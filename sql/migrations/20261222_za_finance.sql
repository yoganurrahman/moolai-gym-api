-- =====================================================================
-- Migration 20261222_za_finance.sql  (Domain ZA - Keuangan sederhana)
-- Idempotent: safe to run more than once.
--
-- Pembukuan berpasangan (double-entry) sederhana di balik form "uang masuk /
-- keluar". Admin hanya mengisi form; laporan Laba Rugi, Arus Kas & Neraca
-- dihitung dari fin_lines sehingga selalu seimbang.
--   fin_accounts      : akun kas / bank / e-wallet (saldo dari mutasi)
--   fin_categories    : pendapatan / beban / modal / kewajiban / aset (sistem + buatan admin)
--   payment_options   : metode bayar dinamis (menggantikan enum statis) → akun tujuan
--   fin_entries/lines : jurnal. Catatan otomatis (penjualan, refund, poin, stok)
--                       punya source_type+source_id unik & bisa dihitung ulang.
-- Setelah migrasi jalankan: ./venv/bin/python -m app.services.finance rebuild
-- =====================================================================

-- ── Metode bayar dinamis: enum → varchar ──
ALTER TABLE transactions MODIFY payment_method VARCHAR(30) NULL;

-- ── Akun kas & bank ──
CREATE TABLE IF NOT EXISTS fin_accounts (
    id INT NOT NULL AUTO_INCREMENT,
    name VARCHAR(100) NOT NULL,
    type ENUM('cash', 'bank', 'ewallet', 'payable') NOT NULL DEFAULT 'cash',  -- payable = utang
    branch_id INT NULL,                          -- NULL = semua cabang
    account_number VARCHAR(60) NULL,
    account_holder VARCHAR(100) NULL,
    opening_balance DECIMAL(14,2) NOT NULL DEFAULT 0,
    opening_date DATE NULL,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    sort_order INT NOT NULL DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NULL ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_fin_accounts_branch (branch_id),
    CONSTRAINT fin_accounts_branch_fk FOREIGN KEY (branch_id) REFERENCES branches (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- ── Kategori ──
CREATE TABLE IF NOT EXISTS fin_categories (
    id INT NOT NULL AUTO_INCREMENT,
    name VARCHAR(100) NOT NULL,
    kind ENUM('income', 'expense', 'equity', 'liability', 'asset') NOT NULL,
    cash_flow_group ENUM('operating', 'investing', 'financing') NOT NULL DEFAULT 'operating',
    system_key VARCHAR(40) NULL,                 -- kategori bawaan sistem (terkunci); NULL = buatan user
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    sort_order INT NOT NULL DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_fin_categories_system (system_key),
    UNIQUE KEY uq_fin_categories_name (name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

INSERT IGNORE INTO fin_categories (name, kind, cash_flow_group, system_key, sort_order) VALUES
    ('Penjualan Membership', 'income', 'operating', 'revenue_membership', 1),
    ('Penjualan Kelas', 'income', 'operating', 'revenue_class_pass', 2),
    ('Penjualan PT', 'income', 'operating', 'revenue_pt_package', 3),
    ('Penjualan Produk', 'income', 'operating', 'revenue_product', 4),
    ('Sewa Barang', 'income', 'operating', 'revenue_rental', 5),
    ('Penjualan Layanan', 'income', 'operating', 'revenue_service', 6),
    ('Service Charge', 'income', 'operating', 'income_service_charge', 7),
    ('Poin Hangus', 'income', 'operating', 'income_points_expired', 8),
    ('Pendapatan Lain-lain', 'income', 'operating', 'other_income', 9),
    ('Harga Pokok Penjualan', 'expense', 'operating', 'cogs', 20),
    ('Beban Program Poin', 'expense', 'operating', 'points_expense', 21),
    ('Pembelian Stok', 'expense', 'operating', 'stock_purchase', 22),
    ('Selisih / Rusak Stok', 'expense', 'operating', 'stock_loss', 23),
    ('Selisih Kas', 'expense', 'operating', 'cash_difference', 24),
    ('Gaji & Upah', 'expense', 'operating', 'expense_salary', 30),
    ('Komisi', 'expense', 'operating', 'expense_commission', 30),
    ('Sewa Tempat', 'expense', 'operating', 'expense_rent', 31),
    ('Listrik, Air & Internet', 'expense', 'operating', 'expense_utilities', 32),
    ('Perawatan Alat & Gedung', 'expense', 'operating', 'expense_maintenance', 33),
    ('Marketing & Promosi', 'expense', 'operating', 'expense_marketing', 34),
    ('Perlengkapan & Kebersihan', 'expense', 'operating', 'expense_supplies', 35),
    ('Biaya Admin Bank', 'expense', 'operating', 'expense_bank_fee', 36),
    ('Beban Lain-lain', 'expense', 'operating', 'other_expense', 39),
    -- Dicatat lewat Uang Keluar, tapi masuk Neraca sebagai harta (tidak mengurangi laba)
    ('Peralatan & Aset Tetap', 'asset', 'investing', 'fixed_assets', 40),
    ('Setoran Modal', 'equity', 'financing', 'capital_in', 50),
    ('Tarik Modal (Prive)', 'equity', 'financing', 'capital_out', 51),
    ('Saldo Awal', 'equity', 'financing', 'opening_equity', 52),
    ('Antar Cabang', 'equity', 'financing', 'interbranch', 53),
    ('Pajak Terutang', 'liability', 'operating', 'tax_payable', 60),
    ('Kewajiban Poin', 'liability', 'operating', 'points_liability', 61),
    ('Persediaan Barang', 'asset', 'operating', 'inventory', 70);

-- ── Metode bayar ──
CREATE TABLE IF NOT EXISTS payment_options (
    id INT NOT NULL AUTO_INCREMENT,
    code VARCHAR(30) NOT NULL,
    name VARCHAR(60) NOT NULL,
    icon VARCHAR(20) NOT NULL DEFAULT 'other',    -- cash | bank | qris | card | wallet | other
    instructions TEXT NULL,                       -- ditampilkan ke member (no. rekening, dll.)
    default_account_id INT NULL,
    show_pos TINYINT(1) NOT NULL DEFAULT 1,
    show_member TINYINT(1) NOT NULL DEFAULT 1,
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    sort_order INT NOT NULL DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NULL ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_payment_options_code (code),
    CONSTRAINT payment_options_account_fk FOREIGN KEY (default_account_id) REFERENCES fin_accounts (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- Akun tujuan per cabang (mengganti akun default metode bayar di cabang itu)
CREATE TABLE IF NOT EXISTS payment_option_accounts (
    payment_option_id INT NOT NULL,
    branch_id INT NOT NULL,
    account_id INT NOT NULL,
    PRIMARY KEY (payment_option_id, branch_id),
    CONSTRAINT pma_method_fk FOREIGN KEY (payment_option_id) REFERENCES payment_options (id) ON DELETE CASCADE,
    CONSTRAINT pma_branch_fk FOREIGN KEY (branch_id) REFERENCES branches (id) ON DELETE CASCADE,
    CONSTRAINT pma_account_fk FOREIGN KEY (account_id) REFERENCES fin_accounts (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- Akun awal (hanya bila belum ada akun sama sekali)
INSERT INTO fin_accounts (name, type, sort_order)
SELECT 'Kas Pusat', 'cash', 1 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM fin_accounts);
INSERT INTO fin_accounts (name, type, sort_order)
SELECT 'BCA', 'bank', 2 FROM DUAL WHERE (SELECT COUNT(*) FROM fin_accounts) = 1;
-- Saldo payment gateway (QRIS / VA / kartu kredit) sebelum dicairkan ke bank
INSERT INTO fin_accounts (name, type, sort_order)
SELECT 'Midtrans', 'ewallet', 3 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM fin_accounts WHERE name = 'Midtrans');
-- Akun utang: beli secara utang = Uang Keluar dari akun ini; bayar = Transfer ke akun ini
INSERT INTO fin_accounts (name, type, sort_order)
SELECT 'Utang Usaha', 'payable', 9 FROM DUAL WHERE NOT EXISTS (SELECT 1 FROM fin_accounts WHERE type = 'payable');

INSERT IGNORE INTO payment_options (code, name, icon, show_pos, show_member, sort_order, default_account_id) VALUES
    ('cash', 'Tunai', 'cash', 1, 1, 1, (SELECT id FROM fin_accounts WHERE type = 'cash' ORDER BY id LIMIT 1)),
    ('qris', 'QRIS / VA / CC / Lainnya', 'qris', 1, 1, 2, (SELECT id FROM fin_accounts WHERE name = 'Midtrans' LIMIT 1)),
    ('transfer', 'Transfer Bank', 'bank', 1, 1, 3, (SELECT id FROM fin_accounts WHERE type = 'bank' ORDER BY id LIMIT 1));

-- Akun kas per cabang ("Kas Kasir JKT", ...) + Tunai di tiap cabang masuk ke kas cabangnya
INSERT INTO fin_accounts (name, type, branch_id, sort_order)
SELECT CONCAT('Kas Kasir ', b.code), 'cash', b.id, 1
FROM branches b
WHERE b.is_active = 1
  AND NOT EXISTS (SELECT 1 FROM fin_accounts a WHERE a.type = 'cash' AND a.branch_id = b.id);

INSERT IGNORE INTO payment_option_accounts (payment_option_id, branch_id, account_id)
SELECT po.id, a.branch_id, MIN(a.id)
FROM payment_options po
JOIN fin_accounts a ON a.type = 'cash' AND a.branch_id IS NOT NULL
WHERE po.code = 'cash'
GROUP BY po.id, a.branch_id;

-- ── Jurnal ──
CREATE TABLE IF NOT EXISTS fin_entries (
    id INT NOT NULL AUTO_INCREMENT,
    entry_date DATE NOT NULL,
    branch_id INT NULL,
    kind ENUM('sale', 'refund', 'points', 'stock', 'purchase', 'income', 'expense', 'transfer',
              'adjustment', 'capital', 'tax', 'opening', 'debt') NOT NULL,  -- debt = bayar utang / terima pinjaman
    source_type VARCHAR(30) NOT NULL DEFAULT 'manual',  -- manual | transaction | refund | point | stock_log | stock_opening | account_opening
    source_id INT NULL,
    account_id INT NULL,                         -- akun kas utama (untuk daftar mutasi)
    category_id INT NULL,                        -- kategori utama (untuk daftar mutasi)
    amount DECIMAL(14,2) NOT NULL DEFAULT 0,     -- nominal tampilan (positif)
    direction ENUM('in', 'out', 'none') NOT NULL DEFAULT 'none',
    description VARCHAR(255) NULL,
    attachment VARCHAR(255) NULL,
    created_by INT NULL,
    voided_at DATETIME NULL,
    voided_by INT NULL,
    void_reason VARCHAR(255) NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    UNIQUE KEY uq_fin_entries_source (source_type, source_id),
    KEY idx_fin_entries_date (entry_date, branch_id),
    KEY idx_fin_entries_account (account_id, entry_date),
    CONSTRAINT fin_entries_actor_fk FOREIGN KEY (created_by) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS fin_lines (
    id INT NOT NULL AUTO_INCREMENT,
    entry_id INT NOT NULL,
    account_id INT NULL,                         -- baris kas/bank
    category_id INT NULL,                        -- baris kategori
    debit DECIMAL(14,2) NOT NULL DEFAULT 0,
    credit DECIMAL(14,2) NOT NULL DEFAULT 0,
    PRIMARY KEY (id),
    KEY idx_fin_lines_entry (entry_id),
    KEY idx_fin_lines_account (account_id),
    KEY idx_fin_lines_category (category_id),
    CONSTRAINT fin_lines_entry_fk FOREIGN KEY (entry_id) REFERENCES fin_entries (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- Transfer antar cabang: 2 catatan saling terhubung (batal → keduanya)
SET @c := (SELECT COUNT(*) FROM information_schema.COLUMNS
           WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'fin_entries' AND COLUMN_NAME = 'pair_id');
SET @s := IF(@c = 0, 'ALTER TABLE fin_entries ADD COLUMN pair_id INT NULL', 'SELECT 1');
PREPARE st FROM @s; EXECUTE st; DEALLOCATE PREPARE st;

-- Pembelian stok dibayar dari akun (tambah stok di menu Produk)
SET @c := (SELECT COUNT(*) FROM information_schema.COLUMNS
           WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'product_stock_logs' AND COLUMN_NAME = 'fin_account_id');
SET @s := IF(@c = 0, 'ALTER TABLE product_stock_logs ADD COLUMN fin_account_id INT NULL, ADD COLUMN fin_amount DECIMAL(14,2) NULL', 'SELECT 1');
PREPARE st FROM @s; EXECUTE st; DEALLOCATE PREPARE st;

-- Harga modal per kejadian: snapshot saat stok bergerak (HPP bulan lalu tidak
-- berubah walau harga modal diganti). Log lama memakai harga modal saat migrasi.
SET @c := (SELECT COUNT(*) FROM information_schema.COLUMNS
           WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'product_stock_logs' AND COLUMN_NAME = 'unit_cost');
SET @s := IF(@c = 0, 'ALTER TABLE product_stock_logs ADD COLUMN unit_cost DECIMAL(12,2) NULL', 'SELECT 1');
PREPARE st FROM @s; EXECUTE st; DEALLOCATE PREPARE st;
UPDATE product_stock_logs l JOIN products p ON p.id = l.product_id
SET l.unit_cost = COALESCE(p.cost_price, 0) WHERE l.unit_cost IS NULL;

-- Perubahan harga modal: sisa stok per cabang saat itu dinilai ulang
CREATE TABLE IF NOT EXISTS product_cost_changes (
    id INT NOT NULL AUTO_INCREMENT,
    product_id INT NOT NULL,
    branch_id INT NOT NULL,
    quantity INT NOT NULL,                       -- sisa stok cabang saat harga diubah
    old_cost DECIMAL(12,2) NOT NULL,
    new_cost DECIMAL(12,2) NOT NULL,
    changed_by INT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_cost_changes_product (product_id, id),
    CONSTRAINT cost_changes_product_fk FOREIGN KEY (product_id) REFERENCES products (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- ── Izin ──
INSERT IGNORE INTO permissions (name, description, created_at) VALUES
    ('finance.view', 'Lihat keuangan & laporan', NOW()),
    ('finance.manage', 'Kelola keuangan: catat, batalkan, pengaturan akun & metode bayar', NOW()),
    ('finance.petty_cash', 'Catat uang keluar kas kecil cabang sendiri', NOW());

INSERT IGNORE INTO role_permissions (role_id, permission_id, created_at)
SELECT r.id, p.id, NOW() FROM roles r JOIN permissions p
  ON p.name IN ('finance.view', 'finance.manage', 'finance.petty_cash')
WHERE r.name IN ('superadmin', 'admin');

INSERT IGNORE INTO role_permissions (role_id, permission_id, created_at)
SELECT r.id, p.id, NOW() FROM roles r JOIN permissions p ON p.name = 'finance.petty_cash'
WHERE r.name = 'staff';
