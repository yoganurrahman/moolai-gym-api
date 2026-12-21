-- =====================================================================
-- Migration 20261221_p_class_book.sql  (Domain P - Booking kelas oleh kasir)
-- Idempotent: safe to run more than once.
--
-- class.book = booking kelas untuk member, batal booking, tandai hadir /
-- no-show / koreksi status. Setara pt.manage untuk PT. Tidak membuka
-- tambah/ubah jadwal, jenis kelas, paket, atau batal sesi (tetap
-- class.create / class.update).
-- Grant: superadmin, admin, staff (kasir).
-- =====================================================================

INSERT IGNORE INTO permissions (name, description, created_at) VALUES
    ('class.book', 'Kelola booking kelas: booking untuk member, hadir/no-show/batal', NOW());

INSERT IGNORE INTO role_permissions (role_id, permission_id, created_at)
SELECT r.id, p.id, NOW()
FROM roles r
JOIN permissions p ON p.name = 'class.book'
WHERE r.name IN ('superadmin', 'admin', 'staff');
