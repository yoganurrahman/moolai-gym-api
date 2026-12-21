-- Domain I (permissions / access control) migration - 2026-12-20
-- Idempotent: safe to run more than once (MySQL 8+/9 and MariaDB).

-- 1) Permission baru untuk Personal Training (sebelumnya memakai trainer.*)
INSERT IGNORE INTO permissions (name, description, created_at) VALUES
    ('pt.view',    'Lihat sesi & booking PT', NOW()),
    ('pt.manage',  'Kelola booking PT: booking untuk member, hadir/no-show/batal, ganti trainer', NOW()),
    ('pt.package', 'Kelola paket PT (buat, ubah, hapus)', NOW());

-- 2) Grant: superadmin & admin -> ketiganya; staff -> pt.view, pt.manage
--    (unique_role_permission (role_id, permission_id) membuat INSERT IGNORE aman)
INSERT IGNORE INTO role_permissions (role_id, permission_id, created_at)
SELECT r.id, p.id, NOW()
FROM roles r
JOIN permissions p ON p.name IN ('pt.view', 'pt.manage', 'pt.package')
WHERE r.name IN ('superadmin', 'admin');

INSERT IGNORE INTO role_permissions (role_id, permission_id, created_at)
SELECT r.id, p.id, NOW()
FROM roles r
JOIN permissions p ON p.name IN ('pt.view', 'pt.manage')
WHERE r.name = 'staff';

-- 3) Member: hanya branch.view & package.view (class.view dicabut; endpoint
--    aplikasi member tidak memakai permission)
DELETE rp FROM role_permissions rp
JOIN roles r ON r.id = rp.role_id
JOIN permissions p ON p.id = rp.permission_id
WHERE r.name = 'member'
  AND p.name IN ('class.view');

-- 4) Trainer: endpoint aplikasi trainer tidak memakai permission; cabut
--    permission CMS supaya trainer tidak bisa memanggil /api/cms/*.
--    branch.view tetap.
DELETE rp FROM role_permissions rp
JOIN roles r ON r.id = rp.role_id
JOIN permissions p ON p.id = rp.permission_id
WHERE r.name = 'trainer'
  AND p.name IN ('trainer.update', 'class.update', 'member.view',
                 'checkin.view', 'trainer.view', 'class.view');
