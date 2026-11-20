"""Standard-library task runner for ChurnBrief."""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ML_DIR = ROOT / "ml"
API_DIR = ROOT / "apps" / "api"
WEB_DIR = ROOT / "apps" / "web"


def _find_uv() -> str:
    """Locate the uv executable across PATH and common Windows install directories."""
    found = shutil.which("uv")
    if found:
        return found

    candidates: list[Path] = []
    user_profile = os.environ.get("USERPROFILE")
    local_app_data = os.environ.get("LOCALAPPDATA")

    if user_profile:
        home = Path(user_profile)
        candidates.extend(
            [
                home / ".local" / "bin" / "uv.exe",
                home / ".cargo" / "bin" / "uv.exe",
            ]
        )

    if local_app_data:
        winget_pkgs = Path(local_app_data) / "Microsoft" / "WinGet" / "Packages"
        if winget_pkgs.exists():
            candidates.extend(winget_pkgs.glob("astral-sh.uv*\\uv.exe"))
        candidates.append(Path(local_app_data) / "Microsoft" / "WinGet" / "Links" / "uv.exe")

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)

    raise FileNotFoundError(
        "Could not find 'uv'. Install uv and ensure it is on PATH."
    )


def _find_pnpm() -> str:
    """Locate the pnpm executable across PATH and common Windows npm directories."""
    for name in ("pnpm.cmd", "pnpm"):
        found = shutil.which(name)
        if found:
            return found

    app_data = os.environ.get("APPDATA")
    if app_data:
        for exe in ("pnpm.cmd", "pnpm.exe"):
            candidate = Path(app_data) / "npm" / exe
            if candidate.is_file():
                return str(candidate)

    raise FileNotFoundError(
        "Could not find 'pnpm'. Install pnpm and ensure it is on PATH."
    )


def _load_dotenv(env: dict[str, str]) -> None:
    """Populate missing env vars from .env when present."""
    dotenv_path = ROOT / ".env"
    if not dotenv_path.is_file():
        return
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in env:
            env[key] = value


def _build_env() -> dict[str, str]:
    """Return environment variables with .env defaults and a writable UV_CACHE_DIR fallback."""
    env = os.environ.copy()
    _load_dotenv(env)
    if "UV_CACHE_DIR" not in env:
        local_app_data = env.get("LOCALAPPDATA")
        default_cache = Path(local_app_data) / "uv" / "cache" if local_app_data else None
        cache_usable = False
        if default_cache is not None:
            try:
                default_cache.mkdir(parents=True, exist_ok=True)
                probe = default_cache / ".write_probe"
                probe.write_text("ok", encoding="utf-8")
                probe.unlink()
                cache_usable = True
            except OSError:
                cache_usable = False
        if not cache_usable:
            env["UV_CACHE_DIR"] = str(Path(tempfile.gettempdir()) / "uv-cache")
    return env


def _run(cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> int:
    """Run a subprocess in cwd, streaming output directly, and return its exit code."""
    print(f"+ [{cwd.relative_to(ROOT) if cwd != ROOT else '.'}] {' '.join(cmd)}", flush=True)
    completed = subprocess.run(cmd, cwd=str(cwd), env=env or _build_env(), check=False)
    return completed.returncode


def task_lint() -> int:
    """Run Python (ruff) and frontend (ESLint + tsc) checks."""
    uv = _find_uv()
    pnpm = _find_pnpm()
    env = _build_env()

    steps: list[tuple[list[str], Path]] = [
        ([uv, "run", "--no-sync", "ruff", "check", "."], ML_DIR),
        ([uv, "run", "--no-sync", "ruff", "check", "."], API_DIR),
        (
            [
                uv,
                "run",
                "--no-sync",
                "--project",
                str(API_DIR),
                "ruff",
                "check",
                "--config",
                str(API_DIR / "pyproject.toml"),
                "scripts",
            ],
            ROOT,
        ),
        ([pnpm, "lint"], WEB_DIR),
        ([pnpm, "typecheck"], WEB_DIR),
    ]
    for cmd, cwd in steps:
        rc = _run(cmd, cwd=cwd, env=env)
        if rc != 0:
            return rc
    return 0


def task_ml_test() -> int:
    """Run the churnbrief_ml pytest suite."""
    uv = _find_uv()
    return _run([uv, "run", "--no-sync", "pytest"], cwd=ML_DIR)


def task_api_test() -> int:
    """Run the FastAPI backend pytest suite."""
    uv = _find_uv()
    return _run([uv, "run", "--no-sync", "pytest"], cwd=API_DIR)


def task_web_test() -> int:
    """Run the Next.js frontend test suite."""
    pnpm = _find_pnpm()
    return _run([pnpm, "test"], cwd=WEB_DIR)


def task_test() -> int:
    """Run ML, API, and Web test suites sequentially."""
    for fn in (task_ml_test, task_api_test, task_web_test):
        rc = fn()
        if rc != 0:
            return rc
    return 0


def task_train(extra_args: list[str] | None = None) -> int:
    """Run the ML training, calibration, evaluation, and bundle export pipeline."""
    uv = _find_uv()
    cmd = [uv, "run", "--no-sync", "python", "-m", "churnbrief_ml.train"]
    if extra_args:
        cmd.extend(extra_args)
    env = _build_env()
    # MLflow writes Unicode run links even when Windows redirects stdout.
    env["PYTHONIOENCODING"] = "utf-8"
    return _run(cmd, cwd=ML_DIR, env=env)


def task_migrate(extra_args: list[str] | None = None) -> int:
    """Apply Alembic database migrations (defaults to upgrade head)."""
    uv = _find_uv()
    alembic_args = extra_args if extra_args else ["upgrade", "head"]
    return _run([uv, "run", "--no-sync", "alembic", *alembic_args], cwd=API_DIR)


def task_promote(extra_args: list[str] | None = None) -> int:
    """Validate and promote a trained model bundle."""
    uv = _find_uv()
    cmd = [
        uv,
        "run",
        "--no-sync",
        "--project",
        str(API_DIR),
        "python",
        str(ROOT / "scripts" / "promote_model.py"),
    ]
    if extra_args:
        cmd.extend(extra_args)
    return _run(cmd, cwd=ROOT)


def task_seed() -> int:
    """Seed demo users and placeholder action catalog rows."""
    uv = _find_uv()
    for script_name in ("seed_users.py", "seed_actions.py"):
        rc = _run(
            [
                uv,
                "run",
                "--no-sync",
                "--project",
                str(API_DIR),
                "python",
                str(ROOT / "scripts" / script_name),
            ],
            cwd=ROOT,
        )
        if rc != 0:
            return rc
    return 0


def task_load_demo(extra_args: list[str] | None = None) -> int:
    """Validate, load, and score the classic Telco demo batch."""
    uv = _find_uv()
    cmd = [
        uv,
        "run",
        "--no-sync",
        "--project",
        str(API_DIR),
        "python",
        str(ROOT / "scripts" / "load_demo_batch.py"),
    ]
    if extra_args:
        cmd.extend(extra_args)
    return _run(cmd, cwd=ROOT)


def task_bootstrap() -> int:
    """Verify dataset, train if unbuilt, migrate DB, promote model, and seed demo records."""
    csv_path = ML_DIR / "data" / "raw" / "WA_Fn-UseC_-Telco-Customer-Churn.csv"
    if not csv_path.is_file():
        print(
            f"Missing classic IBM Telco CSV at {csv_path}. "
            "Download it manually (see README.md) and retry bootstrap.",
            file=sys.stderr,
        )
        return 1

    env = _build_env()
    expected_version = env.get("EXPECTED_MODEL_VERSION", "v1")
    model_dir_cfg = Path(env.get("MODEL_DIR", "models"))
    models_dir = model_dir_cfg if model_dir_cfg.is_absolute() else (ROOT / model_dir_cfg)
    manifest_path = models_dir / "versions" / expected_version / "manifest.json"

    if not manifest_path.is_file():
        rc = task_train()
        if rc != 0:
            return rc
    else:
        print(f"Found existing model bundle at {manifest_path}; skipping retrain.", flush=True)

    for step in (task_migrate, task_promote, task_seed):
        rc = step()
        if rc != 0:
            return rc
    return 0


def task_gen_client() -> int:
    """Export FastAPI OpenAPI schema and generate TypeScript types for apps/web."""
    uv = _find_uv()
    pnpm = _find_pnpm()
    env = _build_env()
    openapi_out = WEB_DIR / "src" / "lib" / "api" / "openapi.json"
    types_out = WEB_DIR / "src" / "lib" / "api" / "schema.d.ts"
    openapi_out.parent.mkdir(parents=True, exist_ok=True)

    export_code = (
        "import json; from pathlib import Path; from app.main import create_app; "
        f"Path({str(openapi_out)!r}).write_text("
        "json.dumps(create_app().openapi(), indent=2) + '\\n', encoding='utf-8')"
    )
    rc = _run([uv, "run", "--no-sync", "python", "-c", export_code], cwd=API_DIR, env=env)
    if rc != 0:
        return rc
    return _run(
        [
            pnpm,
            "exec",
            "openapi-typescript",
            str(openapi_out.relative_to(WEB_DIR)),
            "-o",
            str(types_out.relative_to(WEB_DIR)),
        ],
        cwd=WEB_DIR,
        env=env,
    )


def task_up() -> int:
    """Start the local API, Celery worker and beat, and Next.js."""
    if os.name != "nt":
        raise RuntimeError("The local stack runner requires Windows.")
    from local_stack import up

    return up(_find_uv())


def task_down() -> int:
    """Stop the application processes started by up."""
    if os.name != "nt":
        raise RuntimeError("The local stack runner requires Windows.")
    from local_stack import down

    return down()


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments and dispatch the requested task."""
    all_tasks = [
        "lint",
        "test",
        "ml-test",
        "api-test",
        "web-test",
        "train",
        "migrate",
        "promote",
        "seed",
        "load-demo",
        "bootstrap",
        "gen-client",
        "up",
        "down",
    ]
    parser = argparse.ArgumentParser(description="ChurnBrief task runner")
    parser.add_argument("task", choices=all_tasks, help="Task to execute")
    parser.add_argument("extra", nargs=argparse.REMAINDER, help="Optional task arguments")
    args = parser.parse_args(argv)

    extra_dispatch = {
        "train": task_train,
        "migrate": task_migrate,
        "promote": task_promote,
        "load-demo": task_load_demo,
    }
    if args.task in extra_dispatch:
        try:
            return extra_dispatch[args.task](args.extra)
        except FileNotFoundError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 1

    dispatch = {
        "lint": task_lint,
        "test": task_test,
        "ml-test": task_ml_test,
        "api-test": task_api_test,
        "web-test": task_web_test,
        "seed": task_seed,
        "bootstrap": task_bootstrap,
        "gen-client": task_gen_client,
        "up": task_up,
        "down": task_down,
    }
    try:
        return dispatch[args.task]()
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
