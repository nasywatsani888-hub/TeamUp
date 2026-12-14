# data_store.py — data SEMENTARA di memori (tanpa database)
# Data hilang saat aplikasi ditutup. Database baru dipakai di pertemuan 9.
import atexit
from datetime import date, datetime, timedelta
import threading
import hak_akses
import keamanan_akun
import penanganan_error
from database import db, repository, sandi

users = [
    {
        "nama": "Administrator TeamUp",
        "email": "admin@teamup.com",
        "password": "AdminTeamUp2026!",
        "username": "admin",
        "prodi": "Sistem Informasi",
        "universitas": "TeamUp HQ",
        "domisili": "Yogyakarta",
        "bio": "Administrator Utama Sistem TeamUp",
        "keahlian": ["Administrator", "System Security"],
        "instagram": "",
        "pengalaman": [],
        "foto": "",
    },
    {
        "nama": "Pengguna Demo",
        "email": "demo@teamup.com",
        "password": "demo1234",
        "username": "demo",
        "prodi": "Informatika",
        "universitas": "Universitas Demo",
        "domisili": "Yogyakarta",
        "bio": "",
        "keahlian": [],
        "instagram": "",
        "pengalaman": [],
        "foto": "",
    },
    # --- Data contoh calon rekan tim (untuk halaman Rekan Tim) ---
    {
        "nama": "Marques Hellim",
        "email": "marques@teamup.com",
        "password": "demo1234",
        "username": "Marque_h12",
        "prodi": "Teknik Kimia",
        "universitas": "UGM",
        "domisili": "Sleman, DI Yogyakarta",
        "bio": "Mahasiswa Teknik Kimia yang suka desain antarmuka dan public speaking. "
               "Pernah jadi finalis 3 lomba UI/UX tingkat nasional.",
        "keahlian": ["UI/UX Designer", "Essay"],
        "instagram": "Marqmi_",
        "pengalaman": ["Finalis Lomba UI/UX Nasional 2025", "Juara Hackathon Kampus 2024"],
        "foto": "marques.png",
    },
    {
        "nama": "Ahmed Ahland",
        "email": "ahmed@teamup.com",
        "password": "demo1234",
        "username": "Ahmed4hl",
        "prodi": "Teknologi Informasi",
        "universitas": "UNY",
        "domisili": "Bantul, DI Yogyakarta",
        "bio": "Mahasiswa Teknologi Informasi yang membangun aplikasi web dan senang "
               "eksplorasi teknologi baru. Pernah tergabung dalam finalis 3 hackathon "
               "tingkat nasional sebagai frontend developer.",
        "keahlian": ["Frontend Development", "Programmer"],
        "instagram": "ahmed4hl",
        "pengalaman": ["Finalis Hackathon Nasional 2025", "Juara Hackathon Kampus 2024"],
        "foto": "ahmed.png",
    },
    {
        "nama": "Nadia Putri",
        "email": "nadia@teamup.com",
        "password": "demo1234",
        "username": "nadiaputri",
        "prodi": "Sistem Informasi",
        "universitas": "UII",
        "domisili": "Sleman, DI Yogyakarta",
        "bio": "Suka mengerjakan sisi backend dan basis data.",
        "keahlian": ["Backend Development", "Programmer"],
        "instagram": "nadiaputri",
        "pengalaman": ["Peserta Gemastik 2025"],
        "foto": "nadia.png",
    },
    {
        "nama": "Bima Prakoso",
        "email": "bima@teamup.com",
        "password": "demo1234",
        "username": "bimaprk",
        "prodi": "Desain Komunikasi Visual",
        "universitas": "ISI Yogyakarta",
        "domisili": "Yogyakarta",
        "bio": "Desainer yang fokus ke riset pengguna dan prototipe.",
        "keahlian": ["UI/UX Design", "Ilustrasi"],
        "instagram": "",
        "pengalaman": [],
        "foto": "bima.png",
    },
]

# Kategori di halaman Rekan Tim -> kata kunci yang dicari pada keahlian user
# (keahlian di biodata berupa teks bebas, jadi dicocokkan dengan kata kunci)
KATEGORI_PARTNER = {
    "UI/UX Desain": ["ui/ux", "ui ux", "desain", "design"],
    "Programmer": ["programmer", "developer", "frontend", "backend", "coding"],
}
URUTAN_DEFAULT = "Cari Rekan"
URUTAN_OPSI = ["Nama A-Z", "Nama Z-A"]

def _hitung_sisa_hari(tenggat_iso):
    """Hitung sisa hari menuju tenggat pendaftaran dari tanggal hari ini."""
    if isinstance(tenggat_iso, datetime):
        tenggat = tenggat_iso.astimezone().date() if tenggat_iso.tzinfo is not None else tenggat_iso.date()
        return max(0, (tenggat - date.today()).days)
    if isinstance(tenggat_iso, date):
        return max(0, (tenggat_iso - date.today()).days)
    if not isinstance(tenggat_iso, str):
        return 0
    teks = tenggat_iso.strip()
    if not teks:
        return 0
    try:
        tenggat = date.fromisoformat(teks)
    except ValueError:
        try:
            dt = datetime.fromisoformat(teks)
        except ValueError:
            return 0
        tenggat = dt.astimezone().date() if dt.tzinfo is not None else dt.date()
    return max(0, (tenggat - date.today()).days)


# Data lomba contoh (nanti diisi dari hasil Unggah Info Lomba yang disetujui admin)
# tenggat_pendaftaran = tanggal batas pendaftaran; sisa_hari dihitung dinamis dari tanggal hari ini.
# diunggah_hari_lalu = untuk urutan "Baru diunggah"; dilihat = untuk urutan "Paling populer".
lomba_list = [
    {"id": 1, "judul": "Code & Create: Robotics", "penyelenggara": "Himanika UNY",
     "kategori": "Robotics", "tenggat_pendaftaran": (date.today() + timedelta(days=10)).isoformat(), "warna": "#12351F",
     "tanggal_pelaksanaan": "14 - 15 November 2026", "anggota_tim": "3-5 Anggota",
     "deskripsi": "Kompetisi robotika tingkat mahasiswa. Peserta merancang dan memprogram robot "
                  "untuk menyelesaikan misi pada arena yang sudah ditentukan panitia.",
     "syarat": ["Peserta merupakan mahasiswa aktif D3/S1.",
                "Satu tim terdiri dari 3-5 orang.",
                "Robot dibuat sendiri oleh tim dan dibawa saat final."],
     "link": "https://example.com/robotics-daftar", "diunggah_hari_lalu": 9, "dilihat": 120},
    {"id": 2, "judul": "Lomba UI/UX Nasional", "penyelenggara": "HMIF ITB",
     "kategori": "UI/UX", "tenggat_pendaftaran": (date.today() + timedelta(days=2)).isoformat(), "warna": "#1B2A5C",
     "tanggal_pelaksanaan": "15 - 16 Oktober 2026", "anggota_tim": "2-4 Anggota",
     "deskripsi": "Kompetisi nasional bidang desain antarmuka untuk pelajar SMA/SMK dan mahasiswa. "
                  "Peserta merancang prototipe aplikasi yang menjawab masalah nyata.",
     "syarat": ["Peserta merupakan siswa/i SMA/SMK sederajat atau mahasiswa.",
                "Peserta wajib melakukan pendaftaran sesuai ketentuan yang telah ditetapkan panitia.",
                "Pendaftaran dilaksanakan secara online.",
                "Peserta wajib membayar biaya pendaftaran sebesar Rp35.000.",
                "Karya dikumpulkan dalam rentang waktu yang ditentukan panitia."],
     "link": "https://example.com/uiux-daftar", "diunggah_hari_lalu": 20, "dilihat": 340},
    {"id": 3, "judul": "Lomba Essay Kesehatan", "penyelenggara": "Poltekkes Denpasar",
     "kategori": "Essay", "tenggat_pendaftaran": (date.today() + timedelta(days=30)).isoformat(), "warna": "#7A3B1D",
     "tanggal_pelaksanaan": "20 Desember 2026", "anggota_tim": "Individu",
     "deskripsi": "Lomba menulis esai ilmiah populer bertema kesehatan masyarakat.",
     "syarat": ["Peserta merupakan mahasiswa aktif.",
                "Esai orisinal dan belum pernah dipublikasikan.",
                "Panjang esai 1.000-1.500 kata."],
     "link": "https://example.com/essay-daftar", "diunggah_hari_lalu": 3, "dilihat": 45},
    {"id": 4, "judul": "Byteon Coding Championship", "penyelenggara": "HMIT ITS",
     "kategori": "Coding", "tenggat_pendaftaran": (date.today() + timedelta(days=2)).isoformat(), "warna": "#0F3B2E",
     "tanggal_pelaksanaan": "27 Januari 2027", "anggota_tim": "2-3 Anggota",
     "deskripsi": "Kompetisi pemrograman kompetitif tingkat nasional. Peserta menyelesaikan soal "
                  "algoritma dan struktur data dalam waktu terbatas.",
     "syarat": ["Peserta merupakan mahasiswa aktif D3/S1.",
                "Satu tim terdiri dari 2-3 orang.",
                "Peserta wajib membawa laptop sendiri."],
     "link": "https://example.com/byteon-daftar", "diunggah_hari_lalu": 14, "dilihat": 88},
    {"id": 5, "judul": "Hackathon Competition 2026", "penyelenggara": "Dev Community",
     "kategori": "Hackathon", "tenggat_pendaftaran": (date.today() + timedelta(days=14)).isoformat(), "warna": "#0E4D64",
     "tanggal_pelaksanaan": "28 - 29 November 2026", "anggota_tim": "2-4 Anggota",
     "deskripsi": "Kompetisi membangun solusi digital untuk masalah kampus dalam waktu 24 jam. "
                  "Terbuka untuk seluruh mahasiswa, tim maksimal 4 orang.",
     "syarat": ["Peserta merupakan mahasiswa aktif D3/S1.",
                "Tim terdiri dari 2-4 orang, boleh lintas program studi.",
                "Peserta wajib membawa laptop sendiri.",
                "Hasil karya dinilai oleh dewan juri pada hari final."],
     "link": "https://example.com/hackathon-daftar", "diunggah_hari_lalu": 1, "dilihat": 210},
]

# Atribut tambahan tiap lomba untuk Filter Lomba (data contoh; nanti diisi dari form Unggah).
# jenjang = daftar (boleh lebih dari satu); lainnya = satu nilai.
_ATRIBUT_FILTER = {
    1: {"jenjang": ["Mahasiswa"], "jenis": "Lainnya", "cakupan": "Lokal/Regional", "biaya": "Gratis"},
    2: {"jenjang": ["SMA/SMK/Sederajat", "Mahasiswa"], "jenis": "Desain/UI-UX", "cakupan": "Nasional", "biaya": "Berbayar"},
    3: {"jenjang": ["Mahasiswa"], "jenis": "KTI/PKM", "cakupan": "Nasional", "biaya": "Gratis"},
    4: {"jenjang": ["Mahasiswa"], "jenis": "Lainnya", "cakupan": "Lokal/Regional", "biaya": "Gratis"},
    5: {"jenjang": ["Mahasiswa"], "jenis": "Hackathon", "cakupan": "Nasional", "biaya": "Berbayar"},
}
for _lomba in lomba_list:
    _lomba.update(_ATRIBUT_FILTER.get(_lomba["id"], {}))
    _lomba["sisa_hari"] = _hitung_sisa_hari(_lomba.get("tenggat_pendaftaran"))

# Gambar poster tiap lomba: taruh file-nya di folder assets/poster/. Yang ditulis di sini adalah
# NAMA FILE TANPA EKSTENSI (boleh png / jpg / jpeg / webp). Satu lomba boleh punya beberapa nama
# alternatif; yang pertama ditemukan di folder itulah yang dipakai.
# Kalau tidak ada satu pun, aplikasi otomatis memakai blok warna + judul sebagai cadangan.
_POSTER = {
    1: ["robotics", "robotik"],                                   # Code & Create: Robotics
    2: ["uiux", "informatic", "informatik"],                      # Lomba UI/UX Nasional
    3: ["essay"],                                                 # Lomba Essay Kesehatan
    4: ["byteon"],                                                # Byteon Coding Championship
    5: ["zephyr", "zackhaton", "zakhaton", "hackathon"],          # Hackathon Competition
}
for _lomba in lomba_list:
    _lomba["poster"] = _POSTER.get(_lomba["id"], [])

# Grup Filter Lomba: (kunci, judul, pilihan, hanya_satu). "Semua" = tanpa batasan.
FILTER_LOMBA_GRUP = [
    ("jenjang", "Jenjang", ["SMA/SMK/Sederajat", "Mahasiswa"], False),
    ("jenis", "Jenis Lomba", ["Hackathon", "KTI/PKM", "Desain/UI-UX", "Lainnya"], False),
    ("cakupan", "Cakupan", ["Lokal/Regional", "Nasional", "Internasional"], False),
    ("biaya", "Biaya Pendaftaran", ["Gratis", "Berbayar", "Semua"], True),
    ("anggota", "Anggota Tim", ["Individu", "2-3 Anggota", "4-6 Anggota", "Lainnya"], False),
]
_RENTANG_ANGGOTA = {"Individu": (1, 1), "2-3 Anggota": (2, 3), "4-6 Anggota": (4, 6)}

URUTAN_LOMBA_DEFAULT = "Deadline terdekat"
URUTAN_LOMBA = ["Deadline terdekat", "Baru diunggah", "Paling populer"]

# Notifikasi contoh (nanti dibuat otomatis: partner tertarik, postingan disetujui/perlu revisi)
# jenis: "partner" | "disetujui" | "revisi"; menit_lalu dipakai untuk pengelompokan & teks waktu
notifikasi_list = [
    {"id": 1, "jenis": "partner", "nama": "Marques Hellim", "email": "marques@teamup.com",
     "lomba": "Lomba UI/UX Nasional", "menit_lalu": 10, "dibaca": False},
    {"id": 2, "jenis": "disetujui", "judul": "Lomba UI/UX Nasional 2026",
     "menit_lalu": 120, "dibaca": False},
    {"id": 3, "jenis": "revisi", "judul": "Business Case Competition",
     "menit_lalu": 2 * 24 * 60, "dibaca": True},
]


# Postingan lomba yang diunggah user (Unggah Postingan -> Postingan Saya).
# status: "Ditangguhkan" (sedang ditinjau admin) | "Disetujui" | "Revisi" | "Ditolak" | "Ditarik"
# alasan_singkat = ringkasan 1 baris di daftar; catatan_admin = penjelasan lengkap dari admin.
# bagian_diperbaiki = field yang ditandai admin (saat ini hanya "link").
STATUS_POSTINGAN = ["Ditangguhkan", "Disetujui", "Revisi", "Ditolak", "Ditarik"]
KATEGORI_POSTINGAN = ["Hackathon", "Desain/UI-UX", "KTI/PKM", "Lomba Bisnis",
                      "Seni & Sastra", "Debat", "Robotics", "Lainnya"]


def _postingan_baru(post_id, data):
    """Bungkus data form menjadi satu postingan lengkap (status awal: Ditangguhkan)."""
    return {
        "id": post_id, "judul": data["judul"], "kategori": data["kategori"],
        "gambar": [],
        "penyelenggara": data["penyelenggara"], "deskripsi": data["deskripsi"],
        "syarat": data.get("syarat", ""),
        "lomba_id": None,
        "tanggal_lomba": data["tanggal_lomba"], "tenggat_lomba": data["tenggat_lomba"],
        "link": data["link"], "kontak": data["kontak"],
        "poster": data["poster"], "dokumen": data["dokumen"],
        "status": "Ditangguhkan", "diunggah_hari_lalu": 0,
        "dilihat": 0, "tersimpan": 0, "partner_tertarik": 0,
        "alasan_singkat": "", "catatan_admin": "", "catatan_hari_lalu": 0,
        "bagian_diperbaiki": "",
    }


postingan_list = [
    {"id": 1, "judul": "Lomba UI/UX Nasional 2026", "gambar": ["informatic"], "kategori": "Desain/UI-UX",
     "penyelenggara": "DPTII FT UNY",
     "deskripsi": "Kompetisi nasional bidang desain antarmuka untuk pelajar SMA/SMK dan mahasiswa. "
                  "Peserta merancang prototipe aplikasi yang menjawab masalah nyata.",
     "tanggal_lomba": date(2026, 10, 12), "tenggat_lomba": date(2026, 10, 20),
     "link": "https://example.com/uiux-daftar", "kontak": "081234567824",
     "poster": "poster_uiux.pdf", "dokumen": "surat_tugas.pdf",
     "status": "Disetujui", "diunggah_hari_lalu": 2,
     "dilihat": 248, "tersimpan": 6, "partner_tertarik": 3,
     "alasan_singkat": "", "catatan_admin": "", "catatan_hari_lalu": 0, "bagian_diperbaiki": ""},
    {"id": 2, "judul": "Hackathon Kampus 2026", "gambar": ["zackhaton"], "kategori": "Hackathon",
     "penyelenggara": "DPTEI FT UNY",
     "deskripsi": "Kompetisi membangun solusi digital untuk masalah kampus dalam waktu 24 jam. "
                  "Terbuka untuk seluruh mahasiswa UNY, tim maksimal 4 orang.",
     "tanggal_lomba": date(2026, 10, 12), "tenggat_lomba": date(2026, 10, 20),
     "link": "https://uii.ac.id/lomba-daftar", "kontak": "081234567824",
     "poster": "poster_hackathon.pdf", "dokumen": "",
     "status": "Ditangguhkan", "diunggah_hari_lalu": 1,
     "dilihat": 0, "tersimpan": 0, "partner_tertarik": 0,
     "alasan_singkat": "", "catatan_admin": "", "catatan_hari_lalu": 0, "bagian_diperbaiki": ""},
    {"id": 3, "judul": "Business Case Competition", "gambar": ["pst bisnisn lomba"], "kategori": "Lomba Bisnis",
     "penyelenggara": "BINUS University",
     "deskripsi": "Kompetisi menganalisis studi kasus bisnis nyata dari industri untuk mahasiswa "
                  "se-Indonesia. Tim menyusun strategi solusi (marketing, keuangan, atau operasional) "
                  "dan mempresentasikannya di hadapan juri praktisi bisnis dan akademisi.",
     "tanggal_lomba": date(2026, 10, 12), "tenggat_lomba": date(2026, 10, 20),
     "link": "https://uui.ac/id/bcc-daftar", "kontak": "086677882424",
     "poster": "poster_bcc.pdf", "dokumen": "surat_resmi.pdf",
     "status": "Revisi", "diunggah_hari_lalu": 4,
     "dilihat": 0, "tersimpan": 0, "partner_tertarik": 0,
     "alasan_singkat": "link pendaftaran tidak valid",
     "catatan_admin": "Link pendaftaran yang dicantumkan tidak dapat diakses (404). Mohon perbaiki "
                      "tautan ini dan pastikan link merupakan tautan pendaftaran resmi.",
     "catatan_hari_lalu": 1, "bagian_diperbaiki": "link"},
    {"id": 4, "judul": "Lomba Essay Ilmiah", "gambar": ["essay"], "kategori": "Seni & Sastra",
     "penyelenggara": "Komunitas Literasi Nusantara",
     "deskripsi": "Lomba menulis essay ilmiah bertema inovasi pendidikan untuk mahasiswa.",
     "tanggal_lomba": date(2026, 11, 2), "tenggat_lomba": date(2026, 10, 25),
     "link": "https://example.com/essay-daftar", "kontak": "081200001111",
     "poster": "poster_essay.pdf", "dokumen": "",
     "status": "Ditolak", "diunggah_hari_lalu": 6,
     "dilihat": 0, "tersimpan": 0, "partner_tertarik": 0,
     "alasan_singkat": "penyelenggara tidak terverifikasi",
     "catatan_admin": "Kontak dan dokumen pendukung penyelenggara tidak dapat diverifikasi. Kami tidak "
                      "menemukan bukti resmi bahwa lomba ini diselenggarakan oleh pihak yang tercantum.",
     "catatan_hari_lalu": 1, "bagian_diperbaiki": ""},
]

history = []             # id lomba yang pernah dibuka (untuk halaman Riwayat)
current_user = None      # user yang sedang login
remembered_email = ""    # untuk checkbox "Ingat saya"
reset_email = ""         # email yang sedang reset password
otp_code = ""            # (tidak dipakai lagi) kode OTP TIDAK disimpan di memori; hanya hash-nya di keamanan_akun

# ---------- Jembatan ke SQLite & Indeks O(1) (Pertemuan 10) ----------
PRELOAD_LIMIT = 100
_store_lock = threading.Lock()
_init_lock = threading.Lock()
_seeded_paths = set()
_users_by_email = {}
_users_by_username = {}
_lomba_by_id = {}
_partner_kategori_cache = {}
_partner_cache_versi = 0
_history_cache_email = None


def _pastikan_db_terseed():
    """Pastikan file database aktif sudah di-seed saat fungsi DB dipanggil (tanpa DB I/O waktu import)."""
    jalur = db.DB_PATH
    if jalur in _seeded_paths:
        return
    with _init_lock:
        if jalur in _seeded_paths:
            return
        from database.seeder import seed_database
        seed_database()
        _seeded_paths.add(jalur)


def _bangun_peta_user(daftar_users, sumber="data_store"):
    """Bangun peta email & username sambil memvalidasi tipe string dan melaporkan duplikat."""
    email_index = {}
    username_index = {}
    for user in daftar_users:
        raw_email = user.get("email")
        if raw_email is not None and raw_email != "":
            if not isinstance(raw_email, str):
                penanganan_error.laporkan(
                    TypeError(f"Email tidak bertipe string di data_store: {type(raw_email).__name__}"),
                    sumber,
                )
            else:
                email_key = raw_email.strip().lower()
                if email_key in email_index:
                    penanganan_error.laporkan(
                        ValueError(f"Duplikat email terdeteksi saat memuat data_store: '{raw_email}'"),
                        sumber,
                    )
                elif email_key:
                    email_index[email_key] = user

        raw_uname = user.get("username")
        if raw_uname is not None and raw_uname != "":
            if not isinstance(raw_uname, str):
                penanganan_error.laporkan(
                    TypeError(f"Username tidak bertipe string di data_store: {type(raw_uname).__name__}"),
                    sumber,
                )
            else:
                uname_key = raw_uname.strip().lower()
                if uname_key in username_index:
                    penanganan_error.laporkan(
                        ValueError(f"Duplikat username terdeteksi saat memuat data_store: '{raw_uname}'"),
                        sumber,
                    )
                elif uname_key:
                    username_index[uname_key] = user
    return email_index, username_index


def _bangun_indeks_user():
    """Membangun indeks hash map O(1) in-memory untuk user dan lomba secara atomik di bawah lock."""
    global _users_by_email, _users_by_username, _lomba_by_id
    with _store_lock:
        snapshot_users = list(users)
        snapshot_lomba = list(lomba_list)
        email_index, username_index = _bangun_peta_user(snapshot_users, "_bangun_indeks_user")
        lomba_index = {item["id"]: item for item in snapshot_lomba if "id" in item}
        _users_by_email = email_index
        _users_by_username = username_index
        _lomba_by_id = lomba_index


def inisialisasi_data_store(limit=PRELOAD_LIMIT):
    """Inisialisasi basis data dan muat koleksi awal secara terbatas ke memori di bawah lock."""
    global users, _users_by_email, _users_by_username, lomba_list, _lomba_by_id, postingan_list, notifikasi_list, _partner_cache_versi
    try:
        from database.seeder import seed_database
        seed_database()
        _seeded_paths.add(db.DB_PATH)
        u = repository.muat_users(limit=limit)
        l = repository.muat_lomba(limit=limit)
        p = repository.muat_postingan(limit=limit)
        n = repository.muat_notifikasi(limit=limit)
        new_email_index, new_username_index = _bangun_peta_user(u, "inisialisasi_data_store")
        new_lomba_index = {item["id"]: item for item in l if "id" in item}
        with _store_lock:
            users = u
            _users_by_email = new_email_index
            _users_by_username = new_username_index
            lomba_list = l
            _lomba_by_id = new_lomba_index
            postingan_list = p
            notifikasi_list = n
            _partner_kategori_cache.clear()
            _partner_cache_versi += 1
        return True
    except Exception as _e:
        penanganan_error.laporkan(_e, "inisialisasi_data_store")
        _bangun_indeks_user()
        return False


def segarkan_dari_db(limit=PRELOAD_LIMIT):
    """Muat ulang katalog lomba, postingan, dan notifikasi dari SQLite di bawah lock."""
    global lomba_list, _lomba_by_id, postingan_list, notifikasi_list
    try:
        l = repository.muat_lomba(limit=limit)
        p = repository.muat_postingan(limit=limit)
        n = repository.muat_notifikasi(limit=limit)
        new_lomba_index = {item["id"]: item for item in l if "id" in item}
        with _store_lock:
            lomba_list = l
            _lomba_by_id = new_lomba_index
            postingan_list = p
            notifikasi_list = n
        return True
    except Exception as _e:
        penanganan_error.laporkan(_e, "segarkan_dari_db")
        return False


# Hanya bangun indeks in-memory saat import modul (tanpa I/O DB sinkron saat startup import)
_bangun_indeks_user()


def find_user(email, password):
    if not email:
        return None
    with _store_lock:
        kandidat = _users_by_email.get(email.strip().lower())
    if kandidat is None:
        keamanan_akun.samakan_waktu(password)       # email tak terdaftar tetap memakan waktu hashing yang sama
        return None
    return kandidat if sandi.cocok(kandidat["password"], password) else None


def get_user(email):
    """Ambil record user ASLI dari daftar users berdasarkan email.
    (Signal(dict) di PySide6 mengirim SALINAN dict, jadi listener harus
    mencari lagi record aslinya supaya perubahan tersimpan di data_store.)"""
    if not email:
        return None
    with _store_lock:
        return _users_by_email.get(email.strip().lower())


def email_exists(email):
    if not email:
        return False
    with _store_lock:
        return email.strip().lower() in _users_by_email


def username_exists(username, except_user=None):
    if not username:
        return False
    target = username.strip().lower()
    with _store_lock:
        u = _users_by_username.get(target)
    if u is not None:
        if except_user is not None:
            u_email = (u.get("email") or "").strip().lower()
            ex_email = (except_user.get("email") or "").strip().lower()
            if u_email and ex_email:
                return u_email != ex_email
        return u is not except_user
    return False


def add_user(nama, email, password):
    _pastikan_db_terseed()
    email_bersih = (email or "").strip().lower()
    pass_hash = sandi.hash_password(password)
    user = {
        "nama": nama,
        "email": email_bersih,
        "password": pass_hash,
        "username": "",
        "prodi": "",
        "universitas": "",
        "domisili": "",
        "bio": "",
        "keahlian": [],
        "instagram": "",
        "pengalaman": [],
        "foto": "",
    }
    user["id"] = repository.simpan_user_baru(user)      # gagal -> error naik ke UI (tidak ada akun hantu di memori)
    with _store_lock:
        users.append(user)
        if email_bersih:
            _users_by_email[email_bersih] = user
    return user


def simpan_profil(user=None):
    """Menyimpan pembaruan profil user ke database SQLite secara persisten."""
    global current_user, users, _partner_cache_versi
    _pastikan_db_terseed()
    user = user or current_user
    if user and user.get("email"):
        email_key = user["email"].strip().lower()
        new_username_calon = (user.get("username") or "").strip().lower()
        if new_username_calon:
            with _store_lock:
                pemilik_lama = _users_by_username.get(new_username_calon)
                if pemilik_lama is not None and (pemilik_lama.get("email") or "").strip().lower() != email_key:
                    raise repository.DataTidakValid(f"Username '{user.get('username')}' sudah digunakan pengguna lain.")

        repository.perbarui_user(user["email"], user)   # gagal -> error naik ke UI (dulu hanya di-print)
        with _store_lock:
            target = _users_by_email.get(email_key)
            if target is None:
                for u in users:
                    if (u.get("email") or "").strip().lower() == email_key:
                        target = u
                        break
            if target is not None:
                old_username = (target.get("username") or "").strip().lower()
                target.update(user)
                new_username = (target.get("username") or "").strip().lower()
                if old_username and old_username != new_username:
                    if _users_by_username.get(old_username) is target:
                        _users_by_username.pop(old_username, None)
                if new_username:
                    _users_by_username[new_username] = target
                if current_user and (current_user.get("email") or "").strip().lower() == email_key:
                    current_user = target
                _users_by_email[email_key] = target
            _partner_kategori_cache.clear()
            _partner_cache_versi += 1


def minta_otp(email):
    """Minta kode OTP reset password. Mengembalikan (kode, pesan):
      * (kode, "")   -> kode dibuat (aman: secrets, berlaku 5 menit, maks. 3 percobaan, lihat keamanan_akun)
      * (None, pesan) -> TIDAK ada kode: terlalu sering meminta, atau email tidak terdaftar.
    'pesan' hanya untuk kanal SIMULASI email (aplikasi ini belum mengirim email sungguhan). Layar aplikasi
    sendiri memberi jawaban yang SAMA untuk email terdaftar maupun tidak (mencegah menebak email yang punya akun)."""
    global reset_email
    if not email_exists(email):
        penanganan_error.catat_keamanan("otp_email_tidak_terdaftar", email=email)
        return None, "Tidak ada email yang dikirim: alamat ini tidak terdaftar. (Pesan simulasi, tidak tampil di layar aplikasi.)"
    kode, pesan = keamanan_akun.buat_otp(email)
    if kode is not None:
        reset_email = email
    return kode, pesan


def verifikasi_otp(kode, email=None):
    """Cocokkan kode OTP untuk email yang sedang reset password. Mengembalikan (ok, pesan)."""
    target_email = email if email is not None else reset_email
    ok, pesan = keamanan_akun.periksa_otp(target_email, kode)
    if not ok:
        penanganan_error.catat_keamanan("otp_salah", email=target_email)
    return ok, pesan


def generate_otp(email):
    """Nama lama, dipertahankan agar kode lama tidak rusak: mengembalikan kode, atau "" kalau tidak dibuat."""
    kode, _pesan = minta_otp(email)
    return kode or ""


def update_password(email, new_password):
    """Ganti password. Hanya boleh setelah OTP untuk email ini terbukti benar (izin berlaku 10 menit, sekali pakai)."""
    if not keamanan_akun.izin_reset_password(email):
        penanganan_error.catat_keamanan("reset_password_tanpa_izin", email=email)
        raise repository.HakAksesDitolak("Sesi reset password sudah berakhir. Silakan ulangi dari awal.")
    pass_hash = sandi.hash_password(new_password)
    repository.perbarui_password(email, pass_hash)      # gagal -> error naik ke UI (dulu hanya di-print)
    for user in users:
        if user["email"].lower() == email.lower():
            user["password"] = pass_hash
    keamanan_akun.selesai_reset(email)                  # izin sekali pakai
    keamanan_akun.catat_berhasil(email)                 # reset berhasil -> kunci login (kalau ada) dibuka
    penanganan_error.catat_keamanan("password_direset", email=email)


def is_biodata_complete(user):
    return (user["username"] != "" and user["prodi"] != ""
            and user["universitas"] != "" and user["domisili"] != "")


_pending_dilihat = {}
_dilihat_cond = threading.Condition()
_worker_dilihat_thread = None
_worker_dilihat_stop = threading.Event()


def _kirim_batch_dilihat(batch, sumber):
    """Kirim batch pembaruan counter dilihat ke SQLite di luar lock worker."""
    for lid, delta in batch:
        try:
            repository.tambah_lomba_dilihat(lid, delta=delta)
        except Exception as e:
            penanganan_error.laporkan(e, sumber)


def _mulai_worker_dilihat_terkunci():
    """Pastikan satu worker counter dilihat berjalan (pemanggil harus memegang _dilihat_cond)."""
    global _worker_dilihat_thread
    if _worker_dilihat_thread is not None and _worker_dilihat_thread.is_alive():
        return
    _worker_dilihat_stop.clear()
    stop_event = _worker_dilihat_stop

    def _loop():
        while True:
            with _dilihat_cond:
                while not _pending_dilihat and not stop_event.is_set():
                    _dilihat_cond.wait(timeout=1.0)
                if not _pending_dilihat and stop_event.is_set():
                    return
                batch = list(_pending_dilihat.items())
                _pending_dilihat.clear()
                _dilihat_cond.notify_all()
            _kirim_batch_dilihat(batch, "tambah_lomba_dilihat")

    _worker_dilihat_thread = threading.Thread(target=_loop, daemon=True)
    _worker_dilihat_thread.start()


def _jalankan_worker_dilihat():
    """Jalankan satu worker daemon tunggal yang dapat di-join saat aplikasi keluar."""
    with _dilihat_cond:
        _mulai_worker_dilihat_terkunci()


def _tulis_lomba_dilihat_async(lomba_id):
    """Gabungkan (coalesce) pembaruan counter dilihat per lomba agar tidak ada increment yang hilang."""
    kirim_langsung = False
    with _dilihat_cond:
        _mulai_worker_dilihat_terkunci()
        if _worker_dilihat_stop.is_set():
            kirim_langsung = True
        else:
            _pending_dilihat[lomba_id] = _pending_dilihat.get(lomba_id, 0) + 1
            _dilihat_cond.notify_all()
    if kirim_langsung:
        _kirim_batch_dilihat([(lomba_id, 1)], "tambah_lomba_dilihat")


def tutup_worker_dilihat(timeout=None):
    """Hentikan worker counter dilihat, tunggu penulisan DB selesai, lalu kuras sisa antrean.
    Default timeout=None menunggu penulisan in-flight selesai; mengembalikan False jika join melebihi timeout."""
    global _worker_dilihat_thread
    with _dilihat_cond:
        _worker_dilihat_stop.set()
        _dilihat_cond.notify_all()
        worker_ref = _worker_dilihat_thread
    if worker_ref is not None and worker_ref.is_alive():
        worker_ref.join(timeout=timeout)
        if worker_ref.is_alive():
            penanganan_error.laporkan(
                TimeoutError("Worker counter dilihat masih menulis ke database saat penutupan."),
                "tutup_worker_dilihat",
            )
            return False
    with _dilihat_cond:
        batch = list(_pending_dilihat.items())
        _pending_dilihat.clear()
        if _worker_dilihat_thread is worker_ref:
            _worker_dilihat_thread = None
    _kirim_batch_dilihat(batch, "tutup_worker_dilihat")
    return True


atexit.register(tutup_worker_dilihat)


def get_lomba(lomba_id):
    with _store_lock:
        lomba = _lomba_by_id.get(lomba_id)
        if lomba is None:
            for item in lomba_list:
                if item.get("id") == lomba_id:
                    lomba = item
                    break
        if lomba is None:
            return None
        lomba["dilihat"] = lomba.get("dilihat", 0) + 1
    _tulis_lomba_dilihat_async(lomba_id)
    return lomba


def get_upcoming(count):
    """Lomba dengan tenggat terdekat."""
    if count <= 0:
        return []
    import heapq
    with _store_lock:
        kandidat = list(lomba_list)
    # [Bug #005]: Gunakan default 999999 agar kompetisi tanpa sisa_hari tidak diurutkan paling awal
    return heapq.nsmallest(count, kandidat, key=lambda lomba: lomba.get("sisa_hari", 999999))


def add_to_history(lomba_id):
    """Dicatat setiap lomba dibuka; yang terbaru di urutan pertama."""
    if current_user and current_user.get("email"):
        _pastikan_db_terseed()
        try:
            repository.catat_riwayat(current_user["email"], lomba_id)
        except Exception as e:
            penanganan_error.laporkan(e, "catat_riwayat")
    if lomba_id in history:
        history.remove(lomba_id)
    history.insert(0, lomba_id)


def _cocok_kategori(user, kategori_dipilih):
    """True kalau salah satu keahlian user cocok dengan salah satu kategori terpilih."""
    user_skills_lower = [k.lower() for k in user.get("keahlian", [])]
    if not user_skills_lower:
        return False
    for kategori in kategori_dipilih:
        kata_kunci_list = KATEGORI_PARTNER.get(kategori, [])
        for kata_kunci in kata_kunci_list:
            kw = kata_kunci.lower()
            if any(kw in skill for skill in user_skills_lower):
                return True
    return False


def get_partners(kategori_dipilih=(), urutan=URUTAN_DEFAULT):
    """Daftar calon rekan tim (bukan user yang sedang login, biodata lengkap, punya keahlian).
    kategori_dipilih kosong = semua kategori. urutan: 'Cari Rekan' (urutan asli), 'Nama A-Z', 'Nama Z-A'."""
    with _store_lock:
        daftar_snap = list(users)
    hasil = []
    for user in daftar_snap:
        if current_user is not None and user["email"] == current_user["email"]:
            continue
        if not is_biodata_complete(user) or len(user["keahlian"]) == 0:
            continue
        if len(kategori_dipilih) > 0 and not _cocok_kategori(user, kategori_dipilih):
            continue
        hasil.append(user)

    if urutan == "Nama A-Z":
        hasil.sort(key=lambda user: user["nama"].lower())
    elif urutan == "Nama Z-A":
        hasil.sort(key=lambda user: user["nama"].lower(), reverse=True)
    return hasil


# Kategori lomba -> kata kunci yang dicari pada keahlian user (Bagian 6.3 alur:
# panel "Profil yang Disarankan" di Halaman Detail Lomba). Beda dengan KATEGORI_PARTNER
# (dipakai di halaman Rekan Tim) karena di sini kategorinya mengikuti kategori LOMBA.
KATEGORI_LOMBA_KEAHLIAN = {
    "Robotics": ["robot", "elektro", "mekanik", "embedded", "hardware", "programmer"],
    "UI/UX": ["ui/ux", "ui ux", "desain", "design", "ilustrasi"],
    "Desain/UI-UX": ["ui/ux", "ui ux", "desain", "design", "ilustrasi"],
    "Essay": ["essay", "menulis", "penulis", "riset"],
    "KTI/PKM": ["essay", "menulis", "penulis", "riset", "kti", "pkm"],
    "Coding": ["programmer", "coding", "developer", "backend", "frontend", "algoritma", "web"],
    "Debat": ["debat", "public speaking", "komunikasi"],
    "Hackathon": ["programmer", "developer", "frontend", "backend", "coding", "fullstack"],
    "Lomba Bisnis": ["bisnis", "marketing", "finance", "pitching", "manajemen"],
}


def cari_partner_sesuai_keahlian(kategori_lomba, count=3):
    """Cocokkan kategori lomba (tunggal atau koma-terpisah) dengan keahlian user lain."""
    if count <= 0:
        return []
    daftar_kategori = [k.strip() for k in str(kategori_lomba or "").split(",") if k.strip()]
    kata_kunci = []
    for kat in daftar_kategori:
        for kw in KATEGORI_LOMBA_KEAHLIAN.get(kat, []):
            kl = kw.lower()
            if kl not in kata_kunci:
                kata_kunci.append(kl)
    if not kata_kunci:
        return []

    with _store_lock:
        kandidat = _partner_kategori_cache.get(kategori_lomba)
        if kandidat is None:
            versi_awal = _partner_cache_versi
            daftar_snap = tuple(users)
        else:
            daftar_snap = None

    if kandidat is None:
        kandidat = []
        for user in daftar_snap:
            if not is_biodata_complete(user) or len(user.get("keahlian", [])) == 0:
                continue
            skills_lower = [k.lower() for k in user["keahlian"]]
            if any(kata in sk for sk in skills_lower for kata in kata_kunci):
                kandidat.append(user)
        with _store_lock:
            if _partner_cache_versi == versi_awal:
                _partner_kategori_cache[kategori_lomba] = tuple(kandidat)

    email_aktif = (current_user.get("email") or "").strip().lower() if current_user else None
    hasil = []
    for user in kandidat:
        if email_aktif is not None and (user.get("email") or "").strip().lower() == email_aktif:
            continue
        hasil.append(user)
        if len(hasil) >= count:
            break
    return hasil


def _rentang_tim(teks):
    """'2-4 Anggota' -> (2, 4); 'Individu' -> (1, 1); '3 Anggota' -> (3, 3)."""
    teks_bersih = str(teks or "")
    if not teks_bersih:
        return (0, 0)
    if teks_bersih.lower().startswith("individu"):
        return (1, 1)
    angka = [int(x) for x in "".join(c if c.isdigit() else " " for c in teks_bersih).split()]
    if not angka:
        return (0, 0)
    return (min(angka), max(angka))


def _cocok_anggota(lomba, pilihan):
    """True kalau rentang anggota lomba beririsan dengan salah satu pilihan."""
    anggota_teks = lomba.get("anggota_tim", "")
    if not anggota_teks:
        return False
    awal, akhir = _rentang_tim(anggota_teks)
    for opsi in pilihan:
        if opsi == "Lainnya":
            if not any(awal <= b and akhir >= a for a, b in _RENTANG_ANGGOTA.values()):
                return True
        else:
            rentang = _RENTANG_ANGGOTA.get(opsi)
            if rentang is None:
                continue
            a, b = rentang
            if awal <= b and akhir >= a:
                return True
    return False


def get_lomba_filter(filter_dipilih, urutan=URUTAN_LOMBA_DEFAULT):
    """Filter Lomba bertingkat: nilai dalam satu grup = ATAU, antar grup = DAN.
    filter_dipilih: {kunci_grup: [pilihan, ...]}; grup kosong / 'Semua' = tanpa batasan."""
    hasil = []
    # Bersihkan filter terlebih dahulu menjadi kumpulan set agar lookup O(1)
    filter_bersih = {}
    for kunci, pilihan in filter_dipilih.items():
        opsi = set(p for p in pilihan if p != "Semua")
        if opsi:
            filter_bersih[kunci] = opsi

    with _store_lock:
        daftar_lomba = list(lomba_list)
    for lomba in daftar_lomba:
        cocok = True
        for kunci, pilihan in filter_bersih.items():
            if kunci == "jenjang":
                cocok = any(p in lomba.get("jenjang", []) for p in pilihan)
            elif kunci == "anggota":
                cocok = _cocok_anggota(lomba, pilihan)
            else:
                cocok = lomba.get(kunci) in pilihan
            if not cocok:
                break
        if cocok:
            hasil.append(lomba)
    if urutan == "Baru diunggah":
        hasil.sort(key=lambda lomba: lomba["diunggah_hari_lalu"])
    elif urutan == "Paling populer":
        hasil.sort(key=lambda lomba: lomba["dilihat"], reverse=True)
    else:
        hasil.sort(key=lambda lomba: lomba["sisa_hari"])
    return hasil


def _email_aktif():
    return current_user["email"] if current_user else ""


def _milik_saya(item):
    """True kalau 'item' (postingan / notifikasi) milik user yang sedang login. Belum login -> tidak ada."""
    return hak_akses.boleh_lihat_data_pribadi(_email_aktif(), item.get("pemilik", ""))


def get_postingan(status=None):
    """Postingan milik user YANG LOGIN. status=None -> semua; selain itu hanya yang statusnya cocok.
    (Dulu mengembalikan postingan SEMUA user, jadi 'Postingan Saya' memperlihatkan data orang lain.)"""
    with _store_lock:
        daftar = list(postingan_list)
    return [post for post in daftar if _milik_saya(post) and (status is None or post["status"] == status)]


def get_postingan_by_id(post_id):
    with _store_lock:
        for post in postingan_list:
            if post["id"] == post_id and _milik_saya(post):
                return post
    return None


def tambah_postingan(data):
    """Postingan baru dari form Unggah Info Lomba -> simpan ke DB via repository, status Ditangguhkan."""
    global postingan_list
    if not current_user:                                  # dulu: diam-diam diunggah atas nama demo@teamup.com
        raise repository.HakAksesDitolak("Anda harus masuk terlebih dahulu untuk mengunggah postingan.")
    _pastikan_db_terseed()
    post_id = repository.tambah_postingan(current_user["email"], data)     # gagal -> error naik ke UI
    baru = repository.muat_postingan(limit=PRELOAD_LIMIT)
    with _store_lock:
        postingan_list = baru
    return get_postingan_by_id(post_id)


def kirim_ulang_postingan(post_id, data):
    """Perbaikan dari status Revisi -> simpan ke DB via repository, status kembali Ditangguhkan."""
    global postingan_list
    _pastikan_db_terseed()
    try:
        repository.perbarui_postingan(post_id, data, _email_aktif())
    except repository.HakAksesDitolak:
        penanganan_error.catat_keamanan("akses_ditolak", aksi="perbarui_postingan", id=post_id, pelaku=_email_aktif())
        raise                                             # dulu: ditelan, lalu data di memori tetap diubah
    baru = repository.muat_postingan(limit=PRELOAD_LIMIT)
    with _store_lock:
        postingan_list = baru
    return get_postingan_by_id(post_id)


def hapus_postingan(post_id):
    """Batalkan/hapus pengajuan dari DB via repository dan sinkronkan ulang katalog lomba serta postingan."""
    _pastikan_db_terseed()
    try:
        repository.hapus_postingan(post_id, _email_aktif())
    except repository.HakAksesDitolak:
        penanganan_error.catat_keamanan("akses_ditolak", aksi="hapus_postingan", id=post_id, pelaku=_email_aktif())
        raise
    segarkan_dari_db()


def hitung_postingan():
    """{'Semua': 4, 'Ditangguhkan': 1, ...} untuk angka di chip filter.
    Dihitung dalam satu kali iterasi O(N) tanpa pembuatan list perantara berulang."""
    with _store_lock:
        daftar = list(postingan_list)
    hasil = {s: 0 for s in STATUS_POSTINGAN}
    total = 0
    for post in daftar:
        if _milik_saya(post):
            total += 1
            st = post.get("status")
            if st in hasil:
                hasil[st] += 1
    hasil["Semua"] = total
    return hasil


def get_notifikasi(hanya_belum_dibaca=False):
    """Notifikasi terbaru di atas. hanya_belum_dibaca=True -> untuk tab 'Belum dibaca'."""
    with _store_lock:
        daftar = list(notifikasi_list)
    hasil = [n for n in daftar if _milik_saya(n) and not (hanya_belum_dibaca and n["dibaca"])]
    # [Bug #023]: In-place sort untuk menghemat alokasi list ganda
    hasil.sort(key=lambda n: n["menit_lalu"])
    return hasil


def get_notifikasi_by_id(notif_id):
    with _store_lock:
        for notif in notifikasi_list:
            if notif["id"] == notif_id and _milik_saya(notif):
                return notif
    return None


def tandai_dibaca(notif_id):
    _pastikan_db_terseed()
    try:
        repository.tandai_dibaca(notif_id, _email_aktif())
    except repository.HakAksesDitolak:
        penanganan_error.catat_keamanan("akses_ditolak", aksi="tandai_dibaca", id=notif_id, pelaku=_email_aktif())
        return False
    except Exception as e:
        penanganan_error.laporkan(e, "tandai_dibaca")     # dicatat ke log; layar tidak berubah
        return False
    # [Bug #006]: Keberhasilan update database adalah sumber kebenaran utama
    with _store_lock:
        for notif in notifikasi_list:
            if notif["id"] == notif_id and _milik_saya(notif):
                notif["dibaca"] = True
                break
    return True


def get_history():
    """Lomba yang pernah dibuka user, yang terbaru di atas (dengan cache sesi)."""
    global history, _history_cache_email
    email_aktif = (current_user.get("email") or "").strip().lower() if current_user else None
    if not email_aktif:
        history = []
        _history_cache_email = None
        return []
    _pastikan_db_terseed()
    if _history_cache_email != email_aktif:
        # Kosongkan riwayat user sebelumnya sebelum memuat ulang agar tidak bocor jika gagal
        history = []
        _history_cache_email = None
        try:
            db_history = repository.muat_riwayat(current_user["email"])
            if db_history is not None:
                history = list(db_history)
                _history_cache_email = email_aktif
        except Exception as e:
            penanganan_error.laporkan(e, "get_history")
            return []
    with _store_lock:
        indeks = _lomba_by_id
        if not indeks and lomba_list:
            indeks = {lomba["id"]: lomba for lomba in lomba_list if "id" in lomba}
        return [indeks[lomba_id] for lomba_id in history if lomba_id in indeks]


def reset_sesi_user():
    """Bersihkan riwayat dan status sesi user in-memory saat logout."""
    global current_user, history, _history_cache_email
    current_user = None
    _history_cache_email = None
    history.clear()