-- =====================================================================
-- Migration 20261220_h_member_profile.sql  (Domain H - Data profil member)
-- Idempotent: safe to run more than once.
--
-- Data opsional member untuk keamanan di gym:
--   emergency_contact_name/phone : dihubungi bila member cedera/pingsan
--   health_notes                 : cedera/kondisi kesehatan, dibaca staff & trainer
-- (date_of_birth & gender sudah ada di tabel users.)
-- =====================================================================

SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'users'
                      AND COLUMN_NAME = 'emergency_contact_name');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE users ADD COLUMN emergency_contact_name VARCHAR(100) NULL AFTER address',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'users'
                      AND COLUMN_NAME = 'emergency_contact_phone');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE users ADD COLUMN emergency_contact_phone VARCHAR(20) NULL AFTER emergency_contact_name',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'users'
                      AND COLUMN_NAME = 'health_notes');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE users ADD COLUMN health_notes TEXT NULL AFTER emergency_contact_phone',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
