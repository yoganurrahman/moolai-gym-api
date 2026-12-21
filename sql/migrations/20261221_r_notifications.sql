-- =====================================================================
-- Migration 20261221_r_notifications.sql  (Domain R - Kotak masuk notifikasi)
-- Idempotent: safe to run more than once.
--
-- dedupe_key: kunci unik per user untuk notifikasi yang dikirim job berkala
--   (mis. 'class_reminder:123') → INSERT IGNORE tidak mengirim dua kali.
-- Index (user_id, is_read, created_at) untuk daftar & jumlah belum dibaca.
-- =====================================================================

SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'notifications'
                      AND COLUMN_NAME = 'dedupe_key');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE notifications ADD COLUMN dedupe_key VARCHAR(100) NULL AFTER data',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @idx_exists := (SELECT COUNT(*) FROM information_schema.STATISTICS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'notifications'
                      AND INDEX_NAME = 'uq_notifications_user_dedupe');
SET @sql := IF(@idx_exists = 0,
    'ALTER TABLE notifications ADD UNIQUE INDEX uq_notifications_user_dedupe (user_id, dedupe_key)',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @idx_exists := (SELECT COUNT(*) FROM information_schema.STATISTICS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'notifications'
                      AND INDEX_NAME = 'idx_notifications_inbox');
SET @sql := IF(@idx_exists = 0,
    'ALTER TABLE notifications ADD INDEX idx_notifications_inbox (user_id, is_read, created_at)',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
