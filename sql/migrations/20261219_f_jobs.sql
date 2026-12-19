-- =====================================================================
-- Migration 20261219_f_jobs.sql  (Domain F - Scheduled jobs & membership admin)
-- Idempotent: safe to run more than once.
--
-- No schema change is needed by domain F:
--   * member_memberships.auto_renew already exists (tinyint, default 0).
--   * All statuses written by the jobs exist in the current enums:
--       member_memberships.status   : active / expired / frozen / cancelled
--       member_class_passes.status  : active / expired / completed
--       member_pt_sessions.status   : active / expired / completed
--       class_bookings / pt_bookings: no_show
--       transactions.payment_status : failed  (+ failure_type='expired', columns
--                                     added by 20261219_a_transactions.sql)
--       subscriptions.status        : active (auto-resume after pause)
--
-- Jobs are run by APScheduler (app/tasks/scheduler.py) and manually with
--   ./venv/bin/python -m app.tasks.run <job|all>
-- =====================================================================

-- ---------------------------------------------------------------------
-- F-1. DATA FIX: memberships still 'frozen' after their frozen_until date
-- Why: there was no auto-unfreeze job, so e.g. membership #5 (user 10,
-- frozen 2026-01-20 until 2026-02-03, end_date 2026-01-31) stayed frozen.
-- Preferred fix = run the job (`python -m app.tasks.run auto_unfreeze`), which
-- also shifts queued (extension) memberships. This statement is the SQL
-- equivalent for environments where the job has not run yet: reactivate and
-- extend end_date by the approved freeze length (frozen_until - frozen_at).
-- The nightly expire job then expires it if the extended end_date is past.
-- Guarded by status='frozen' AND frozen_until < CURDATE(), so a second run is a no-op.
-- Logged result (local dev DB, 2026-12-19): fixed by running the job —
--   membership #5: frozen -> active, end_date 2026-01-31 -> 2026-02-14 (+14 days),
--   then expired by job_expire_memberships. This UPDATE therefore matched 0 rows locally.
-- ---------------------------------------------------------------------
UPDATE member_memberships
   SET status = 'active',
       end_date = CASE WHEN end_date IS NULL OR frozen_at IS NULL THEN end_date
                       ELSE DATE_ADD(end_date, INTERVAL GREATEST(DATEDIFF(frozen_until, DATE(frozen_at)), 0) DAY) END,
       frozen_at = NULL,
       frozen_until = NULL,
       freeze_reason = NULL,
       updated_at = NOW()
 WHERE status = 'frozen'
   AND frozen_until IS NOT NULL
   AND frozen_until < CURDATE();
