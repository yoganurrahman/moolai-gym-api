-- =====================================================================
-- Migration 20261219_b_classes.sql  (Domain B - Group classes)
-- Idempotent: safe to run more than once.
-- =====================================================================

-- ---------------------------------------------------------------------
-- B-1. Staff "cancel class session" (one schedule on one date).
-- Why: after staff cancels a session (all bookings cancelled + refunded) the
-- session must stay closed, otherwise members could immediately re-book it.
-- The API checks this table in booking and marks the session `is_cancelled`
-- in member/CMS schedule views. Deleting the row re-opens the session.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS `class_session_cancellations` (
  `id` int NOT NULL AUTO_INCREMENT,
  `schedule_id` int NOT NULL,
  `class_date` date NOT NULL,
  `reason` varchar(255) COLLATE utf8mb4_general_ci DEFAULT NULL,
  `cancelled_by` int DEFAULT NULL COMMENT 'User CMS yang membatalkan sesi',
  `cancelled_bookings` int NOT NULL DEFAULT 0 COMMENT 'Jumlah booking yang dibatalkan + refund',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uniq_session_cancel` (`schedule_id`, `class_date`),
  KEY `idx_session_cancel_date` (`class_date`),
  CONSTRAINT `class_session_cancellations_schedule_fk`
    FOREIGN KEY (`schedule_id`) REFERENCES `class_schedules` (`id`),
  CONSTRAINT `class_session_cancellations_user_fk`
    FOREIGN KEY (`cancelled_by`) REFERENCES `users` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- ---------------------------------------------------------------------
-- B-2. Data fix: bookings whose class_date weekday does not match the
-- schedule's day_of_week (seed data was off by one day).
--
-- Local DB audit (2026-12-19), query:
--   SELECT cb.status, COUNT(*) FROM class_bookings cb
--   JOIN class_schedules cs ON cs.id = cb.schedule_id
--   WHERE cs.day_of_week <> DAYOFWEEK(cb.class_date) - 1 GROUP BY cb.status;
--   -> attended 15, no_show 7, cancelled 1  (22 non-cancelled, all Jan-Feb 2026)
--   -> future + still `booked`: 0 rows locally.
-- Past rows are intentionally left untouched (history / commission; the nightly
-- job of domain F resolves unmarked past `booked` rows to no_show).
-- Future rows still `booked` (none locally, may exist elsewhere) are cancelled
-- and their credit refunded, because they can never be attended on that date.
-- ---------------------------------------------------------------------
DROP TEMPORARY TABLE IF EXISTS tmp_b_mismatched_bookings;
CREATE TEMPORARY TABLE tmp_b_mismatched_bookings AS
SELECT cb.id, cb.access_type, cb.membership_id, cb.class_pass_id
FROM class_bookings cb
JOIN class_schedules cs ON cs.id = cb.schedule_id
WHERE cb.status = 'booked'
  AND cs.day_of_week <> DAYOFWEEK(cb.class_date) - 1
  AND TIMESTAMP(cb.class_date, cs.start_time) > NOW();

-- Log how many rows the fix touches (visible in mysql client output).
SELECT COUNT(*) AS b2_future_mismatched_booked_to_cancel FROM tmp_b_mismatched_bookings;

-- Refund membership class quota (unlimited memberships, class_remaining NULL, untouched).
UPDATE member_memberships mm
JOIN (
  SELECT membership_id, COUNT(*) AS n FROM tmp_b_mismatched_bookings
  WHERE access_type = 'membership' AND membership_id IS NOT NULL
  GROUP BY membership_id
) t ON t.membership_id = mm.id
SET mm.class_remaining = mm.class_remaining + t.n
WHERE mm.class_remaining IS NOT NULL;

-- Refund class pass usage (never below zero; re-open a pass marked completed if still valid).
UPDATE member_class_passes mcp
JOIN (
  SELECT class_pass_id, COUNT(*) AS n FROM tmp_b_mismatched_bookings
  WHERE access_type = 'class_pass' AND class_pass_id IS NOT NULL
  GROUP BY class_pass_id
) t ON t.class_pass_id = mcp.id
SET mcp.used_classes = GREATEST(mcp.used_classes - t.n, 0),
    mcp.status = CASE WHEN mcp.status = 'completed' AND mcp.expire_date >= CURDATE()
                      THEN 'active' ELSE mcp.status END;

-- Cancel the bookings themselves (guarded on status so re-runs are no-ops).
UPDATE class_bookings cb
JOIN tmp_b_mismatched_bookings t ON t.id = cb.id
SET cb.status = 'cancelled',
    cb.cancelled_at = NOW(),
    cb.cancellation_reason = 'Data fix 20261219: tanggal booking tidak sesuai hari jadwal (refund)',
    cb.updated_at = NOW()
WHERE cb.status = 'booked';

DROP TEMPORARY TABLE IF EXISTS tmp_b_mismatched_bookings;
