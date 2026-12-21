-- Final schema (equivalent to the PHP app's migrations 001-011). Safe on an empty database.
-- If you reuse the PHP app's database you do NOT run this: the tables already exist.
CREATE TABLE IF NOT EXISTS documents (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  type VARCHAR(50) NOT NULL DEFAULT 'INVOICE',
  number VARCHAR(100) NOT NULL DEFAULT '',
  date DATE NOT NULL,
  status ENUM('draft','final','paid') NOT NULL DEFAULT 'draft',
  template_id VARCHAR(50) NOT NULL DEFAULT 'invoice',
  created_by INT UNSIGNED NULL,
  customer MEDIUMTEXT NOT NULL,
  data MEDIUMTEXT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT NOW(),
  updated_at DATETIME NOT NULL DEFAULT NOW() ON UPDATE NOW(),
  INDEX idx_type (type), INDEX idx_status (status), INDEX idx_updated (updated_at), INDEX idx_template (template_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS document_numbers (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  prefix VARCHAR(10) NOT NULL, date_key VARCHAR(8) NOT NULL, counter INT UNSIGNED NOT NULL DEFAULT 1,
  UNIQUE KEY uq_prefix_date (prefix, date_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS customers (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name MEDIUMTEXT NOT NULL, address MEDIUMTEXT NOT NULL, city MEDIUMTEXT NOT NULL,
  contact MEDIUMTEXT NOT NULL, phone MEDIUMTEXT NOT NULL, vat MEDIUMTEXT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT NOW(),
  updated_at DATETIME NOT NULL DEFAULT NOW() ON UPDATE NOW()
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS items (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  reference VARCHAR(100) NOT NULL DEFAULT '', title VARCHAR(255) NOT NULL DEFAULT '',
  unit VARCHAR(100) NOT NULL DEFAULT '', price DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  description TEXT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT NOW(),
  updated_at DATETIME NOT NULL DEFAULT NOW() ON UPDATE NOW(),
  INDEX idx_reference (reference), INDEX idx_title (title)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS users (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(255) NOT NULL DEFAULT '', email VARCHAR(190) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('admin','user') NOT NULL DEFAULT 'user',
  disabled_at DATETIME NULL,
  totp_secret TEXT NULL, totp_enabled_at DATETIME NULL, totp_last_step BIGINT NULL,
  auth_version INT UNSIGNED NOT NULL DEFAULT 1, last_login_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT NOW(),
  updated_at DATETIME NOT NULL DEFAULT NOW() ON UPDATE NOW(),
  UNIQUE KEY uq_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS login_attempts (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  ip VARCHAR(45) NOT NULL, email VARCHAR(190) NOT NULL DEFAULT '',
  attempted_at DATETIME NOT NULL DEFAULT NOW(),
  INDEX idx_attempts_ip_time (ip, attempted_at), INDEX idx_attempts_pair_time (ip, email, attempted_at),
  INDEX idx_attempts_time (attempted_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS auth_devices (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id INT UNSIGNED NOT NULL, selector CHAR(24) NOT NULL, token_hash CHAR(64) NOT NULL,
  prev_hash CHAR(64) NULL, prev_valid_until DATETIME NULL,
  auth_version INT UNSIGNED NOT NULL DEFAULT 1,
  browser VARCHAR(40) NOT NULL DEFAULT '', os VARCHAR(40) NOT NULL DEFAULT '',
  user_agent VARCHAR(255) NOT NULL DEFAULT '',
  ip_created VARCHAR(45) NOT NULL DEFAULT '', ip_last VARCHAR(45) NOT NULL DEFAULT '',
  created_at DATETIME NOT NULL DEFAULT NOW(), last_used_at DATETIME NOT NULL DEFAULT NOW(),
  rotated_at DATETIME NULL, expires_at DATETIME NOT NULL, hard_expires_at DATETIME NULL,
  UNIQUE KEY uq_device_selector (selector), INDEX idx_device_user (user_id), INDEX idx_device_expires (expires_at),
  CONSTRAINT fk_device_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS app_logs (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  level ENUM('DEBUG','INFO','WARNING','ERROR') NOT NULL DEFAULT 'INFO',
  event VARCHAR(100) NOT NULL, ip VARCHAR(45) NOT NULL DEFAULT '', user_id INT UNSIGNED NULL,
  context JSON NULL, logged_at DATETIME NOT NULL DEFAULT NOW(),
  INDEX idx_logs_level (level), INDEX idx_logs_event (event), INDEX idx_logs_ip (ip),
  INDEX idx_logs_user (user_id), INDEX idx_logs_logged_at (logged_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS notes (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id INT UNSIGNED NOT NULL, url VARCHAR(500) NOT NULL DEFAULT '', title VARCHAR(255) NOT NULL DEFAULT '',
  body TEXT NOT NULL, images LONGTEXT NOT NULL, created_at DATETIME NOT NULL DEFAULT NOW(),
  INDEX idx_notes_user (user_id), INDEX idx_notes_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS password_resets (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id INT UNSIGNED NOT NULL, token_hash CHAR(64) NOT NULL, ip VARCHAR(45) NOT NULL DEFAULT '',
  expires_at DATETIME NOT NULL, used_at DATETIME NULL, created_at DATETIME NOT NULL DEFAULT NOW(),
  UNIQUE KEY uq_reset_token (token_hash), INDEX idx_reset_user (user_id), INDEX idx_reset_expires (expires_at),
  CONSTRAINT fk_reset_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS password_reset_requests (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  ip VARCHAR(45) NOT NULL, email_hash CHAR(64) NOT NULL, requested_at DATETIME NOT NULL DEFAULT NOW(),
  INDEX idx_prr_ip (ip, requested_at), INDEX idx_prr_email (email_hash, requested_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS totp_recovery_codes (
  id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id INT UNSIGNED NOT NULL, code_hash CHAR(64) NOT NULL, used_at DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT NOW(),
  UNIQUE KEY uq_recovery_hash (code_hash), INDEX idx_recovery_user (user_id),
  CONSTRAINT fk_recovery_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS totp_failures (
  id BIGINT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
  user_id INT UNSIGNED NOT NULL, ip VARCHAR(45) NOT NULL, failed_at DATETIME NOT NULL DEFAULT NOW(),
  INDEX idx_totpf_user (user_id, failed_at), INDEX idx_totpf_ip (ip, failed_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
