"""
Registry of all scheduled jobs + CLI to run them manually (for testing / ops).

Usage:
    ./venv/bin/python -m app.tasks.run list
    ./venv/bin/python -m app.tasks.run <job_name> [<job_name> ...]
    ./venv/bin/python -m app.tasks.run all        # semua job, urutan nightly
"""
import json
import logging
import sys

from app.tasks.membership_jobs import (
    job_send_expiry_reminders,
    job_expire_memberships,
    job_auto_unfreeze_memberships,
    job_auto_renew_memberships,
)
from app.tasks.points_jobs import (
    job_expire_points,
    job_points_expiry_reminders,
    job_release_referrals,
)
from app.tasks.nightly_jobs import (
    job_auto_checkout,
    job_auto_no_show,
    job_expire_class_passes,
    job_expire_pt_packages,
    job_expire_pending_transactions,
    job_resume_paused_subscriptions,
    job_expire_class_waitlist,
    job_auto_attend,
    job_promote_open_waitlists,
    job_send_upcoming_reminders,
    job_purge_audit_logs,
)

# Urutan penting: auto_attend sebelum no-show (booking yang sudah datang tidak jadi no-show);
# no-show sebelum pass/PT completed; unfreeze sebelum expire;
# expire sebelum auto-renew; reminder terakhir.
JOBS = {
    "auto_attend": job_auto_attend,
    "promote_waitlists": job_promote_open_waitlists,
    "auto_checkout": job_auto_checkout,
    "auto_no_show": job_auto_no_show,
    "expire_class_waitlist": job_expire_class_waitlist,
    "auto_unfreeze": job_auto_unfreeze_memberships,
    "expire_memberships": job_expire_memberships,
    "expire_class_passes": job_expire_class_passes,
    "expire_pt_packages": job_expire_pt_packages,
    "expire_pending_transactions": job_expire_pending_transactions,
    "resume_subscriptions": job_resume_paused_subscriptions,
    "auto_renew": job_auto_renew_memberships,
    "expiry_reminders": job_send_expiry_reminders,
    "expire_points": job_expire_points,
    "points_expiry_reminders": job_points_expiry_reminders,
    "release_referrals": job_release_referrals,
    "upcoming_reminders": job_send_upcoming_reminders,
    "purge_audit_logs": job_purge_audit_logs,
}


def main(argv):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    if not argv or argv[0] in ("-h", "--help", "list"):
        print(__doc__)
        print("Jobs:", ", ".join(JOBS))
        return 0
    names = list(JOBS) if argv == ["all"] else argv
    unknown = [n for n in names if n not in JOBS]
    if unknown:
        print(f"Unknown job(s): {', '.join(unknown)}. Available: {', '.join(JOBS)}")
        return 2
    results = {name: JOBS[name]() for name in names}
    print(json.dumps(results, indent=2, default=str))
    return 1 if any(isinstance(r, dict) and r.get("error") for r in results.values()) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
