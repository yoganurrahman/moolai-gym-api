-- =====================================================================
-- Migration 20261220_k_memberships.sql  (Domain K - Membership freeze limit)
-- Idempotent: aman dijalankan berkali-kali.
--
-- 1. Setting `max_freeze_days` (default 30): batas TOTAL hari freeze per
--    membership (kumulatif). Nilai <= 0 = tanpa batas.
-- 2. Kolom member_memberships.total_frozen_days: jatah freeze yang sudah
--    dipakai. Ditambah sebesar durasi freeze saat freeze (frozen_until - hari
--    freeze); unfreeze manual lebih awal mengembalikan sisa hari yang tidak
--    terpakai. Auto-unfreeze malam hari (frozen_until <= hari ini) memakai
--    durasi penuh sehingga tidak perlu penyesuaian.
-- =====================================================================

INSERT INTO settings (`key`, `value`, `type`, `description`, `created_at`)
SELECT 'max_freeze_days', '30', 'number',
       'Maksimal total hari freeze per membership (kumulatif, 0 = tanpa batas)', NOW()
WHERE NOT EXISTS (SELECT 1 FROM settings WHERE `key` = 'max_freeze_days');

SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'member_memberships'
                      AND COLUMN_NAME = 'total_frozen_days');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE member_memberships ADD COLUMN total_frozen_days INT NOT NULL DEFAULT 0 COMMENT ''Total hari jatah freeze yang sudah dipakai (lihat setting max_freeze_days)'' AFTER freeze_reason',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- Membership yang sedang frozen sebelum migrasi ini: catat durasi freeze berjalan
-- sebagai jatah terpakai (hanya bila masih 0, jadi aman diulang).
UPDATE member_memberships
   SET total_frozen_days = GREATEST(0, DATEDIFF(frozen_until, DATE(frozen_at)))
 WHERE status = 'frozen'
   AND frozen_at IS NOT NULL AND frozen_until IS NOT NULL
   AND total_frozen_days = 0;
