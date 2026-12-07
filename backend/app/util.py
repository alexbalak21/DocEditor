import os
import re
from datetime import datetime

from flask import current_app, request

from .extensions import db


# ── errors ───────────────────────────────────────────────────
class ApiError(Exception):
    def __init__(self, message, status=400, code="error", **extra):
        super().__init__(message)
        self.message, self.status, self.code, self.extra = message, status, code, extra


def now():
    return datetime.now().replace(microsecond=0)


def client_ip() -> str:
    if current_app.config["TRUSTED_PROXY"]:
        fwd = request.headers.get("X-Forwarded-For", "")
        if fwd:
            return fwd.split(",")[0].strip()[:45]
    return (request.remote_addr or "")[:45]


def user_agent() -> str:
    return (request.headers.get("User-Agent") or "")[:255]


def parse_ua(ua: str) -> dict:
    if re.search(r"\b(Edg|EdgA|EdgiOS|Edge)/", ua):
        b = "Edge"
    elif re.search(r"\b(OPR|OPiOS|Opera)\b", ua):
        b = "Opera"
    elif "SamsungBrowser/" in ua:
        b = "Samsung Internet"
    elif re.search(r"\b(Firefox|FxiOS)/", ua):
        b = "Firefox"
    elif re.search(r"\b(Chrome|CriOS|Chromium)/", ua):
        b = "Chrome"
    elif "Safari/" in ua:
        b = "Safari"
    else:
        b = "Other"
    if re.search(r"iPhone|iPad|iPod", ua):
        o = "iOS"
    elif "Android" in ua:
        o = "Android"
    elif "Windows" in ua:
        o = "Windows"
    elif "CrOS" in ua:
        o = "ChromeOS"
    elif re.search(r"Macintosh|Mac OS X", ua):
        o = "macOS"
    elif re.search(r"Linux|X11", ua):
        o = "Linux"
    else:
        o = "Other"
    return {"browser": b, "os": o}


# ── logger: daily file + app_logs table (same line format as PHP) ──
_BLOCK = ("password", "token", "secret", "hash", "cookie")


def _sanitise(ctx: dict) -> dict:
    out = {}
    for k, v in (ctx or {}).items():
        if any(b in str(k).lower() for b in _BLOCK):
            out[k] = "***"
        else:
            out[k] = v if isinstance(v, (str, int, float, bool)) or v is None else str(v)
    return out


def log(level: str, event: str, uid=None, **ctx):
    from .models import AppLog
    ctx = _sanitise(ctx)
    ts = now()
    try:
        ip = client_ip()
    except RuntimeError:
        ip = ""
    try:
        import json
        os.makedirs(current_app.config["LOG_DIR"], exist_ok=True)
        tail = (" " + json.dumps(ctx, ensure_ascii=False)) if ctx else ""
        line = f"[{ts:%Y-%m-%d %H:%M:%S}] [{level}] [{ip}] [uid:{uid or ''}] {event}{tail}\n"
        with open(os.path.join(current_app.config["LOG_DIR"], f"app-{ts:%Y-%m-%d}.log"), "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass
    try:
        # separate connection so a failed request transaction does not swallow the log
        with db.engine.begin() as conn:
            conn.execute(AppLog.__table__.insert().values(
                level=level, event=event[:100], ip=ip, user_id=uid or None,
                context=ctx or None, logged_at=ts))
    except Exception:
        pass


def info(event, uid=None, **c): log("INFO", event, uid, **c)
def warning(event, uid=None, **c): log("WARNING", event, uid, **c)
def error(event, uid=None, **c): log("ERROR", event, uid, **c)


def body() -> dict:
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def statements(sql: str):
    """Split a .sql file into statements (ignores -- comment lines)."""
    clean = "\n".join(l for l in sql.splitlines() if not l.strip().startswith("--"))
    return [s.strip() for s in clean.split(";") if s.strip()]
