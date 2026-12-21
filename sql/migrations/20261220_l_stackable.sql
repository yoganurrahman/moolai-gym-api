-- =====================================================================
-- Migration 20261220_l_stackable.sql  (Domain L - Promo/voucher bisa digabung)
-- Idempotent: safe to run more than once.
--
-- is_stackable = 1 → bisa dipakai bersama promo/voucher lain (bertingkat).
-- is_stackable = 0 → hanya berlaku sendirian; checkout memilih kombinasi
--                    dengan potongan terbesar.
-- =====================================================================

SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'promos'
                      AND COLUMN_NAME = 'is_stackable');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE promos ADD COLUMN is_stackable TINYINT(1) NOT NULL DEFAULT 1 AFTER member_only',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'vouchers'
                      AND COLUMN_NAME = 'is_stackable');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE vouchers ADD COLUMN is_stackable TINYINT(1) NOT NULL DEFAULT 1 AFTER is_single_use',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
