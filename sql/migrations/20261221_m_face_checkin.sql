-- =====================================================================
-- Migration 20261221_m_face_checkin.sql  (Domain M - Check-in wajah & CCTV)
-- Idempotent: safe to run more than once.
--
-- - member_faces            : embedding wajah member (SFace float32 128-d = 512 byte)
-- - users.face_consent_at   : waktu member memberi persetujuan data wajah
-- - branch_checkin_settings : metode check-in yang aktif per cabang
-- - branch_cameras          : kamera CCTV (Tapo RTSP) per cabang
-- - face_scan_logs          : log setiap scan wajah (kiosk / cctv)
-- - member_checkins.checkin_method + 'face'
-- - settings: face_match_threshold, face_cctv_threshold, face_gallery_version
--
-- Kredensial kamera TIDAK disimpan di file ini (diisi lewat CMS / skrip lokal).
-- =====================================================================

CREATE TABLE IF NOT EXISTS member_faces (
    id INT NOT NULL AUTO_INCREMENT,
    user_id INT NOT NULL,
    embedding BLOB NOT NULL COMMENT 'float32 x 128 (L2-normalized) = 512 byte',
    image_path VARCHAR(500) NULL COMMENT 'Crop wajah (tidak dilayani publik)',
    created_by INT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_member_faces_user (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'users'
                      AND COLUMN_NAME = 'face_consent_at');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE users ADD COLUMN face_consent_at DATETIME NULL',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

CREATE TABLE IF NOT EXISTS branch_checkin_settings (
    branch_id INT NOT NULL,
    qr_enabled TINYINT(1) NOT NULL DEFAULT 1,
    face_kiosk_enabled TINYINT(1) NOT NULL DEFAULT 1,
    cctv_enabled TINYINT(1) NOT NULL DEFAULT 0,
    updated_at DATETIME NULL,
    PRIMARY KEY (branch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- Satu baris per cabang yang sudah ada (cabang baru memakai default tabel)
INSERT IGNORE INTO branch_checkin_settings (branch_id)
SELECT id FROM branches;

CREATE TABLE IF NOT EXISTS branch_cameras (
    id INT NOT NULL AUTO_INCREMENT,
    branch_id INT NOT NULL,
    name VARCHAR(100) NOT NULL,
    ip_address VARCHAR(100) NOT NULL,
    port INT NOT NULL DEFAULT 554,
    username VARCHAR(100) NULL,
    password VARCHAR(255) NULL,
    stream_path VARCHAR(50) NOT NULL DEFAULT 'stream2',
    zone ENUM('entrance','exit','studio') NOT NULL DEFAULT 'entrance',
    room VARCHAR(50) NULL COMMENT 'Untuk zone studio: cocokkan dengan class_schedules.room',
    is_active TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NULL,
    PRIMARY KEY (id),
    KEY idx_branch_cameras_branch (branch_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

CREATE TABLE IF NOT EXISTS face_scan_logs (
    id INT NOT NULL AUTO_INCREMENT,
    branch_id INT NULL,
    source ENUM('kiosk','cctv') NOT NULL,
    camera_id INT NULL,
    user_id INT NULL,
    similarity DECIMAL(5,3) NULL,
    status VARCHAR(30) NOT NULL,
    action VARCHAR(30) NULL,
    message VARCHAR(255) NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_face_scan_logs_branch (branch_id, created_at),
    KEY idx_face_scan_logs_user (user_id, created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- Metode check-in 'face' (kiosk & CCTV)
SET @col_type := (SELECT COLUMN_TYPE FROM information_schema.COLUMNS
                  WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'member_checkins'
                    AND COLUMN_NAME = 'checkin_method');
SET @sql := IF(@col_type NOT LIKE '%''face''%',
    'ALTER TABLE member_checkins MODIFY COLUMN checkin_method ENUM(''qr_code'',''manual'',''card'',''face'') CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci NOT NULL DEFAULT ''qr_code''',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- Setting ambang kemiripan (cosine SFace) & versi galeri wajah
INSERT INTO settings (`key`, `value`, `type`, `description`)
SELECT 'face_match_threshold', '0.40', 'number', 'Ambang kemiripan wajah untuk kiosk (cosine SFace, 0-1)'
WHERE NOT EXISTS (SELECT 1 FROM settings WHERE `key` = 'face_match_threshold');

INSERT INTO settings (`key`, `value`, `type`, `description`)
SELECT 'face_cctv_threshold', '0.45', 'number', 'Ambang kemiripan wajah untuk CCTV (cosine SFace, 0-1)'
WHERE NOT EXISTS (SELECT 1 FROM settings WHERE `key` = 'face_cctv_threshold');

INSERT INTO settings (`key`, `value`, `type`, `description`)
SELECT 'face_gallery_version', '1', 'number', 'Versi galeri wajah (naik setiap daftar/hapus wajah, untuk invalidasi cache)'
WHERE NOT EXISTS (SELECT 1 FROM settings WHERE `key` = 'face_gallery_version');
