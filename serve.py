"""Titik masuk server: aplikasi Streamlit (app.py) + endpoint SSO + API untuk backend utama.

Jalankan:  streamlit run serve.py --server.port $PORT --server.address 0.0.0.0 --server.headless true
(lokal tanpa SSO/API tetap boleh: streamlit run app.py)
"""
import secrets, time
import streamlit as st
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, RedirectResponse, HTMLResponse
from starlette.routing import Route
from core import settings as S, sso, store, evaluation
from core.processor import instance

# ------------------------------------------------------------------ SSO
OPEN_PREFIXES = ("/sso/", "/api/", "/_stcore/", "/static/", "/component/", "/media/", "/app/static/", "/favicon")

class SSOGate(BaseHTTPMiddleware):
    """Bila SSO aktif, halaman aplikasi hanya dikirim ke pengguna yang sudah login di web utama."""
    async def dispatch(self, request, call_next):
        if S.SSO_ENABLED and request.method == "GET" and not request.url.path.startswith(OPEN_PREFIXES):
            if not sso.get(request.cookies.get(sso.COOKIE)): return RedirectResponse("/sso/login", status_code=303)
        return await call_next(request)

def _base(request): return sso.base_url(request.headers, request.url.scheme, request.url.netloc)

async def sso_login(request):
    if not S.SSO_ENABLED: return RedirectResponse("/", status_code=303)
    return RedirectResponse(sso.login_url(_base(request)), status_code=303)

async def sso_callback(request):
    if not S.SSO_ENABLED: return RedirectResponse("/", status_code=303)
    user = sso.verify_token(request.query_params.get(S.SSO_TOKEN_PARAM))
    if user is None:
        return HTMLResponse("<h3>Login gagal atau token tidak valid.</h3><a href='/sso/login'>Coba lagi</a>", status_code=401)
    r = RedirectResponse("/", status_code=303)
    r.set_cookie(sso.COOKIE, sso.create(user, sso.role_of(user)), httponly=True, samesite="lax",
                 secure=_base(request).startswith("https"), max_age=sso.TTL)
    return r

async def sso_logout(request):
    sso.drop(request.cookies.get(sso.COOKIE))
    nxt = (S.MAIN_WEB_LOGOUT_URL or sso.login_url(_base(request))) if S.SSO_ENABLED else "/"
    r = RedirectResponse(nxt, status_code=303); r.delete_cookie(sso.COOKIE); return r

# ------------------------------------------------------------------ API untuk backend utama (header X-Pin)
def _pin_ok(request):
    if not S.ADMIN_PIN: return JSONResponse({"detail": "ADMIN_PIN belum diatur di server"}, status_code=503)
    if not secrets.compare_digest(request.headers.get("x-pin", ""), S.ADMIN_PIN): return JSONResponse({"detail": "X-Pin salah"}, status_code=401)
    return None

def _int(request, k, d=None):
    v = request.query_params.get(k)
    try: return int(v) if v not in (None, "") else d
    except ValueError: return d

def guarded(fn):
    async def h(request):
        bad = _pin_ok(request)
        if bad: return bad
        try: return JSONResponse(fn(request))
        except Exception as e: return JSONResponse({"detail": f"Gagal membaca data: {e}"}, status_code=500)
    return h

async def v1_health(request):
    return JSONResponse({"ok": True, "service": S.SERVICE_ID, "database": "firestore" if S.USE_FIRESTORE else "sqlite", "sso": S.SSO_ENABLED})

def v1_status(request):
    return {"service": S.SERVICE_ID, "room_id": S.ROOM_ID or None, **instance().snapshot(), "time": int(time.time())}

def v1_minutes(request):
    lim = min(max(_int(request, "limit", 1440), 1), 5000)
    return {"service": S.SERVICE_ID, "items": store.minutes(_int(request, "start"), _int(request, "end"), lim)}

def v1_sessions(request):
    return {"service": S.SERVICE_ID, "items": store.sessions(min(max(_int(request, "limit", 50), 1), 500))}

def v1_summary(request):
    start, end = _int(request, "start"), _int(request, "end")
    rows = store.minutes(start, end, 5000)
    w = sum(r["samples"] for r in rows)
    return {"service": S.SERVICE_ID, "room_id": S.ROOM_ID or None, "start": start, "end": end, "minutes_total": len(rows),
            "avg_children_in_zone": round(sum(r["avg_count"] * r["samples"] for r in rows) / w, 2) if w else None,
            "max_children_in_zone": max((r["max_count"] for r in rows), default=None),
            "active_minutes": sum(1 for r in rows if r["max_count"] > 0)}

def v1_evaluations(request):
    return {"service": S.SERVICE_ID, "summary": evaluation.summary(), "items": evaluation.rows()}

routes = [
    Route("/sso/login", sso_login), Route("/sso/callback", sso_callback), Route("/sso/logout", sso_logout),
    Route("/api/v1/health", v1_health), Route("/api/v1/status", guarded(v1_status)),
    Route("/api/v1/minutes", guarded(v1_minutes)), Route("/api/v1/sessions", guarded(v1_sessions)),
    Route("/api/v1/summary", guarded(v1_summary)), Route("/api/v1/evaluations", guarded(v1_evaluations)),
]

app = st.App("app.py", routes=routes, middleware=[Middleware(SSOGate)])
