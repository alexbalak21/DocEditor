-- Upgrade an EXISTING database to the admin/user roles (fresh installs already get this from schema.sql).
-- Run once:  mysql -u USER -p DBNAME < migrations/001_roles.sql
ALTER TABLE users     ADD COLUMN role ENUM('admin','user') NOT NULL DEFAULT 'user' AFTER password_hash;
ALTER TABLE documents ADD COLUMN created_by INT UNSIGNED NULL AFTER template_id;
-- everybody that existed before roles was the owner: make them administrators
UPDATE users SET role = 'admin';
