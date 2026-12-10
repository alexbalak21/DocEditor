CREATE EXTENSION IF NOT EXISTS citext;

-- ---------- accounts ----------
CREATE TABLE users (
  id                    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name                  text        NOT NULL,
  email                 citext      NOT NULL UNIQUE,
  password_hash         text        NOT NULL,
  auth_version          integer     NOT NULL DEFAULT 1,
  totp_secret           text,                       -- encrypted (secretbox envelope)
  totp_pending_secret   text,                       -- encrypted, between setup and enable
  totp_enabled          boolean     NOT NULL DEFAULT false,
  totp_last_step        bigint,
  created_at            timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE auth_devices (
  id                    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id               bigint      NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  selector              text        NOT NULL UNIQUE,
  validator_hash        text        NOT NULL,
  prev_hash             text,
  prev_valid_until      timestamptz,
  browser               text        NOT NULL DEFAULT '',
  os                    text        NOT NULL DEFAULT '',
  ip                    text        NOT NULL DEFAULT '',
  label                 text        NOT NULL DEFAULT '',
  remember              boolean     NOT NULL DEFAULT false,
  auth_version          integer     NOT NULL,
  rotated_at            timestamptz NOT NULL DEFAULT now(),
  last_used_at          timestamptz NOT NULL DEFAULT now(),
  expires_at            timestamptz NOT NULL,
  absolute_expires_at   timestamptz NOT NULL,
  created_at            timestamptz NOT NULL DEFAULT now(),
  revoked_at            timestamptz
);
CREATE INDEX idx_auth_devices_user ON auth_devices(user_id);

CREATE TABLE login_attempts (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  email       text        NOT NULL,
  ip          text        NOT NULL,
  success     boolean     NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_login_attempts_email_ip ON login_attempts(email, ip, created_at);
CREATE INDEX idx_login_attempts_ip ON login_attempts(ip, created_at);

CREATE TABLE password_resets (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id     bigint      NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash  text        NOT NULL UNIQUE,
  expires_at  timestamptz NOT NULL,
  used_at     timestamptz
);

CREATE TABLE password_reset_requests (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  email       text        NOT NULL,
  ip          text        NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_pw_reset_req ON password_reset_requests(email, created_at);

CREATE TABLE totp_recovery_codes (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id     bigint NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  code_hmac   text   NOT NULL,
  used_at     timestamptz
);
CREATE INDEX idx_recovery_user ON totp_recovery_codes(user_id, code_hmac);

CREATE TABLE totp_failures (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id     bigint      NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  ip          text        NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_totp_failures_user ON totp_failures(user_id, created_at);
CREATE INDEX idx_totp_failures_ip ON totp_failures(ip, created_at);

-- ---------- documents ----------
CREATE TABLE documents (
  id                 bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  type               text          NOT NULL,
  number             text          NOT NULL UNIQUE,
  status             text          NOT NULL DEFAULT 'draft',
  doc_date           date          NOT NULL,
  total              numeric(12,2) NOT NULL DEFAULT 0,
  currency           text          NOT NULL DEFAULT 'EUR',
  customer           text          NOT NULL DEFAULT '',   -- encrypted JSON
  data               text          NOT NULL DEFAULT '',   -- encrypted JSON
  converted_from_id  bigint REFERENCES documents(id) ON DELETE SET NULL,
  created_at         timestamptz   NOT NULL DEFAULT now(),
  updated_at         timestamptz   NOT NULL DEFAULT now()
);
CREATE INDEX idx_documents_type ON documents(type);
CREATE INDEX idx_documents_date ON documents(doc_date);
CREATE INDEX idx_documents_status ON documents(status);
CREATE INDEX idx_documents_converted ON documents(converted_from_id);

CREATE TABLE document_numbers (
  type     text    NOT NULL,
  day      date    NOT NULL,
  counter  integer NOT NULL,
  PRIMARY KEY (type, day)
);

-- ---------- catalogues ----------
CREATE TABLE customers (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  natural_key  text        NOT NULL UNIQUE,     -- HMAC(APP_KEY, lower(name)|lower(email)): blind index for dedupe
  name         text        NOT NULL,            -- all text columns below hold encrypted envelopes
  email        text        NOT NULL DEFAULT '',
  phone        text        NOT NULL DEFAULT '',
  address      text        NOT NULL DEFAULT '',
  vat_number   text        NOT NULL DEFAULT '',
  notes        text        NOT NULL DEFAULT '',
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE items (
  id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  reference    text          NOT NULL DEFAULT '',
  title        text          NOT NULL,
  unit         text          NOT NULL DEFAULT '',
  price        numeric(12,2) NOT NULL DEFAULT 0,
  description  text          NOT NULL DEFAULT '',
  created_at   timestamptz   NOT NULL DEFAULT now(),
  updated_at   timestamptz   NOT NULL DEFAULT now()
);

-- ---------- misc ----------
CREATE TABLE notes (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  body        text        NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE app_logs (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  level       text        NOT NULL,
  message     text        NOT NULL,
  context     text        NOT NULL DEFAULT '',
  created_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX idx_app_logs_created ON app_logs(created_at);
