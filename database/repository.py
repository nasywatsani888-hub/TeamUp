# database/repository.py — Semua query (native SQL) untuk CRUD TeamUp  [Pertemuan 10]
#
# Perbaikan Orang 1 (Database & Persistence Core):
#   * [Bug #010, #045]: Paginasi SQL dan memory-safe loading pada muat_users() tanpa intermediate fetchall.
#   * [Bug #011, #048]: Keyset pagination bertahap pada amankan_kontak_lama() (hemat RAM O(batch)).
#   * [Bug #012, #049]: Paginasi SQL & streaming kursor pada muat_postingan().
#   * [Bug #013, #050]: Deduplikasi publikasi lomba membandingkan judul & penyelenggara dengan indeks efisien.
#   * [Bug #014, #051]: Paginasi SQL & streaming kursor pada muat_notifikasi().
#   * [Bug #046]: Batch insert & retrieval untuk master keahlian dan relasi user_keahlian (hilangkan 3xN query).
#   * [Bug #047]: Streaming kursor & opsi paginasi pada muat_lomba().
#   * [Bug #052]: Streaming kursor & opsi paginasi pada muat_riwayat().
#   * [Bug #053, #054]: Perbaikan validasi remark string kosong dengan 'if remark is not None:'.
import os
import sqlite3
import unicodedata
from datetime import date, datetime, timedelta

import enkripsi
import hak_akses
from database import db, sandi


class DataTidakValid(Exception):
    """Data melanggar batasan database (UNIQUE, CHECK, FOREIGN KEY, ...) atau kesalahan operasional."""


class AturanBisnis(DataTidakValid):
    """Operasi ditolak oleh aturan bisnis (mis. hanya postingan berstatus Revisi yang boleh diperbarui)."""


class HakAksesDitolak(AturanBisnis):
    """Pelaku tidak berhak melakukan operasi ini (bukan pemilik, bukan admin, atau belum login)."""


FORMAT_WAKTU = "%Y-%m-%d %H:%M:%S"
DEFAULT_LIMIT = 500
MAX_LIMIT = DEFAULT_LIMIT * 4
MAX_RELASI_PER_ITEM = 50
KOLOM_PROFIL = ("nama", "username", "prodi", "universitas", "domisili", "bio", "instagram", "foto")

# SQL statis (tanpa penyambungan string): kolom yang tidak diubah dipertahankan lewat CASE.
_SQL_UBAH_PROFIL = (
    "UPDATE users SET "
    "nama = CASE WHEN :ubah_nama THEN :nama ELSE nama END, "
    "username = CASE WHEN :ubah_username THEN :username ELSE username END, "
    "prodi = CASE WHEN :ubah_prodi THEN :prodi ELSE prodi END, "
    "universitas = CASE WHEN :ubah_universitas THEN :universitas ELSE universitas END, "
    "domisili = CASE WHEN :ubah_domisili THEN :domisili ELSE domisili END, "
    "bio = CASE WHEN :ubah_bio THEN :bio ELSE bio END, "
    "instagram = CASE WHEN :ubah_instagram THEN :instagram ELSE instagram END, "
    "foto = CASE WHEN :ubah_foto THEN :foto ELSE foto END "
    "WHERE id = :id"
)


def _batas_halaman(limit):
    """Kembalikan batas jumlah baris yang aman (tidak pernah tanpa LIMIT)."""
    lim = DEFAULT_LIMIT if limit is None else int(limit)
    if lim <= 0:
        return 0
    return min(lim, MAX_LIMIT)


def _parse_int_ketat(nilai, nama):
    """Konversi nilai ke bilangan bulat secara ketat (tolak boolean dan angka pecahan)."""
    if isinstance(nilai, bool):
        raise DataTidakValid(f"Nilai {nama} tidak valid: {nilai}")
    if isinstance(nilai, int):
        return nilai
    if isinstance(nilai, str):
        teks = nilai.strip()
        if teks:
            try:
                return int(teks)
            except ValueError as exc:
                raise DataTidakValid(f"Nilai {nama} tidak valid: {nilai}") from exc
    raise DataTidakValid(f"Nilai {nama} harus berupa bilangan bulat: {nilai}")


def _wajibkan_offset_nol(offset):
    """OFFSET sengaja TIDAK didukung: nilai selain 0/None ditolak dengan DataTidakValid (bukan diabaikan diam-diam).
    Halaman berikutnya diminta lewat keyset cursor + LIMIT."""
    if offset is None or (isinstance(offset, str) and offset.strip() == ""):
        return 0
    off = _parse_int_ketat(offset, "offset")
    if off != 0:
        raise DataTidakValid(
            "Paginasi OFFSET dinonaktifkan untuk mencegah pemindaian baris mendalam; gunakan keyset cursor."
        )
    return 0


def _validasi_cursor_id(cursor_id):
    """Validasi cursor_id menjadi integer secara ketat (tolak boolean/float) atau lempar DataTidakValid."""
    return _parse_int_ketat(cursor_id, "cursor_id")


def _validasi_cursor_waktu(cursor_waktu, presisi_ms=False):
    """Validasi dan normalisasi cursor timestamp ke waktu lokal kanonik FORMAT_WAKTU."""
    try:
        dt = datetime.fromisoformat(str(cursor_waktu).strip())
        if dt.tzinfo is not None:
            dt = dt.astimezone().replace(tzinfo=None)
        if presisi_ms:
            return dt.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        return dt.strftime(FORMAT_WAKTU)
    except (TypeError, ValueError) as exc:
        raise DataTidakValid(f"Format cursor timestamp tidak valid: {cursor_waktu}") from exc
KOLOM_POSTINGAN = ("judul", "kategori", "deskripsi", "tanggal_lomba", "tenggat_lomba", "link", "kontak", "poster", "dokumen", "syarat")

# SQL statis untuk kirim ulang perbaikan postingan (kolom tak diubah dipertahankan lewat CASE).
_SQL_UBAH_POSTINGAN = (
    "UPDATE postingan SET "
    "judul = CASE WHEN :ubah_judul THEN :judul ELSE judul END, "
    "kategori = CASE WHEN :ubah_kategori THEN :kategori ELSE kategori END, "
    "deskripsi = CASE WHEN :ubah_deskripsi THEN :deskripsi ELSE deskripsi END, "
    "tanggal_lomba = CASE WHEN :ubah_tanggal_lomba THEN :tanggal_lomba ELSE tanggal_lomba END, "
    "tenggat_lomba = CASE WHEN :ubah_tenggat_lomba THEN :tenggat_lomba ELSE tenggat_lomba END, "
    "link = CASE WHEN :ubah_link THEN :link ELSE link END, "
    "kontak = CASE WHEN :ubah_kontak THEN :kontak ELSE kontak END, "
    "poster = CASE WHEN :ubah_poster THEN :poster ELSE poster END, "
    "dokumen = CASE WHEN :ubah_dokumen THEN :dokumen ELSE dokumen END, "
    "syarat = CASE WHEN :ubah_syarat THEN :syarat ELSE syarat END, "
    "status = 'Ditangguhkan', alasan_singkat = '', catatan_admin = '', catatan_pada = NULL, "
    "bagian_diperbaiki = '', dibuat_pada = :sekarang, diperbarui_pada = :sekarang WHERE id = :id"
)


# ------------------------------------------------------------------ waktu
def _sekarang():
    return datetime.now()


def _tulis_waktu(dt):
    return dt.strftime(FORMAT_WAKTU)


def _baca_waktu(teks):
    return datetime.strptime(teks.split(".")[0], FORMAT_WAKTU)


def _hari_lalu(teks, sekarang=None):
    """Selisih HARI KALENDER: diunggah kemarin malam = 1 hari lalu."""
    sekarang = sekarang or _sekarang()
    return max(0, (sekarang.date() - _baca_waktu(teks).date()).days)


def _menit_lalu(teks, sekarang=None):
    sekarang = sekarang or _sekarang()
    return max(0, int((sekarang - _baca_waktu(teks)).total_seconds() // 60))


_BULAN_ID = (
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
)
_EKSTENSI_POSTER_GAMBAR = (".png", ".jpg", ".jpeg", ".webp")


def _iso(tanggal):
    return tanggal.isoformat() if tanggal else None


def _dari_iso(teks):
    return date.fromisoformat(teks) if teks else None


def _simpan_tanggal_post(val):
    """Konversi date, tuple rentang (awal, akhir), atau string tanggal menjadi teks database."""
    if val is None or val == "":
        return None
    if isinstance(val, (tuple, list)) and len(val) == 2:
        awal = _simpan_tanggal_post(val[0])
        akhir = _simpan_tanggal_post(val[1])
        if awal and akhir and awal != akhir:
            return f"{awal}..{akhir}"
        return awal or akhir
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    teks = str(val).strip()
    return teks or None


def _baca_tanggal_post(teks):
    """Baca tanggal tunggal sebagai date ISO, atau biarkan string rentang YYYY-MM-DD..YYYY-MM-DD."""
    if not teks:
        return None
    s = str(teks).strip()
    if ".." not in s:
        try:
            return date.fromisoformat(s)
        except ValueError:
            return s
    return s


def _format_tanggal_display(teks):
    """Ubah ISO tanggal atau rentang 'YYYY-MM-DD..YYYY-MM-DD' ke teks Indonesia untuk tabel lomba."""
    if not teks:
        return ""
    s = str(teks).strip()
    if ".." in s:
        bagian = [b.strip() for b in s.split("..", 1)]
        try:
            d1 = date.fromisoformat(bagian[0])
            d2 = date.fromisoformat(bagian[1])
        except ValueError:
            return s
        if d1 == d2:
            return f"{d1.day} {_BULAN_ID[d1.month - 1]} {d1.year}"
        if d1.year == d2.year and d1.month == d2.month:
            return f"{d1.day} - {d2.day} {_BULAN_ID[d1.month - 1]} {d1.year}"
        if d1.year == d2.year:
            return f"{d1.day} {_BULAN_ID[d1.month - 1]} - {d2.day} {_BULAN_ID[d2.month - 1]} {d1.year}"
        return (
            f"{d1.day} {_BULAN_ID[d1.month - 1]} {d1.year} - "
            f"{d2.day} {_BULAN_ID[d2.month - 1]} {d2.year}"
        )
    try:
        d = date.fromisoformat(s)
        return f"{d.day} {_BULAN_ID[d.month - 1]} {d.year}"
    except ValueError:
        return s


def _chunk_list(lst, size=499):
    """Pecah list menjadi potongan maksimal 'size' elemen untuk mencegah batas variabel bind SQLite."""
    for i in range(0, len(lst), size):
        yield lst[i:i + size]


def _isi_relasi_terbatas(conn, parent_ids, sql_template, col_parent, col_nilai, batas=MAX_RELASI_PER_ITEM):
    """Muat relasi 1-ke-N per induk secara batch (maks 499 induk per query, batas ROW_NUMBER SQL + Python)."""
    hasil = {}
    for chunk in _chunk_list(parent_ids, 499):
        tanda = ",".join("?" for _ in chunk)          # hanya placeholder '?' yang digabung ke klausa IN
        sql = sql_template.format(p_chunk=tanda)       # nosec B608
        for r in conn.execute(sql, (*chunk, batas)):
            daftar = hasil.setdefault(r[col_parent], [])
            if len(daftar) < batas:
                daftar.append(r[col_nilai])
    return hasil


def teks_tim(tim_min, tim_maks):
    """(2, 4) -> '2-4 Anggota'; (3, 3) -> '3 Anggota'; (1, 1) -> 'Individu'."""
    if tim_min == tim_maks == 1:
        return "Individu"
    return f"{tim_min} Anggota" if tim_min == tim_maks else f"{tim_min}-{tim_maks} Anggota"


def _bungkus(fungsi):
    """Ubah error sqlite3 (IntegrityError dan OperationalError) menjadi DataTidakValid agar lapisan UI bersih."""
    def pembungkus(*args, **kwargs):
        try:
            return fungsi(*args, **kwargs)
        except (sqlite3.IntegrityError, sqlite3.OperationalError) as error:
            raise DataTidakValid(str(error)) from error
    pembungkus.__name__ = fungsi.__name__
    pembungkus.__doc__ = fungsi.__doc__
    return pembungkus


# ================================================================== USERS
def muat_users(limit=DEFAULT_LIMIT, offset=0, cursor_id=None):
    """
    Memuat pengguna secara terpaginasi berbasis keyset cursor_id dengan batas relasi per user (MAX_RELASI_PER_ITEM).
    Parameter offset dipertahankan hanya untuk kompatibilitas tanda tangan (harus 0/None).
    """
    lim = _batas_halaman(limit)
    if lim <= 0:
        return []
    _wajibkan_offset_nol(offset)   # offset != 0 DITOLAK di sini; paginasi memakai keyset cursor
    cid = _validasi_cursor_id(cursor_id) if cursor_id is not None else None
    with db.koneksi() as c:
        sql = "SELECT * FROM users"
        params = []
        if cid is not None:
            sql += " WHERE id > ?"
            params.append(cid)
        sql += " ORDER BY id LIMIT ?"
        params.append(lim)

        cur = c.execute(sql, params)
        baris = list(cur)
        if not baris:
            return []

        user_ids = [r["id"] for r in baris]
        keahlian = _isi_relasi_terbatas(
            c,
            user_ids,
            "SELECT user_id, nama FROM ("
            "SELECT uk.user_id, k.nama, "
            "ROW_NUMBER() OVER (PARTITION BY uk.user_id ORDER BY uk.rowid) AS rn "
            "FROM user_keahlian uk JOIN keahlian k ON k.id = uk.keahlian_id "
            "WHERE uk.user_id IN ({p_chunk})"
            ") WHERE rn <= ? ORDER BY user_id, rn",
            "user_id",
            "nama",
            batas=MAX_RELASI_PER_ITEM,
        )
        pengalaman = _isi_relasi_terbatas(
            c,
            user_ids,
            "SELECT user_id, judul FROM ("
            "SELECT user_id, judul, "
            "ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY id) AS rn "
            "FROM pengalaman WHERE user_id IN ({p_chunk})"
            ") WHERE rn <= ? ORDER BY user_id, rn",
            "user_id",
            "judul",
            batas=MAX_RELASI_PER_ITEM,
        )

    return [{
        "id": r["id"], "nama": r["nama"], "email": r["email"], "password": r["password"], "username": r["username"] or "",
        "prodi": r["prodi"], "universitas": r["universitas"], "domisili": r["domisili"], "bio": r["bio"],
        "keahlian": keahlian.get(r["id"], []), "instagram": r["instagram"],
        "pengalaman": pengalaman.get(r["id"], []), "foto": r["foto"],
        "remark": r["remark"] if "remark" in r.keys() else "",
        "created_at": r["created_at"] if "created_at" in r.keys() else "",
    } for r in baris]


def _id_user(c, email):
    baris = c.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
    if baris is None:
        raise DataTidakValid(f"Pengguna dengan email {email} tidak ditemukan")
    return baris["id"]


def _tulis_keahlian(c, user_id, daftar):
    """
    [Bug #046]: Mengoptimasi penulisan keahlian dengan batching (executemany)
    dan single lookup IN (...), menggantikan loop N kali query individu.
    """
    c.execute("DELETE FROM user_keahlian WHERE user_id = ?", (user_id,))
    if not daftar:
        return

    # Bersihkan duplikasi nama keahlian dalam daftar masukan
    unik_daftar = list(dict.fromkeys(filter(None, (d.strip() for d in daftar))))
    if not unik_daftar:
        return

    # 1. Masukkan nama-nama baru sekaligus
    c.executemany("INSERT OR IGNORE INTO keahlian(nama) VALUES (?)", ((nama,) for nama in unik_daftar))

    # 2. Ambil ID semua keahlian terkait secara batch aman
    id_map = {}
    for chunk in _chunk_list(unik_daftar, 500):
        tanda = ",".join("?" for _ in chunk)          # hanya tanda '?'; nama keahlian tetap lewat parameter
        for r in c.execute(f"SELECT id, nama FROM keahlian WHERE nama IN ({tanda})", chunk):  # nosec B608
            id_map[r["nama"]] = r["id"]

    # 3. Hubungkan relasi user_keahlian secara batch (generator expression tanpa materialisasi penuh)
    c.executemany(
        "INSERT OR IGNORE INTO user_keahlian(user_id, keahlian_id) VALUES (?, ?)",
        ((user_id, id_map[nama]) for nama in unik_daftar if nama in id_map),
    )


def _tulis_pengalaman(c, user_id, daftar):
    c.execute("DELETE FROM pengalaman WHERE user_id = ?", (user_id,))
    c.executemany("INSERT INTO pengalaman(user_id, judul) VALUES (?, ?)", ((user_id, judul) for judul in daftar))


@_bungkus
def simpan_user_baru(user):
    """CREATE: pendaftaran. 'password' pada dict harus sudah berupa hash."""
    with db.koneksi() as c:
        cur = c.execute(
            "INSERT INTO users(nama, email, password, username, prodi, universitas, domisili, bio, instagram, foto, remark) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (user["nama"], user["email"], user["password"], user.get("username") or None,
             user.get("prodi", ""), user.get("universitas", ""), user.get("domisili", ""), user.get("bio", ""),
             user.get("instagram", ""), user.get("foto", ""), user.get("remark", "Pendaftaran mandiri via aplikasi")))
        _tulis_keahlian(c, cur.lastrowid, user.get("keahlian", []))
        _tulis_pengalaman(c, cur.lastrowid, user.get("pengalaman", []))
        return cur.lastrowid


@_bungkus
def perbarui_user(email, perubahan):
    """UPDATE profil. Keahlian & pengalaman diganti seluruhnya, dalam SATU transaksi dengan kolom profil."""
    with db.koneksi() as c:
        user_id = _id_user(c, email)
        if any(k in perubahan for k in KOLOM_PROFIL):
            param = {"id": user_id}
            for k in KOLOM_PROFIL:
                ada = k in perubahan
                param["ubah_" + k] = 1 if ada else 0
                param[k] = ((perubahan[k] or None) if k == "username" else perubahan[k]) if ada else None
            c.execute(_SQL_UBAH_PROFIL, param)
        if "keahlian" in perubahan:
            _tulis_keahlian(c, user_id, perubahan["keahlian"])
        if "pengalaman" in perubahan:
            _tulis_pengalaman(c, user_id, perubahan["pengalaman"])


@_bungkus
def perbarui_password(email, password_hash):
    with db.koneksi() as c:
        c.execute("UPDATE users SET password = ? WHERE id = ?", (password_hash, _id_user(c, email)))


@_bungkus
def hapus_user(email):
    """DELETE akun user. Mengembalikan True bila ada baris terhapus, False bila email tidak ditemukan."""
    with db.koneksi() as c:
        cur = c.execute("DELETE FROM users WHERE email = ?", (email,))
        return cur.rowcount > 0


# ================================================================== LOMBA
def muat_lomba(limit=DEFAULT_LIMIT, offset=0, cursor_id=None):
    """
    Memuat lomba secara terpaginasi berbasis keyset cursor_id tanpa pemindaian OFFSET.
    Parameter offset dipertahankan untuk kompatibilitas tanda tangan (harus 0/None).
    """
    lim = _batas_halaman(limit)
    if lim <= 0:
        return []
    _wajibkan_offset_nol(offset)   # offset != 0 DITOLAK di sini; paginasi memakai keyset cursor
    cid = _validasi_cursor_id(cursor_id) if cursor_id is not None else None
    sekarang = _sekarang()
    with db.koneksi() as c:
        sql = "SELECT * FROM lomba"
        params = []
        if cid is not None:
            sql += " WHERE id > ?"
            params.append(cid)
        sql += " ORDER BY id LIMIT ?"
        params.append(lim)

        cur = c.execute(sql, params)
        baris = list(cur)
        if not baris:
            return []

        lomba_ids = [r["id"] for r in baris]
        syarat = _isi_relasi_terbatas(
            c,
            lomba_ids,
            "SELECT lomba_id, isi_syarat FROM ("
            "SELECT lomba_id, isi_syarat, "
            "ROW_NUMBER() OVER (PARTITION BY lomba_id ORDER BY urutan) AS rn "
            "FROM syarat_lomba WHERE lomba_id IN ({p_chunk})"
            ") WHERE rn <= ? ORDER BY lomba_id, rn",
            "lomba_id",
            "isi_syarat",
            batas=MAX_RELASI_PER_ITEM,
        )
        poster = _isi_relasi_terbatas(
            c,
            lomba_ids,
            "SELECT lomba_id, nama_file FROM ("
            "SELECT lomba_id, nama_file, "
            "ROW_NUMBER() OVER (PARTITION BY lomba_id ORDER BY id) AS rn "
            "FROM poster_lomba WHERE lomba_id IN ({p_chunk})"
            ") WHERE rn <= ? ORDER BY lomba_id, rn",
            "lomba_id",
            "nama_file",
            batas=MAX_RELASI_PER_ITEM,
        )
        jenjang = _isi_relasi_terbatas(
            c,
            lomba_ids,
            "SELECT lomba_id, jenjang FROM ("
            "SELECT lomba_id, jenjang, "
            "ROW_NUMBER() OVER (PARTITION BY lomba_id ORDER BY rowid) AS rn "
            "FROM lomba_jenjang WHERE lomba_id IN ({p_chunk})"
            ") WHERE rn <= ? ORDER BY lomba_id, rn",
            "lomba_id",
            "jenjang",
            batas=MAX_RELASI_PER_ITEM,
        )

    return [{
        "id": r["id"], "judul": r["judul"], "penyelenggara": r["penyelenggara"], "kategori": r["kategori"],
        "sisa_hari": max(0, (_dari_iso(r["tenggat_pendaftaran"]) - sekarang.date()).days), "warna": r["warna"],
        "tanggal_pelaksanaan": r["tanggal_pelaksanaan"], "anggota_tim": teks_tim(r["tim_min"], r["tim_maks"]),
        "deskripsi": r["deskripsi"], "syarat": syarat.get(r["id"], []), "link": r["link"],
        "diunggah_hari_lalu": _hari_lalu(r["diunggah_pada"], sekarang), "dilihat": r["dilihat"],
        "jenjang": jenjang.get(r["id"], []), "jenis": r["jenis"], "cakupan": r["cakupan"], "biaya": r["biaya"],
        "poster": poster.get(r["id"], []),
    } for r in baris]


@_bungkus
def tambah_lomba_dilihat(lomba_id, delta=1):
    """Menaikkan counter dilihat pada kompetisi saat detail lomba dibuka."""
    nilai = max(1, int(delta or 1))
    with db.koneksi() as c:
        c.execute("UPDATE lomba SET dilihat = dilihat + ? WHERE id = ?", (nilai, lomba_id))


# ================================================================== POSTINGAN
def _baca_kontak(nilai):
    """Kontak penyelenggara disimpan TERENKRIPSI di database; dibuka di sini."""
    try:
        return enkripsi.dekripsi_teks(nilai)
    except enkripsi.DataRusak:
        return "(kontak tidak dapat dibuka)"


def amankan_kontak_lama(batch_size=100):
    """
    [Bug #011, #048, #012]: Migrasi bertahap (keyset pagination berbasis ID) untuk mengenkripsi kontak lama.
    Memori stabil pada batas O(batch_size) terlepas dari jutaan total baris database.
    """
    batch_size = max(1, int(batch_size or 100))
    total_diperbarui = 0
    last_id = 0
    while True:
        with db.koneksi() as c:
            cursor = c.execute(
                "SELECT id, kontak FROM postingan "
                "WHERE id > ? AND kontak != '' AND kontak NOT LIKE ? "
                "ORDER BY id ASC LIMIT ?",
                (last_id, enkripsi.AWALAN_TEKS + "%", batch_size)
            )
            baris = list(cursor)
            if not baris:
                break

            for r in baris:
                c.execute("UPDATE postingan SET kontak = ? WHERE id = ?", (enkripsi.enkripsi_teks(r["kontak"]), r["id"]))

            total_diperbarui += len(baris)
            last_id = baris[-1]["id"]

    return total_diperbarui


def _dict_postingan(r, sekarang):
    keys = r.keys()
    return {
        "id": r["id"], "judul": r["judul"], "gambar": [r["gambar"]] if r["gambar"] else [],
        "kategori": r["kategori"], "penyelenggara": r["penyelenggara"], "deskripsi": r["deskripsi"],
        "syarat": r["syarat"] if "syarat" in keys else "",
        "lomba_id": r["lomba_id"] if "lomba_id" in keys else None,
        "tanggal_lomba": _baca_tanggal_post(r["tanggal_lomba"]), "tenggat_lomba": _dari_iso(r["tenggat_lomba"]),
        "link": r["link"], "kontak": _baca_kontak(r["kontak"]), "poster": r["poster"], "dokumen": r["dokumen"],
        "status": r["status"], "diunggah_hari_lalu": _hari_lalu(r["dibuat_pada"], sekarang),
        "dilihat": r["dilihat"], "tersimpan": r["tersimpan"], "partner_tertarik": r["partner_tertarik"],
        "alasan_singkat": r["alasan_singkat"], "catatan_admin": r["catatan_admin"],
        "catatan_hari_lalu": _hari_lalu(r["catatan_pada"], sekarang) if r["catatan_pada"] else 0,
        "bagian_diperbaiki": r["bagian_diperbaiki"], "pemilik": r["pemilik"],
        "remark": r["remark"] if "remark" in keys else "",
        "dibuat_pada": r["dibuat_pada"] if "dibuat_pada" in keys else "",
    }


def muat_postingan(email_pemilik=None, status=None, limit=DEFAULT_LIMIT, offset=0, cursor_dibuat_pada=None, cursor_id=None):
    """
    Memuat postingan lomba secara terpaginasi berbasis keyset cursor tanpa pemindaian OFFSET.
    Batas aman selalu diterapkan agar memori tidak membengkak meski limit=None.
    """
    if (cursor_dibuat_pada is None) != (cursor_id is None):
        raise DataTidakValid("cursor_dibuat_pada dan cursor_id harus diberikan bersamaan.")
    pakai_cursor = cursor_dibuat_pada is not None and cursor_id is not None

    sekarang = _sekarang()
    lim = _batas_halaman(limit)
    if lim <= 0:
        return []
    _wajibkan_offset_nol(offset)   # offset != 0 DITOLAK di sini; paginasi memakai keyset cursor
    cid = _validasi_cursor_id(cursor_id) if pakai_cursor else None
    cwaktu = _validasi_cursor_waktu(cursor_dibuat_pada) if pakai_cursor else None

    with db.koneksi() as c:
        sql = "SELECT p.*, u.email AS pemilik FROM postingan p JOIN users u ON u.id = p.user_id"
        kondisi = []
        params = []
        if email_pemilik:
            kondisi.append("u.email = ?")
            params.append(email_pemilik)
        if status:
            kondisi.append("p.status = ?")
            params.append(status)
        if pakai_cursor:
            kondisi.append("(p.dibuat_pada < ? OR (p.dibuat_pada = ? AND p.id < ?))")
            params.extend([cwaktu, cwaktu, cid])
        if kondisi:
            sql += " WHERE " + " AND ".join(kondisi)
        sql += " ORDER BY p.dibuat_pada DESC, p.id DESC LIMIT ?"
        params.append(lim)

        cur = c.execute(sql, params)
        return [_dict_postingan(r, sekarang) for r in cur]


@_bungkus
def tambah_postingan(email_pemilik, data):
    """CREATE: postingan baru, status awal Ditangguhkan. Mengembalikan id baru."""
    gambar_val = data.get("gambar")
    if isinstance(gambar_val, (list, tuple)):
        gambar_utama = gambar_val[0] if gambar_val else ""
    else:
        gambar_utama = gambar_val or ""
    with db.koneksi() as c:
        cur = c.execute(
            "INSERT INTO postingan(user_id, judul, kategori, penyelenggara, deskripsi, syarat, tanggal_lomba, tenggat_lomba, "
            "link, kontak, poster, dokumen, gambar, remark) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (_id_user(c, email_pemilik), data["judul"], data["kategori"], data["penyelenggara"], data.get("deskripsi", ""),
             data.get("syarat", ""), _simpan_tanggal_post(data.get("tanggal_lomba")), _iso(data.get("tenggat_lomba")),
             data.get("link", ""), enkripsi.enkripsi_teks(data.get("kontak", "")),
             data.get("poster", ""), data.get("dokumen", ""), gambar_utama, data.get("remark", "Pengajuan baru pengguna")))
        return cur.lastrowid


@_bungkus
def perbarui_postingan(post_id, data, email_pemilik=None):
    """UPDATE (kirim ulang perbaikan). ATURAN: hanya postingan berstatus Revisi. Status kembali Ditangguhkan."""
    with db.koneksi() as c:
        baris = c.execute("SELECT p.status, u.email AS pemilik FROM postingan p JOIN users u ON u.id = p.user_id "
                          "WHERE p.id = ?", (post_id,)).fetchone()
        if baris is None:
            raise DataTidakValid(f"Postingan {post_id} tidak ditemukan")
        izin, pesan = hak_akses.boleh_ubah_postingan(email_pemilik, baris["pemilik"], baris["status"])
        if not izin:
            raise HakAksesDitolak(pesan)
        sekarang = _tulis_waktu(_sekarang())
        param = {"id": post_id, "sekarang": sekarang}
        for k in KOLOM_POSTINGAN:
            ada = k in data
            param["ubah_" + k] = 1 if ada else 0
            if not ada:
                param[k] = None
            elif k == "tanggal_lomba":
                param[k] = _simpan_tanggal_post(data[k])
            elif k == "tenggat_lomba":
                param[k] = _iso(data[k])
            elif k == "kontak":
                param[k] = enkripsi.enkripsi_teks(data[k])
            else:
                param[k] = data[k]
        c.execute(_SQL_UBAH_POSTINGAN, param)


@_bungkus
def hapus_postingan(post_id, email_pemilik=None):
    """DELETE (batalkan / hapus pengajuan). Pemilik dapat menghapus postingan pada status valid mana pun;
    jika sudah dipublikasikan sebagai lomba, entri katalog lomba ikut dihapus."""
    with db.koneksi() as c:
        baris = c.execute("SELECT p.*, u.email AS pemilik FROM postingan p JOIN users u ON u.id = p.user_id "
                          "WHERE p.id = ?", (post_id,)).fetchone()
        if baris is None:
            return False
        izin, pesan = hak_akses.boleh_hapus_postingan(email_pemilik, baris["pemilik"], baris["status"])
        if not izin:
            raise HakAksesDitolak(pesan)
        if baris["status"] == "Disetujui" or ("lomba_id" in baris.keys() and baris["lomba_id"] is not None):
            _cabut_dari_lomba(c, baris)
        c.execute("DELETE FROM postingan WHERE id = ?", (post_id,))
        return True


_SQL_COUNTER = {
    "dilihat": "UPDATE postingan SET dilihat = MAX(0, dilihat + ?) WHERE id = ?",
    "tersimpan": "UPDATE postingan SET tersimpan = MAX(0, tersimpan + ?) WHERE id = ?",
    "partner_tertarik": "UPDATE postingan SET partner_tertarik = MAX(0, partner_tertarik + ?) WHERE id = ?",
}


@_bungkus
def tambah_postingan_counter(post_id, kolom, delta=1):
    """Menaikkan counter postingan: dilihat, tersimpan, atau partner_tertarik."""
    sql = _SQL_COUNTER.get(kolom)
    if sql is None:
        raise DataTidakValid(f"Kolom counter tidak dikenal: {kolom}")
    with db.koneksi() as c:
        c.execute(sql, (delta, post_id))


def _petakan_jenis_lomba(kategori):
    """Petakan kategori postingan ke daftar nilai CHECK kolom lomba.jenis."""
    import re
    k = (kategori or "").lower()
    if re.search(r"\bhackathon\b", k):
        return "Hackathon"
    if re.search(r"\b(kti|pkm|essay|karya tulis)\b", k):
        return "KTI/PKM"
    if re.search(r"\b(ui/ux|ui|ux|desain|design)\b", k):
        return "Desain/UI-UX"
    return "Lainnya"


def _normalisasi_teks(teks):
    """Normalisasi Unicode NFKC + casefold agar deduplikasi peka huruf non-ASCII."""
    return unicodedata.normalize("NFKC", str(teks or "")).strip().casefold()


def _cabut_dari_lomba(c, baris):
    """Hapus lomba hasil publikasi postingan ini dari katalog publik saat ditarik admin atau dihapus pemilik."""
    lomba_id = baris["lomba_id"] if "lomba_id" in baris.keys() else None
    if lomba_id is not None:
        c.execute("DELETE FROM lomba WHERE id = ?", (lomba_id,))
        return
    penyelenggara = baris["penyelenggara"] or "Penyelenggara Terverifikasi"
    row = c.execute(
        "SELECT id FROM lomba WHERE judul = ? COLLATE NOCASE AND penyelenggara = ? COLLATE NOCASE LIMIT 1",
        (baris["judul"], penyelenggara),
    ).fetchone()
    if row is None:
        row = c.execute(
            "SELECT id FROM lomba WHERE judul_norm = ? AND penyelenggara_norm = ? LIMIT 1",
            (_normalisasi_teks(baris["judul"]), _normalisasi_teks(penyelenggara)),
        ).fetchone()
    if row is not None:
        lain = c.execute(
            "SELECT 1 FROM postingan WHERE id != ? AND status = 'Disetujui' AND lomba_id = ? LIMIT 1",
            (baris["id"], row["id"]),
        ).fetchone()
        if lain is None:
            c.execute("DELETE FROM lomba WHERE id = ?", (row["id"],))


def _publikasikan_ke_lomba(c, baris, sekarang):
    """
    Salin postingan yang disetujui ke katalog tabel 'lomba' jika belum ada,
    lalu tautkan postingan.lomba_id agar bisa dicabut kembali saat ditarik/dihapus.
    """
    keys = baris.keys()
    lomba_terkait = baris["lomba_id"] if "lomba_id" in keys else None
    if lomba_terkait is not None:
        masih_ada = c.execute("SELECT id FROM lomba WHERE id = ?", (lomba_terkait,)).fetchone()
        if masih_ada:
            return

    penyelenggara = baris["penyelenggara"] or "Penyelenggara Terverifikasi"
    judul_norm = _normalisasi_teks(baris["judul"])
    penyelenggara_norm = _normalisasi_teks(penyelenggara)
    sudah_ada = c.execute(
        "SELECT id FROM lomba WHERE judul = ? COLLATE NOCASE AND penyelenggara = ? COLLATE NOCASE LIMIT 1",
        (baris["judul"], penyelenggara),
    ).fetchone()
    if sudah_ada:
        c.execute("UPDATE postingan SET lomba_id = ? WHERE id = ?", (sudah_ada["id"], baris["id"]))
        return
    sudah_ada_norm = c.execute(
        "SELECT id FROM lomba WHERE judul_norm = ? AND penyelenggara_norm = ? LIMIT 1",
        (judul_norm, penyelenggara_norm),
    ).fetchone()
    if sudah_ada_norm:
        c.execute("UPDATE postingan SET lomba_id = ? WHERE id = ?", (sudah_ada_norm["id"], baris["id"]))
        return

    tenggat = baris["tenggat_lomba"] or (_sekarang() + timedelta(days=30)).date().isoformat()
    tanggal_pel = _format_tanggal_display(baris["tanggal_lomba"])
    jenis = _petakan_jenis_lomba(baris["kategori"])
    cur = c.execute(
        "INSERT INTO lomba(judul, penyelenggara, kategori, warna, tanggal_pelaksanaan, "
        "tenggat_pendaftaran, deskripsi, link, diunggah_pada, jenis, judul_norm, penyelenggara_norm) "
        "VALUES (?, ?, ?, '#1B2A5E', ?, ?, ?, ?, ?, ?, ?, ?)",
        (baris["judul"], penyelenggara, baris["kategori"] or "Umum", tanggal_pel,
         tenggat, baris["deskripsi"] or "", baris["link"] or "", sekarang, jenis,
         judul_norm, penyelenggara_norm),
    )
    lomba_id = cur.lastrowid
    c.execute("UPDATE postingan SET lomba_id = ? WHERE id = ?", (lomba_id, baris["id"]))
    c.execute("INSERT OR IGNORE INTO lomba_jenjang(lomba_id, jenjang) VALUES (?, 'Mahasiswa')", (lomba_id,))

    syarat_teks = baris["syarat"] if "syarat" in keys else ""
    baris_syarat = [s.strip() for s in str(syarat_teks or "").splitlines() if s.strip()]
    if baris_syarat:
        c.executemany(
            "INSERT OR IGNORE INTO syarat_lomba(lomba_id, urutan, isi_syarat) VALUES (?, ?, ?)",
            [(lomba_id, idx, isi) for idx, isi in enumerate(baris_syarat, start=1)],
        )

    poster_unggah = str(baris["poster"] or "").strip()
    if poster_unggah and os.path.splitext(poster_unggah)[1].lower() in _EKSTENSI_POSTER_GAMBAR:
        nama_poster = poster_unggah
    else:
        nama_poster = baris["gambar"] or poster_unggah or ""
    if nama_poster:
        c.execute("INSERT INTO poster_lomba(lomba_id, nama_file) VALUES (?, ?)", (lomba_id, nama_poster))


@_bungkus
def putuskan_postingan(post_id, status, alasan_singkat="", catatan_admin="", bagian_diperbaiki="", oleh=None):
    """Sisi ADMIN: ubah status + sinkronkan katalog lomba & buat notifikasi dalam SATU transaksi."""
    izin, pesan = hak_akses.boleh_putuskan_postingan(oleh)
    if not izin:
        raise HakAksesDitolak(pesan)
    if status not in hak_akses.STATUS_VALID:
        raise DataTidakValid(f"Status tidak dikenal: {status}")
    with db.koneksi() as c:
        baris = c.execute("SELECT p.* FROM postingan p WHERE p.id = ?", (post_id,)).fetchone()
        if baris is None:
            raise DataTidakValid(f"Postingan {post_id} tidak ditemukan")
        sekarang = _tulis_waktu(_sekarang())
        c.execute("UPDATE postingan SET status = ?, alasan_singkat = ?, catatan_admin = ?, catatan_pada = ?, "
                  "bagian_diperbaiki = ?, diperbarui_pada = ? WHERE id = ?",
                  (status, alasan_singkat, catatan_admin, sekarang if catatan_admin else None, bagian_diperbaiki, sekarang, post_id))
        if status in ("Disetujui", "Revisi", "Ditarik"):
            # [Bug #012]: Cek status saat ini agar keputusan admin berulang bersifat idempoten & tidak memicu duplikasi notifikasi
            if baris["status"] != status:
                c.execute("INSERT INTO notifikasi(user_id, jenis, judul, dibuat_pada) VALUES (?, ?, ?, ?)",
                          (baris["user_id"], status.lower(), baris["judul"], sekarang))
        if status == "Disetujui":
            _publikasikan_ke_lomba(c, baris, sekarang)
        elif status == "Ditarik":
            _cabut_dari_lomba(c, baris)
            c.execute("UPDATE postingan SET lomba_id = NULL WHERE id = ?", (post_id,))


# ================================================================== NOTIFIKASI
def muat_notifikasi(email_pemilik=None, hanya_belum_dibaca=False, limit=DEFAULT_LIMIT, offset=0, cursor_dibuat_pada=None, cursor_id=None):
    """
    Memuat notifikasi secara terpaginasi berbasis keyset cursor tanpa pemindaian OFFSET.
    """
    if (cursor_dibuat_pada is None) != (cursor_id is None):
        raise DataTidakValid("cursor_dibuat_pada dan cursor_id harus diberikan bersamaan.")
    pakai_cursor = cursor_dibuat_pada is not None and cursor_id is not None

    lim = _batas_halaman(limit)
    if lim <= 0:
        return []
    _wajibkan_offset_nol(offset)   # offset != 0 DITOLAK di sini; paginasi memakai keyset cursor
    cid = _validasi_cursor_id(cursor_id) if pakai_cursor else None
    cwaktu = _validasi_cursor_waktu(cursor_dibuat_pada) if pakai_cursor else None

    sekarang = _sekarang()
    with db.koneksi() as c:
        sql = ("SELECT n.*, u.email AS pemilik, s.nama AS nama_pengirim, s.email AS email_pengirim "
               "FROM notifikasi n JOIN users u ON u.id = n.user_id LEFT JOIN users s ON s.id = n.pengirim_id")
        kondisi = []
        params = []
        if email_pemilik:
            kondisi.append("u.email = ?")
            params.append(email_pemilik)
        if hanya_belum_dibaca:
            kondisi.append("n.dibaca = 0")
        if pakai_cursor:
            kondisi.append("(n.dibuat_pada < ? OR (n.dibuat_pada = ? AND n.id < ?))")
            params.extend([cwaktu, cwaktu, cid])
        if kondisi:
            sql += " WHERE " + " AND ".join(kondisi)
        sql += " ORDER BY n.dibuat_pada DESC, n.id DESC LIMIT ?"
        params.append(lim)

        cur = c.execute(sql, params)

        hasil = []
        for r in cur:
            item = {"id": r["id"], "jenis": r["jenis"]}
            if r["jenis"] == "partner":
                item.update({"nama": r["nama_pengirim"] or "Seseorang", "email": r["email_pengirim"] or "", "lomba": r["judul"]})
            else:
                item["judul"] = r["judul"]
            item.update({"menit_lalu": _menit_lalu(r["dibuat_pada"], sekarang), "dibaca": bool(r["dibaca"]), "pemilik": r["pemilik"]})
            hasil.append(item)
        return hasil


@_bungkus
def buat_notifikasi(email_penerima, jenis, judul, email_pengirim=None):
    with db.koneksi() as c:
        pengirim = _id_user(c, email_pengirim) if email_pengirim else None
        return c.execute("INSERT INTO notifikasi(user_id, pengirim_id, jenis, judul, dibuat_pada) VALUES (?, ?, ?, ?, ?)",
                         (_id_user(c, email_penerima), pengirim, jenis, judul, _tulis_waktu(_sekarang()))).lastrowid


def tandai_dibaca(notif_id, email_pemilik=None):
    with db.koneksi() as c:
        baris = c.execute("SELECT u.email AS pemilik FROM notifikasi n JOIN users u ON u.id = n.user_id "
                          "WHERE n.id = ?", (notif_id,)).fetchone()
        izin, _pesan = hak_akses.boleh_akses_milik(email_pemilik, baris["pemilik"] if baris else "")
        if not izin:
            raise HakAksesDitolak("Notifikasi tidak ditemukan atau bukan milik Anda.")
        c.execute("UPDATE notifikasi SET dibaca = 1 WHERE id = ?", (notif_id,))


@_bungkus
def tandai_semua_notifikasi_dibaca(email_penerima):
    with db.koneksi() as c:
        user_id = _id_user(c, email_penerima)
        c.execute("UPDATE notifikasi SET dibaca = 1 WHERE user_id = ?", (user_id,))


@_bungkus
def hapus_notifikasi(notif_id, email_pemilik=None):
    with db.koneksi() as c:
        baris = c.execute("SELECT u.email AS pemilik FROM notifikasi n JOIN users u ON u.id = n.user_id "
                          "WHERE n.id = ?", (notif_id,)).fetchone()
        izin, _pesan = hak_akses.boleh_akses_milik(email_pemilik, baris["pemilik"] if baris else "")
        if not izin:
            raise HakAksesDitolak("Notifikasi tidak ditemukan atau bukan milik Anda.")
        c.execute("DELETE FROM notifikasi WHERE id = ?", (notif_id,))


# ================================================================== RIWAYAT
def muat_riwayat(email, limit=DEFAULT_LIMIT, offset=0, cursor_dibuka_pada=None, cursor_id=None):
    """
    id lomba yang pernah dibuka user ini secara terpaginasi berbasis keyset cursor + LIMIT.
    """
    if (cursor_dibuka_pada is None) != (cursor_id is None):
        raise DataTidakValid("cursor_dibuka_pada dan cursor_id harus diberikan bersamaan.")
    pakai_cursor = cursor_dibuka_pada is not None and cursor_id is not None

    lim = _batas_halaman(limit)
    if lim <= 0:
        return []
    _wajibkan_offset_nol(offset)   # offset != 0 DITOLAK di sini; paginasi memakai keyset cursor
    cid = _validasi_cursor_id(cursor_id) if pakai_cursor else None
    cwaktu = _validasi_cursor_waktu(cursor_dibuka_pada, presisi_ms=True) if pakai_cursor else None
    with db.koneksi() as c:
        sql = "SELECT r.lomba_id FROM riwayat r JOIN users u ON u.id = r.user_id WHERE u.email = ?"
        params = [email]
        if pakai_cursor:
            sql += " AND (r.dibuka_pada < ? OR (r.dibuka_pada = ? AND r.id < ?))"
            params.extend([cwaktu, cwaktu, cid])
        sql += " ORDER BY r.dibuka_pada DESC, r.id DESC LIMIT ?"
        params.append(lim)

        cur = c.execute(sql, params)
        return [r["lomba_id"] for r in cur]


@_bungkus
def catat_riwayat(email, lomba_id):
    """UPSERT: pertama kali -> INSERT; dibuka lagi -> hanya perbarui waktunya."""
    with db.koneksi() as c:
        c.execute("INSERT INTO riwayat(user_id, lomba_id, dibuka_pada) VALUES (?, ?, ?) "
                  "ON CONFLICT(user_id, lomba_id) DO UPDATE SET dibuka_pada = excluded.dibuka_pada",
                  (_id_user(c, email), lomba_id, _sekarang().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]))


@_bungkus
def hapus_riwayat(email, lomba_id=None):
    """Hapus satu entri riwayat lomba, atau hapus seluruh riwayat jika lomba_id=None."""
    with db.koneksi() as c:
        user_id = _id_user(c, email)
        if lomba_id is not None:
            c.execute("DELETE FROM riwayat WHERE user_id = ? AND lomba_id = ?", (user_id, lomba_id))
        else:
            c.execute("DELETE FROM riwayat WHERE user_id = ?", (user_id,))


# ================================================================== AUDIT TRAIL
def validasi_audit_user(user_id, created_at, remark=None):
    """
    Validasi ganda untuk keperluan audit:
    [Bug #053]: Membedakan remark string kosong "" dengan None menggunakan 'if remark is not None:'.
    """
    with db.koneksi() as c:
        if remark is not None:
            baris = c.execute(
                "SELECT id, nama, email, created_at, remark FROM users WHERE id = ? AND created_at = ? AND remark = ?",
                (user_id, created_at, remark)
            ).fetchone()
        else:
            baris = c.execute(
                "SELECT id, nama, email, created_at, remark FROM users WHERE id = ? AND created_at = ?",
                (user_id, created_at)
            ).fetchone()
        if baris is None:
            return None
        return dict(baris) if hasattr(baris, "keys") else {col[0]: baris[idx] for idx, col in enumerate(c.description)}


def validasi_audit_postingan(post_id, dibuat_pada, remark=None):
    """
    Validasi ganda untuk keperluan audit:
    [Bug #054]: Membedakan remark string kosong "" dengan None menggunakan 'if remark is not None:'.
    """
    with db.koneksi() as c:
        if remark is not None:
            baris = c.execute(
                "SELECT id, judul, status, dibuat_pada, remark FROM postingan WHERE id = ? AND dibuat_pada = ? AND remark = ?",
                (post_id, dibuat_pada, remark)
            ).fetchone()
        else:
            baris = c.execute(
                "SELECT id, judul, status, dibuat_pada, remark FROM postingan WHERE id = ? AND dibuat_pada = ?",
                (post_id, dibuat_pada)
            ).fetchone()
        if baris is None:
            return None
        return dict(baris) if hasattr(baris, "keys") else {col[0]: baris[idx] for idx, col in enumerate(c.description)}
