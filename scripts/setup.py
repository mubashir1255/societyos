"""Cross-platform local installation. Run from any directory."""

import os, shutil, subprocess, sys, venv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = ROOT / (".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")


def run(args, cwd=ROOT, **kwargs):
    return subprocess.run([str(a) for a in args], cwd=cwd, check=True, **kwargs)


def main():
    if sys.version_info < (3, 12):
        raise RuntimeError("Install Python 3.12 or newer, then rerun setup.")
    node = shutil.which("node")
    npm = shutil.which("npm")
    if not node or not npm:
        raise RuntimeError(
            "Install Node.js 22 or newer, reopen your terminal, then rerun setup."
        )
    major = int(
        subprocess.check_output([node, "--version"], text=True)
        .strip()
        .lstrip("v")
        .split(".")[0]
    )
    if major < 22:
        raise RuntimeError("Node.js 22 or newer is required.")
    if not PYTHON.exists():
        venv.EnvBuilder(with_pip=True).create(ROOT / ".venv")
    run(
        [
            PYTHON,
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "-r",
            ROOT / "backend/requirements.lock.txt",
        ]
    )
    run([PYTHON, ROOT / "scripts/configure.py"])
    run([npm, "ci", "--no-fund"], cwd=ROOT / "frontend")
    manage = [PYTHON, ROOT / "backend/manage.py"]
    run(manage + ["migrate", "--noinput"])
    run(manage + ["createcachetable"])
    run(manage + ["collectstatic", "--noinput"])
    if "--no-demo" not in sys.argv:
        result = run(manage + ["seed_demo"], capture_output=True, text=True)
        print(result.stdout)
        if "shared demo password:" in result.stdout:
            file = ROOT / "database/LOCAL_DEMO_CREDENTIALS.txt"
            file.write_text(result.stdout, encoding="utf-8")
            try:
                file.chmod(0o600)
            except OSError:
                pass
        print("Demo credentials: database/LOCAL_DEMO_CREDENTIALS.txt (keep private).")
    print(
        "\nSetup complete. Run start_local.cmd on Windows or python scripts/run_local.py."
    )
    print("Open http://127.0.0.1:3000 (localhost:3000 also works).")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.CalledProcessError) as e:
        print("\nSETUP FAILED:", e, file=sys.stderr)
        sys.exit(1)
