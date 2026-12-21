import os
import pymysql
from dotenv import load_dotenv

load_dotenv()

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "localhost"),
    "port": int(os.getenv("DB_PORT", 3306)),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "moolai_gym"),
}


class ConnectionWrapper:
    def __init__(self, conn):
        self._conn = conn

    def cursor(self, dictionary=False):
        if dictionary:
            return self._conn.cursor(pymysql.cursors.DictCursor)
        return self._conn.cursor()

    def commit(self):
        return self._conn.commit()

    def rollback(self):
        return self._conn.rollback()

    def close(self):
        # Jalur error yang lupa rollback: lepaskan lock transaksi yang belum di-commit
        # sebelum koneksi ditutup (yang sudah di-commit tidak terpengaruh)
        try:
            self._conn.rollback()
        except Exception:  # noqa: BLE001 — koneksi bisa sudah putus
            pass
        return self._conn.close()


def get_db_connection(auth=None):
    """Get MySQL connection with dictionary cursor support"""
    conn = pymysql.connect(
        host=DB_CONFIG["host"],
        port=DB_CONFIG["port"],
        user=DB_CONFIG["user"],
        password=DB_CONFIG["password"],
        database=DB_CONFIG["database"],
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
        # READ COMMITTED: bacaan biasa setelah FOR UPDATE melihat data terbaru
        # (REPEATABLE READ memakai snapshot lama → cek bentrok/duplikat bisa
        # lolos dua kali) dan gap lock jauh berkurang (lebih sedikit deadlock).
        init_command="SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED",
    )
    return ConnectionWrapper(conn)
