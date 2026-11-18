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

UNIMPLEMENTED_TASKS = (
    "bootstrap",
    "up",
    "down",
    "migrate",
    "seed",
    "train",
    "promote",
    "load-demo",
    "gen-client",
)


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


def _build_env() -> dict[str, str]:
    """Return environment variables with a writable UV_CACHE_DIR fallback."""
    env = os.environ.copy()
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


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments and dispatch the requested task."""
    all_tasks = [
        "lint",
        "test",
        "ml-test",
        "api-test",
        "web-test",
        *UNIMPLEMENTED_TASKS,
    ]
    parser = argparse.ArgumentParser(description="ChurnBrief task runner")
    parser.add_argument("task", choices=all_tasks, help="Task to execute")
    args = parser.parse_args(argv)

    if args.task in UNIMPLEMENTED_TASKS:
        print(
            f"Task '{args.task}' is not implemented yet (scheduled for a later prompt).",
            file=sys.stderr,
        )
        return 1

    dispatch = {
        "lint": task_lint,
        "test": task_test,
        "ml-test": task_ml_test,
        "api-test": task_api_test,
        "web-test": task_web_test,
    }
    try:
        return dispatch[args.task]()
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
