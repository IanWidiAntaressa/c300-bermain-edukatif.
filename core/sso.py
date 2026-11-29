"""SSO lewat backend utama untuk aplikasi Streamlit.

Alur: halaman diminta tanpa sesi -> /sso/login -> MAIN_WEB_LOGIN_URL?redirect=<PUBLIC>/sso/callback
-> web utama kembali ke /sso/callback?token=... -> token diverifikasi ke AUTH_VERIFY_URL
-> cookie sesi HttpOnly dibuat -> kembali ke halaman utama. Skrip Streamlit membaca cookie itu.
"""
import secrets, time, json, urllib.request, urllib.parse
from . import settings as S

COOKIE = "c300_session"
TTL = 8 * 3600
_sessions = {}   # cookie -> {"exp", "user", "role"}

def create(user, role):
    t = secrets.token_urlsafe(32); _sessions[t] = {"exp": time.time() + TTL, "user": user or {}, "role": role}; return t

def get(t):
    s = _sessions.get(t) if t else None
    if s and s["exp"] > time.time(): return s
    if s: _sessions.pop(t, None)
    return None

def drop(t): _sessions.pop(t, None)

def verify_token(token):
    if not token: return None
    try:
        if S.AUTH_VERIFY_METHOD == "POST":
            req = urllib.request.Request(S.AUTH_VERIFY_URL, data=json.dumps({"token": token}).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
        else:
            req = urllib.request.Request(S.AUTH_VERIFY_URL, headers={"Authorization": f"Bearer {token}"})
        with urllib.request.urlopen(req, timeout=6) as r:
            if r.status != 200: return None
            body = json.loads(r.read() or b"{}")
    except Exception:
        return None
    if isinstance(body, dict) and (body.get("valid") is False or body.get("ok") is False): return None
    return body.get("user") if isinstance(body, dict) and isinstance(body.get("user"), dict) else (body if isinstance(body, dict) else {})

def role_of(user):
    if not S.SSO_ADMIN_ROLES: return "admin"
    r = str(user.get("role") or user.get("roles") or "").lower()
    return "admin" if any(x in r for x in S.SSO_ADMIN_ROLES) else "guest"

def display_name(user): return user.get("name") or user.get("username") or user.get("email") or "Pengguna"

def base_url(headers, scheme, netloc):
    if S.PUBLIC_URL: return S.PUBLIC_URL
    proto = headers.get("x-forwarded-proto") or scheme
    host = headers.get("x-forwarded-host") or headers.get("host") or netloc
    return f"{proto}://{host}"

def login_url(base):
    sep = "&" if "?" in S.MAIN_WEB_LOGIN_URL else "?"
    return S.MAIN_WEB_LOGIN_URL + sep + urllib.parse.urlencode({S.SSO_REDIRECT_PARAM: base + "/sso/callback"})
