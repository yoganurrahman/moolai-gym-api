-- =====================================================================
-- Migration 20261221_n_class_arrival.sql  (Domain N - Kedatangan kelas/PT & kuota visit harian)
-- Idempotent: safe to run more than once.
--
-- - class_bookings.arrived_at  : waktu member terdeteksi datang (QR gym / kiosk / CCTV entrance)
--                                dalam jendela kedatangan (jam mulai - class_cancel_hours)
-- - pt_bookings.arrived_at     : idem untuk PT (jam mulai - pt_cancel_hours)
-- - member_checkins.visit_deducted : 1 = check-in gym ini memotong kuota visit,
--                                0 = tidak (kunjungan hari ini sudah terhitung / datang untuk kelas),
--                                NULL = data lama (paket visit dulu selalu dipotong)
-- - member_checkins.checkin_method + 'auto' (kehadiran otomatis oleh scheduler)
-- =====================================================================

SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'class_bookings'
                      AND COLUMN_NAME = 'arrived_at');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE class_bookings ADD COLUMN arrived_at DATETIME NULL AFTER attended_at',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'pt_bookings'
                      AND COLUMN_NAME = 'arrived_at');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE pt_bookings ADD COLUMN arrived_at DATETIME NULL AFTER attended_at',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'member_checkins'
                      AND COLUMN_NAME = 'visit_deducted');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE member_checkins ADD COLUMN visit_deducted TINYINT(1) NULL COMMENT ''1=memotong kuota visit, 0=tidak, NULL=data lama'' AFTER membership_id',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col_type := (SELECT COLUMN_TYPE FROM information_schema.COLUMNS
                  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'member_checkins'
                    AND COLUMN_NAME = 'checkin_method');
SET @sql := IF(@col_type NOT LIKE '%''auto''%',
    'ALTER TABLE member_checkins MODIFY COLUMN checkin_method ENUM(''qr_code'',''manual'',''card'',''face'',''auto'') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT ''qr_code''',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
