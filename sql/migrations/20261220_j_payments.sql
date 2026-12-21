-- Domain J (payments: kasir tunai, refund prorata, komisi PT) migration - 2026-12-20
-- Idempotent: aman dijalankan lebih dari sekali (MySQL 8+/9 dan MariaDB).

-- 1) transactions.refund_amount: nominal yang benar-benar dikembalikan ke member
--    (boleh sebagian / prorata). NULL = belum pernah di-refund.
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'transactions'
                      AND COLUMN_NAME = 'refund_amount');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE transactions ADD COLUMN refund_amount DECIMAL(12,2) NULL DEFAULT NULL AFTER paid_amount',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 2) transactions.refunded_at: waktu refund diproses.
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'transactions'
                      AND COLUMN_NAME = 'refunded_at');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE transactions ADD COLUMN refunded_at DATETIME NULL DEFAULT NULL AFTER refund_amount',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 3) transactions.refunded_by: user (staff) yang memproses refund.
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'transactions'
                      AND COLUMN_NAME = 'refunded_by');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE transactions ADD COLUMN refunded_by INT NULL DEFAULT NULL AFTER refunded_at',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 4) Data fix: refund lama selalu penuh → refund_amount = paid_amount (atau grand_total).
UPDATE transactions
SET refund_amount = COALESCE(NULLIF(paid_amount, 0), grand_total)
WHERE payment_status = 'refunded' AND refund_amount IS NULL;

-- 5) member_pt_sessions.price_per_session: harga yang DIBAYAR per sesi (dasar komisi trainer).
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'member_pt_sessions'
                      AND COLUMN_NAME = 'price_per_session');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE member_pt_sessions ADD COLUMN price_per_session DECIMAL(12,2) NULL DEFAULT NULL AFTER total_sessions',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 6) Backfill price_per_session dari item transaksinya (hanya bila item paket PT itu
--    unik di transaksinya). Nilai = bagian item dari total setelah diskon level
--    transaksi (subtotal item × subtotal_after_discount / subtotal) ÷ total sesi.
UPDATE member_pt_sessions mps
JOIN transactions t ON t.id = mps.transaction_id
JOIN (
    SELECT transaction_id, item_id, MAX(subtotal) AS subtotal
    FROM transaction_items
    WHERE item_type = 'pt_package'
    GROUP BY transaction_id, item_id
    HAVING COUNT(*) = 1
) ti ON ti.transaction_id = mps.transaction_id AND ti.item_id = mps.pt_package_id
SET mps.price_per_session = ROUND(
        ti.subtotal
        * (CASE WHEN IFNULL(t.subtotal, 0) > 0 AND t.subtotal_after_discount IS NOT NULL
                THEN t.subtotal_after_discount / t.subtotal ELSE 1 END)
        / mps.total_sessions, 2)
WHERE mps.price_per_session IS NULL
  AND mps.total_sessions > 0;
