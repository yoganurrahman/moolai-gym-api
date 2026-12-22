from fastapi import APIRouter, Depends

from app.middleware import require_cms_access

# Guard global: seluruh /api/cms/* hanya untuk role CMS (member & trainer
# ditolak 403 CMS_ACCESS_DENIED). Semua endpoint CMS memang butuh token.
router = APIRouter(prefix="/api/cms", dependencies=[Depends(require_cms_access)])

from . import (
    users, roles, permissions, packages, products,
    memberships, checkins, classes, trainers, pt,
    transactions, subscriptions, reports, branches, settings, promos, face, audit,
    branch_closures, quota, points, finance, payment_gateway,
)

# Sebelum branches: /branches/closures jangan tertangkap /branches/{branch_id}
router.include_router(branch_closures.router)
router.include_router(branches.router)
router.include_router(users.router)
router.include_router(roles.router)
router.include_router(permissions.router)
router.include_router(packages.router)
router.include_router(products.router)
router.include_router(memberships.router)
router.include_router(checkins.router)
router.include_router(classes.router)
router.include_router(trainers.router)
router.include_router(pt.router)
router.include_router(transactions.router)
router.include_router(subscriptions.router)
router.include_router(reports.router)
router.include_router(settings.router)
router.include_router(promos.router)
router.include_router(face.router)
router.include_router(audit.router)
router.include_router(quota.router)
router.include_router(points.router)
router.include_router(finance.router)
router.include_router(payment_gateway.router)
