-- =====================================================================
-- Migration 20261221_w_concurrency_fixes.sql  (Domain W - Konkurensi)
-- Idempotent: safe to run more than once.
--
-- 1. checkin_qr_tokens.is_checkout : aksi QR gym ditentukan saat QR dibuat
--    (check-in / check-out), scan tidak lagi "bolak-balik".
-- 2. class_bookings (schedule_id, class_date, status) : lock per sesi kelas
--    hanya menyentuh baris sesi tsb (bukan semua tanggal jadwal itu).
-- 3. scheduler_runs : satu job hanya jalan sekali walau API memakai banyak worker.
-- =====================================================================

SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'checkin_qr_tokens'
                      AND COLUMN_NAME = 'is_checkout');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE checkin_qr_tokens ADD COLUMN is_checkout TINYINT(1) NOT NULL DEFAULT 0 AFTER branch_id',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @idx_exists := (SELECT COUNT(*) FROM information_schema.STATISTICS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'class_bookings'
                      AND INDEX_NAME = 'idx_booking_session');
SET @sql := IF(@idx_exists = 0,
    'ALTER TABLE class_bookings ADD INDEX idx_booking_session (schedule_id, class_date, status)',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

CREATE TABLE IF NOT EXISTS scheduler_runs (
    job_key VARCHAR(64) NOT NULL,
    last_run_at DATETIME NOT NULL,
    PRIMARY KEY (job_key)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;
