-- Migration 010 — "Forgot password"
-- password_resets         : one row per emailed reset link. Only the SHA-256 of the token is stored,
--                           so a database leak cannot be used to reset anybody's password.
-- password_reset_requests : every request (known email or not) — used only for rate limiting.

CREATE TABLE IF NOT EXISTS password_resets (
    id         INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id    INT UNSIGNED NOT NULL,
    token_hash CHAR(64)     NOT NULL,
    ip         VARCHAR(45)  NOT NULL DEFAULT '',
    expires_at DATETIME     NOT NULL,
    used_at    DATETIME     NULL,
    created_at DATETIME     NOT NULL DEFAULT NOW(),
    UNIQUE KEY uq_reset_token (token_hash),
    INDEX idx_reset_user    (user_id),
    INDEX idx_reset_expires (expires_at),
    CONSTRAINT fk_reset_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS password_reset_requests (
    id           BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    ip           VARCHAR(45)  NOT NULL,
    email_hash   CHAR(64)     NOT NULL,          -- sha256 of the lower-cased email (no address stored)
    requested_at DATETIME     NOT NULL DEFAULT NOW(),
    INDEX idx_prr_ip    (ip, requested_at),
    INDEX idx_prr_email (email_hash, requested_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
