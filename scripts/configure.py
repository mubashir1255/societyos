"""Create local settings once. Existing secrets and database choices are preserved."""

from pathlib import Path
import secrets

root = Path(__file__).resolve().parents[1]
(root / "database").mkdir(exist_ok=True)
backend = root / "backend/.env"
if not backend.exists():
    backend.write_text(
        "SECRET_KEY="
        + secrets.token_urlsafe(64)
        + "\nDB_ENGINE=sqlite\nPUBLIC_ORIGIN=http://127.0.0.1:3000\nALLOWED_HOSTS=127.0.0.1,localhost\nTIME_ZONE=Asia/Karachi\n",
        encoding="utf-8",
    )
    try:
        backend.chmod(0o600)
    except OSError:
        pass
front = root / "frontend/.env.local"
if not front.exists():
    front.write_text((root / "frontend/.env.example").read_text(), encoding="utf-8")
print("Local configuration is ready. Existing settings were preserved.")
