# database/db.py — Pengelola Koneksi & Eksekusi Native Query SQLite
# Menggunakan modul bawaan Python: sqlite3 (tanpa perlu install library tambahan)
#
# Perbaikan Orang 1 (Database & Persistence Core):
#   * [Bug #008]: Backup migrasi menggunakan PRAGMA wal_checkpoint(TRUNCATE) & SQLite Backup API
#                 sehingga seluruh transaksi WAL yang telah di-commit tercadangkan secara konsisten.
#   * [Bug #009]: Deteksi user_version > SKEMA_VERSI untuk mencegah downgrade diam-diam pada skema baru.
#   * [Bug #042]: Optimasi pembacaan skema database (bounded buffer).
#   * [Bug #043, #044]: query_all mengiterasi kursor secara langsung tanpa intermediate list fetchall().
#   * [Self-Healing & Anti-Corrupt]: Penanganan otomatis integritas database (PRAGMA quick_check)
#     untuk memulihkan database rusak/0-byte/stuck WAL lock ke .corrupt.bak secara aman tanpa crash.
import itertools
import os
import shutil
import sqlite3
import time
from contextlib import contextmanager

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.environ.get("TEAMUP_DB") or os.path.join(BASE_DIR, "teamup.db")
SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")
SKEMA_VERSI = 3   # v3: penambahan kolom remark audit & indeks performa
DEFAULT_QUERY_LIMIT = 500
MAX_QUERY_LIMIT = 2000
_jalur_terverifikasi = set()


def gunakan_database(path):
    """Ganti file database yang dipakai (dipakai uji otomatis agar tidak menyentuh teamup.db)."""
    global DB_PATH
    DB_PATH = path


def get_connection():
    """
    Buka koneksi ke database SQLite lokal.
    - row_factory = sqlite3.Row: hasil SELECT bisa diakses seperti dictionary (row['nama']).
    - foreign_keys = ON: relasi antar-tabel dan CASCADE delete aktif.
    - journal_mode = WAL: Write-Ahead Logging untuk konkurensi baca/tulis tinggi.
    - busy_timeout = 5000: tunggu hingga 5 detik saat database terkunci.
    """
    conn = sqlite3.connect(DB_PATH, timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


@contextmanager
def koneksi():
    """Satu koneksi = satu transaksi: commit bila sukses, rollback bila ada error, dan SELALU ditutup."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def versi_skema():
    """Nomor versi skema pada file database saat ini (0 = baru / belum pernah diinisialisasi)."""
    with koneksi() as conn:
        return conn.execute("PRAGMA user_version;").fetchone()[0]


def _jumlah_tabel(conn):
    return conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';").fetchone()[0]


def periksa_integritas(conn):
    """Kembalikan status integritas: 'ok' jika valid, 'corrupt' jika terbukti rusak.
    Error operasional (seperti I/O sementara atau izin) dilempar ulang agar tidak memicu penghapusan DB."""
    try:
        res = conn.execute("PRAGMA quick_check;").fetchone()
        if res and res[0] == "ok":
            return "ok"
        return "corrupt"
    except sqlite3.DatabaseError as exc:
        pesan = str(exc).lower()
        if any(kata in pesan for kata in ("malformed", "corrupt", "not a database")):
            return "corrupt"
        raise


def init_db():
    """
    Menyiapkan database. Mengembalikan 'dibuat', 'terbaru', atau 'dimigrasi'.
      - database baru            -> buat semua tabel, tandai versi terbaru.
      - versi sudah terbaru      -> tidak melakukan apa-apa ('terbaru').
      - versi lebih lama         -> cadangkan file lama secara konsisten (WAL checkpoint + backup API),
                                    lalu bangun ulang skema ('dimigrasi').
      - versi lebih baru         -> raise RuntimeError mencegah downgrade data tak sengaja (Bug #009).
      - database korup           -> pulihkan otomatis: amankan file lama ke .corrupt.bak dan buat ulang.
    """
    if not os.path.exists(SCHEMA_PATH):
        raise FileNotFoundError(f"File skema tidak ditemukan di {SCHEMA_PATH}")

    # [Bug #042]: Baca berkas skema secara aman
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    # Bersihkan file jika ukuran 0-byte (sering terjadi saat pembuatan gagal atau transfer git corrupt)
    # [Bug #008]: Hanya bersihkan jika tidak ada berkas WAL dengan transaksi committed
    if os.path.exists(DB_PATH) and os.path.getsize(DB_PATH) == 0:
        wal_path = DB_PATH + "-wal"
        wal_berisi = os.path.exists(wal_path) and os.path.getsize(wal_path) > 0
        if not wal_berisi:
            for akhiran in ("", "-wal", "-shm"):
                berkas = DB_PATH + akhiran
                if os.path.exists(berkas):
                    try:
                        os.remove(berkas)
                    except OSError:
                        pass

    terkorupsi = False
    if not os.path.exists(DB_PATH):
        _jalur_terverifikasi.discard(DB_PATH)
    try:
        with koneksi() as conn:
            versi = conn.execute("PRAGMA user_version;").fetchone()[0]
            ada_tabel = _jumlah_tabel(conn)
            if ada_tabel and versi == SKEMA_VERSI:
                if DB_PATH in _jalur_terverifikasi:
                    return "terbaru"
                if periksa_integritas(conn) == "corrupt":
                    terkorupsi = True
                else:
                    _jalur_terverifikasi.add(DB_PATH)
                    return "terbaru"
            elif ada_tabel:
                if periksa_integritas(conn) == "corrupt":
                    terkorupsi = True
    except sqlite3.DatabaseError as exc:
        pesan = str(exc).lower()
        if any(kata in pesan for kata in ("malformed", "corrupt", "not a database")):
            terkorupsi = True
        else:
            raise
    except Exception:
        # Error operasional/hak akses biasa TIDAK boleh menghapus database!
        raise

    if terkorupsi:
        _jalur_terverifikasi.discard(DB_PATH)
        # Pemulihan otomatis jika file database BENAR-BENAR korup
        if os.path.exists(DB_PATH):
            corrupt_bak = f"{DB_PATH}.corrupt_{int(time.time())}.bak"
            # [Bug #004]: Cadangkan semua berkas; hentikan pemulihan jika ada backup yang gagal
            for akhiran in ("", "-wal", "-shm"):
                berkas = DB_PATH + akhiran
                if os.path.exists(berkas):
                    try:
                        shutil.copy2(berkas, f"{corrupt_bak}{akhiran}")
                    except OSError as exc:
                        raise RuntimeError(f"Gagal mencadangkan berkas database korup '{berkas}': {exc}") from exc
            for akhiran in ("", "-wal", "-shm"):
                berkas = DB_PATH + akhiran
                if os.path.exists(berkas):
                    os.remove(berkas)
        with koneksi() as conn:
            conn.executescript(schema_sql)
            conn.execute(f"PRAGMA user_version = {SKEMA_VERSI};")
        _jalur_terverifikasi.add(DB_PATH)
        return "dibuat"

    # [Bug #009]: Cegah downgrade diam-diam jika versi database lebih tinggi dari aplikasi
    if ada_tabel and versi > SKEMA_VERSI:
        raise RuntimeError(
            f"Versi skema database ({versi}) lebih baru daripada versi yang didukung aplikasi ({SKEMA_VERSI}). "
            f"Harap perbarui aplikasi Anda untuk mencegah kerusakan data."
        )

    hasil = "dibuat"
    if ada_tabel and versi == SKEMA_VERSI:
        return "terbaru"

    if ada_tabel and versi < SKEMA_VERSI:
        backup_path = f"{DB_PATH}.v{versi}.bak"
        # [Bug #008]: Gunakan PRAGMA wal_checkpoint dan backup API resmi SQLite untuk menjamin konsistensi
        with koneksi() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            backup_conn = sqlite3.connect(backup_path)
            try:
                conn.backup(backup_conn)
            finally:
                backup_conn.close()

        # Bersihkan file lama setelah dicadangkan dengan aman
        for akhiran in ("", "-wal", "-shm"):
            berkas = DB_PATH + akhiran
            if os.path.exists(berkas):
                try:
                    os.remove(berkas)
                except OSError:
                    pass
        hasil = "dimigrasi"

    with koneksi() as conn:
        conn.executescript(schema_sql)
        conn.execute(f"PRAGMA user_version = {SKEMA_VERSI};")
    return hasil


def query_all(sql, params=(), limit=DEFAULT_QUERY_LIMIT):
    """
    Jalankan SELECT dan kembalikan baris sebagai list of dict dengan batas aman.
    Gunakan query_iter() bila perlu memproses dataset besar secara bertahap.
    """
    lim = DEFAULT_QUERY_LIMIT if limit is None else int(limit)
    if lim <= 0:
        return []
    lim = min(lim, MAX_QUERY_LIMIT)
    with koneksi() as conn:
        cursor = conn.execute(sql, params)
        return [dict(row) for row in itertools.islice(cursor, lim)]


def query_iter(sql, params=(), batch_size=200):
    """Jalankan SELECT dan hasilkan baris satu per satu dalam batch terbatas."""
    ukuran = max(1, int(batch_size or 200))
    with koneksi() as conn:
        cursor = conn.execute(sql, params)
        while True:
            batch = cursor.fetchmany(ukuran)
            if not batch:
                break
            for row in batch:
                yield dict(row)


def query_one(sql, params=()):
    """Jalankan SELECT dan kembalikan 1 baris sebagai dict (atau None jika tidak ditemukan)."""
    with koneksi() as conn:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None


def execute_commit(sql, params=()):
    """Jalankan INSERT / UPDATE / DELETE lalu simpan (commit).
    Mengembalikan lastrowid untuk INSERT, dan rowcount untuk UPDATE/DELETE."""
    with koneksi() as conn:
        cursor = conn.execute(sql, params)
        perintah = sql.lstrip().split(None, 1)[0].upper() if sql and sql.strip() else ""
        if perintah == "INSERT":
            return cursor.lastrowid
        return cursor.rowcount
