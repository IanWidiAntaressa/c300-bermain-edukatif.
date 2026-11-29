"""Penyimpanan data modul: Firestore bila kredensial Firebase diisi, SQLite lokal bila tidak.

Data: ringkasan per menit jumlah anak di zona, sesi pemrosesan, dan catatan pengujian akurasi.
Akun admin lokal (dipakai hanya saat SSO mati) tetap di SQLite (core/db.py).
"""
import threading, time
from . import settings as S
from .db import conn

_lock = threading.Lock()

def _sql():
    c = conn()
    c.execute("CREATE TABLE IF NOT EXISTS minutes(minute_ts INTEGER PRIMARY KEY, source TEXT, profile TEXT, samples INTEGER,"
              " avg_count REAL, max_count INTEGER, min_count INTEGER)")
    c.execute("CREATE TABLE IF NOT EXISTS sessions(id INTEGER PRIMARY KEY AUTOINCREMENT, start_ts INTEGER, end_ts INTEGER, source TEXT, profile TEXT)")
    return c

_client = None
def _fs():
    global _client
    if _client is None:
        import firebase_admin
        from firebase_admin import credentials, firestore
        cred = credentials.Certificate(S.FIREBASE_CREDENTIALS) if S.FIREBASE_CREDENTIALS else credentials.Certificate({
            "type": "service_account", "project_id": S.FIREBASE_PROJECT_ID, "client_email": S.FIREBASE_CLIENT_EMAIL,
            "private_key": S.FIREBASE_PRIVATE_KEY, "token_uri": "https://oauth2.googleapis.com/token"})
        try: app = firebase_admin.get_app(S.SERVICE_ID)
        except ValueError: app = firebase_admin.initialize_app(cred, name=S.SERVICE_ID)
        _client = firestore.client(app)
    return _client

def _meta(): return {"service_id": S.SERVICE_ID, "room_id": S.ROOM_ID or None}

_cache = {}
def _cached(key, ttl, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl: return hit[1]
    v = fn(); _cache[key] = (time.time(), v); return v
def _bust(): _cache.clear()

def _range_query(col, field, start, end, limit, desc=True):
    from google.cloud.firestore_v1.base_query import FieldFilter
    q = _fs().collection(col)
    if start: q = q.where(filter=FieldFilter(field, ">=", int(start)))
    if end: q = q.where(filter=FieldFilter(field, "<=", int(end)))
    docs = q.order_by(field, direction="DESCENDING" if desc else "ASCENDING").limit(int(limit)).stream()
    return [{"id": d.id, **d.to_dict()} for d in docs]


# ------------------------------------------------------------------ jumlah anak per menit
def save_minute(ts, source, profile, samples, avg_count, max_count, min_count):
    row = {"minute_ts": int(ts), "source": source, "profile": profile, "samples": int(samples),
           "avg_count": round(float(avg_count), 3), "max_count": int(max_count), "min_count": int(min_count)}
    if S.USE_FIRESTORE:
        _fs().collection(S.COL_MINUTES).document(str(int(ts))).set({**row, **_meta(), "created_at": int(time.time())}); _bust(); return
    with _lock, _sql() as c:
        c.execute("INSERT OR REPLACE INTO minutes VALUES(?,?,?,?,?,?,?)", tuple(row.values()))

def minutes(start=None, end=None, limit=1440):
    if not start and not end: start = int(time.time()) - 86400
    if S.USE_FIRESTORE:
        return _cached(("m", start, end, limit), 30, lambda: [
            {k: v for k, v in r.items() if k != "id"} for r in _range_query(S.COL_MINUTES, "minute_ts", start, end, limit)][::-1])
    q, a = "SELECT * FROM minutes WHERE 1=1", []
    if start: q += " AND minute_ts>=?"; a.append(int(start))
    if end: q += " AND minute_ts<=?"; a.append(int(end))
    with _sql() as c: return [dict(r) for r in c.execute(q + " ORDER BY minute_ts DESC LIMIT ?", (*a, int(limit)))][::-1]


# ------------------------------------------------------------------ sesi pemrosesan
def start_session(source, profile):
    now = int(time.time())
    if S.USE_FIRESTORE:
        ref = _fs().collection(S.COL_SESSIONS).document()
        ref.set({"start_ts": now, "end_ts": None, "source": source, "profile": profile, **_meta()}); _bust(); return ref.id
    with _lock, _sql() as c:
        return c.execute("INSERT INTO sessions(start_ts,source,profile) VALUES(?,?,?)", (now, source, profile)).lastrowid

def end_session(sid):
    if sid is None: return
    now = int(time.time())
    if S.USE_FIRESTORE: _fs().collection(S.COL_SESSIONS).document(str(sid)).update({"end_ts": now}); _bust(); return
    with _lock, _sql() as c: c.execute("UPDATE sessions SET end_ts=? WHERE id=?", (now, sid))

def sessions(limit=50):
    if S.USE_FIRESTORE:
        return _cached(("s", limit), 30, lambda: _range_query(S.COL_SESSIONS, "start_ts", None, None, limit))
    with _sql() as c: return [dict(r) for r in c.execute("SELECT * FROM sessions ORDER BY id DESC LIMIT ?", (int(limit),))]


# ------------------------------------------------------------------ pengujian akurasi
def eval_add(row):
    if S.USE_FIRESTORE:
        _fs().collection(S.COL_EVAL).document().set({**row, **_meta()}); _bust(); return
    with _lock, conn() as c:
        c.execute("INSERT INTO eval(ts,cond,profile,truth,system,diff,acc,note) VALUES(?,?,?,?,?,?,?,?)",
                  (row["ts"], row["cond"], row["profile"], row["truth"], row["system"], row["diff"], row["acc"], row["note"]))

def eval_rows():
    if S.USE_FIRESTORE:
        return _cached(("e",), 10, lambda: _range_query(S.COL_EVAL, "ts", None, None, 5000, desc=False))
    with conn() as c: return [dict(r) for r in c.execute("SELECT * FROM eval ORDER BY id")]

def eval_delete(i):
    if S.USE_FIRESTORE: _fs().collection(S.COL_EVAL).document(str(i)).delete(); _bust(); return
    with _lock, conn() as c: c.execute("DELETE FROM eval WHERE id=?", (i,))
