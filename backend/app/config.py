import os
from dotenv import load_dotenv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(ROOT, ".env"))


def env(key, default=""):
    return os.environ.get(key, default)


def env_int(key, default):
    try:
        return int(env(key, default))
    except ValueError:
        return default


def env_bool(key, default=False):
    v = str(env(key, str(default))).strip().lower()
    return v in ("1", "true", "yes", "on")


class Config:
    ROOT = ROOT
    TEMPLATES_DIR = os.path.join(ROOT, "templates")
    LOG_DIR = os.path.join(ROOT, "storage", "logs")
    APP_ENV = env("APP_ENV", "production")
    APP_NAME = env("APP_NAME", "DocEditor")
    APP_URL = env("APP_URL", "")
    SECRET_KEY = env("SECRET_KEY", "")
    APP_KEY = env("APP_KEY", "")
    SQLALCHEMY_DATABASE_URI = env("DB_URL", "mysql+pymysql://root@localhost/docedit?charset=utf8mb4")
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 280}
    ACCESS_TTL = env_int("ACCESS_TTL_MINUTES", 15) * 60
    REMEMBER_DAYS = max(1, env_int("REMEMBER_DAYS", 180))
    SESSION_HOURS = max(1, env_int("SESSION_HOURS", 12))
    REMEMBER_MAX_DAYS = max(0, env_int("REMEMBER_MAX_DAYS", 0))
    ROTATE_SECONDS = max(0, env_int("REMEMBER_ROTATE_MINUTES", 60)) * 60
    GRACE_SECONDS = max(0, env_int("REMEMBER_GRACE_SECONDS", 60))
    BIND_IP = env_bool("REMEMBER_BIND_IP", False)
    COOKIE_SECURE = env("COOKIE_SECURE", "auto")
    TRUSTED_PROXY = env_bool("TRUSTED_PROXY", False)
    MAIL_DRIVER = env("MAIL_DRIVER", "log").lower()
    PDF_ENABLED = env("PDF_ENABLED", "auto")
    PDF_NO_SANDBOX = env_bool("PDF_NO_SANDBOX", False)   # needed when Chromium runs as root / in Docker
    MAX_CONTENT_LENGTH = 40 * 1024 * 1024
    JSON_SORT_KEYS = False
