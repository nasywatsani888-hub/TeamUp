# database/seeder.py — Migrasi Data Awal (Mock Data -> SQLite Versi 2)
#
# Perbaikan Orang 1 (Database & Persistence Core):
#   * [Bug #016]: Resolusi user_id dinamis untuk postingan seeder (tidak hardcode user_id = 1),
#                 memastikan integritas relasi foreign key dan kepemilikan akun yang valid.
#   * [Bug #055, #056]: Batch insertion relasi keahlian dan pengalaman user.
#   * [Bug #057, #058, #060]: Batch insertion jenjang, syarat, dan poster lomba.
#   * [Bug #059]: Normalisasi data 'syarat' lomba (mencegah string diiterasi per-karakter).
import json
import sys
import os
import unicodedata
from datetime import date, datetime, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from database import db, sandi


def _rentang_tim(teks):
    """'2-4 Anggota' -> (2, 4); 'Individu' -> (1, 1); '3 Anggota' -> (3, 3)."""
    if not teks or teks.lower().startswith("individu"):
        return (1, 1)
    angka = [int(x) for x in "".join(c if c.isdigit() else " " for c in teks).split()]
    if not angka:
        return (1, 1)
    return (min(angka), max(angka))


def seed_database():
    import data_store
    """Mengisi database dengan data awal jika tabel masih kosong (kompatibel skema v2 & v3)."""
    status_db = db.init_db()
    sekarang = datetime.now()

    with db.koneksi() as conn:
        cursor = conn.cursor()

        # =====================================================================
        # 1. SEED USERS & KEAHLIAN & PENGALAMAN
        # =====================================================================
        cursor.execute("SELECT COUNT(*) FROM users;")
        if cursor.fetchone()[0] == 0:
            print("[SEED] Memasukkan data users...")
            for u in data_store.users:
                pass_hash = sandi.hash_password(u.get("password", "demo1234"))
                cursor.execute("""
                    INSERT INTO users (nama, email, password, username, prodi, universitas, domisili, bio, instagram, foto, remark)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """, (
                    u.get("nama", ""),
                    u.get("email", ""),
                    pass_hash,
                    u.get("username") or None,
                    u.get("prodi", ""),
                    u.get("universitas", ""),
                    u.get("domisili", ""),
                    u.get("bio", ""),
                    u.get("instagram", ""),
                    u.get("foto", ""),
                    u.get("remark", "Akun contoh seeder")
                ))
                user_id = cursor.lastrowid

                # [Bug #055]: Batch insertion keahlian user
                keahlian_list = u.get("keahlian", [])
                if keahlian_list:
                    # Pastikan master keahlian terisi
                    cursor.executemany("INSERT OR IGNORE INTO keahlian (nama) VALUES (?);", [(k,) for k in keahlian_list])
                    cursor.execute("SELECT id, nama FROM keahlian WHERE nama IN (SELECT value FROM json_each(?));",
                                   (json.dumps(list(keahlian_list)),))
                    id_map = {row["nama"]: row["id"] for row in cursor.fetchall()}
                    links = [(user_id, id_map[k]) for k in keahlian_list if k in id_map]
                    if links:
                        cursor.executemany("INSERT OR IGNORE INTO user_keahlian (user_id, keahlian_id) VALUES (?, ?);", links)

                # [Bug #056]: Batch insertion pengalaman user
                pengalaman_list = u.get("pengalaman", [])
                if pengalaman_list:
                    cursor.executemany("""
                        INSERT INTO pengalaman (user_id, judul) VALUES (?, ?);
                    """, [(user_id, exp_title) for exp_title in pengalaman_list])

        # =====================================================================
        # 2. SEED LOMBA, JENJANG, SYARAT, & POSTER
        # =====================================================================
        cursor.execute("SELECT COUNT(*) FROM lomba;")
        if cursor.fetchone()[0] == 0:
            print("[SEED] Memasukkan data lomba...")
            for l in data_store.lomba_list:
                tim_min, tim_maks = _rentang_tim(l.get("anggota_tim", ""))
                sisa_hari = l.get("sisa_hari", 0)
                tenggat_iso = (sekarang.date() + timedelta(days=sisa_hari)).isoformat()
                diunggah_iso = (sekarang - timedelta(days=l.get("diunggah_hari_lalu", 0))).strftime("%Y-%m-%d %H:%M:%S")

                judul_str = l.get("judul", "")
                penyelenggara_str = l.get("penyelenggara", "")
                judul_norm = unicodedata.normalize("NFKC", judul_str).strip().casefold()
                penyelenggara_norm = unicodedata.normalize("NFKC", penyelenggara_str).strip().casefold()

                cursor.execute("""
                    INSERT INTO lomba (
                        id, judul, penyelenggara, kategori, warna,
                        tanggal_pelaksanaan, tenggat_pendaftaran, tim_min, tim_maks,
                        deskripsi, link, diunggah_pada, dilihat, jenis, cakupan, biaya,
                        judul_norm, penyelenggara_norm, remark
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """, (
                    l.get("id"),
                    judul_str,
                    penyelenggara_str,
                    l.get("kategori", ""),
                    l.get("warna", "#1B2A5E"),
                    l.get("tanggal_pelaksanaan", ""),
                    tenggat_iso,
                    tim_min,
                    tim_maks,
                    l.get("deskripsi", ""),
                    l.get("link", ""),
                    diunggah_iso,
                    l.get("dilihat", 0),
                    l.get("jenis", "Lainnya"),
                    l.get("cakupan", "Nasional"),
                    l.get("biaya", "Gratis"),
                    judul_norm,
                    penyelenggara_norm,
                    l.get("remark", "Lomba contoh seeder")
                ))
                lomba_id = l.get("id")

                # [Bug #057]: Normalisasi dan batch insertion jenjang
                jenjang_raw = l.get("jenjang", [])
                if isinstance(jenjang_raw, str):
                    jenjang_list = [j.strip() for j in jenjang_raw.split(",") if j.strip()]
                elif isinstance(jenjang_raw, (list, tuple)):
                    jenjang_list = list(jenjang_raw)
                else:
                    jenjang_list = []

                jenjang_valid = [(lomba_id, j) for j in jenjang_list if j in ('SMA/SMK/Sederajat', 'Mahasiswa')]
                if jenjang_valid:
                    cursor.executemany("INSERT OR IGNORE INTO lomba_jenjang (lomba_id, jenjang) VALUES (?, ?);", jenjang_valid)

                # [Bug #058, #059]: Normalisasi data syarat (cegah loop karakter bila input berupa string)
                syarat_raw = l.get("syarat", [])
                if isinstance(syarat_raw, str):
                    syarat_list = [s.strip() for s in syarat_raw.split("\n") if s.strip()] if "\n" in syarat_raw else ([syarat_raw.strip()] if syarat_raw.strip() else [])
                elif isinstance(syarat_raw, (list, tuple)):
                    syarat_list = [str(s).strip() for s in syarat_raw if str(s).strip()]
                else:
                    syarat_list = []

                if syarat_list:
                    cursor.executemany("""
                        INSERT INTO syarat_lomba (lomba_id, urutan, isi_syarat) VALUES (?, ?, ?);
                    """, [(lomba_id, idx + 1, s) for idx, s in enumerate(syarat_list)])

                # [Bug #060]: Normalisasi dan batch insertion poster alternatif
                poster_raw = l.get("poster", [])
                if isinstance(poster_raw, str):
                    poster_list = [poster_raw.strip()] if poster_raw.strip() else []
                elif isinstance(poster_raw, (list, tuple)):
                    poster_list = [str(p).strip() for p in poster_raw if str(p).strip()]
                else:
                    poster_list = []

                if poster_list:
                    cursor.executemany("""
                        INSERT INTO poster_lomba (lomba_id, nama_file) VALUES (?, ?);
                    """, [(lomba_id, p_file) for p_file in poster_list])

        # =====================================================================
        # 3. SEED POSTINGAN
        # =====================================================================
        cursor.execute("SELECT COUNT(*) FROM postingan;")
        if cursor.fetchone()[0] == 0:
            print("[SEED] Memasukkan data postingan...")
            for p in data_store.postingan_list:
                dibuat_iso = (sekarang - timedelta(days=p.get("diunggah_hari_lalu", 0))).strftime("%Y-%m-%d %H:%M:%S")
                catatan_iso = (sekarang - timedelta(days=p.get("catatan_hari_lalu", 0))).strftime("%Y-%m-%d %H:%M:%S") if p.get("catatan_admin") else None
                gambar_str = (p.get("gambar") or [""])[0] if isinstance(p.get("gambar"), list) else str(p.get("gambar") or "")

                tgl_lomba = p.get("tanggal_lomba")
                tenggat_lomba = p.get("tenggat_lomba")
                tgl_lomba_iso = tgl_lomba.isoformat() if hasattr(tgl_lomba, "isoformat") else (str(tgl_lomba) if tgl_lomba else None)
                tenggat_lomba_iso = tenggat_lomba.isoformat() if hasattr(tenggat_lomba, "isoformat") else (str(tenggat_lomba) if tenggat_lomba else None)

                # [Bug #016]: Resolusi user_id dinamis agar tidak hardcode user_id = 1
                owner_id = None
                if p.get("user_id"):
                    cursor.execute("SELECT id FROM users WHERE id = ?;", (p["user_id"],))
                    row = cursor.fetchone()
                    if row:
                        owner_id = row[0]
                if not owner_id and (p.get("pemilik") or p.get("email")):
                    cursor.execute("SELECT id FROM users WHERE email = ?;", (p.get("pemilik") or p.get("email"),))
                    row = cursor.fetchone()
                    if row:
                        owner_id = row[0]
                if not owner_id:
                    # Fallback ke akun pengguna reguler 'demo@teamup.com' atau akun pertama yang ada
                    cursor.execute("SELECT id FROM users WHERE email = 'demo@teamup.com';")
                    row = cursor.fetchone()
                    if row:
                        owner_id = row[0]
                    else:
                        cursor.execute("SELECT id FROM users ORDER BY id ASC LIMIT 1;")
                        row = cursor.fetchone()
                        owner_id = row[0] if row else 1

                cursor.execute("""
                    INSERT INTO postingan (
                        id, user_id, judul, kategori, penyelenggara, deskripsi,
                        tanggal_lomba, tenggat_lomba, link, kontak, poster, dokumen, gambar,
                        status, dilihat, tersimpan, partner_tertarik,
                        alasan_singkat, catatan_admin, catatan_pada, bagian_diperbaiki,
                        remark, dibuat_pada, diperbarui_pada
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
                """, (
                    p.get("id"),
                    owner_id,
                    p.get("judul", ""),
                    p.get("kategori", ""),
                    p.get("penyelenggara", ""),
                    p.get("deskripsi", ""),
                    tgl_lomba_iso,
                    tenggat_lomba_iso,
                    p.get("link", ""),
                    p.get("kontak", ""),
                    p.get("poster", ""),
                    p.get("dokumen", ""),
                    gambar_str,
                    p.get("status", "Ditangguhkan"),
                    p.get("dilihat", 0),
                    p.get("tersimpan", 0),
                    p.get("partner_tertarik", 0),
                    p.get("alasan_singkat", ""),
                    p.get("catatan_admin", ""),
                    catatan_iso,
                    p.get("bagian_diperbaiki", ""),
                    p.get("remark", "Postingan contoh seeder"),
                    dibuat_iso,
                    dibuat_iso
                ))

        # =====================================================================
        # 4. SEED NOTIFIKASI
        # =====================================================================
        cursor.execute("SELECT COUNT(*) FROM notifikasi;")
        if cursor.fetchone()[0] == 0:
            print("[SEED] Memasukkan data notifikasi...")
            for n in data_store.notifikasi_list:
                dibuat_iso = (sekarang - timedelta(minutes=n.get("menit_lalu", 0))).strftime("%Y-%m-%d %H:%M:%S")
                # Cari id pengirim jika jenis partner
                pengirim_id = None
                if n.get("email"):
                    cursor.execute("SELECT id FROM users WHERE email = ?;", (n["email"],))
                    row = cursor.fetchone()
                    if row:
                        pengirim_id = row[0]

                # Tentukan target user penerima notifikasi secara dinamis
                penerima_id = None
                if n.get("user_id"):
                    cursor.execute("SELECT id FROM users WHERE id = ?;", (n["user_id"],))
                    row = cursor.fetchone()
                    if row:
                        penerima_id = row[0]
                if not penerima_id:
                    cursor.execute("SELECT id FROM users WHERE email = 'demo@teamup.com';")
                    row = cursor.fetchone()
                    if row:
                        penerima_id = row[0]
                    else:
                        cursor.execute("SELECT id FROM users ORDER BY id ASC LIMIT 1;")
                        row = cursor.fetchone()
                        penerima_id = row[0] if row else 1

                cursor.execute("""
                    INSERT INTO notifikasi (id, user_id, pengirim_id, jenis, judul, dibaca, dibuat_pada)
                    VALUES (?, ?, ?, ?, ?, ?, ?);
                """, (
                    n.get("id"),
                    penerima_id,
                    pengirim_id,
                    n.get("jenis", "partner"),
                    n.get("judul", n.get("lomba", "")),
                    1 if n.get("dibaca") else 0,
                    dibuat_iso
                ))

        print("[SEED] Sukses! Database SQLite lokal 'teamup.db' (Versi 2/3) telah siap dan terisi data.")


if __name__ == "__main__":
    seed_database()
