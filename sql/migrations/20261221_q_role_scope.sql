-- =====================================================================
-- Migration 20261221_q_role_scope.sql  (Domain Q - Cakupan admin & kasir)
-- Idempotent: safe to run more than once.
--
-- Kasir (staff): transaction.approve = setujui/tolak pembayaran
--   (transfer/QRIS). Refund tetap transaction.update (admin & superadmin).
-- Admin: semua kegiatan operasional seperti superadmin, TANPA pengaturan:
--   pengaturan aplikasi (settings.*), role & permission (role.*,
--   permission.*), dan kelola cabang (branch.create/update/delete).
--   branch.view tetap (dipakai memilih cabang).
-- =====================================================================

INSERT IGNORE INTO permissions (name, description, created_at) VALUES
    ('transaction.approve', 'Setujui / tolak pembayaran transaksi (bukan refund)', NOW());

-- Kasir, admin, superadmin -> transaction.approve
INSERT IGNORE INTO role_permissions (role_id, permission_id, created_at)
SELECT r.id, p.id, NOW()
FROM roles r
JOIN permissions p ON p.name = 'transaction.approve'
WHERE r.name IN ('superadmin', 'admin', 'staff');

-- Admin -> semua permission operasional (yang belum ada)
INSERT IGNORE INTO role_permissions (role_id, permission_id, created_at)
SELECT r.id, p.id, NOW()
FROM roles r
JOIN permissions p
WHERE r.name = 'admin'
  AND p.name NOT LIKE 'settings.%'
  AND p.name NOT LIKE 'role.%'
  AND p.name NOT LIKE 'permission.%'
  AND p.name NOT IN ('branch.create', 'branch.update', 'branch.delete');

-- Admin -> cabut permission pengaturan
DELETE rp FROM role_permissions rp
JOIN roles r ON r.id = rp.role_id
JOIN permissions p ON p.id = rp.permission_id
WHERE r.name = 'admin'
  AND (p.name LIKE 'settings.%'
       OR p.name LIKE 'role.%'
       OR p.name LIKE 'permission.%'
       OR p.name IN ('branch.create', 'branch.update', 'branch.delete'));
