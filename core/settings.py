"""Pengaturan dari environment (Railway Variables / .env). Semua opsional untuk jalan lokal."""
import os, pathlib

def _env(k, d=""): return os.environ.get(k, d).strip()

ROOT = pathlib.Path(__file__).resolve().parent.parent
try:
    from dotenv import load_dotenv; load_dotenv(ROOT / ".env")
except Exception:
    pass

SERVICE_ID = _env("SERVICE_ID", "area-bermain")
ROOM_ID = _env("ROOM_ID", "")

# --- Firestore proyek Firebase milik service ini. Kosong = SQLite lokal ---
FIREBASE_CREDENTIALS = _env("FIREBASE_CREDENTIALS")
FIREBASE_PROJECT_ID = _env("FIREBASE_PROJECT_ID")
FIREBASE_CLIENT_EMAIL = _env("FIREBASE_CLIENT_EMAIL")
FIREBASE_PRIVATE_KEY = _env("FIREBASE_PRIVATE_KEY").replace("\\n", "\n")
USE_FIRESTORE = bool(FIREBASE_CREDENTIALS or (FIREBASE_PROJECT_ID and FIREBASE_CLIENT_EMAIL and FIREBASE_PRIVATE_KEY))
COL_MINUTES = _env("COL_MINUTES", "play_zone_minutes")        # sesuaikan dengan ERD Putra
COL_SESSIONS = _env("COL_SESSIONS", "play_zone_sessions")
COL_EVAL = _env("COL_EVAL", "play_zone_evaluations")

# --- API server-ke-server untuk backend utama (header X-Pin) ---
ADMIN_PIN = _env("ADMIN_PIN")

# --- SSO lewat backend utama. Kosong = SSO mati (login Admin/Guest lokal) ---
AUTH_VERIFY_URL = _env("AUTH_VERIFY_URL")
AUTH_VERIFY_METHOD = _env("AUTH_VERIFY_METHOD", "GET").upper()
MAIN_WEB_LOGIN_URL = _env("MAIN_WEB_LOGIN_URL")
MAIN_WEB_LOGOUT_URL = _env("MAIN_WEB_LOGOUT_URL")
SSO_REDIRECT_PARAM = _env("SSO_REDIRECT_PARAM", "redirect")
SSO_TOKEN_PARAM = _env("SSO_TOKEN_PARAM", "token")
SSO_ADMIN_ROLES = {r.strip().lower() for r in _env("SSO_ADMIN_ROLES").split(",") if r.strip()}
PUBLIC_URL = _env("PUBLIC_URL").rstrip("/")
SSO_ENABLED = bool(AUTH_VERIFY_URL and MAIN_WEB_LOGIN_URL)
