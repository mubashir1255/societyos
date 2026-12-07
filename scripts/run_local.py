"""Start both local servers and stop both on Ctrl+C; never kills unrelated processes."""

from pathlib import Path
import os, shutil, socket, subprocess, sys, time

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")


def main():
    if not PYTHON.exists() or not (ROOT / "frontend/node_modules/next").exists():
        raise RuntimeError("Run setup_local.cmd or python scripts/setup.py first.")
    for port in (8000, 3000):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                raise RuntimeError(
                    f"Port {port} is busy. Stop its server and rerun. No process has been stopped automatically."
                )
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings.development",
        "NEXT_TELEMETRY_DISABLED": "1",
    }
    subprocess.run(
        [str(PYTHON), str(ROOT / "scripts/configure.py")], check=True, env=env
    )
    for args in [["migrate", "--noinput"], ["createcachetable"]]:
        subprocess.run(
            [str(PYTHON), str(ROOT / "backend/manage.py"), *args], check=True, env=env
        )
    node = shutil.which("node")
    if not node:
        raise RuntimeError(
            "Node.js is not on PATH. Reopen your terminal after installing it."
        )
    children = []
    try:
        children.append(
            subprocess.Popen(
                [str(PYTHON), "manage.py", "runserver", "127.0.0.1:8000", "--noreload"],
                cwd=ROOT / "backend",
                env=env,
            )
        )
        args = (
            ["scripts/start.mjs"]
            if "--production-build" in sys.argv
            else ["node_modules/next/dist/bin/next", "dev", "--hostname", "127.0.0.1"]
        )
        children.append(subprocess.Popen([node, *args], cwd=ROOT / "frontend", env=env))
        print(
            "\nSocietyOS: http://127.0.0.1:3000\nPress Ctrl+C to stop both servers.\n",
            flush=True,
        )
        while all(p.poll() is None for p in children):
            time.sleep(0.5)
        if any(p.returncode not in (None, 0) for p in children):
            raise RuntimeError("A server exited. Read its error above.")
    except KeyboardInterrupt:
        print("\nStopping local servers…")
    finally:
        for p in children:
            if p.poll() is None:
                p.terminate()
        for p in children:
            try:
                p.wait(timeout=8)
            except subprocess.TimeoutExpired:
                p.kill()


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.CalledProcessError) as e:
        print(e, file=sys.stderr)
        sys.exit(1)
