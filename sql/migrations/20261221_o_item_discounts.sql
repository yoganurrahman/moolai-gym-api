-- =====================================================================
-- Migration 20261221_o_item_discounts.sql  (Domain O - Diskon per item)
-- Idempotent: safe to run more than once.
--
-- Semua potongan (diskon manual transaksi, promo, voucher) dicatat per baris
-- item dalam rupiah utuh, sehingga jumlah per baris == total di header
-- transaksi. Dipakai untuk refund per item dan faktur (mis. Accurate:
-- diskon nominal per baris, tanpa diskon level faktur).
--
-- subtotal       = qty x harga - diskon manual item (kolom lama)
-- net_amount     = subtotal - trx_discount_amount - promo_discount_amount
--                  - voucher_discount_amount   (dasar pajak & service)
-- "Tidak bisa digabung" berlaku per item: promo/voucher is_stackable = 0
-- tidak boleh berbagi baris item dengan promo/voucher lain.
-- =====================================================================

-- trx_discount_amount: bagian diskon manual level transaksi (kasir)
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'transaction_items'
                      AND COLUMN_NAME = 'trx_discount_amount');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE transaction_items ADD COLUMN trx_discount_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00 AFTER subtotal',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- promo_discount_amount: potongan promo pada baris ini
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'transaction_items'
                      AND COLUMN_NAME = 'promo_discount_amount');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE transaction_items ADD COLUMN promo_discount_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00 AFTER trx_discount_amount',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- voucher_discount_amount: potongan voucher pada baris ini
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'transaction_items'
                      AND COLUMN_NAME = 'voucher_discount_amount');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE transaction_items ADD COLUMN voucher_discount_amount DECIMAL(12,2) NOT NULL DEFAULT 0.00 AFTER promo_discount_amount',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- net_amount: subtotal - semua potongan di atas (sebelum pajak)
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'transaction_items'
                      AND COLUMN_NAME = 'net_amount');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE transaction_items ADD COLUMN net_amount DECIMAL(12,2) NULL AFTER voucher_discount_amount',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- discount_breakdown: rincian [{type,id,code,name,amount}]
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'transaction_items'
                      AND COLUMN_NAME = 'discount_breakdown');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE transaction_items ADD COLUMN discount_breakdown JSON NULL AFTER net_amount',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;
