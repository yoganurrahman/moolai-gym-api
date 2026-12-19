-- Domain E (auth, security, admin, reports) migration - 2026-12-19
-- Idempotent: safe to run more than once (MySQL 8+/9 and MariaDB).

-- 1) otp_verifications.attempts: count wrong guesses per OTP so the code is
--    invalidated after 5 failed tries (OTP brute-force protection).
SET @col_exists := (SELECT COUNT(*) FROM information_schema.COLUMNS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'otp_verifications'
                      AND COLUMN_NAME = 'attempts');
SET @sql := IF(@col_exists = 0,
    'ALTER TABLE otp_verifications ADD COLUMN attempts INT NOT NULL DEFAULT 0 AFTER otp_code',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 2) otp_verifications.otp_code widened to VARCHAR(128): codes are now stored
--    as an HMAC-SHA256 hex digest (64 chars) instead of plain text. MODIFY keeps
--    existing (legacy plain-text) values; the app still accepts them until they expire.
ALTER TABLE otp_verifications MODIFY COLUMN otp_code VARCHAR(128) NOT NULL;

-- 3) Index for resend cooldown / hourly limit lookups (contact + type + created_at).
SET @idx_exists := (SELECT COUNT(*) FROM information_schema.STATISTICS
                    WHERE TABLE_SCHEMA = DATABASE()
                      AND TABLE_NAME = 'otp_verifications'
                      AND INDEX_NAME = 'idx_otp_contact_created');
SET @sql := IF(@idx_exists = 0,
    'ALTER TABLE otp_verifications ADD INDEX idx_otp_contact_created (contact_value, otp_type, created_at)',
    'SELECT 1');
PREPARE stmt FROM @sql; EXECUTE stmt; DEALLOCATE PREPARE stmt;

-- 4) Data fix: invalidate any still-open plain-text OTPs so only hashed codes
--    (with attempt counting) can be used from now on. Business data untouched.
UPDATE otp_verifications
SET is_expired = 1
WHERE is_used = 0 AND is_expired = 0 AND CHAR_LENGTH(otp_code) <= 10;
