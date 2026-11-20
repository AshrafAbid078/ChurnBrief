"""Start and stop the four local application processes on Windows."""

from __future__ import annotations

import errno
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

from run import API_DIR, ROOT, WEB_DIR, _build_env

STATE_DIR = ROOT / ".pids"
READY = STATE_DIR / "ready"
STOP = STATE_DIR / "stop"
LOOPBACK = "127.0.0.1"


@contextmanager
def _lock(name: str) -> Iterator[bool]:
    """Hold a Windows file lock, which is released even if the owner exits abruptly."""
    import msvcrt

    with (STATE_DIR / name).open("a+b") as lock_file:
        lock_file.seek(0)
        try:
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            if exc.errno != errno.EACCES:
                raise
            yield False
        else:
            yield True


def _running() -> bool:
    with _lock("stack.lock") as acquired:
        return not acquired


def _origins(env: dict[str, str]) -> tuple[str, int, int]:
    web_url = env.get("WEB_ORIGIN", "http://localhost:3000")
    api_url = env.get("NEXT_PUBLIC_API_URL", "http://localhost:8000")
    web, api = (urlsplit(url) for url in (web_url, api_url))
    if (
        any(
            url.scheme != "http"
            or url.hostname not in ("localhost", LOOPBACK)
            or url.username is not None
            or url.path
            or url.query
            or url.fragment
            for url in (web, api)
        )
        or web.hostname != api.hostname
    ):
        raise ValueError("Use matching HTTP loopback hosts in WEB_ORIGIN and NEXT_PUBLIC_API_URL.")
    web_port, api_port = web.port or 80, api.port or 80
    if web_port == api_port:
        raise ValueError("WEB_ORIGIN and NEXT_PUBLIC_API_URL must use different ports.")
    return web_url, web_port, api_port


def _spawn(name: str, command: list[str], cwd: Path, env: dict[str, str]) -> subprocess.Popen:
    with (STATE_DIR / f"{name}.log").open("w", encoding="utf-8") as output:
        return subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )


def _http_ready(port: int, path: str) -> bool:
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with direct.open(f"http://{LOOPBACK}:{port}{path}", timeout=1) as response:
            return response.status == 200
    except OSError:
        return False


def _check_children(children: dict[str, subprocess.Popen]) -> None:
    for name, child in children.items():
        if child.poll() is not None:
            raise RuntimeError(f"{name} exited with code {child.returncode}. See .pids/{name}.log.")


def _supervise(uv: str) -> None:
    from windows_job import contain_process_tree

    with _lock("stack.lock") as acquired:
        if not acquired:
            raise RuntimeError("The local stack is already running.")
        contain_process_tree()
        env = _build_env()
        _, web_port, api_port = _origins(env)
        for port in (web_port, api_port):
            with socket.socket() as listener:
                listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                try:
                    listener.bind((LOOPBACK, port))
                except OSError as exc:
                    raise RuntimeError(f"Port {port} is unavailable on {LOOPBACK}.") from exc

        node = shutil.which("node")
        next_cli = WEB_DIR / "node_modules" / "next" / "dist" / "bin" / "next"
        if node is None or not next_cli.is_file():
            raise RuntimeError("Install Node.js and the locked web dependencies first.")
        web_env = os.environ.copy()
        for key in (
            "DATABASE_URL",
            "REDIS_URL",
            "SECRET_KEY",
            "CSRF_SECRET",
            "DEMO_ANALYST_PASSWORD",
            "DEMO_MANAGER_PASSWORD",
        ):
            web_env.pop(key, None)
        web_env["NEXT_PUBLIC_API_URL"] = env.get("NEXT_PUBLIC_API_URL", "http://localhost:8000")
        web_env["NEXT_TELEMETRY_DISABLED"] = "1"
        next_command = [node, str(next_cli)]
        build = _spawn("web-build", [*next_command, "build"], WEB_DIR, web_env)
        if build.wait() != 0:
            raise RuntimeError("Next.js build failed. See .pids/web-build.log.")

        python = [uv, "run", "--no-sync", "python", "-m"]
        celery = [*python, "celery", "-A", "app.workers.celery_app"]
        commands = {
            "api": (
                [*python, "uvicorn", "app.main:app", "--host", LOOPBACK, "--port", str(api_port)],
                API_DIR,
                env,
            ),
            "worker": ([*celery, "worker", "--pool=solo", "--loglevel=info"], API_DIR, env),
            "beat": (
                [
                    *celery,
                    "beat",
                    "--loglevel=info",
                    "--schedule",
                    str(STATE_DIR / "celerybeat-schedule"),
                ],
                API_DIR,
                env,
            ),
            "web": (
                [*next_command, "start", "--hostname", LOOPBACK, "--port", str(web_port)],
                WEB_DIR,
                web_env,
            ),
        }
        children = {name: _spawn(name, *spec) for name, spec in commands.items()}
        try:
            deadline = time.monotonic() + 45
            while not STOP.exists() and time.monotonic() < deadline:
                _check_children(children)
                if _http_ready(api_port, "/ready") and _http_ready(web_port, "/"):
                    _check_children(children)
                    READY.touch()
                    break
                time.sleep(0.25)
            else:
                if not STOP.exists():
                    raise RuntimeError("Startup timed out. Verify bootstrap and check .pids/*.log.")

            while not STOP.exists():
                _check_children(children)
                time.sleep(0.25)
        finally:
            READY.unlink(missing_ok=True)


def up(uv: str) -> int:
    """Build the web app and launch one supervised stack."""
    STATE_DIR.mkdir(exist_ok=True)
    with _lock("command.lock") as acquired:
        if not acquired:
            raise RuntimeError("Another up or down command is in progress.")
        if _running():
            print("The local stack is already running.")
            return 0

        web_url, _, _ = _origins(_build_env())
        READY.unlink(missing_ok=True)
        STOP.unlink(missing_ok=True)
        print("Building the web app and starting the local stack (.pids/*.log)...", flush=True)
        command = [sys._base_executable, str(Path(__file__).resolve()), uv]
        supervisor = _spawn("supervisor", command, ROOT, os.environ.copy())
        deadline = time.monotonic() + 180
        try:
            while supervisor.poll() is None and time.monotonic() < deadline:
                if READY.exists():
                    print(f"ChurnBrief is running at {web_url}.")
                    return 0
                time.sleep(0.25)
        except KeyboardInterrupt:
            supervisor.terminate()
            supervisor.wait(timeout=10)
            return 130

        if supervisor.poll() is None:
            supervisor.terminate()
            supervisor.wait(timeout=10)
        raise RuntimeError("The local stack failed to start. See .pids/supervisor.log.")


def down() -> int:
    """Request shutdown of this checkout's supervised stack."""
    STATE_DIR.mkdir(exist_ok=True)
    with _lock("command.lock") as acquired:
        if not acquired:
            raise RuntimeError("Another up or down command is in progress.")
        if not _running():
            print("The local stack is already stopped.")
            return 0

        STOP.touch()
        deadline = time.monotonic() + 15
        while _running():
            if time.monotonic() >= deadline:
                raise RuntimeError("Shutdown timed out. See .pids/supervisor.log.")
            time.sleep(0.25)
        print("Stopped the local application stack.")
        return 0


if __name__ == "__main__":
    _supervise(sys.argv[1])
