-- =====================================================================
-- Migration 20261221_t_transaction_actors.sql  (Domain T - Pelaku transaksi)
-- Idempotent: safe to run more than once.
--
-- Catatan transaksi (notes) hanya untuk catatan kasir/pelanggan. Jejak
-- sistem ("[APPROVED] by staff #3", "[REFUND] ...") tidak lagi ditulis ke
-- notes; pelaku & alasan disimpan di kolom sendiri:
--   approved_by/approved_at (sudah ada), refunded_by/refunded_at (sudah ada),
--   failed_by (baru)      : user yang menolak / membatalkan
--   refund_reason (baru)  : alasan refund
-- Baris jejak lama di notes dibersihkan; alasan refund & penolak dipindah.
-- =====================================================================

SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'transactions'
                      AND COLUMN_NAME = 'failed_by');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE transactions ADD COLUMN failed_by INT NULL AFTER failed_at',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'transactions'
                      AND COLUMN_NAME = 'refund_reason');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE transactions ADD COLUMN refund_reason VARCHAR(255) NULL AFTER refunded_by',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- Backfill dari jejak lama sebelum notes dibersihkan
UPDATE transactions
SET refund_reason = LEFT(TRIM(SUBSTRING_INDEX(
        SUBSTRING_INDEX(SUBSTRING(notes, LOCATE('[REFUND]', notes)), '\n', 1), ' - ', -1)), 255)
WHERE refund_reason IS NULL AND notes LIKE '%[REFUND]% - %';

UPDATE transactions
SET failed_by = CAST(REGEXP_SUBSTR(SUBSTRING(notes, LOCATE('[REJECTED] by staff #', notes) + 21), '^[0-9]+') AS UNSIGNED)
WHERE failed_by IS NULL AND notes LIKE '%[REJECTED] by staff #%';

-- Hapus baris jejak sistem dari notes (sisakan catatan asli)
UPDATE transactions
SET notes = NULLIF(TRIM(BOTH '\n' FROM REGEXP_REPLACE(
        notes, '(^|\n)\\[(APPROVED|PAID-CASH|REJECTED|REFUND|CANCELLED|EXPIRED)\\][^\n]*', '')), '')
WHERE notes REGEXP '\\[(APPROVED|PAID-CASH|REJECTED|REFUND|CANCELLED|EXPIRED)\\]';

-- "Self-checkout" otomatis dari checkout member (dikenali dari staff_id NULL)
UPDATE transactions
SET notes = NULLIF(TRIM(BOTH '\n' FROM REGEXP_REPLACE(notes, '^Self-checkout( \\(auto_renew=[A-Za-z]+\\))?', '')), '')
WHERE notes LIKE 'Self-checkout%';
