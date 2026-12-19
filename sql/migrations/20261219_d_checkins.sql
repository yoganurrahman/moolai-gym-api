-- ============================================================================
-- Migration 20261219_d_checkins  (Domain D — Check-in & trainer dashboard)
-- Idempotent: aman dijalankan berulang.
-- ============================================================================

-- 1) member_checkins.checkin_type: tambah 'pt'.
--    Alasan: scan QR PT di CMS meng-INSERT checkin_type='pt' dan selalu gagal
--    (STRICT_TRANS_TABLES) karena enum hanya ('gym','class_only').
--    MODIFY mempertahankan nilai lama & default 'gym'. Sama dengan base schema sql/moolai_gym.sql.
ALTER TABLE `member_checkins`
  MODIFY `checkin_type` enum('gym','class_only','pt') NOT NULL DEFAULT 'gym'
  COMMENT 'gym=akses penuh, class_only=hanya area kelas, pt=personal training';

-- 2) Permission checkin.update (dipakai endpoint force checkout POST /cms/checkins/{id}/checkout).
--    Alasan: permission belum ada sehingga hanya superadmin (bypass) yang bisa force checkout.
INSERT IGNORE INTO `permissions` (`name`, `description`)
VALUES ('checkin.update', 'Force checkout member');

-- 3) Grant checkin.update ke superadmin, admin, staff (sama seperti checkin.create).
INSERT IGNORE INTO `role_permissions` (`role_id`, `permission_id`)
SELECT r.id, p.id
FROM `roles` r
JOIN `permissions` p ON p.name = 'checkin.update'
WHERE r.name IN ('superadmin', 'admin', 'staff');

-- 4) Data fix: catatan kehadiran kelas/PT (checkin_type <> 'gym') yang masih "terbuka".
--    Alasan: aturan baru — kehadiran kelas/PT disimpan sudah tertutup (checkout_time = checkin_time)
--    dan tidak dihitung sebagai "sedang di gym". Baris lama yang terbuka ditutup supaya
--    tidak memblokir check-in gym. Tidak ada data yang dihapus.
UPDATE `member_checkins`
SET `checkout_time` = `checkin_time`,
    `notes` = CONCAT_WS(' | ', `notes`, 'Ditutup otomatis (migrasi 20261219_d: catatan kehadiran kelas/PT)')
WHERE `checkin_type` <> 'gym' AND `checkout_time` IS NULL;
