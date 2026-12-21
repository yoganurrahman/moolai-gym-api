-- =====================================================================
-- Migration 20261221_x_quota_adjustments.sql  (Domain X - Penyesuaian kuota)
-- Idempotent: safe to run more than once.
--
-- Penyesuaian manual kuota oleh CMS (kompensasi, koreksi, bonus):
--   pt         → member_pt_sessions.total_sessions (+ expire_date)
--   class_pass → member_class_passes.total_classes (+ expire_date)
--   membership → member_memberships.class_remaining (kuota kelas membership)
-- Setiap perubahan dicatat (sebelum/sesudah, alasan, pelaku).
-- =====================================================================

CREATE TABLE IF NOT EXISTS quota_adjustments (
    id INT NOT NULL AUTO_INCREMENT,
    kind ENUM('pt', 'class_pass', 'membership') NOT NULL,
    entitlement_id INT NOT NULL,
    user_id INT NOT NULL,
    delta INT NOT NULL,
    remaining_before INT NOT NULL,
    remaining_after INT NOT NULL,
    extend_days INT NOT NULL DEFAULT 0,
    expire_before DATE NULL,
    expire_after DATE NULL,
    reason VARCHAR(255) NOT NULL,
    created_by INT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    KEY idx_quota_adj_entitlement (kind, entitlement_id),
    KEY idx_quota_adj_user (user_id),
    CONSTRAINT quota_adjustments_user_fk FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    CONSTRAINT quota_adjustments_actor_fk FOREIGN KEY (created_by) REFERENCES users (id) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

INSERT IGNORE INTO permissions (name, description, created_at) VALUES
    ('quota.adjust', 'Sesuaikan kuota PT / kelas member secara manual', NOW());

INSERT IGNORE INTO role_permissions (role_id, permission_id, created_at)
SELECT r.id, p.id, NOW()
FROM roles r
JOIN permissions p ON p.name = 'quota.adjust'
WHERE r.name IN ('superadmin', 'admin');
