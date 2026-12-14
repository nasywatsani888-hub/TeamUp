# database/seeder.py — Migrasi Data Awal (Mock Data -> SQLite Versi 2)
#
# Perbaikan Orang 1 (Database & Persistence Core):
#   * [Bug #016]: Resolusi user_id dinamis untuk postingan seeder (tidak hardcode user_id = 1),
#                 memastikan integritas relasi foreign key dan kepemilikan akun yang valid.
#   * [Bug #055, #056]: Batch insertion relasi keahlian dan pengalaman user.
#   * [Bug #057, #058, #060]: Batch insertion jenjang, syarat, dan poster lomba.
#   * [Bug #059]: Normalisasi data 'syarat' lomba (mencegah string diiterasi per-karakter).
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


def _cari_user_id(cursor, user_id=None, email=None):
    """Cari id user dari id atau email yang DITENTUKAN eksplisit. None bila tidak ketemu."""
    if user_id:
        baris = cursor.execute("SELECT id FROM users WHERE id = ?;", (user_id,)).fetchone()
        if baris:
            return baris[0]
    if email:
        baris = cursor.execute("SELECT id FROM users WHERE email = ?;", (email,)).fetchone()
        if baris:
            return baris[0]
    return None


def _user_fallback(cursor):
    """Pemilik cadangan HANYA untuk data seed yang tidak menyebut pemilik: akun demo, lalu user pertama.
    Bila tabel users kosong, hentikan dengan pesan jelas (bukan menebak id 1 yang belum tentu ada)."""
    baris = cursor.execute("SELECT id FROM users WHERE email = 'demo@teamup.com';").fetchone()
    if baris is None:
        baris = cursor.execute("SELECT id FROM users ORDER BY id ASC LIMIT 1;").fetchone()
    if baris is None:
        raise RuntimeError("Seeder: tabel users kosong, tidak ada pemilik untuk postingan/notifikasi seed.")
    return baris[0]


def seed_database():
    import data_store
    """Mengisi database secara idempoten per record jika data seed belum ada (kompatibel skema v2-v4)."""
    db.init_db()
    sekarang = datetime.now()

    with db.koneksi() as conn:
        cursor = conn.cursor()

        # =====================================================================
        # 1. SEED USERS & KEAHLIAN & PENGALAMAN (idempoten per email)
        # =====================================================================
        cetak_user = False
        for u in data_store.users:
            email_u = u.get("email", "")
            if email_u and cursor.execute("SELECT 1 FROM users WHERE email = ?;", (email_u,)).fetchone():
                continue
            pass_hash = sandi.hash_password(u.get("password", "demo1234"))
            cursor.execute("""
                INSERT OR IGNORE INTO users (nama, email, password, username, prodi, universitas, domisili, bio, instagram, foto, remark)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                u.get("nama", ""),
                email_u,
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
            if cursor.rowcount == 0:
                continue
            if not cetak_user:
                print("[SEED] Memasukkan data users...")
                cetak_user = True
            user_id = cursor.lastrowid

            # [Bug #055]: Batch insertion keahlian user (terpotong <= 500 parameter & generator links)
            keahlian_list = u.get("keahlian", [])
            if keahlian_list:
                cursor.executemany("INSERT OR IGNORE INTO keahlian (nama) VALUES (?);", ((k,) for k in keahlian_list))
                id_map = {}
                for potong in range(0, len(keahlian_list), 500):
                    bagian = keahlian_list[potong:potong + 500]
                    tanda = ",".join("?" for _ in bagian)
                    cursor.execute(f"SELECT id, nama FROM keahlian WHERE nama IN ({tanda});", bagian)  # nosec B608
                    id_map.update({row["nama"]: row["id"] for row in cursor})
                cursor.executemany(
                    "INSERT OR IGNORE INTO user_keahlian (user_id, keahlian_id) VALUES (?, ?);",
                    ((user_id, id_map[k]) for k in keahlian_list if k in id_map),
                )

            # [Bug #056]: Batch insertion pengalaman user
            pengalaman_list = u.get("pengalaman", [])
            if pengalaman_list:
                cursor.executemany(
                    "INSERT INTO pengalaman (user_id, judul) VALUES (?, ?);",
                    ((user_id, exp_title) for exp_title in pengalaman_list),
                )

        # =====================================================================
        # 2. SEED LOMBA, JENJANG, SYARAT, & POSTER (idempoten per ID / pasangan normalisasi)
        # =====================================================================
        cetak_lomba = False
        for l in data_store.lomba_list:
            judul_str = l.get("judul", "")
            penyelenggara_str = l.get("penyelenggara", "")
            judul_norm = unicodedata.normalize("NFKC", judul_str).strip().casefold()
            penyelenggara_norm = unicodedata.normalize("NFKC", penyelenggara_str).strip().casefold()

            id_eksplisit = l.get("id")
            if id_eksplisit is not None and cursor.execute("SELECT 1 FROM lomba WHERE id = ?;", (id_eksplisit,)).fetchone():
                continue
            if cursor.execute(
                "SELECT 1 FROM lomba WHERE judul_norm = ? AND penyelenggara_norm = ? LIMIT 1;",
                (judul_norm, penyelenggara_norm),
            ).fetchone():
                continue

            tim_min, tim_maks = _rentang_tim(l.get("anggota_tim", ""))
            sisa_hari = l.get("sisa_hari", 0)
            tenggat_iso = l.get("tenggat_pendaftaran") or (sekarang.date() + timedelta(days=sisa_hari)).isoformat()
            diunggah_iso = (sekarang - timedelta(days=l.get("diunggah_hari_lalu", 0))).strftime("%Y-%m-%d %H:%M:%S")

            cursor.execute("""
                INSERT OR IGNORE INTO lomba (
                    id, judul, penyelenggara, kategori, warna,
                    tanggal_pelaksanaan, tenggat_pendaftaran, tim_min, tim_maks,
                    deskripsi, link, diunggah_pada, dilihat, jenis, cakupan, biaya,
                    judul_norm, penyelenggara_norm, remark
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                id_eksplisit,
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
            if cursor.rowcount == 0:
                continue
            if not cetak_lomba:
                print("[SEED] Memasukkan data lomba...")
                cetak_lomba = True

            # Pakai ID yang baru disisipkan (termasuk bila id di dict sumber adalah None)
            lomba_id = id_eksplisit if id_eksplisit is not None else cursor.lastrowid
            if lomba_id is None:
                raise RuntimeError("Seeder: gagal memperoleh ID lomba setelah penyisipan.")

            # [Bug #057]: Normalisasi dan batch insertion jenjang
            jenjang_raw = l.get("jenjang", [])
            if isinstance(jenjang_raw, str):
                jenjang_list = [j.strip() for j in jenjang_raw.split(",") if j.strip()]
            elif isinstance(jenjang_raw, (list, tuple)):
                jenjang_list = list(jenjang_raw)
            else:
                jenjang_list = []

            if jenjang_list:
                cursor.executemany(
                    "INSERT OR IGNORE INTO lomba_jenjang (lomba_id, jenjang) VALUES (?, ?);",
                    ((lomba_id, j) for j in jenjang_list if j in ("SMA/SMK/Sederajat", "Mahasiswa")),
                )

            # [Bug #058, #059]: Normalisasi data syarat (cegah loop karakter bila input berupa string)
            syarat_raw = l.get("syarat", [])
            if isinstance(syarat_raw, str):
                syarat_list = [s.strip() for s in syarat_raw.split("\n") if s.strip()] if "\n" in syarat_raw else ([syarat_raw.strip()] if syarat_raw.strip() else [])
            elif isinstance(syarat_raw, (list, tuple)):
                syarat_list = [str(s).strip() for s in syarat_raw if str(s).strip()]
            else:
                syarat_list = []

            if syarat_list:
                cursor.executemany(
                    "INSERT OR IGNORE INTO syarat_lomba (lomba_id, urutan, isi_syarat) VALUES (?, ?, ?);",
                    ((lomba_id, idx + 1, s) for idx, s in enumerate(syarat_list)),
                )

            # [Bug #060]: Normalisasi dan batch insertion poster alternatif
            poster_raw = l.get("poster", [])
            if isinstance(poster_raw, str):
                poster_list = [poster_raw.strip()] if poster_raw.strip() else []
            elif isinstance(poster_raw, (list, tuple)):
                poster_list = [str(p).strip() for p in poster_raw if str(p).strip()]
            else:
                poster_list = []

            if poster_list:
                cursor.executemany(
                    "INSERT INTO poster_lomba (lomba_id, nama_file) VALUES (?, ?);",
                    ((lomba_id, p_file) for p_file in poster_list),
                )

        # =====================================================================
        # 3. SEED POSTINGAN (idempoten per record, mengisi baris yang hilang)
        # =====================================================================
        # Postingan contoh TIDAK dimasukkan secara bawaan: berkasnya (poster/dokumen) fiktif sehingga tidak bisa dibuka
        # admin, dan antrian verifikasi jadi tercampur dengan data uji sungguhan. Set TEAMUP_SEED_POSTINGAN=1 bila perlu.
        seed_postingan = os.environ.get("TEAMUP_SEED_POSTINGAN") == "1"
        if not seed_postingan:
            # Bersihkan sisa seed lama di database yang sudah terlanjur terisi (hanya baris bertanda remark seeder).
            cursor.execute("DELETE FROM postingan WHERE remark = 'Postingan contoh seeder';")
            if cursor.rowcount:
                print(f"[SEED] Menghapus {cursor.rowcount} postingan contoh lama.")
        cetak_post = False
        for p in (data_store.postingan_list if seed_postingan else []):
            post_id = p.get("id")
            if post_id is not None and cursor.execute("SELECT 1 FROM postingan WHERE id = ?;", (post_id,)).fetchone():
                continue

            # [Bug #016]: Resolusi user_id dinamis agar tidak hardcode user_id = 1
            email_pemilik = p.get("pemilik") or p.get("email")
            owner_id = _cari_user_id(cursor, p.get("user_id"), email_pemilik)
            if owner_id is None:
                if p.get("user_id") or email_pemilik:
                    # Pemilik disebut tapi tidak ada: jangan diam-diam diberikan ke akun lain.
                    print(f"[SEED] Lewati postingan id={post_id}: pemilik yang ditentukan tidak ditemukan.")
                    continue
                owner_id = _user_fallback(cursor)

            if post_id is None and cursor.execute(
                "SELECT 1 FROM postingan WHERE user_id = ? AND judul = ? AND penyelenggara = ? LIMIT 1;",
                (owner_id, p.get("judul", ""), p.get("penyelenggara", "")),
            ).fetchone():
                continue

            dibuat_iso = (sekarang - timedelta(days=p.get("diunggah_hari_lalu", 0))).strftime("%Y-%m-%d %H:%M:%S")
            catatan_iso = (sekarang - timedelta(days=p.get("catatan_hari_lalu", 0))).strftime("%Y-%m-%d %H:%M:%S") if p.get("catatan_admin") else None
            gambar_str = (p.get("gambar") or [""])[0] if isinstance(p.get("gambar"), list) else str(p.get("gambar") or "")

            tgl_lomba = p.get("tanggal_lomba")
            tenggat_lomba = p.get("tenggat_lomba")
            tgl_lomba_iso = tgl_lomba.isoformat() if hasattr(tgl_lomba, "isoformat") else (str(tgl_lomba) if tgl_lomba else None)
            tenggat_lomba_iso = tenggat_lomba.isoformat() if hasattr(tenggat_lomba, "isoformat") else (str(tenggat_lomba) if tenggat_lomba else None)

            if not cetak_post:
                print("[SEED] Memasukkan data postingan...")
                cetak_post = True

            cursor.execute("""
                INSERT OR IGNORE INTO postingan (
                    id, user_id, judul, kategori, penyelenggara, deskripsi,
                    tanggal_lomba, tenggat_lomba, link, kontak, poster, dokumen, gambar,
                    status, dilihat, tersimpan, partner_tertarik,
                    alasan_singkat, catatan_admin, catatan_pada, bagian_diperbaiki,
                    remark, dibuat_pada, diperbarui_pada
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """, (
                post_id,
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
        # 4. SEED NOTIFIKASI (idempoten per record, mengisi baris yang hilang)
        # =====================================================================
        cetak_notif = False
        for n in data_store.notifikasi_list:
            notif_id = n.get("id")
            if notif_id is not None and cursor.execute("SELECT 1 FROM notifikasi WHERE id = ?;", (notif_id,)).fetchone():
                continue

            dibuat_iso = (sekarang - timedelta(minutes=n.get("menit_lalu", 0))).strftime("%Y-%m-%d %H:%M:%S")
            # Cari id pengirim jika jenis partner
            pengirim_id = None
            if n.get("email"):
                row = cursor.execute("SELECT id FROM users WHERE email = ?;", (n["email"],)).fetchone()
                if row:
                    pengirim_id = row[0]

            # Tentukan target user penerima notifikasi secara dinamis
            penerima_id = _cari_user_id(cursor, n.get("user_id"))
            if penerima_id is None:
                if n.get("user_id"):
                    print(f"[SEED] Lewati notifikasi id={notif_id}: penerima yang ditentukan tidak ditemukan.")
                    continue
                penerima_id = _user_fallback(cursor)

            jenis_n = n.get("jenis", "partner")
            judul_n = n.get("judul", n.get("lomba", ""))
            if notif_id is None and cursor.execute(
                "SELECT 1 FROM notifikasi WHERE user_id = ? AND jenis = ? AND judul = ? LIMIT 1;",
                (penerima_id, jenis_n, judul_n),
            ).fetchone():
                continue

            if not cetak_notif:
                print("[SEED] Memasukkan data notifikasi...")
                cetak_notif = True

            cursor.execute("""
                INSERT OR IGNORE INTO notifikasi (id, user_id, pengirim_id, jenis, judul, dibaca, dibuat_pada)
                VALUES (?, ?, ?, ?, ?, ?, ?);
            """, (
                notif_id,
                penerima_id,
                pengirim_id,
                jenis_n,
                judul_n,
                1 if n.get("dibaca") else 0,
                dibuat_iso
            ))

        print("[SEED] Sukses! Database SQLite lokal 'teamup.db' (Versi 2/3) telah siap dan terisi data.")


if __name__ == "__main__":
    seed_database()
