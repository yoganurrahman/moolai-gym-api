-- =====================================================================
-- Migration 20261221_v_branch_closures.sql  (Domain V - Tanggal tutup cabang)
-- Idempotent: safe to run more than once.
--
-- Libur / tutup sementara per cabang (branch_id NULL = semua cabang).
-- Selama tanggal tutup: check-in gym, booking kelas & PT ditolak; sesi kelas
-- tampil "dibatalkan" dan booking yang sudah ada dibatalkan + kuota kembali.
-- =====================================================================

CREATE TABLE IF NOT EXISTS branch_closures (
    id INT NOT NULL AUTO_INCREMENT,
    branch_id INT NULL COMMENT 'NULL = semua cabang',
    start_date DATE NOT NULL,
    end_date DATE NOT NULL,
    reason VARCHAR(150) NOT NULL,
    created_by INT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NULL ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_branch_closures_range (start_date, end_date),
    KEY idx_branch_closures_branch (branch_id),
    CONSTRAINT branch_closures_branch_fk FOREIGN KEY (branch_id) REFERENCES branches (id) ON DELETE CASCADE,
    CONSTRAINT branch_closures_user_fk FOREIGN KEY (created_by) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- Izin kelola tanggal tutup (terpisah dari branch.update supaya admin bisa
-- mengatur libur tanpa mengubah data cabang).
INSERT IGNORE INTO permissions (name, description, created_at) VALUES
    ('branch.closure', 'Kelola tanggal tutup / libur cabang', NOW());

INSERT IGNORE INTO role_permissions (role_id, permission_id, created_at)
SELECT r.id, p.id, NOW()
FROM roles r
JOIN permissions p ON p.name = 'branch.closure'
WHERE r.name IN ('superadmin', 'admin');
