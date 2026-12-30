"""PRAVIZ WORKSPACE — One-command local runner & smoke-test script.

Uses only Python's standard library so you can run it immediately:
    python run_local.py

Useful flags:
    python run_local.py --seed          # Run MongoDB seed script before starting
    python run_local.py --test          # Run backend pytest + frontend build check
    python run_local.py --backend-only  # Start only FastAPI backend
    python run_local.py --frontend-only # Start only Vite React frontend
    python run_local.py --with-celery   # Also start Celery worker & beat (requires Redis)
    python run_local.py --skip-install  # Skip pip/npm dependency install checks
    python run_local.py --no-browser    # Do not auto-open the browser
"""

from __future__ import annotations

import argparse
import getpass
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import TextIO

ROOT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = ROOT_DIR / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"
ENV_FILE = ROOT_DIR / ".env"
ENV_EXAMPLE = ROOT_DIR / ".env.example"

IS_WINDOWS = os.name == "nt"
BACKEND_PORT = 8000
FRONTEND_PORT = 5173
BACKEND_URL = f"http://127.0.0.1:{BACKEND_PORT}"
FRONTEND_URL = f"http://localhost:{FRONTEND_PORT}"


def log(prefix: str, message: str) -> None:
    print(f"[{prefix}] {message}", flush=True)


def venv_dir() -> Path:
    return BACKEND_DIR / ".venv"


def venv_python() -> Path:
    if IS_WINDOWS:
        return venv_dir() / "Scripts" / "python.exe"
    return venv_dir() / "bin" / "python"


def read_env_file(path: Path) -> dict[str, str]:
    data: dict[str, str] = {}
    if not path.exists():
        return data
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        data[key.strip()] = val.strip()
    return data


def update_env_values(path: Path, updates: dict[str, str]) -> None:
    lines = path.read_text(encoding="utf-8").splitlines()
    remaining = dict(updates)
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                out.append(f"{key}={remaining.pop(key)}")
                continue
        out.append(line)
    for key, val in remaining.items():
        out.append(f"{key}={val}")
    path.write_text("\n".join(out) + "\n", encoding="utf-8")


def ensure_env_file(prompt_seed_passwords: bool) -> dict[str, str]:
    if not ENV_FILE.exists():
        if not ENV_EXAMPLE.exists():
            raise RuntimeError("Missing .env.example in workspace root.")
        shutil.copyfile(ENV_EXAMPLE, ENV_FILE)
        log("ENV", "Created .env from .env.example.")

    env_vars = read_env_file(ENV_FILE)
    updates: dict[str, str] = {}

    jwt_secret = env_vars.get("JWT_SECRET_KEY", "")
    if not jwt_secret or jwt_secret.startswith("replace_with_") or len(jwt_secret) < 32:
        updates["JWT_SECRET_KEY"] = secrets.token_urlsafe(48)
        log("ENV", "Generated a strong random JWT_SECRET_KEY in .env.")

    # Ensure local frontend URLs work smoothly
    if not env_vars.get("APP_BASE_URL"):
        updates["APP_BASE_URL"] = FRONTEND_URL
    if not env_vars.get("MONGODB_URI"):
        updates["MONGODB_URI"] = "mongodb://localhost:27017"
    if not env_vars.get("MONGODB_DB_NAME"):
        updates["MONGODB_DB_NAME"] = "praviz_workspace"

    if prompt_seed_passwords:
        print()
        log("SEED", "Checking founder & admin seed password env vars (must be >= 10 chars).")
        for key, label in [
            ("SEED_CTO_PASSWORD", f"CTO ({env_vars.get('SEED_CTO_EMAIL', 'zaid@praviz.local')})"),
            ("SEED_COO_PASSWORD", f"COO ({env_vars.get('SEED_COO_EMAIL', 'pranjal@praviz.local')})"),
            ("SEED_ADMIN_PASSWORD", f"Admin ({env_vars.get('SEED_ADMIN_EMAIL', 'admin@praviz.local')})"),
        ]:
            current = env_vars.get(key, "")
            if len(current) >= 10:
                continue
            if sys.stdin.isatty():
                pw = getpass.getpass(f"  Enter password for {label} (leave blank to skip): ").strip()
                if pw and len(pw) < 10:
                    log("SEED", f"Password too short (< 10 chars); skipping {key}.")
                elif pw:
                    updates[key] = pw
            else:
                log("SEED", f"{key} is empty (non-interactive mode); skipping user creation.")

    if updates:
        update_env_values(ENV_FILE, updates)
        env_vars = read_env_file(ENV_FILE)
    return env_vars


def parse_host_port(uri: str, default_host: str, default_port: int) -> tuple[str, int] | None:
    """Return (host, port) for local tcp URI checks; None for mongodb+srv://."""
    if uri.startswith("mongodb+srv://"):
        return None
    m = re.match(r"^[a-zA-Z0-9+]+://(?:[^@]+@)?([^:/,?]+)(?::(\d+))?", uri)
    if not m:
        return default_host, default_port
    host = m.group(1)
    port = int(m.group(2)) if m.group(2) else default_port
    return host, port


def tcp_check(host: str, port: int, timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def ensure_backend_venv(skip_install: bool) -> Path:
    py = venv_python()
    if not py.exists():
        log("BACKEND", f"Creating virtual environment at {venv_dir()} ...")
        subprocess.run([sys.executable, "-m", "venv", str(venv_dir())], check=True)

    if skip_install:
        return py

    req_file = BACKEND_DIR / "requirements.txt"
    check = subprocess.run(
        [str(py), "-c", "import fastapi, uvicorn, motor, pymongo, dns, argon2, jwt, celery, jinja2"],
        capture_output=True,
    )
    if check.returncode != 0:
        log("BACKEND", "Installing Python dependencies from backend/requirements.txt ...")
        subprocess.run([str(py), "-m", "pip", "install", "--upgrade", "pip"], check=True)
        subprocess.run([str(py), "-m", "pip", "install", "-r", str(req_file)], check=True)
    else:
        log("BACKEND", "Python dependencies already installed.")
    return py


def ensure_frontend_deps(skip_install: bool) -> str | None:
    npm_cmd = shutil.which("npm.cmd" if IS_WINDOWS else "npm") or shutil.which("npm")
    if not npm_cmd:
        log("FRONTEND", "WARNING: 'npm' was not found in PATH. Install Node.js 18+ to run the frontend.")
        return None

    node_modules = FRONTEND_DIR / "node_modules"
    if not skip_install and not node_modules.exists():
        log("FRONTEND", "Installing npm dependencies in frontend/ ...")
        subprocess.run([npm_cmd, "install"], cwd=str(FRONTEND_DIR), check=True)
    else:
        log("FRONTEND", "Frontend node_modules ready.")
    return npm_cmd


def maybe_start_docker_services(env_vars: dict[str, str], with_celery: bool) -> None:
    mongo_hp = parse_host_port(env_vars.get("MONGODB_URI", "mongodb://localhost:27017"), "localhost", 27017)
    mongo_ok = mongo_hp is None or tcp_check(*mongo_hp)
    redis_hp = parse_host_port(env_vars.get("REDIS_URL", "redis://localhost:6379/0"), "localhost", 6379)
    redis_ok = redis_hp is None or tcp_check(*redis_hp)

    if mongo_ok and (not with_celery or redis_ok):
        if mongo_hp:
            log("DB", f"MongoDB reachable at {mongo_hp[0]}:{mongo_hp[1]}.")
        else:
            log("DB", "Using MongoDB Atlas URI (mongodb+srv://).")
        return

    docker_cmd = shutil.which("docker")
    if not mongo_ok:
        log("DB", f"MongoDB is NOT reachable at {mongo_hp[0]}:{mongo_hp[1]}.")
    if with_celery and not redis_ok:
        log("REDIS", f"Redis is NOT reachable at {redis_hp[0]}:{redis_hp[1]}.")

    if docker_cmd and sys.stdin.isatty():
        answer = input("  Start missing local services with 'docker compose up -d'? [Y/n]: ").strip().lower()
        if answer in ("", "y", "yes"):
            services = []
            if not mongo_ok:
                services.append("mongo")
            if with_celery and not redis_ok:
                services.append("redis")
            log("DOCKER", f"Starting services: {', '.join(services)} ...")
            res = subprocess.run([docker_cmd, "compose", "up", "-d", *services], cwd=str(ROOT_DIR))
            if res.returncode == 0:
                for _ in range(15):
                    if (mongo_hp is None or tcp_check(*mongo_hp)) and (
                        not with_celery or redis_hp is None or tcp_check(*redis_hp)
                    ):
                        log("DOCKER", "Database services are ready.")
                        return
                    time.sleep(1)
            log("DOCKER", "Services may still be starting or Docker daemon is not running.")
    else:
        log(
            "DB",
            "Start MongoDB locally (or set MONGODB_URI to Atlas in .env), then re-run this script. "
            "The API will still start, but DB-backed endpoints require MongoDB.",
        )


def run_seed(py: Path, env: dict[str, str]) -> None:
    log("SEED", "Running MongoDB seed script (python -m app.scripts.seed) ...")
    res = subprocess.run([str(py), "-m", "app.scripts.seed"], cwd=str(BACKEND_DIR), env=env)
    if res.returncode != 0:
        log("SEED", "WARNING: Seed script failed. Check MONGODB_URI and MongoDB status.")
    else:
        log("SEED", "Seed script completed.")


def run_reset_password(py: Path, env: dict[str, str], email: str) -> int:
    normalized = email.strip().lower()
    pw = getpass.getpass(f"Enter NEW password for {normalized} (min 10 chars, leave blank to auto-generate): ").strip()
    if not pw:
        pw = secrets.token_urlsafe(14)
        print(f"[AUTH] Generated password for {normalized}: {pw}")
    elif len(pw) < 10:
        log("ERROR", "Password must be at least 10 characters.")
        return 1

    reset_env = dict(env)
    reset_env["RESET_USER_EMAIL"] = normalized
    reset_env["RESET_USER_PASSWORD"] = pw
    code = (
        "import os, sys; "
        "from app.core.database import get_sync_db, utc_now; "
        "from app.core.security import hash_password; "
        "email = os.environ['RESET_USER_EMAIL']; "
        "pw = os.environ['RESET_USER_PASSWORD']; "
        "db = get_sync_db(); "
        "res = db['users'].update_one({'email': email}, {'$set': {'password_hash': hash_password(pw), 'is_active': True, 'must_change_password': False, 'updated_at': utc_now()}}); "
        "print('UPDATED' if res.matched_count else 'NOT_FOUND'); "
        "sys.exit(0 if res.matched_count else 2)"
    )
    res = subprocess.run([str(py), "-c", code], cwd=str(BACKEND_DIR), env=reset_env)
    if res.returncode == 0:
        log("AUTH", f"Password updated in MongoDB for {normalized}. You can sign in now.")
        return 0
    if res.returncode == 2:
        log("AUTH", f"User '{normalized}' was not found in MongoDB. Run 'python run_local.py --seed' first.")
        return 1
    log("ERROR", "Failed to reset password. Check MongoDB connection.")
    return 1


def run_tests(py: Path, npm_cmd: str | None) -> int:
    log("TEST", "Running backend pytest suite ...")
    be_res = subprocess.run([str(py), "-m", "pytest"], cwd=str(BACKEND_DIR))
    fe_code = 0
    if npm_cmd:
        log("TEST", "Running frontend TypeScript + Vite production build check ...")
        fe_res = subprocess.run([npm_cmd, "run", "build"], cwd=str(FRONTEND_DIR))
        fe_code = fe_res.returncode
    else:
        log("TEST", "Skipping frontend build check (npm not found).")

    if be_res.returncode == 0 and fe_code == 0:
        log("TEST", "ALL CHECKS PASSED.")
        return 0
    log("TEST", f"Checks finished with errors (pytest={be_res.returncode}, frontend_build={fe_code}).")
    return 1


def stream_output(name: str, pipe: TextIO | None) -> None:
    if pipe is None:
        return
    try:
        for line in pipe:
            print(f"[{name}] {line.rstrip()}", flush=True)
    except Exception:
        pass


def fetch_json(url: str, timeout: float = 2.0) -> tuple[int, dict | str]:
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                return resp.status, json.loads(raw)
            except json.JSONDecodeError:
                return resp.status, raw
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            return err.code, json.loads(raw)
        except json.JSONDecodeError:
            return err.code, raw
    except Exception as exc:
        return 0, str(exc)


def wait_and_smoke_test(check_backend: bool, check_frontend: bool, open_browser: bool) -> None:
    if check_backend:
        log("CHECK", f"Waiting for FastAPI backend at {BACKEND_URL}/health ...")
        backend_up = False
        for _ in range(30):
            code, payload = fetch_json(f"{BACKEND_URL}/health", timeout=1.5)
            if code == 200:
                log("CHECK", f"Backend healthy: {payload}")
                backend_up = True
                break
            time.sleep(0.75)
        if backend_up:
            db_code, db_payload = fetch_json(f"{BACKEND_URL}/api/v1/health/db", timeout=3.0)
            if db_code == 200:
                log("CHECK", f"MongoDB healthy: {db_payload}")
            else:
                log("CHECK", f"MongoDB probe returned HTTP {db_code}: {db_payload}")
        else:
            log("CHECK", "WARNING: Backend did not respond within timeout. Check [BACKEND] logs above.")

    if check_frontend:
        log("CHECK", f"Waiting for Vite frontend at {FRONTEND_URL} ...")
        for _ in range(30):
            if tcp_check("127.0.0.1", FRONTEND_PORT, timeout=1.0):
                log("CHECK", f"Frontend reachable at {FRONTEND_URL}")
                break
            time.sleep(0.75)

    print("\n" + "=" * 68)
    print("  PRAVIZ WORKSPACE — LOCAL TEST SERVER READY")
    print("=" * 68)
    if check_frontend:
        print(f"  Frontend App : {FRONTEND_URL}")
    if check_backend:
        print(f"  API Health   : {BACKEND_URL}/health")
        print(f"  DB Health    : {BACKEND_URL}/api/v1/health/db")
        print(f"  Swagger Docs : {BACKEND_URL}/api/v1/docs")
    print("  Stop servers : Press Ctrl+C")
    print("=" * 68 + "\n", flush=True)

    if open_browser:
        target = FRONTEND_URL if check_frontend else f"{BACKEND_URL}/api/v1/docs"
        try:
            webbrowser.open(target)
        except Exception:
            pass


def terminate_processes(procs: list[tuple[str, subprocess.Popen[str]]]) -> None:
    for name, proc in procs:
        if proc.poll() is not None:
            continue
        log("STOP", f"Stopping {name} (pid={proc.pid}) ...")
        try:
            if IS_WINDOWS:
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                    capture_output=True,
                )
            else:
                proc.send_signal(signal.SIGTERM)
                proc.wait(timeout=5)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def main() -> int:
    parser = argparse.ArgumentParser(description="Run PRAVIZ WORKSPACE locally for testing.")
    parser.add_argument("--seed", action="store_true", help="Run MongoDB seed script before starting.")
    parser.add_argument("--reset-password", metavar="EMAIL", help="Reset password for an existing user in MongoDB.")
    parser.add_argument("--test", action="store_true", help="Run backend pytest & frontend build check only.")
    parser.add_argument("--backend-only", action="store_true", help="Run only the FastAPI backend.")
    parser.add_argument("--frontend-only", action="store_true", help="Run only the Vite frontend.")
    parser.add_argument("--with-celery", action="store_true", help="Also start Celery worker & beat.")
    parser.add_argument("--skip-install", action="store_true", help="Skip dependency installation checks.")
    parser.add_argument("--no-browser", action="store_true", help="Do not open browser automatically.")
    args = parser.parse_args()

    if args.backend_only and args.frontend_only:
        parser.error("Choose at most one of --backend-only or --frontend-only.")

    run_backend = not args.frontend_only
    run_frontend = not args.backend_only

    try:
        env_vars = ensure_env_file(prompt_seed_passwords=args.seed)
    except Exception as exc:
        log("ERROR", str(exc))
        return 1

    py: Path | None = None
    npm_cmd: str | None = None

    if run_backend or args.test or args.seed or args.reset_password:
        py = ensure_backend_venv(skip_install=args.skip_install)
    if run_frontend or args.test:
        npm_cmd = ensure_frontend_deps(skip_install=args.skip_install)
        if run_frontend and not npm_cmd and not run_backend:
            return 1
        if run_frontend and not npm_cmd:
            run_frontend = False

    if args.reset_password:
        assert py is not None
        reset_env = os.environ.copy()
        reset_env.update(env_vars)
        return run_reset_password(py, reset_env, args.reset_password)

    if args.test:
        assert py is not None
        return run_tests(py, npm_cmd)

    if run_backend:
        maybe_start_docker_services(env_vars, with_celery=args.with_celery)

    child_env = os.environ.copy()
    child_env.update(env_vars)

    if args.seed and py is not None:
        run_seed(py, child_env)

    procs: list[tuple[str, subprocess.Popen[str]]] = []
    threads: list[threading.Thread] = []

    def spawn(name: str, cmd: list[str], cwd: Path) -> None:
        log("START", f"Launching {name}: {' '.join(cmd)}")
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            env=child_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        procs.append((name, proc))
        t = threading.Thread(target=stream_output, args=(name, proc.stdout), daemon=True)
        t.start()
        threads.append(t)

    try:
        if run_backend and py is not None:
            spawn(
                "BACKEND",
                [str(py), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(BACKEND_PORT), "--reload"],
                BACKEND_DIR,
            )

        if args.with_celery and run_backend and py is not None:
            worker_cmd = [str(py), "-m", "celery", "-A", "app.tasks.celery_app", "worker", "--loglevel=info"]
            if IS_WINDOWS:
                worker_cmd.extend(["--pool=solo"])
            spawn("CELERY-WORKER", worker_cmd, BACKEND_DIR)
            spawn(
                "CELERY-BEAT",
                [str(py), "-m", "celery", "-A", "app.tasks.celery_app", "beat", "--loglevel=info"],
                BACKEND_DIR,
            )

        if run_frontend and npm_cmd is not None:
            spawn(
                "FRONTEND",
                [npm_cmd, "run", "dev", "--", "--port", str(FRONTEND_PORT)],
                FRONTEND_DIR,
            )

        if not procs:
            log("ERROR", "No services were started.")
            return 1

        wait_and_smoke_test(
            check_backend=run_backend,
            check_frontend=run_frontend,
            open_browser=not args.no_browser,
        )

        # Monitor child processes until Ctrl+C
        while True:
            time.sleep(1)
            for name, proc in procs:
                code = proc.poll()
                if code is not None:
                    log("WARN", f"{name} exited with code {code}.")
                    return code
    except KeyboardInterrupt:
        print()
        log("STOP", "Shutting down local servers...")
    finally:
        terminate_processes(procs)
        log("STOP", "All processes stopped.")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
