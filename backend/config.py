import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
try:
    if os.access(BASE_DIR, os.W_OK):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
except OSError:
    pass
FRONTEND_DIR = BASE_DIR / "frontend"


def _load_dotenv() -> None:
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


_load_dotenv()

TURSO_DATABASE_URL = os.getenv("TURSO_DATABASE_URL", "").strip()
TURSO_AUTH_TOKEN = os.getenv("TURSO_AUTH_TOKEN", "").strip()

DEFAULT_SQLITE_PATH = (DATA_DIR / "autowheel.db").as_posix()
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_SQLITE_PATH}")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = "postgresql://" + DATABASE_URL[len("postgres://"):]

SECRET_KEY = os.getenv("SECRET_KEY", "autowheel-dev-secret-change-in-production")
COMPANY_ID = int(os.getenv("COMPANY_ID", "1"))
SESSION_COOKIE_NAME = "autowheel_session"
SESSION_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days
