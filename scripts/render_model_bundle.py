"""Move ignored model artifacts to Render through a shared plaintext secret file."""

from __future__ import annotations

import argparse
import base64
import io
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

REPO_ROOT = Path(__file__).resolve().parents[1]
SECRET_FILE = Path("/etc/secrets/churnbrief-models.b64")
SECRET_MAX_BYTES = 1_000_000
VERSION_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
ARTIFACTS = {
    "model.cbm",
    "model.joblib",
    "calibrator.joblib",
    "feature_schema.json",
    "metrics.json",
    "global_shap.json",
    "reference_stats.json",
    "manifest.json",
}


def pack(models: Path, output: Path) -> None:
    """Create the plaintext secret from the current and retained model versions."""
    current = (models / "CURRENT").read_text(encoding="utf-8").strip()
    versions = [
        path
        for path in sorted((models / "versions").iterdir())
        if path.is_dir() and not path.is_symlink() and VERSION_NAME.fullmatch(path.name)
    ]
    if not any(path.name == current for path in versions):
        raise ValueError("models/CURRENT must point to a local version directory")

    buffer = io.BytesIO()
    with ZipFile(buffer, mode="w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("CURRENT", f"{current}\n")
        for version in versions:
            if not (version / "manifest.json").is_file():
                raise ValueError(f"Missing manifest for model {version.name}")
            for name in sorted(ARTIFACTS):
                artifact = version / name
                if artifact.is_file() and not artifact.is_symlink():
                    archive.write(artifact, f"versions/{version.name}/{name}")
    encoded = base64.b64encode(buffer.getvalue())
    if len(encoded) > SECRET_MAX_BYTES:
        raise ValueError("Model bundle exceeds the Render secret file limit")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(encoded)


def unpack(secret: Path, models: Path) -> None:
    """Stage files from the deployment secret in an empty runtime model directory."""
    encoded = secret.read_bytes().strip()
    if len(encoded) > SECRET_MAX_BYTES:
        raise ValueError("Model bundle exceeds the Render secret file limit")
    with ZipFile(io.BytesIO(base64.b64decode(encoded, validate=True))) as archive:
        names = archive.namelist()
        if len(set(names)) != len(names) or "CURRENT" not in names:
            raise ValueError("Model bundle needs a unique CURRENT and unique artifacts")
        for name in names:
            if name != "CURRENT":
                parts = name.split("/")
                if (
                    len(parts) != 3
                    or parts[0] != "versions"
                    or not VERSION_NAME.fullmatch(parts[1])
                    or parts[2] not in ARTIFACTS
                ):
                    raise ValueError("Invalid entry in the model bundle")
        current = archive.read("CURRENT").decode("utf-8").strip()
        if (
            not VERSION_NAME.fullmatch(current)
            or f"versions/{current}/manifest.json" not in names
        ):
            raise ValueError("Model bundle is missing its current version manifest")
        models.mkdir(parents=True)
        for name in names:
            path = models / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.read(name))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pack_parser = commands.add_parser("pack")
    pack_parser.add_argument("--models", type=Path, default=REPO_ROOT / "models")
    pack_parser.add_argument(
        "--output", type=Path, default=REPO_ROOT / ".pids" / SECRET_FILE.name
    )
    unpack_parser = commands.add_parser("unpack")
    unpack_parser.add_argument("--secret", type=Path, default=SECRET_FILE)
    unpack_parser.add_argument("--models", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "pack":
        pack(args.models, args.output)
        print(f"Created {args.output} ({args.output.stat().st_size} bytes)")
    else:
        unpack(args.secret, args.models)


if __name__ == "__main__":
    main()
