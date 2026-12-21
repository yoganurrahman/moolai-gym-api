-- =====================================================================
-- Migration 20261221_y_transaction_sequences.sql  (Domain Y - Kode transaksi)
-- Idempotent: safe to run more than once.
--
-- Kode transaksi baru: SI-{kode cabang}-{YYMMDD}-{urut 4 digit}
-- (mis. SI-JKT-261221-0042 = transaksi ke-42 cabang JKT tanggal 21-12-2026).
-- Nomor urut per cabang per hari diambil dari tabel ini (atomik, row lock).
-- Kode lama (TRX-...) tetap berlaku.
-- =====================================================================

CREATE TABLE IF NOT EXISTS transaction_sequences (
    branch_code VARCHAR(20) NOT NULL,
    seq_date DATE NOT NULL,
    last_no INT NOT NULL DEFAULT 0,
    PRIMARY KEY (branch_code, seq_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_general_ci;

-- ---------------------------------------------------------------------
-- Ubah kode lama (TRX-...) ke format baru, urut per cabang per hari sesuai
-- waktu dibuat. Nomor melanjutkan penghitung yang sudah ada (aman diulang:
-- hanya baris yang masih TRX- yang diubah). Kode di teks notifikasi ikut
-- diganti; audit log dibiarkan (riwayat apa adanya).
-- ---------------------------------------------------------------------
DROP TEMPORARY TABLE IF EXISTS tmp_trx_codes;
CREATE TEMPORARY TABLE tmp_trx_codes AS
SELECT t.id, t.transaction_code AS old_code,
       UPPER(COALESCE(b.code, '')) AS bc,
       DATE(COALESCE(t.created_at, NOW())) AS d,
       ROW_NUMBER() OVER (
           PARTITION BY UPPER(COALESCE(b.code, '')), DATE(COALESCE(t.created_at, NOW()))
           ORDER BY t.created_at, t.id
       ) AS rn,
       CAST(NULL AS CHAR(50)) AS new_code
FROM transactions t
LEFT JOIN branches b ON b.id = t.branch_id
WHERE t.transaction_code LIKE 'TRX-%';

UPDATE tmp_trx_codes x
LEFT JOIN transaction_sequences s ON s.branch_code = x.bc AND s.seq_date = x.d
SET x.rn = x.rn + COALESCE(s.last_no, 0),
    x.new_code = CONCAT('SI-', IF(x.bc = '', '', CONCAT(x.bc, '-')),
                        DATE_FORMAT(x.d, '%y%m%d'), '-',
                        LPAD(x.rn + COALESCE(s.last_no, 0), 4, '0'));

UPDATE notifications n
JOIN tmp_trx_codes x ON n.message LIKE CONCAT('%', x.old_code, '%')
SET n.message = REPLACE(n.message, x.old_code, x.new_code);

UPDATE transactions t
JOIN tmp_trx_codes x ON x.id = t.id
SET t.transaction_code = x.new_code;

INSERT INTO transaction_sequences (branch_code, seq_date, last_no)
SELECT bc, d, MAX(rn) FROM tmp_trx_codes GROUP BY bc, d
ON DUPLICATE KEY UPDATE last_no = GREATEST(last_no, VALUES(last_no));

DROP TEMPORARY TABLE IF EXISTS tmp_trx_codes;
