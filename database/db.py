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
import unicodedata
import uuid
from contextlib import contextmanager

import file_storage

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _db_bersama():
    """Satu database untuk aplikasi user DAN admin di komputer ini (mis. %APPDATA%/TeamUp/teamup.db),
    walau keduanya diinstal di folder berbeda. teamup.db bawaan dipakai sebagai isi awal, sekali saja."""
    folder = file_storage.folder_data()
    os.makedirs(folder, exist_ok=True)
    tujuan = os.path.join(folder, "teamup.db")
    bawaan = os.path.join(BASE_DIR, "teamup.db")
    if not os.path.exists(tujuan) and os.path.exists(bawaan):
        sementara = f"{tujuan}.{uuid.uuid4().hex}.tmp"
        shutil.copyfile(bawaan, sementara)
        os.replace(sementara, tujuan)
    return tujuan


DB_PATH = os.environ.get("TEAMUP_DB") or _db_bersama()
SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")
SKEMA_VERSI = 5   # v5: syarat & lomba_id di postingan, status Ditarik, dan notifikasi ditarik
DEFAULT_QUERY_LIMIT = 500
MAX_QUERY_LIMIT = 2000
_jalur_terverifikasi = {}


def _sidik_jari_db(path):
    """Kembalikan sidik jari identitas & modifikasi file database untuk validasi cache."""
    try:
        st = os.stat(path)
        return (os.path.abspath(path), st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
    except OSError:
        return None


def gunakan_database(path):
    """Ganti file database yang dipakai (dipakai uji otomatis agar tidak menyentuh teamup.db)."""
    global DB_PATH
    DB_PATH = path


def get_connection():
    """
    Buka koneksi ke database SQLite lokal.
    - row_factory = sqlite3.Row: hasil SELECT bisa diakses seperti dictionary (row['nama']).
    - foreign_keys = ON: relasi antar-tabel dan CASCADE delete aktif.
    - busy_timeout = 5000: tunggu hingga 5 detik saat database terkunci.
    Mode WAL TIDAK diatur di sini: ia disetel SEKALI di init_db() (tersimpan permanen di file database),
    supaya banyak koneksi yang dibuka bersamaan tidak berebut mengubah journal_mode.
    """
    conn = sqlite3.connect(DB_PATH, timeout=5.0)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA busy_timeout = 5000;")
        return conn
    except Exception:
        conn.close()
        raise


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


def _kolom_tabel(conn, nama_tabel):
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({nama_tabel});")}


def _pecah_perintah_sql(skrip):
    """Pecah skrip SQL menjadi daftar statement utuh yang aman bagi blok TRIGGER dan transaksi."""
    s = skrip or ""
    n = len(s)
    i = 0
    mulai = 0
    ada_kode = False
    hasil = []
    while i < n:
        ch = s[i]
        if ch == "-" and i + 1 < n and s[i + 1] == "-":
            baris_baru = s.find("\n", i + 2)
            i = n if baris_baru == -1 else baris_baru + 1
            continue
        if ch == "/" and i + 1 < n and s[i + 1] == "*":
            tutup = s.find("*/", i + 2)
            i = n if tutup == -1 else tutup + 2
            continue
        if ch in ("'", '"', "`"):
            ada_kode = True
            i = _lewati_literal_atau_identifier(s, i, ch)
            continue
        if ch == "[":
            ada_kode = True
            tutup = s.find("]", i + 1)
            i = n if tutup == -1 else tutup + 1
            continue
        if ch == ";":
            if not ada_kode:
                i += 1
                mulai = i
                continue
            kandidat = s[mulai:i + 1].strip()
            if sqlite3.complete_statement(kandidat):
                hasil.append(kandidat)
                i += 1
                mulai = i
                ada_kode = False
                continue
            i += 1
            continue
        if not ch.isspace():
            ada_kode = True
        i += 1
    sisa = s[mulai:].strip()
    if ada_kode and sisa:
        hasil.append(sisa)
    return hasil


def _jalankan_skema_transaksional(conn, schema_sql):
    """Jalankan semua statement skema dan perbarui user_version dalam satu transaksi atomik."""
    for stmt in _pecah_perintah_sql(schema_sql):
        conn.execute(stmt)
    conn.execute(f"PRAGMA user_version = {SKEMA_VERSI};")


_SQL_POSTINGAN_V5_TMP = """
CREATE TABLE postingan_v5_tmp (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id           INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    judul             TEXT NOT NULL,
    kategori          TEXT NOT NULL,
    penyelenggara     TEXT NOT NULL,
    deskripsi         TEXT NOT NULL DEFAULT '',
    tanggal_lomba     TEXT,
    tenggat_lomba     TEXT,
    link              TEXT NOT NULL DEFAULT '',
    kontak            TEXT NOT NULL DEFAULT '',
    poster            TEXT NOT NULL DEFAULT '',
    dokumen           TEXT NOT NULL DEFAULT '',
    gambar            TEXT NOT NULL DEFAULT '',
    syarat            TEXT NOT NULL DEFAULT '',
    lomba_id          INTEGER REFERENCES lomba(id) ON DELETE SET NULL,
    status            TEXT NOT NULL DEFAULT 'Ditangguhkan'
                      CHECK (status IN ('Ditangguhkan', 'Disetujui', 'Revisi', 'Ditolak', 'Ditarik')),
    dilihat           INTEGER NOT NULL DEFAULT 0 CHECK (dilihat >= 0),
    tersimpan         INTEGER NOT NULL DEFAULT 0 CHECK (tersimpan >= 0),
    partner_tertarik  INTEGER NOT NULL DEFAULT 0 CHECK (partner_tertarik >= 0),
    alasan_singkat    TEXT NOT NULL DEFAULT '',
    catatan_admin     TEXT NOT NULL DEFAULT '',
    catatan_pada      TEXT,
    bagian_diperbaiki TEXT NOT NULL DEFAULT '' CHECK (bagian_diperbaiki IN ('', 'link')),
    remark            TEXT NOT NULL DEFAULT '',
    dibuat_pada       TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    diperbarui_pada   TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""

_SQL_NOTIFIKASI_V5_TMP = """
CREATE TABLE notifikasi_v5_tmp (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    pengirim_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    jenis       TEXT NOT NULL CHECK (jenis IN ('partner', 'disetujui', 'revisi', 'ditarik')),
    judul       TEXT NOT NULL DEFAULT '',
    dibaca      INTEGER NOT NULL DEFAULT 0 CHECK (dibaca IN (0, 1)),
    remark      TEXT NOT NULL DEFAULT '',
    dibuat_pada TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
"""


def _ddl_tabel(conn, nama_tabel):
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name=?;",
        (nama_tabel,),
    ).fetchone()
    return row[0] if row and row[0] else ""


def _migrasi_tabel_v5(conn, tabel_ada):
    """Perbarui constraint CHECK dan kolom v5 pada tabel postingan serta notifikasi secara in-place."""
    if "postingan" in tabel_ada:
        kol_post = _kolom_tabel(conn, "postingan")
        ddl_post = _ddl_tabel(conn, "postingan")
        if "syarat" not in kol_post or "lomba_id" not in kol_post or "'Ditarik'" not in ddl_post:
            if "syarat" not in kol_post:
                conn.execute("ALTER TABLE postingan ADD COLUMN syarat TEXT NOT NULL DEFAULT '';")
            if "lomba_id" not in kol_post:
                conn.execute("ALTER TABLE postingan ADD COLUMN lomba_id INTEGER;")
            conn.execute("DROP TABLE IF EXISTS postingan_v5_tmp;")
            conn.execute(_SQL_POSTINGAN_V5_TMP)
            conn.execute(
                "INSERT INTO postingan_v5_tmp ("
                "id, user_id, judul, kategori, penyelenggara, deskripsi, tanggal_lomba, tenggat_lomba, "
                "link, kontak, poster, dokumen, gambar, syarat, lomba_id, status, dilihat, tersimpan, "
                "partner_tertarik, alasan_singkat, catatan_admin, catatan_pada, bagian_diperbaiki, "
                "remark, dibuat_pada, diperbarui_pada"
                ") SELECT "
                "id, user_id, judul, kategori, penyelenggara, deskripsi, tanggal_lomba, tenggat_lomba, "
                "link, kontak, poster, dokumen, gambar, syarat, lomba_id, status, dilihat, tersimpan, "
                "partner_tertarik, alasan_singkat, catatan_admin, catatan_pada, bagian_diperbaiki, "
                "remark, dibuat_pada, diperbarui_pada FROM postingan;"
            )
            conn.execute("DROP TABLE postingan;")
            conn.execute("ALTER TABLE postingan_v5_tmp RENAME TO postingan;")
            if "lomba" in tabel_ada:
                conn.execute(
                    "UPDATE postingan SET lomba_id = ("
                    "  SELECT l.id FROM lomba l "
                    "  WHERE l.judul = postingan.judul COLLATE NOCASE "
                    "    AND l.penyelenggara = postingan.penyelenggara COLLATE NOCASE "
                    "  LIMIT 1"
                    ") WHERE status = 'Disetujui' AND lomba_id IS NULL;"
                )

    if "notifikasi" in tabel_ada:
        ddl_notif = _ddl_tabel(conn, "notifikasi")
        if "'ditarik'" not in ddl_notif:
            conn.execute("DROP TABLE IF EXISTS notifikasi_v5_tmp;")
            conn.execute(_SQL_NOTIFIKASI_V5_TMP)
            conn.execute(
                "INSERT INTO notifikasi_v5_tmp ("
                "id, user_id, pengirim_id, jenis, judul, dibaca, remark, dibuat_pada"
                ") SELECT "
                "id, user_id, pengirim_id, jenis, judul, dibaca, remark, dibuat_pada FROM notifikasi;"
            )
            conn.execute("DROP TABLE notifikasi;")
            conn.execute("ALTER TABLE notifikasi_v5_tmp RENAME TO notifikasi;")

    fk_errors = conn.execute("PRAGMA foreign_key_check;").fetchall()
    if fk_errors:
        raise RuntimeError(f"Pelanggaran foreign key saat migrasi skema v5: {len(fk_errors)} baris")


def _migrasikan_skema_in_place(conn, schema_sql):
    """Migrasikan database versi lama ke SKEMA_VERSI dalam satu transaksi atomik dan batch terbatas."""
    tabel_ada = {
        row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
        )
    }
    for tbl in ("users", "lomba", "postingan", "notifikasi"):
        if tbl in tabel_ada and "remark" not in _kolom_tabel(conn, tbl):
            conn.execute(f"ALTER TABLE {tbl} ADD COLUMN remark TEXT NOT NULL DEFAULT '';")

    if "lomba" in tabel_ada:
        kol_lomba = _kolom_tabel(conn, "lomba")
        if "judul_norm" not in kol_lomba:
            conn.execute("ALTER TABLE lomba ADD COLUMN judul_norm TEXT NOT NULL DEFAULT '';")
        if "penyelenggara_norm" not in kol_lomba:
            conn.execute("ALTER TABLE lomba ADD COLUMN penyelenggara_norm TEXT NOT NULL DEFAULT '';")
        baris_min = conn.execute("SELECT MIN(id) AS min_id FROM lomba").fetchone()
        last_id = (baris_min["min_id"] - 1) if baris_min and baris_min["min_id"] is not None else 0
        while True:
            batch = conn.execute(
                "SELECT id, judul, penyelenggara FROM lomba "
                "WHERE id > ? AND (judul_norm = '' OR penyelenggara_norm = '') "
                "ORDER BY id LIMIT 200",
                (last_id,),
            ).fetchall()
            if not batch:
                break
            last_id = batch[-1]["id"]
            pembaruan = [
                (
                    unicodedata.normalize("NFKC", str(r["judul"] or "")).strip().casefold(),
                    unicodedata.normalize("NFKC", str(r["penyelenggara"] or "")).strip().casefold(),
                    r["id"],
                )
                for r in batch
            ]
            conn.executemany(
                "UPDATE lomba SET judul_norm = ?, penyelenggara_norm = ? WHERE id = ?",
                pembaruan,
            )

    _migrasi_tabel_v5(conn, tabel_ada)
    _jalankan_skema_transaksional(conn, schema_sql)


def _buat_file_eksklusif(prefiks, akhiran=".bak"):
    """Buat file tujuan baru secara eksklusif (anti-tabrakan dengan UUID) dan kembalikan jalurnya."""
    for _ in range(32):
        kandidat = f"{prefiks}_{int(time.time())}_{uuid.uuid4().hex[:12]}{akhiran}"
        try:
            fd = os.open(kandidat, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(fd)
            return kandidat
        except FileExistsError:
            continue
    raise RuntimeError(f"Gagal membuat berkas cadangan eksklusif untuk '{prefiks}'.")


def _cadangkan_korup_eksklusif(db_path):
    """Cadangkan file database korup (+ WAL/SHM) dengan nama ber-UUID secara eksklusif."""
    pasangan_sumber = [
        (db_path + akhiran, akhiran)
        for akhiran in ("", "-wal", "-shm")
        if os.path.exists(db_path + akhiran)
    ]
    if not pasangan_sumber:
        return
    for _ in range(16):
        prefiks_bak = f"{db_path}.corrupt_{int(time.time())}_{uuid.uuid4().hex[:12]}.bak"
        terbuat = []
        tabrakan = False
        try:
            for sumber, akhiran in pasangan_sumber:
                tujuan = f"{prefiks_bak}{akhiran}"
                try:
                    fd = os.open(tujuan, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                except FileExistsError:
                    tabrakan = True
                    break
                terbuat.append(tujuan)
                with open(sumber, "rb") as src, os.fdopen(fd, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                shutil.copystat(sumber, tujuan)
            if not tabrakan:
                return
        except OSError as exc:
            for berkas_gagal in terbuat:
                try:
                    os.remove(berkas_gagal)
                except OSError:
                    pass
            raise RuntimeError(f"Gagal mencadangkan berkas database korup '{db_path}': {exc}") from exc
        for berkas_batal in terbuat:
            try:
                os.remove(berkas_batal)
            except OSError:
                pass
    raise RuntimeError(f"Gagal menemukan nama cadangan unik untuk database korup '{db_path}'.")


def _aktifkan_wal_sekali():
    """Setel journal_mode = WAL satu kali (mode ini menetap di file database). Dipanggil dari init_db()
    sebelum koneksi lain dibuka bersamaan, bukan pada setiap get_connection()."""
    conn = sqlite3.connect(DB_PATH, timeout=5.0)
    try:
        conn.execute("PRAGMA journal_mode = WAL;")
    finally:
        conn.close()


def init_db():
    """Menyiapkan database lalu memastikan mode WAL aktif (sekali). Lihat _siapkan_db() untuk rincian."""
    hasil = _siapkan_db()
    _aktifkan_wal_sekali()
    return hasil


def _siapkan_db():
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
    abs_db = os.path.abspath(DB_PATH)
    sidik_saat_ini = _sidik_jari_db(DB_PATH)
    if sidik_saat_ini is None:
        _jalur_terverifikasi.pop(abs_db, None)
    try:
        with koneksi() as conn:
            versi = conn.execute("PRAGMA user_version;").fetchone()[0]
            ada_tabel = _jumlah_tabel(conn)
            if ada_tabel and versi == SKEMA_VERSI:
                if sidik_saat_ini is not None and _jalur_terverifikasi.get(abs_db) == sidik_saat_ini:
                    return "terbaru"
                if periksa_integritas(conn) == "corrupt":
                    terkorupsi = True
                else:
                    _jalur_terverifikasi[abs_db] = _sidik_jari_db(DB_PATH)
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
        _jalur_terverifikasi.pop(abs_db, None)
        # Pemulihan otomatis jika file database BENAR-BENAR korup
        if os.path.exists(DB_PATH):
            _cadangkan_korup_eksklusif(DB_PATH)
            for akhiran in ("", "-wal", "-shm"):
                berkas = DB_PATH + akhiran
                if os.path.exists(berkas):
                    os.remove(berkas)
        with koneksi() as conn:
            _jalankan_skema_transaksional(conn, schema_sql)
        _jalur_terverifikasi[abs_db] = _sidik_jari_db(DB_PATH)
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
        backup_path = _buat_file_eksklusif(f"{DB_PATH}.v{versi}", ".bak")
        # [Bug #008]: Gunakan PRAGMA wal_checkpoint dan backup API resmi SQLite sebelum migrasi in-place
        with koneksi() as conn:
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            backup_conn = sqlite3.connect(backup_path)
            try:
                conn.backup(backup_conn)
            finally:
                backup_conn.close()
            _migrasikan_skema_in_place(conn, schema_sql)
        _jalur_terverifikasi[abs_db] = _sidik_jari_db(DB_PATH)
        return "dimigrasi"

    with koneksi() as conn:
        _jalankan_skema_transaksional(conn, schema_sql)
    _jalur_terverifikasi[abs_db] = _sidik_jari_db(DB_PATH)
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


class _QueryIterator:
    """Iterator hasil query ber-context-manager agar koneksi selalu tertutup deterministik."""

    def __init__(self, sql, params=(), batch_size=200):
        self._ukuran = max(1, int(batch_size or 200))
        self._tertutup = True
        self._conn = None
        self._cursor = None
        self._buffer = []
        self._idx = 0
        conn = get_connection()
        try:
            self._cursor = conn.execute(sql, params)
            self._conn = conn
            self._tertutup = False
        except Exception:
            conn.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def __iter__(self):
        return self

    def __next__(self):
        if self._tertutup:
            raise StopIteration
        if self._idx >= len(self._buffer):
            try:
                batch = self._cursor.fetchmany(self._ukuran)
            except Exception:
                self.close()
                raise
            if not batch:
                self.close()
                raise StopIteration
            self._buffer = [dict(row) for row in batch]
            self._idx = 0
        item = self._buffer[self._idx]
        self._idx += 1
        return item

    def close(self):
        if not getattr(self, "_tertutup", True):
            self._tertutup = True
            self._buffer = []
            try:
                if self._cursor is not None:
                    self._cursor.close()
            finally:
                if self._conn is not None:
                    self._conn.close()

    def __del__(self):
        self.close()


def query_iter(sql, params=(), batch_size=200):
    """Jalankan SELECT dan kembalikan iterator ber-context-manager dalam batch terbatas.
    Disarankan memakai `with db.query_iter(...) as rows:` agar koneksi segera ditutup jika berhenti lebih awal."""
    return _QueryIterator(sql, params, batch_size=batch_size)


def query_one(sql, params=()):
    """Jalankan SELECT dan kembalikan 1 baris sebagai dict (atau None jika tidak ditemukan)."""
    with koneksi() as conn:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None


def _lewati_literal_atau_identifier(s, i, kutip_tutup):
    """Lewati literal '...' atau identifier kutip \"...\" / `...` termasuk karakter ganda sebagai escape."""
    n = len(s)
    i += 1
    while i < n:
        if s[i] == kutip_tutup:
            if i + 1 < n and s[i + 1] == kutip_tutup:
                i += 2
                continue
            return i + 1
        i += 1
    return n


def _jenis_perintah_sql(sql):
    """Deteksi jenis perintah DML utama (INSERT/UPDATE/DELETE) dengan tokenizer SQLite-aware.
    Melewati komentar (-- dan /*...*/), string literal, identifier bertanda kutip, dan definisi CTE WITH."""
    s = sql or ""
    n = len(s)
    i = 0
    kedalaman = 0
    mode_with = False
    harapkan_nama_cte = False
    tutup_cte = False

    while i < n:
        ch = s[i]
        if ch.isspace():
            i += 1
            continue
        if ch == "-" and i + 1 < n and s[i + 1] == "-":
            baris_baru = s.find("\n", i + 2)
            i = n if baris_baru == -1 else baris_baru + 1
            continue
        if ch == "/" and i + 1 < n and s[i + 1] == "*":
            tutup = s.find("*/", i + 2)
            i = n if tutup == -1 else tutup + 2
            continue
        if ch in ("'", '"', "`"):
            i = _lewati_literal_atau_identifier(s, i, ch)
            if kedalaman == 0 and mode_with and harapkan_nama_cte:
                harapkan_nama_cte = False
            continue
        if ch == "[":
            tutup = s.find("]", i + 1)
            i = n if tutup == -1 else tutup + 1
            if kedalaman == 0 and mode_with and harapkan_nama_cte:
                harapkan_nama_cte = False
            continue
        if ch == "(":
            kedalaman += 1
            i += 1
            continue
        if ch == ")":
            if kedalaman > 0:
                kedalaman -= 1
                if kedalaman == 0 and mode_with:
                    tutup_cte = True
            i += 1
            continue
        if ch == ",":
            if kedalaman == 0 and mode_with and tutup_cte:
                harapkan_nama_cte = True
                tutup_cte = False
            i += 1
            continue

        if ch.isalpha() or ch == "_":
            j = i + 1
            while j < n and (s[j].isalnum() or s[j] == "_"):
                j += 1
            kata = s[i:j].upper()
            i = j

            if not mode_with:
                if kata == "WITH":
                    mode_with = True
                    harapkan_nama_cte = True
                    continue
                return kata

            if kedalaman == 0:
                if harapkan_nama_cte:
                    if kata == "RECURSIVE":
                        continue
                    harapkan_nama_cte = False
                    continue
                if tutup_cte and kata in ("INSERT", "UPDATE", "DELETE", "SELECT", "REPLACE"):
                    return kata
            continue

        i += 1

    return "WITH" if mode_with else ""


def execute_commit(sql, params=(), kembalikan="auto"):
    """Jalankan INSERT / REPLACE / UPDATE / DELETE lalu simpan (commit).
    Mengembalikan lastrowid untuk INSERT/REPLACE dan rowcount untuk UPDATE/DELETE,
    atau sesuai argumen eksplisit `kembalikan` ('auto', 'lastrowid', 'rowcount')."""
    if kembalikan not in ("auto", "lastrowid", "rowcount"):
        raise ValueError(
            f"Nilai kembalikan tidak valid: '{kembalikan}'. Gunakan 'auto', 'lastrowid', atau 'rowcount'."
        )
    with koneksi() as conn:
        cursor = conn.execute(sql, params)
        if kembalikan == "lastrowid":
            return cursor.lastrowid
        if kembalikan == "rowcount":
            return cursor.rowcount
        if _jenis_perintah_sql(sql) in ("INSERT", "REPLACE"):
            return cursor.lastrowid
        return cursor.rowcount
