"""
One-off: konversi semua gambar upload (JPG/PNG) yang direferensikan DB menjadi WebP.

Langkah:
1. Backup — mysqldump tabel yang menyimpan path gambar + salin seluruh folder uploads/.
2. Kumpulkan semua path 'uploads/...(.jpg|.jpeg|.png)' dari SEMUA kolom teks di DB.
3. Konversi tiap file ke .webp di folder yang sama (nama dasar sama).
4. Update semua referensi DB dalam satu transaksi (images: file_path, file_name,
   mime_type, file_size, width, height; kolom lain: REPLACE path lama → baru).
5. Hapus file lama hanya setelah commit berhasil.

Idempoten: path yang sudah .webp dilewati. File di uploads/ yang tidak direferensikan
DB TIDAK disentuh (hanya dihitung).

Usage (kredensial DB dari env, .env tidak menimpa env yang sudah diset):
    DB_USER=root DB_PASSWORD= ./venv/bin/python -m app.tasks.convert_images_to_webp \\
        --backup-sql /path/webp_backup.sql --backup-uploads /path/uploads_before_webp
    Opsi: --dry-run (tanpa menulis apa pun), --skip-backup
"""
import argparse
import logging
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from app.db import DB_CONFIG, get_db_connection
from app.utils.image_convert import WEBP_MIME, convert_to_webp, webp_filename

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("convert_images_to_webp")

BASE_DIR = Path(__file__).resolve().parents[2]
UPLOADS_ROOT = BASE_DIR / "uploads"
PATH_RE = re.compile(r"uploads/[^\s\"'<>()\\,]+?\.(?:jpe?g|png)\b", re.IGNORECASE)
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp"}
TEXT_TYPES = ("char", "varchar", "tinytext", "text", "mediumtext", "longtext", "json")


def _text_columns(cursor):
    cursor.execute(
        """
        SELECT c.TABLE_NAME AS t, c.COLUMN_NAME AS c
        FROM information_schema.COLUMNS c
        JOIN information_schema.TABLES tb
          ON tb.TABLE_SCHEMA = c.TABLE_SCHEMA AND tb.TABLE_NAME = c.TABLE_NAME
        WHERE c.TABLE_SCHEMA = %s AND tb.TABLE_TYPE = 'BASE TABLE' AND c.DATA_TYPE IN %s
        ORDER BY c.TABLE_NAME, c.ORDINAL_POSITION
        """,
        (DB_CONFIG["database"], TEXT_TYPES),
    )
    return [(r["t"], r["c"]) for r in cursor.fetchall()]


def _find_references(cursor):
    """Return (refs: {old_path: set((table, col))}, tables_with_refs)."""
    refs = {}
    for table, col in _text_columns(cursor):
        cursor.execute(
            f"SELECT `{col}` AS v FROM `{table}` WHERE `{col}` LIKE %s", ("%uploads/%",)
        )
        for row in cursor.fetchall():
            for m in PATH_RE.findall(str(row["v"] or "")):
                refs.setdefault(m, set()).add((table, col))
    return refs


def _backup(tables, sql_path, uploads_dst):
    sql_path = Path(sql_path)
    sql_path.parent.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, MYSQL_PWD=DB_CONFIG["password"] or "")
    cmd = [
        "mysqldump", "-h", DB_CONFIG["host"], "-P", str(DB_CONFIG["port"]),
        "-u", DB_CONFIG["user"], "--single-transaction", "--skip-lock-tables",
        DB_CONFIG["database"], *sorted(tables),
    ]
    # --set-gtid-purged=OFF agar dump bisa di-restore tanpa error GTID (MySQL); fallback untuk MariaDB
    with open(sql_path, "wb") as f:
        res = subprocess.run(cmd[:1] + ["--set-gtid-purged=OFF"] + cmd[1:], stdout=f, env=env)
    if res.returncode != 0:
        with open(sql_path, "wb") as f:
            subprocess.run(cmd, stdout=f, env=env, check=True)
    logger.info("Backup DB (%s) → %s (%d bytes)", ", ".join(sorted(tables)), sql_path, sql_path.stat().st_size)

    uploads_dst = Path(uploads_dst)
    if uploads_dst.exists():
        raise SystemExit(f"Folder backup uploads sudah ada: {uploads_dst} — hapus/ganti dulu")
    uploads_dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["cp", "-R", str(UPLOADS_ROOT), str(uploads_dst)], check=True)
    logger.info("Backup uploads/ → %s", uploads_dst)


def _count_orphans(referenced_after):
    orphans = 0
    for p in UPLOADS_ROOT.rglob("*"):
        if p.is_file() and p.suffix.lower() in IMAGE_EXTS:
            rel = p.relative_to(BASE_DIR).as_posix()
            if rel not in referenced_after:
                orphans += 1
    return orphans


def main():
    ap = argparse.ArgumentParser()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    ap.add_argument("--backup-sql", default=str(BASE_DIR / "backups" / f"webp_backup_{stamp}.sql"))
    ap.add_argument("--backup-uploads", default=str(BASE_DIR / "backups" / f"uploads_before_webp_{stamp}"))
    ap.add_argument("--skip-backup", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    refs = _find_references(cursor)
    logger.info("Ditemukan %d path gambar non-webp yang direferensikan DB", len(refs))
    for old, cols in sorted(refs.items()):
        logger.info("  %s  ← %s", old, ", ".join(f"{t}.{c}" for t, c in sorted(cols)))

    if not refs:
        logger.info("Tidak ada yang perlu dikonversi (sudah webp semua).")
    if args.dry_run:
        conn.close()
        return

    if refs and not args.skip_backup:
        tables = {t for cols in refs.values() for t, _ in cols}
        tables |= {"images", "transactions", "users", "products", "product_categories", "class_types", "branches"}
        _backup(tables, args.backup_sql, args.backup_uploads)

    # 1) Konversi file (tulis .webp baru, file lama belum dihapus)
    converted = {}  # old_rel -> dict(new_rel, size_before, size_after, w, h)
    failures = []
    created_files = []
    for old_rel in sorted(refs):
        old_abs = BASE_DIR / old_rel
        new_rel = str(Path(old_rel).with_suffix(".webp").as_posix())
        new_abs = BASE_DIR / new_rel
        try:
            if not old_abs.is_file():
                raise FileNotFoundError("file tidak ada di disk")
            data = old_abs.read_bytes()
            webp, w, h = convert_to_webp(data)
            if new_abs.exists():
                raise FileExistsError(f"target sudah ada: {new_rel}")
            new_abs.write_bytes(webp)
            created_files.append(new_abs)
            converted[old_rel] = {
                "new_rel": new_rel, "size_before": len(data), "size_after": len(webp), "w": w, "h": h,
            }
        except Exception as e:
            failures.append((old_rel, str(e)))
            logger.warning("GAGAL konversi %s: %s", old_rel, e)

    # 2) Update DB dalam satu transaksi
    try:
        for old_rel, info in converted.items():
            new_rel = info["new_rel"]
            cursor.execute("SELECT id, file_name FROM images WHERE file_path = %s", (old_rel,))
            for row in cursor.fetchall():
                cursor.execute(
                    """
                    UPDATE images
                    SET file_path = %s, file_name = %s, mime_type = %s, file_size = %s,
                        width = %s, height = %s
                    WHERE id = %s
                    """,
                    (new_rel, webp_filename(row["file_name"]), WEBP_MIME, info["size_after"],
                     info["w"], info["h"], row["id"]),
                )
            for table, col in refs[old_rel]:
                if table == "images" and col in ("file_path", "file_name"):
                    continue
                cursor.execute(
                    f"UPDATE `{table}` SET `{col}` = REPLACE(`{col}`, %s, %s) WHERE `{col}` LIKE %s",
                    (old_rel, new_rel, f"%{old_rel}%"),
                )
        conn.commit()
    except Exception:
        conn.rollback()
        for p in created_files:
            p.unlink(missing_ok=True)
        logger.exception("Update DB gagal — rollback, file .webp baru dihapus, file lama tetap")
        raise

    # 3) Hapus file lama setelah commit
    for old_rel in converted:
        try:
            (BASE_DIR / old_rel).unlink()
        except OSError as e:
            logger.warning("Gagal hapus file lama %s: %s", old_rel, e)

    # Ringkasan
    refs_after = _find_references(cursor)
    cursor.execute("SELECT file_path FROM images")
    referenced_after = {r["file_path"] for r in cursor.fetchall()}
    for table, col in _text_columns(cursor):
        cursor.execute(f"SELECT `{col}` AS v FROM `{table}` WHERE `{col}` LIKE %s", ("%uploads/%",))
        for row in cursor.fetchall():
            referenced_after.update(re.findall(r"uploads/[^\s\"'<>()\\,]+", str(row["v"] or "")))
    conn.close()

    before = sum(i["size_before"] for i in converted.values())
    after = sum(i["size_after"] for i in converted.values())
    logger.info("=" * 60)
    logger.info("Dikonversi   : %d file", len(converted))
    logger.info("Ukuran       : %.2f MB → %.2f MB (hemat %.1f%%)",
                before / 1048576, after / 1048576, (1 - after / before) * 100 if before else 0)
    logger.info("Gagal        : %d", len(failures))
    for old_rel, err in failures:
        logger.info("  - %s: %s", old_rel, err)
    logger.info("Sisa referensi non-webp di DB: %d", len(refs_after))
    logger.info("File gambar di uploads/ tanpa referensi DB (tidak disentuh): %d", _count_orphans(referenced_after))
    if failures:
        sys.exit(1)


if __name__ == "__main__":
    main()
