-- =====================================================================
-- Migration 20261222_z_points_referral.sql  (Domain Z - Poin & Referral)
-- Idempotent: safe to run more than once.
--
-- Poin: 1 poin = Rp1 potongan. Didapat dari belanja lunas (persen dari nilai
-- bersih sebelum pajak) & referral; dipakai sebagai potongan saat checkout
-- (sebelum pajak, dibagi ke baris item seperti voucher).
--   point_ledger  : setiap mutasi poin. Baris positif adalah "lot" dengan sisa
--                   (`remaining`) & tanggal hangus; pemakaian memotong lot FIFO.
--   users.points_balance : saldo cache (= SUM(remaining) lot aktif).
--   transaksi PENDING yang memakai poin = reservasi (seperti kuota voucher);
--   poin baru benar-benar dipotong saat lunas.
-- Referral: kode per member; hadiah diberikan setelah pembelian pertama
-- yang lunas ≥ minimal & melewati masa tahan (refund di masa tahan → batal).
-- =====================================================================

-- ── users ──
SET @c := (SELECT COUNT(*) FROM information_schema.COLUMNS
           WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users' AND COLUMN_NAME = 'points_balance');
SET @s := IF(@c = 0, 'ALTER TABLE users ADD COLUMN points_balance INT NOT NULL DEFAULT 0', 'SELECT 1');
PREPARE st FROM @s; EXECUTE st; DEALLOCATE PREPARE st;

SET @c := (SELECT COUNT(*) FROM information_schema.COLUMNS
           WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users' AND COLUMN_NAME = 'referral_code');
SET @s := IF(@c = 0, 'ALTER TABLE users ADD COLUMN referral_code VARCHAR(16) NULL, ADD UNIQUE KEY uq_users_referral_code (referral_code)', 'SELECT 1');
PREPARE st FROM @s; EXECUTE st; DEALLOCATE PREPARE st;

-- ── transactions / transaction_items ──
SET @c := (SELECT COUNT(*) FROM information_schema.COLUMNS
           WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'transactions' AND COLUMN_NAME = 'points_used');
SET @s := IF(@c = 0, 'ALTER TABLE transactions ADD COLUMN points_used INT NOT NULL DEFAULT 0, ADD COLUMN points_discount DECIMAL(12,2) NOT NULL DEFAULT 0, ADD COLUMN points_earned INT NOT NULL DEFAULT 0', 'SELECT 1');
PREPARE st FROM @s; EXECUTE st; DEALLOCATE PREPARE st;

SET @c := (SELECT COUNT(*) FROM information_schema.COLUMNS
           WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'transaction_items' AND COLUMN_NAME = 'points_discount_amount');
SET @s := IF(@c = 0, 'ALTER TABLE transaction_items ADD COLUMN points_discount_amount DECIMAL(12,2) NOT NULL DEFAULT 0 AFTER voucher_discount_amount', 'SELECT 1');
PREPARE st FROM @s; EXECUTE st; DEALLOCATE PREPARE st;

-- ── Ledger ──
CREATE TABLE IF NOT EXISTS point_ledger (
    id INT NOT NULL AUTO_INCREMENT,
    user_id INT NOT NULL,
    type ENUM('earn', 'redeem', 'return', 'clawback', 'expire', 'adjust', 'referral') NOT NULL,
    delta INT NOT NULL,
    balance_after INT NOT NULL,
    remaining INT NOT NULL DEFAULT 0,        -- sisa lot (hanya baris positif)
    expires_at DATE NULL,                    -- tanggal hangus lot (NULL = tidak hangus)
    expiry_notified TINYINT(1) NOT NULL DEFAULT 0,
    transaction_id INT NULL,
    referral_id INT NULL,
    note VARCHAR(255) NULL,
    created_by INT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_point_ledger_user (user_id, id),
    KEY idx_point_ledger_lots (user_id, remaining, expires_at),
    KEY idx_point_ledger_trx (transaction_id),
    KEY idx_point_ledger_expiry (expires_at, remaining),
    CONSTRAINT point_ledger_user_fk FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT point_ledger_actor_fk FOREIGN KEY (created_by) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- ── Referral ──
CREATE TABLE IF NOT EXISTS referrals (
    id INT NOT NULL AUTO_INCREMENT,
    referrer_id INT NOT NULL,
    referee_id INT NOT NULL,
    code VARCHAR(16) NOT NULL,
    status ENUM('pending', 'qualified', 'rewarded', 'void') NOT NULL DEFAULT 'pending',
    transaction_id INT NULL,                 -- pembelian pertama yang memenuhi syarat
    qualified_at DATETIME NULL,
    release_at DATETIME NULL,                -- hadiah cair setelah masa tahan
    rewarded_at DATETIME NULL,
    referrer_points INT NOT NULL DEFAULT 0,
    referee_points INT NOT NULL DEFAULT 0,
    void_reason VARCHAR(255) NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_referrals_referee (referee_id),
    KEY idx_referrals_referrer (referrer_id, status),
    KEY idx_referrals_release (status, release_at),
    CONSTRAINT referrals_referrer_fk FOREIGN KEY (referrer_id) REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT referrals_referee_fk FOREIGN KEY (referee_id) REFERENCES users (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- ── Pengaturan (grup "Poin & Referral") ──
INSERT IGNORE INTO settings (`key`, `value`, `type`, `description`) VALUES
    ('points_enabled', 'true', 'boolean', 'Aktifkan program poin'),
    ('points_earn_percent', '1', 'number', 'Poin didapat (% dari belanja bersih, 1 poin = Rp1)'),
    ('points_redeem_min', '1000', 'number', 'Minimal poin sekali pakai'),
    ('points_redeem_max_percent', '50', 'number', 'Maks. potongan poin (% dari total belanja)'),
    ('points_expiry_months', '12', 'number', 'Masa berlaku poin (bulan, 0 = tidak hangus)'),
    ('referral_enabled', 'true', 'boolean', 'Aktifkan program referral'),
    ('referral_referrer_points', '20000', 'number', 'Poin untuk member yang mengajak'),
    ('referral_referee_points', '10000', 'number', 'Poin untuk member baru yang diajak'),
    ('referral_min_purchase', '150000', 'number', 'Minimal pembelian pertama agar referral berlaku (Rp)'),
    ('referral_hold_days', '7', 'number', 'Masa tahan hadiah referral (hari, batal jika di-refund)'),
    ('referral_monthly_cap', '10', 'number', 'Maks. hadiah referral per pengajak per bulan (0 = tanpa batas)');

-- ── Izin ──
INSERT IGNORE INTO permissions (name, description, created_at) VALUES
    ('points.adjust', 'Tambah / kurangi poin member secara manual', NOW());

INSERT IGNORE INTO role_permissions (role_id, permission_id, created_at)
SELECT r.id, p.id, NOW()
FROM roles r
JOIN permissions p ON p.name = 'points.adjust'
WHERE r.name IN ('superadmin', 'admin');
