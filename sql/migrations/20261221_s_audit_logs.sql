-- =====================================================================
-- Migration 20261221_s_audit_logs.sql  (Domain S - Audit log lengkap)
-- Idempotent: safe to run more than once.
--
-- audit_logs mencatat:
--   source='request' : setiap request yang mengubah data (POST/PUT/PATCH/DELETE)
--                      + old_data/new_data = HANYA field yang berubah (JSON)
--   source='auth'    : login berhasil/gagal, logout, ganti password/PIN
-- action jadi VARCHAR (create/update/delete/approve-payment/refund/login/...).
-- Log hanya ditambah (tidak ada endpoint ubah/hapus); dibersihkan job retensi.
-- =====================================================================

ALTER TABLE audit_logs MODIFY COLUMN action VARCHAR(50) NULL;

-- source: request | auth | job
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'audit_logs'
                      AND COLUMN_NAME = 'source');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE audit_logs ADD COLUMN source VARCHAR(20) NOT NULL DEFAULT ''request'' AFTER id',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- user_name: nama user saat kejadian
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'audit_logs'
                      AND COLUMN_NAME = 'user_name');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE audit_logs ADD COLUMN user_name VARCHAR(100) NULL AFTER user_id',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- role_name: role saat kejadian
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'audit_logs'
                      AND COLUMN_NAME = 'role_name');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE audit_logs ADD COLUMN role_name VARCHAR(50) NULL AFTER user_name',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- method: HTTP method
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'audit_logs'
                      AND COLUMN_NAME = 'method');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE audit_logs ADD COLUMN method VARCHAR(10) NULL AFTER action',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- path: endpoint
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'audit_logs'
                      AND COLUMN_NAME = 'path');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE audit_logs ADD COLUMN path VARCHAR(255) NULL AFTER method',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- status: success | failed
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'audit_logs'
                      AND COLUMN_NAME = 'status');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE audit_logs ADD COLUMN status VARCHAR(20) NULL AFTER path',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- status_code: HTTP status
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'audit_logs'
                      AND COLUMN_NAME = 'status_code');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE audit_logs ADD COLUMN status_code SMALLINT NULL AFTER status',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- summary: ringkasan yang mudah dibaca
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'audit_logs'
                      AND COLUMN_NAME = 'summary');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE audit_logs ADD COLUMN summary VARCHAR(500) NULL AFTER status_code',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- request_data: body request (disensor)
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'audit_logs'
                      AND COLUMN_NAME = 'request_data');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE audit_logs ADD COLUMN request_data LONGTEXT NULL AFTER new_data',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @idx_exists := (SELECT COUNT(*) FROM information_schema.STATISTICS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'audit_logs'
                      AND INDEX_NAME = 'idx_audit_created');
SET @sql := IF(@idx_exists = 0,
    'ALTER TABLE audit_logs ADD INDEX idx_audit_created (created_at)',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @idx_exists := (SELECT COUNT(*) FROM information_schema.STATISTICS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'audit_logs'
                      AND INDEX_NAME = 'idx_audit_user_created');
SET @sql := IF(@idx_exists = 0,
    'ALTER TABLE audit_logs ADD INDEX idx_audit_user_created (user_id, created_at)',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @idx_exists := (SELECT COUNT(*) FROM information_schema.STATISTICS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'audit_logs'
                      AND INDEX_NAME = 'idx_audit_record');
SET @sql := IF(@idx_exists = 0,
    'ALTER TABLE audit_logs ADD INDEX idx_audit_record (table_name, record_id)',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
