"""ORM models mapped onto the SAME tables as the PHP app (see schema.sql)."""
from sqlalchemy import JSON, BigInteger, Column, DateTime, Integer, String, Text, func
from sqlalchemy.dialects.mysql import MEDIUMTEXT, LONGTEXT

from .extensions import db

BigPK = BigInteger().with_variant(Integer, "sqlite")


class User(db.Model):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    name = Column(String(255), nullable=False, default="")
    email = Column(String(190), nullable=False, unique=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(10), nullable=False, default="user")      # 'admin' | 'user'
    disabled_at = Column(DateTime)                                 # set = account suspended (cannot sign in)
    totp_secret = Column(Text)
    totp_enabled_at = Column(DateTime)
    totp_last_step = Column(BigInteger)
    auth_version = Column(Integer, nullable=False, default=1)
    last_login_at = Column(DateTime)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class LoginAttempt(db.Model):
    __tablename__ = "login_attempts"
    id = Column(BigPK, primary_key=True)
    ip = Column(String(45), nullable=False)
    email = Column(String(190), nullable=False, default="")
    attempted_at = Column(DateTime, nullable=False, server_default=func.now())


class AuthDevice(db.Model):
    __tablename__ = "auth_devices"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)
    selector = Column(String(24), nullable=False, unique=True)
    token_hash = Column(String(64), nullable=False)
    prev_hash = Column(String(64))
    prev_valid_until = Column(DateTime)
    auth_version = Column(Integer, nullable=False, default=1)
    browser = Column(String(40), nullable=False, default="")
    os = Column(String(40), nullable=False, default="")
    user_agent = Column(String(255), nullable=False, default="")
    ip_created = Column(String(45), nullable=False, default="")
    ip_last = Column(String(45), nullable=False, default="")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    last_used_at = Column(DateTime, nullable=False, server_default=func.now())
    rotated_at = Column(DateTime)
    expires_at = Column(DateTime, nullable=False)
    hard_expires_at = Column(DateTime)


class PasswordReset(db.Model):
    __tablename__ = "password_resets"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)
    token_hash = Column(String(64), nullable=False, unique=True)
    ip = Column(String(45), nullable=False, default="")
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class PasswordResetRequest(db.Model):
    __tablename__ = "password_reset_requests"
    id = Column(BigPK, primary_key=True)
    ip = Column(String(45), nullable=False)
    email_hash = Column(String(64), nullable=False)
    requested_at = Column(DateTime, nullable=False, server_default=func.now())


class TotpRecoveryCode(db.Model):
    __tablename__ = "totp_recovery_codes"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)
    code_hash = Column(String(64), nullable=False, unique=True)
    used_at = Column(DateTime)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class TotpFailure(db.Model):
    __tablename__ = "totp_failures"
    id = Column(BigPK, primary_key=True)
    user_id = Column(Integer, nullable=False)
    ip = Column(String(45), nullable=False)
    failed_at = Column(DateTime, nullable=False, server_default=func.now())


class Document(db.Model):
    __tablename__ = "documents"
    id = Column(Integer, primary_key=True)
    type = Column(String(50), nullable=False, default="INVOICE")
    number = Column(String(100), nullable=False, default="")
    date = Column(db.Date, nullable=False)
    status = Column(String(10), nullable=False, default="draft")
    template_id = Column(String(50), nullable=False, default="invoice")
    created_by = Column(Integer)                                       # users.id (nullable: imported / legacy rows)
    customer = Column(MEDIUMTEXT().with_variant(Text, "sqlite"), nullable=False, default="")  # encrypted
    data = Column(MEDIUMTEXT().with_variant(Text, "sqlite"), nullable=False)                  # encrypted JSON
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class DocumentNumber(db.Model):
    __tablename__ = "document_numbers"
    id = Column(Integer, primary_key=True)
    prefix = Column(String(10), nullable=False)
    date_key = Column(String(8), nullable=False)
    counter = Column(Integer, nullable=False, default=1)
    __table_args__ = (db.UniqueConstraint("prefix", "date_key", name="uq_prefix_date"),)


class Customer(db.Model):
    __tablename__ = "customers"
    id = Column(Integer, primary_key=True)
    # all text columns are encrypted at rest
    name = Column(MEDIUMTEXT().with_variant(Text, "sqlite"), nullable=False, default="")
    address = Column(MEDIUMTEXT().with_variant(Text, "sqlite"), nullable=False, default="")
    city = Column(MEDIUMTEXT().with_variant(Text, "sqlite"), nullable=False, default="")
    contact = Column(MEDIUMTEXT().with_variant(Text, "sqlite"), nullable=False, default="")
    phone = Column(MEDIUMTEXT().with_variant(Text, "sqlite"), nullable=False, default="")
    vat = Column(MEDIUMTEXT().with_variant(Text, "sqlite"), nullable=False, default="")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class Item(db.Model):
    __tablename__ = "items"
    id = Column(Integer, primary_key=True)
    reference = Column(String(100), nullable=False, default="")
    title = Column(String(255), nullable=False, default="")
    unit = Column(String(100), nullable=False, default="")
    price = Column(db.Numeric(10, 2), nullable=False, default=0)
    description = Column(Text, nullable=False, default="")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class AppLog(db.Model):
    __tablename__ = "app_logs"
    id = Column(BigPK, primary_key=True)
    level = Column(String(10), nullable=False, default="INFO")
    event = Column(String(100), nullable=False)
    ip = Column(String(45), nullable=False, default="")
    user_id = Column(Integer)
    context = Column(JSON)
    logged_at = Column(DateTime, nullable=False, server_default=func.now())


class Note(db.Model):
    __tablename__ = "notes"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, nullable=False)
    url = Column(String(500), nullable=False, default="")
    title = Column(String(255), nullable=False, default="")
    body = Column(Text, nullable=False)
    images = Column(LONGTEXT().with_variant(Text, "sqlite"), nullable=False, default="[]")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
