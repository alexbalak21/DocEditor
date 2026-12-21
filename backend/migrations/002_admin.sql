-- Upgrade an EXISTING database for the admin user-management features (fresh installs get this from schema.sql).
-- Run once:  mysql -u USER -p DBNAME < migrations/002_admin.sql
ALTER TABLE users ADD COLUMN disabled_at DATETIME NULL AFTER password_hash;
