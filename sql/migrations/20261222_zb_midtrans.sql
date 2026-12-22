-- =====================================================================
-- Migration 20261222_zb_midtrans.sql  (Domain ZB - Pembayaran online Midtrans)
-- Idempotent: safe to run more than once.
--
-- Pola sama dengan TRAVEL (visa): satu baris sesi per percobaan bayar
-- (order_id Midtrans unik per percobaan), lunas lewat webhook
-- /api/webhooks/midtrans atau cek status dari aplikasi. Saat lunas transaksi
-- diselesaikan lewat jalur yang sama dengan approve-payment dan dicatat ke
-- Keuangan memakai metode bayar 'qris' (QRIS / VA / CC / Lainnya → akun Midtrans).
-- Kunci di tabel settings: midtrans_server_key, midtrans_client_key, midtrans_is_production.
-- =====================================================================

CREATE TABLE IF NOT EXISTS payment_gateway_sessions (
    id INT NOT NULL AUTO_INCREMENT,
    purpose ENUM('transaction') NOT NULL DEFAULT 'transaction',  -- reference_id = transactions.id
    reference_id INT NOT NULL,
    gateway ENUM('midtrans') NOT NULL DEFAULT 'midtrans',
    gateway_order_id VARCHAR(50) NOT NULL,       -- <kode transaksi>-<epoch ms>, unik per percobaan
    amount DECIMAL(14,2) NOT NULL,
    status ENUM('pending', 'paid', 'failed', 'expired', 'cancelled', 'needs_refund') NOT NULL DEFAULT 'pending',
    snap_token VARCHAR(100) NULL,
    redirect_url VARCHAR(500) NULL,
    payment_type VARCHAR(40) NULL,               -- dari Midtrans: bank_transfer, qris, gopay, credit_card, ...
    gateway_transaction_id VARCHAR(100) NULL,
    gateway_status VARCHAR(30) NULL,             -- transaction_status terakhir dari Midtrans
    expires_at DATETIME NULL,
    paid_at DATETIME NULL,
    note VARCHAR(255) NULL,
    created_by INT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NULL ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_pgs_gateway_order (gateway_order_id),
    KEY idx_pgs_ref (purpose, reference_id, status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

INSERT IGNORE INTO settings (`key`, `value`, `type`, `description`) VALUES
    ('midtrans_server_key', '', 'string', 'Midtrans server key (rahasia)'),
    ('midtrans_client_key', '', 'string', 'Midtrans client key'),
    ('midtrans_is_production', 'false', 'boolean', 'Midtrans mode production (mati = sandbox)');
