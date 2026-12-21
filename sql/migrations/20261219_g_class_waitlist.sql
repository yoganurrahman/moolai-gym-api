-- =====================================================================
-- Migration 20261219_g_class_waitlist.sql  (Domain G - Class waitlist)
-- Idempotent: safe to run more than once.
--
-- Waitlist per session (schedule_id + class_date) when a class is full.
--   status  waiting  : in the queue (FIFO by id)
--           promoted : got a seat -> booking_id (credit consumed at promotion time)
--           left     : member left the queue
--           skipped  : a seat was offered but the member had no valid access
--                      (or a time conflict) at promotion time
--           expired  : session started / was cancelled / schedule changed
-- One active ('waiting') entry per member per session: enforced in code under the
-- schedule row lock AND at DB level through the generated column `waiting_key`
-- (NULL for every non-waiting row, so history rows never collide).
-- Max queue length = schedule capacity (enforced in code).
-- =====================================================================

CREATE TABLE IF NOT EXISTS `class_waitlist` (
  `id` int NOT NULL AUTO_INCREMENT,
  `schedule_id` int NOT NULL,
  `class_date` date NOT NULL,
  `user_id` int NOT NULL,
  `branch_id` int DEFAULT NULL COMMENT 'Cabang jadwal kelas',
  `status` enum('waiting','promoted','left','skipped','expired') COLLATE utf8mb4_general_ci NOT NULL DEFAULT 'waiting',
  `booking_id` int DEFAULT NULL COMMENT 'Booking hasil promosi',
  `status_note` varchar(255) COLLATE utf8mb4_general_ci DEFAULT NULL COMMENT 'Alasan skipped/expired',
  `promoted_at` datetime DEFAULT NULL,
  `left_at` datetime DEFAULT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT NULL ON UPDATE CURRENT_TIMESTAMP,
  `waiting_key` tinyint GENERATED ALWAYS AS (IF(`status` = 'waiting', 1, NULL)) STORED,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uniq_waitlist_waiting` (`schedule_id`, `class_date`, `user_id`, `waiting_key`),
  KEY `idx_waitlist_session` (`schedule_id`, `class_date`, `status`, `id`),
  KEY `idx_waitlist_user` (`user_id`, `status`),
  KEY `idx_waitlist_date` (`class_date`, `status`),
  KEY `idx_waitlist_branch` (`branch_id`),
  KEY `idx_waitlist_booking` (`booking_id`),
  CONSTRAINT `class_waitlist_schedule_fk` FOREIGN KEY (`schedule_id`) REFERENCES `class_schedules` (`id`),
  CONSTRAINT `class_waitlist_user_fk` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE,
  CONSTRAINT `class_waitlist_branch_fk` FOREIGN KEY (`branch_id`) REFERENCES `branches` (`id`) ON DELETE SET NULL,
  CONSTRAINT `class_waitlist_booking_fk` FOREIGN KEY (`booking_id`) REFERENCES `class_bookings` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- Nightly job `expire_class_waitlist` (app/tasks/nightly_jobs.py) + lazy expiry on read
-- mark entries of sessions that already started as 'expired'. SQL equivalent:
UPDATE class_waitlist w
JOIN class_schedules cs ON cs.id = w.schedule_id
   SET w.status = 'expired',
       w.status_note = 'Kelas sudah dimulai',
       w.updated_at = NOW()
 WHERE w.status = 'waiting'
   AND TIMESTAMP(w.class_date, cs.start_time) <= NOW();
