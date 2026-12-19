-- =====================================================================
-- Domain C - Personal Training flow fixes (2026-12-19)
-- Idempotent: safe to run more than once. No schema columns/enums change.
-- =====================================================================

-- 1) Index for the "package completed?" check (booked bookings per package)
--    used by app/services/pt_service.refresh_package_status() on every
--    attend / no-show / cancel. MySQL has no CREATE INDEX IF NOT EXISTS, so
--    guard via information_schema.
SET @idx_exists := (
    SELECT COUNT(*) FROM information_schema.statistics
    WHERE table_schema = DATABASE()
      AND table_name = 'pt_bookings'
      AND index_name = 'idx_pt_booking_session_status'
);
SET @sql := IF(@idx_exists = 0,
    'ALTER TABLE pt_bookings ADD INDEX idx_pt_booking_session_status (member_pt_session_id, status)',
    'SELECT ''idx_pt_booking_session_status already exists''');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 2) Index for member overlap checks (user_id + booking_date) done inside the
--    booking transaction.
SET @idx_exists := (
    SELECT COUNT(*) FROM information_schema.statistics
    WHERE table_schema = DATABASE()
      AND table_name = 'pt_bookings'
      AND index_name = 'idx_pt_booking_user_date'
);
SET @sql := IF(@idx_exists = 0,
    'ALTER TABLE pt_bookings ADD INDEX idx_pt_booking_user_date (user_id, booking_date)',
    'SELECT ''idx_pt_booking_user_date already exists''');
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

-- 3) Data fix: packages that were marked `completed` too early (old rule
--    "remaining = 0" ignored still-`booked` sessions, and refunds never
--    re-activated them). Re-activate when NOT expired and either sessions are
--    left or a booked session is still pending.
--    Affected rows are logged by the SELECT below before the UPDATE.
SELECT mps.id, mps.user_id, mps.total_sessions, mps.used_sessions, mps.expire_date, mps.status
FROM member_pt_sessions mps
WHERE mps.status = 'completed'
  AND mps.expire_date >= CURDATE()
  AND (mps.used_sessions < mps.total_sessions
       OR EXISTS (SELECT 1 FROM pt_bookings pb
                  WHERE pb.member_pt_session_id = mps.id AND pb.status = 'booked'));

UPDATE member_pt_sessions mps
SET mps.status = 'active', mps.updated_at = NOW()
WHERE mps.status = 'completed'
  AND mps.expire_date >= CURDATE()
  AND (mps.used_sessions < mps.total_sessions
       OR EXISTS (SELECT 1 FROM pt_bookings pb
                  WHERE pb.member_pt_session_id = mps.id AND pb.status = 'booked'));
