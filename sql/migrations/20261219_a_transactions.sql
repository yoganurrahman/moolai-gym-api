-- =====================================================================
-- Migration 20261219_a_transactions.sql  (Domain A - Transactions & payments)
-- Idempotent: safe to run more than once (columns are added only when
-- missing, the data fix only touches rows that still need it).
--
-- STATUS CONTRACT (for domain F's 48h pending-expiry job and anyone else):
--   A pending transaction that does not become paid ends as
--       payment_status = 'failed'            (no enum change needed)
--   and the reason is distinguished by `failure_type`:
--       'rejected'  -> admin rejected the payment   (CMS reject-payment)
--       'cancelled' -> member cancelled it           (POST /api/member/transactions/{id}/cancel)
--       'expired'   -> 48h without payment           (domain F job)
--   plus `failure_reason` (text shown to the member) and `failed_at`.
--   Suggested job UPDATE (domain F):
--     UPDATE transactions
--        SET payment_status='failed', failure_type='expired',
--            failure_reason='Kedaluwarsa: tidak dibayar dalam 48 jam', failed_at=NOW()
--      WHERE payment_status='pending' AND user_id IS NOT NULL AND staff_id IS NULL
--        AND payment_submitted_at IS NULL
--        AND created_at < NOW() - INTERVAL 48 HOUR;
--   Nothing else has to be released: promo/voucher quota "reservations" are
--   simply the pending transactions themselves (they stop counting as soon as
--   payment_status leaves 'pending'); stock/packages are only touched on approve.
-- =====================================================================

-- ---------------------------------------------------------------------
-- A-1. transactions.payment_submitted_at
-- Why: member "Submit Pembayaran" (with or without proof) was a no-op for
-- non-cash methods. We now stamp the moment the member says "I have paid" so
-- the app can show "Menunggu verifikasi" and CMS can tell submitted vs not.
-- ---------------------------------------------------------------------
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'transactions' AND COLUMN_NAME = 'payment_submitted_at');
SET @sql := IF(@col_exists = 0,
  'ALTER TABLE transactions ADD COLUMN payment_submitted_at DATETIME DEFAULT NULL COMMENT ''Waktu member submit pembayaran'' AFTER payment_proof',
  'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- ---------------------------------------------------------------------
-- A-2. transactions.failure_type
-- Why: rejected / member-cancelled / expired all use payment_status='failed';
-- this column tells them apart (see STATUS CONTRACT above).
-- ---------------------------------------------------------------------
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'transactions' AND COLUMN_NAME = 'failure_type');
SET @sql := IF(@col_exists = 0,
  'ALTER TABLE transactions ADD COLUMN failure_type ENUM(''rejected'',''cancelled'',''expired'') DEFAULT NULL COMMENT ''Jenis kegagalan saat payment_status=failed'' AFTER payment_status',
  'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- ---------------------------------------------------------------------
-- A-3. transactions.failure_reason
-- Why: the rejection reason was only appended to `notes`; the member app
-- needs a clean field to show "Alasan penolakan".
-- ---------------------------------------------------------------------
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'transactions' AND COLUMN_NAME = 'failure_reason');
SET @sql := IF(@col_exists = 0,
  'ALTER TABLE transactions ADD COLUMN failure_reason VARCHAR(255) DEFAULT NULL COMMENT ''Alasan ditolak/dibatalkan/kedaluwarsa'' AFTER failure_type',
  'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- ---------------------------------------------------------------------
-- A-4. transactions.failed_at
-- Why: timestamp of reject / cancel / expiry (updated_at changes on any edit).
-- ---------------------------------------------------------------------
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'transactions' AND COLUMN_NAME = 'failed_at');
SET @sql := IF(@col_exists = 0,
  'ALTER TABLE transactions ADD COLUMN failed_at DATETIME DEFAULT NULL COMMENT ''Waktu ditolak/dibatalkan/kedaluwarsa'' AFTER failure_reason',
  'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- ---------------------------------------------------------------------
-- A-5. transactions.discount_breakdown
-- Why: per-promo / per-voucher discount amounts were split evenly at approve
-- time. Checkout now stores the exact amounts as JSON
--   {"promos":[{"id":1,"name":"..","amount":10000}],"vouchers":[{"id":2,"code":"X","amount":5000}]}
-- and approve writes those amounts into discount_usages.
-- ---------------------------------------------------------------------
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'transactions' AND COLUMN_NAME = 'discount_breakdown');
SET @sql := IF(@col_exists = 0,
  'ALTER TABLE transactions ADD COLUMN discount_breakdown LONGTEXT DEFAULT NULL COMMENT ''Rincian diskon per promo/voucher (JSON)'' AFTER voucher_discount',
  'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- ---------------------------------------------------------------------
-- A-6. Backfill failure_type/failure_reason for already rejected transactions
-- Why: before this migration reject-payment only wrote "[REJECTED] <reason>"
-- into notes. Copy the reason so the member app can show it.
-- Only rows with payment_status='failed' AND failure_type IS NULL AND a
-- [REJECTED] marker in notes are touched.
-- ---------------------------------------------------------------------
UPDATE transactions
   SET failure_type = 'rejected',
       failure_reason = LEFT(TRIM(SUBSTRING_INDEX(notes, '[REJECTED]', -1)), 255),
       failed_at = IFNULL(failed_at, updated_at)
 WHERE payment_status = 'failed' AND failure_type IS NULL AND notes LIKE '%[REJECTED]%';

-- A-6b. Same for transactions already expired by domain F's nightly job
-- (it writes the note 'Kedaluwarsa otomatis (48 jam)').
UPDATE transactions
   SET failure_type = 'expired',
       failure_reason = 'Kedaluwarsa: tidak dibayar dalam 48 jam',
       failed_at = IFNULL(failed_at, updated_at)
 WHERE payment_status = 'failed' AND failure_type IS NULL AND notes LIKE '%Kedaluwarsa otomatis%';

-- ---------------------------------------------------------------------
-- A-7. DATA FIX: quantity ignored on package activation (audit item 2)
-- Business decision #3: class pass qty N -> class_count x N classes.
-- Transaction 24 (TRX paid, user 7) bought class_pass "Single Class"
-- (class_count=1) with quantity=2 but approve created a pass with only
-- total_classes=1 (member_class_passes.id = 9). Top it up to 2.
-- Guarded: only runs while the pass still has the wrong total.
-- Logged result (local dev DB, 2026-12-19): member_class_passes id=9
--   total_classes 1 -> 2 (remaining 0 -> 1). No other paid transaction had a
--   package item with quantity > 1 (checked with the query below).
--   SELECT ti.transaction_id, ti.item_type, ti.quantity FROM transaction_items ti
--     JOIN transactions t ON t.id = ti.transaction_id
--    WHERE ti.quantity > 1 AND ti.item_type IN ('membership','class_pass','pt_package')
--      AND t.payment_status = 'paid';
-- ---------------------------------------------------------------------
UPDATE member_class_passes mcp
  JOIN transaction_items ti
    ON ti.transaction_id = mcp.transaction_id
   AND ti.item_type = 'class_pass'
   AND ti.item_id = mcp.class_package_id
  JOIN transactions t ON t.id = ti.transaction_id AND t.payment_status = 'paid'
   SET mcp.total_classes = CAST(JSON_UNQUOTE(JSON_EXTRACT(ti.metadata, '$.details.class_count')) AS UNSIGNED) * ti.quantity,
       mcp.status = IF(mcp.status = 'completed' AND mcp.expire_date >= CURDATE(), 'active', mcp.status)
 WHERE mcp.transaction_id = 24
   AND ti.quantity = 2
   AND mcp.total_classes = CAST(JSON_UNQUOTE(JSON_EXTRACT(ti.metadata, '$.details.class_count')) AS UNSIGNED);
