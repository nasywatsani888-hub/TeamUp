# tes_unit_halaman.py — UNIT TEST halaman UI dengan kerangka `unittest` bawaan Python (Pertemuan 13)
#
# Mengapa file ini ada: laporan cakupan (ukur_cakupan.py) menunjukkan bagian yang paling lemah dijaga tes adalah alur UI:
#   views/upload_dialog.py 42,9%   views/biodata_page.py 49,5%   views/edit_profile_page.py 68,0%   main.py 70,2%
#
# Unit test berbeda dengan skrip uji gaya lama di proyek ini:
#   * Satu TEST = satu perilaku kecil yang diberi nama (test_tarik_file_masuk_menandai_hover), bukan urutan panjang.
#   * Setiap test MANDIRI: setUp() membuat keadaan segar (akun baru, form bersih), sehingga urutan test tidak berpengaruh
#     dan satu kegagalan menunjuk tepat ke satu perilaku.
#   * Bagian luar DITIRUKAN (mock): dialog pilih file, kotak input, dan dialog UI lain yang akan memblokir tes dipalsukan
#     dengan unittest.mock, jadi yang diuji hanya logika halaman itu sendiri.
#   * Pola Arrange-Act-Assert: siapkan data, jalankan satu aksi, periksa hasilnya.
#   * subTest() dipakai untuk satu perilaku dengan banyak contoh masukan (laporan menunjuk contoh mana yang gagal).
#
# TERISOLASI: database, folder data, dan kunci sementara; tidak menyentuh data asli. Tanpa jendela (offscreen).
# Cara menjalankan:   python3 tes_unit_halaman.py            (semua)
#                     python3 tes_unit_halaman.py -v         (nama tiap test)
#                     python3 tes_unit_halaman.py TestUploadDialog.test_file_valid_mengaktifkan_tombol
import os
import secrets
import shutil
import sys
import tempfile
import unittest
from unittest import mock

POSTER_PDF = os.path.join(tempfile.gettempdir(), "poster.pdf")   # path contoh (file tidak dibuat)

TEMP = tempfile.mkdtemp(prefix="teamup_unit_")
os.environ["TEAMUP_DATA"] = os.path.join(TEMP, "data")
os.environ["TEAMUP_DB"] = os.path.join(TEMP, "teamup.db")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["HMAC_SECRET_KEY"] = secrets.token_hex(32)          # tidak bergantung pada .env milik developer
os.environ.pop("TEAMUP_ADMIN", None)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDropEvent, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QInputDialog, QMessageBox, QPushButton

import config
import data_store
import file_storage
import keamanan_akun
import main as modul_utama
import settings_store
import styles
from database import repository
from views.upload_dialog import DropZone, UploadDialog
from views.edit_profile_page import SkillChip

APP = None
JENDELA = None
PATCH_PESAN = {}
_urut = [0]


def setUpModule():
    """Dibuat SEKALI untuk seluruh berkas (membuat MainWindow itu mahal). Dialog modal dipalsukan agar tes tak macet."""
    global APP, JENDELA
    APP = QApplication.instance() or QApplication([])
    APP.setStyleSheet(styles.APP_STYLE)
    for nama in ("information", "warning", "question", "critical"):
        patcher = mock.patch.object(QMessageBox, nama, return_value=QMessageBox.StandardButton.Yes)
        PATCH_PESAN[nama] = patcher.start()
    JENDELA = modul_utama.MainWindow()
    JENDELA.show_page(JENDELA.login_page)


def tearDownModule():
    JENDELA.close()
    JENDELA.deleteLater()
    APP.processEvents()
    mock.patch.stopall()
    shutil.rmtree(TEMP, ignore_errors=True)


# ============================================================== Alat bantu
class Rekam:
    """Merekam argumen setiap kali sebuah Signal dipancarkan."""
    def __init__(self, sinyal):
        self.hasil = []
        sinyal.connect(lambda *a: self.hasil.append(a))

    def __len__(self):
        return len(self.hasil)


def tulis(path, isi=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(isi)
    return path


def berkas_besar(path, ukuran_byte):
    """Berkas 'berongga' (sparse) berukuran tertentu tanpa benar-benar memakai disk."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.truncate(ukuran_byte)
    return path


def buat_png(path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    gambar = QImage(8, 8, QImage.Format.Format_RGB32)
    gambar.fill(0x2255AA)
    assert gambar.save(path, "PNG")
    return path


def buat_user():
    """Akun baru yang belum melengkapi biodata (seperti user yang baru mendaftar)."""
    _urut[0] += 1
    return data_store.add_user("Penguji Unit", f"penguji{_urut[0]}@kampus.ac.id", "Sandi-Kuat-Panjang-2026!")


def pesan(halaman):
    return halaman.message_label.text()


class DasarTes(unittest.TestCase):
    """Keadaan segar untuk setiap test: akun baru yang login, pembatas/OTP kosong, kotak pesan tercatat ulang."""
    def setUp(self):
        keamanan_akun.atur_ulang()
        self.user = buat_user()
        data_store.current_user = self.user
        for mock_pesan in PATCH_PESAN.values():
            mock_pesan.reset_mock()
        self.tmp = tempfile.mkdtemp(dir=TEMP)

    def tearDown(self):
        data_store.current_user = None
        APP.processEvents()


# ============================================================== DropZone
class TestDropZone(DasarTes):
    def setUp(self):
        super().setUp()
        self.zone = DropZone()
        self.mime = QMimeData()                      # harus dipegang agar tidak dibuang sebelum event selesai
        self.hover = lambda: self.zone.property("hover")

    def kirim_drag_masuk(self):
        peristiwa = QDragEnterEvent(QPoint(5, 5), Qt.DropAction.CopyAction, self.mime,
                                    Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        APP.sendEvent(self.zone, peristiwa)
        return peristiwa

    def test_tarik_file_masuk_menandai_hover(self):
        self.mime.setUrls([QUrl.fromLocalFile(POSTER_PDF)])
        peristiwa = self.kirim_drag_masuk()
        self.assertTrue(peristiwa.isAccepted())
        self.assertTrue(self.hover())

    def test_tarik_masuk_tanpa_file_diabaikan(self):
        self.mime.setText("hanya teks, bukan file")
        self.kirim_drag_masuk()
        self.assertFalse(self.hover())

    def test_tarik_keluar_menghapus_hover(self):
        self.mime.setUrls([QUrl.fromLocalFile(POSTER_PDF)])
        self.kirim_drag_masuk()
        APP.sendEvent(self.zone, QDragLeaveEvent())
        self.assertFalse(self.hover())

    def test_jatuhkan_file_memancarkan_file_chosen(self):
        rekam = Rekam(self.zone.file_chosen)
        self.mime.setUrls([QUrl.fromLocalFile(POSTER_PDF)])
        peristiwa = QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, self.mime,
                               Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        self.zone.dropEvent(peristiwa)                # Qt hanya mengirim Drop lewat sendEvent saat ada drag sungguhan
        self.assertEqual(rekam.hasil, [(POSTER_PDF,)])
        self.assertFalse(self.hover())

    def test_jatuhkan_tanpa_url_tidak_memancarkan_apa_apa(self):
        rekam = Rekam(self.zone.file_chosen)
        self.mime.setText("teks")
        self.zone.dropEvent(QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, self.mime,
                                       Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        self.assertEqual(len(rekam), 0)

    def test_klik_memancarkan_clicked(self):
        rekam = Rekam(self.zone.clicked)
        self.zone.mousePressEvent(None)
        self.assertEqual(len(rekam), 1)


# ============================================================== UploadDialog
class TestUploadDialog(DasarTes):
    def setUp(self):
        super().setUp()
        self.dialog = UploadDialog(title="Uji Upload", max_mb=1)

    def tearDown(self):
        self.dialog.deleteLater()
        super().tearDown()

    def test_awalnya_tombol_upload_nonaktif_dan_belum_ada_file(self):
        self.assertFalse(self.dialog.upload_button.isEnabled())
        self.assertEqual(self.dialog.selected_path, "")

    def test_file_valid_mengaktifkan_tombol(self):
        path = tulis(os.path.join(self.tmp, "poster.pdf"))
        self.dialog.handle_file_chosen(path)
        self.assertEqual(self.dialog.selected_path, path)
        self.assertTrue(self.dialog.upload_button.isEnabled())
        self.assertIn("siap diunggah", pesan(self.dialog))
        self.assertEqual(self.dialog.drop_zone.text_label.text(), "poster.pdf")

    def test_ekstensi_huruf_besar_tetap_diterima(self):
        self.dialog.handle_file_chosen(tulis(os.path.join(self.tmp, "FOTO.PNG")))
        self.assertTrue(self.dialog.upload_button.isEnabled())

    def test_format_tidak_didukung_ditolak(self):
        for nama in ("virus.exe", "catatan.txt", "arsip.zip", "tanpa_ekstensi"):
            with self.subTest(nama=nama):
                self.dialog.handle_file_chosen(tulis(os.path.join(self.tmp, nama)))
                self.assertIn("Format file tidak didukung", pesan(self.dialog))
                self.assertFalse(self.dialog.upload_button.isEnabled())
                self.assertEqual(self.dialog.selected_path, "")

    def test_file_tidak_ada_ditolak(self):
        self.dialog.handle_file_chosen(os.path.join(self.tmp, "hilang.pdf"))
        self.assertIn("Format file tidak didukung", pesan(self.dialog))
        self.assertFalse(self.dialog.upload_button.isEnabled())

    def test_file_melebihi_batas_ukuran_ditolak(self):
        self.dialog.handle_file_chosen(berkas_besar(os.path.join(self.tmp, "besar.pdf"), 1024 * 1024 + 1))
        self.assertIn("Ukuran file maksimal 1 MB", pesan(self.dialog))
        self.assertFalse(self.dialog.upload_button.isEnabled())

    def test_file_tepat_di_batas_ukuran_diterima(self):
        self.dialog.handle_file_chosen(berkas_besar(os.path.join(self.tmp, "pas.pdf"), 1024 * 1024))
        self.assertTrue(self.dialog.upload_button.isEnabled())

    def test_pilihan_baru_yang_salah_membatalkan_pilihan_sebelumnya(self):
        self.dialog.handle_file_chosen(tulis(os.path.join(self.tmp, "bagus.pdf")))
        self.dialog.handle_file_chosen(tulis(os.path.join(self.tmp, "jelek.exe")))
        self.assertEqual(self.dialog.selected_path, "")
        self.assertFalse(self.dialog.upload_button.isEnabled())

    def test_dialog_pilih_file_dibatalkan_tidak_mengubah_apa_apa(self):
        with mock.patch.object(QFileDialog, "getOpenFileName", return_value=("", "")):
            self.dialog.handle_browse()
        self.assertEqual(self.dialog.selected_path, "")
        self.assertFalse(self.dialog.upload_button.isEnabled())

    def test_dialog_pilih_file_memakai_path_yang_dipilih(self):
        path = tulis(os.path.join(self.tmp, "dipilih.jpg"))
        with mock.patch.object(QFileDialog, "getOpenFileName", return_value=(path, "")) as palsu:
            self.dialog.handle_browse()
        self.assertEqual(self.dialog.selected_path, path)
        self.assertIn("*.pdf", palsu.call_args[0][3])            # filter dialog memuat ekstensi yang diizinkan

    def test_klik_kotak_tarik_membuka_dialog_pilih_file(self):
        with mock.patch.object(UploadDialog, "handle_browse") as palsu:
            self.dialog.drop_zone.clicked.emit()
        palsu.assert_called_once()

    def test_klik_upload_setelah_file_valid_menerima_dialog(self):
        self.dialog.handle_file_chosen(tulis(os.path.join(self.tmp, "ok.pdf")))
        self.dialog.upload_button.click()
        self.assertEqual(self.dialog.result(), QDialog.DialogCode.Accepted)

    def test_file_dijatuhkan_ke_kotak_diproses_seperti_dipilih(self):
        path = tulis(os.path.join(self.tmp, "tarik.png"))
        self.dialog.drop_zone.file_chosen.emit(path)
        self.assertEqual(self.dialog.selected_path, path)


# ============================================================== BiodataPage
class TestBiodataPage(DasarTes):
    def setUp(self):
        super().setUp()
        self.halaman = JENDELA.biodata_page
        self.halaman.on_show()
        self.disimpan = Rekam(self.halaman.biodata_saved)

    def isi(self, nama="Budi Santoso", username="budi_s", prodi="Informatika", univ="Universitas Demo",
            domisili="Yogyakarta", bio=""):
        self.halaman.name_input.setText(nama)
        self.halaman.username_input.setText(username)
        self.halaman.prodi_input.setText(prodi)
        self.halaman.univ_input.setText(univ)
        self.halaman.domisili_input.setText(domisili)
        self.halaman.bio_input.setPlainText(bio)

    def test_on_show_mengisi_nama_dari_akun_dan_mengosongkan_sisanya(self):
        self.halaman.username_input.setText("sisa")
        self.halaman.on_show()
        self.assertEqual(self.halaman.name_input.text(), "Penguji Unit")
        self.assertEqual(self.halaman.username_input.text(), "")
        self.assertEqual(pesan(self.halaman), "")

    def test_isian_kosong_ditolak(self):
        for kolom in ("nama", "username", "prodi", "univ", "domisili"):
            with self.subTest(kosong=kolom):
                self.isi(**{kolom: ""})
                self.halaman.handle_save()
                self.assertIn("lengkapi semua data", pesan(self.halaman))
        self.assertEqual(len(self.disimpan), 0)

    def test_isian_tidak_valid_ditolak_dengan_pesan_yang_sesuai(self):
        kasus = (("nama berisi angka", dict(nama="Budi123"), "Nama hanya boleh"),
                 ("username berspasi", dict(username="bu di"), "Username hanya boleh"),
                 ("username dicadangkan", dict(username="admin"), "dicadangkan"),
                 ("prodi satu huruf", dict(prodi="I"), "minimal"),
                 ("bio berisi tag HTML", dict(bio="<script>alert(1)</script>"), "tanda < atau >"),
                 ("domisili terlalu panjang", dict(domisili="x" * 200), "maksimal"))
        for nama, argumen, harapan in kasus:
            with self.subTest(nama):
                self.isi(**argumen)
                self.halaman.handle_save()
                self.assertIn(harapan, pesan(self.halaman))
        self.assertEqual(len(self.disimpan), 0)

    def test_username_yang_sudah_dipakai_user_lain_ditolak(self):
        pakai = next(u["username"] for u in data_store.users if u["username"] and u["email"] != self.user["email"])
        self.isi(username=pakai)
        self.halaman.handle_save()
        self.assertIn("Username sudah dipakai", pesan(self.halaman))
        self.assertEqual(len(self.disimpan), 0)

    def test_simpan_berhasil_memancarkan_sinyal_dan_menyimpan_ke_database(self):
        self.isi(username="@budi_baru", bio="  Suka   desain  \n\n\n\n dan kode  ")
        self.halaman.skills = ["UI/UX Design"]
        self.halaman.handle_save()
        self.assertEqual(len(self.disimpan), 1)
        tersimpan = next(u for u in repository.muat_users() if u["email"] == self.user["email"])
        self.assertEqual(tersimpan["username"], "budi_baru")                  # '@' di depan dibuang
        self.assertEqual(tersimpan["nama"], "Budi Santoso")
        self.assertEqual(tersimpan["keahlian"], ["UI/UX Design"])
        self.assertEqual(tersimpan["bio"], "Suka desain\n\ndan kode")          # spasi dipadatkan, baris kosong dibatasi
        self.assertTrue(data_store.is_biodata_complete(data_store.current_user))

    def test_tambah_keahlian_menambah_chip(self):
        with mock.patch.object(QInputDialog, "getText", return_value=("Python", True)):
            self.halaman.handle_add_skill()
        self.assertEqual(self.halaman.skills, ["Python"])
        self.assertEqual(self.halaman.chips_layout.count(), 1)

    def test_keahlian_kosong_ganda_atau_dibatalkan_diabaikan(self):
        self.halaman.skills = ["Python"]
        self.halaman.refresh_skills()
        for nama, hasil in (("kosong", ("   ", True)), ("ganda", ("Python", True)), ("dibatalkan", ("Java", False))):
            with self.subTest(nama):
                with mock.patch.object(QInputDialog, "getText", return_value=hasil):
                    self.halaman.handle_add_skill()
                self.assertEqual(self.halaman.skills, ["Python"])

    def test_refresh_skills_membangun_ulang_chip_sesuai_daftar(self):
        self.halaman.skills = ["A", "B", "C"]
        self.halaman.refresh_skills()
        self.assertEqual(self.halaman.chips_layout.count(), 3)
        self.halaman.skills = ["A"]
        self.halaman.refresh_skills()
        self.assertEqual(self.halaman.chips_layout.count(), 1)

    def test_error_database_tidak_membocorkan_detail_dan_tidak_menyimpan(self):
        self.isi()
        with mock.patch.object(data_store, "simpan_profil", side_effect=RuntimeError("UNIQUE constraint failed: users.username")):
            self.halaman.handle_save()
        self.assertNotIn("UNIQUE", pesan(self.halaman))
        self.assertIn("kode:", pesan(self.halaman))
        self.assertEqual(len(self.disimpan), 0)

    def test_gagal_menyimpan_tidak_mengubah_data_di_memori(self):
        """Regresi: dulu memori diubah SEBELUM database menyimpan, jadi gagal simpan membuat layar dan database berbeda."""
        self.isi(username="gagal_simpan")
        with mock.patch.object(data_store, "simpan_profil", side_effect=RuntimeError("gagal")):
            self.halaman.handle_save()
        self.assertEqual(data_store.current_user["username"], "")
        self.assertEqual(data_store.current_user["nama"], "Penguji Unit")
        self.assertFalse(data_store.username_exists("gagal_simpan"))


# ============================================================== EditProfilePage & SkillChip
class TestSkillChip(DasarTes):
    def test_tombol_hapus_memancarkan_teks_keahlian(self):
        chip = SkillChip("UI/UX Design")
        rekam = Rekam(chip.remove_clicked)
        chip.findChildren(QPushButton)[0].click()
        self.assertEqual(rekam.hasil, [("UI/UX Design",)])


class TestEditProfilePage(DasarTes):
    def setUp(self):
        super().setUp()
        self.halaman = JENDELA.dashboard_page.edit_profile_page
        self.halaman.load_user()
        self.disimpan = Rekam(self.halaman.profile_saved)

    def isi_valid(self):
        self.username = "siti_" + self.user["email"].split("@")[0]        # unik per tes (username tidak boleh kembar)
        self.halaman.name_input.setText("Siti Aminah")
        self.halaman.username_input.setText(self.username)
        self.halaman.prodi_input.setText("Sistem Informasi")
        self.halaman.univ_input.setText("Universitas Demo")
        self.halaman.domisili_input.setText("Sleman")

    # ---- keahlian
    def test_tambah_hapus_keahlian_menjaga_tombol_tambah(self):
        with mock.patch.object(QInputDialog, "getText", return_value=("Figma", True)):
            self.halaman.handle_add_skill()
        self.assertEqual(self.halaman.skills, ["Figma"])
        self.assertIsNotNone(self.halaman.skills_grid.itemAtPosition(0, 1))          # chip + tombol Tambah
        self.halaman.handle_remove_skill("Figma")
        self.assertEqual(self.halaman.skills, [])
        self.assertIs(self.halaman.skills_grid.itemAtPosition(0, 0).widget(), self.halaman.add_skill_button)

    def test_hapus_keahlian_yang_tidak_ada_tidak_error(self):
        self.halaman.handle_remove_skill("tidak-ada")
        self.assertEqual(self.halaman.skills, [])

    def test_keahlian_kosong_ganda_dibatalkan_diabaikan(self):
        self.halaman.skills = ["Python"]
        for nama, hasil in (("kosong", ("", True)), ("ganda", ("Python", True)), ("dibatalkan", ("Go", False))):
            with self.subTest(nama):
                with mock.patch.object(QInputDialog, "getText", return_value=hasil):
                    self.halaman.handle_add_skill()
                self.assertEqual(self.halaman.skills, ["Python"])

    # ---- pengalaman & prestasi
    def test_tambah_pengalaman_dari_dialog_upload(self):
        class DialogPalsu:
            selected_path = "/x/y/sertifikat.pdf"
            def __init__(self, *a, **kw): pass
            def exec(self): return QDialog.DialogCode.Accepted
        with mock.patch("views.edit_profile_page.UploadDialog", DialogPalsu):
            self.halaman.handle_add_experience()
            self.halaman.handle_add_experience()                                      # ganda: tidak ditambahkan lagi
        self.assertEqual(self.halaman.experiences, ["sertifikat.pdf"])
        self.assertEqual(self.halaman.exp_layout.count(), 1)

    def test_dialog_upload_ditolak_tidak_menambah_pengalaman(self):
        class DialogPalsu:
            selected_path = "/x/y/a.pdf"
            def __init__(self, *a, **kw): pass
            def exec(self): return QDialog.DialogCode.Rejected
        with mock.patch("views.edit_profile_page.UploadDialog", DialogPalsu):
            self.halaman.handle_add_experience()
        self.assertEqual(self.halaman.experiences, [])

    def test_ubah_keterangan_pengalaman(self):
        self.halaman.experiences = ["lama.pdf"]
        self.halaman.refresh_experiences()
        with mock.patch.object(QInputDialog, "getText", return_value=("  Juara 1 Hackathon  ", True)):
            self.halaman.handle_edit_experience(0)
        self.assertEqual(self.halaman.experiences, ["Juara 1 Hackathon"])

    def test_ubah_keterangan_kosong_atau_dibatalkan_diabaikan(self):
        self.halaman.experiences = ["lama.pdf"]
        for hasil in (("", True), ("baru", False)):
            with self.subTest(hasil=hasil):
                with mock.patch.object(QInputDialog, "getText", return_value=hasil):
                    self.halaman.handle_edit_experience(0)
                self.assertEqual(self.halaman.experiences, ["lama.pdf"])

    def test_hapus_pengalaman_membangun_ulang_baris(self):
        self.halaman.experiences = ["a.pdf", "b.pdf", "c.pdf"]
        self.halaman.refresh_experiences()
        self.assertEqual(self.halaman.exp_layout.count(), 3)
        self.halaman.handle_remove_experience(1)
        self.assertEqual(self.halaman.experiences, ["a.pdf", "c.pdf"])
        self.assertEqual(self.halaman.exp_layout.count(), 2)

    def test_tombol_di_baris_pengalaman_memanggil_handler_yang_benar(self):
        self.halaman.experiences = ["a.pdf", "b.pdf"]
        self.halaman.refresh_experiences()
        baris = self.halaman.exp_layout.itemAt(1).widget()
        tombol_ubah, tombol_hapus = baris.findChildren(QPushButton)
        with mock.patch.object(self.halaman, "handle_edit_experience") as ubah:
            tombol_ubah.click()
        ubah.assert_called_once_with(1)                                              # indeks baris yang diklik, bukan baris lain
        tombol_hapus.click()
        self.assertEqual(self.halaman.experiences, ["a.pdf"])

    # ---- reset & muat
    def test_reset_mengosongkan_form_tetapi_belum_menyimpan(self):
        self.isi_valid()
        self.halaman.skills = ["A"]
        self.halaman.experiences = ["b.pdf"]
        self.halaman.handle_reset()
        for kolom in (self.halaman.name_input, self.halaman.username_input, self.halaman.prodi_input,
                      self.halaman.univ_input, self.halaman.domisili_input):
            self.assertEqual(kolom.text(), "")
        self.assertEqual((self.halaman.skills, self.halaman.experiences), ([], []))
        self.assertIn("Form dikosongkan", pesan(self.halaman))
        self.assertEqual(data_store.current_user["nama"], "Penguji Unit")           # akun belum berubah

    def test_load_user_mengisi_form_dari_akun(self):
        self.user.update(nama="Rina", username="rina_x", prodi="DKV", universitas="UGM", domisili="Bantul",
                         keahlian=["Figma"], pengalaman=["sertifikat.pdf"])
        self.halaman.load_user()
        self.assertEqual(self.halaman.name_input.text(), "Rina")
        self.assertEqual(self.halaman.username_input.text(), "rina_x")
        self.assertEqual(self.halaman.skills, ["Figma"])
        self.assertEqual(self.halaman.experiences, ["sertifikat.pdf"])

    # ---- foto profil
    def test_ganti_foto_dibatalkan_tidak_mengubah_apa_apa(self):
        with mock.patch.object(QFileDialog, "getOpenFileName", return_value=("", "")):
            self.halaman.handle_change_photo()
        self.assertEqual(self.halaman.photo_name, self.halaman.foto_awal)

    def test_ganti_foto_format_salah_ditolak(self):
        path = tulis(os.path.join(self.tmp, "dokumen.txt"))
        with mock.patch.object(QFileDialog, "getOpenFileName", return_value=(path, "")):
            self.halaman.handle_change_photo()
        self.assertIn("Format berkas harus", pesan(self.halaman))
        self.assertEqual(self.halaman.photo_name, self.halaman.foto_awal)

    def test_ganti_foto_terlalu_besar_ditolak(self):
        path = berkas_besar(os.path.join(self.tmp, "besar.png"), config.MAX_ATTACHMENT_SIZE_MB * 1024 * 1024 + 1)
        with mock.patch.object(QFileDialog, "getOpenFileName", return_value=(path, "")):
            self.halaman.handle_change_photo()
        self.assertIn("Ukuran berkas maksimal", pesan(self.halaman))

    def test_ganti_foto_berhasil_menyimpan_ke_folder_data_aplikasi(self):
        path = buat_png(os.path.join(self.tmp, "saya.png"))
        with mock.patch.object(QFileDialog, "getOpenFileName", return_value=(path, "")):
            self.halaman.handle_change_photo()
        self.assertNotEqual(self.halaman.photo_name, self.halaman.foto_awal)
        self.assertTrue(file_storage.berkas_ada("foto", self.halaman.photo_name))

    def test_memilih_foto_dua_kali_membuang_pilihan_pertama_yang_belum_disimpan(self):
        pertama = buat_png(os.path.join(self.tmp, "satu.png"))
        kedua = buat_png(os.path.join(self.tmp, "dua.png"))
        with mock.patch.object(QFileDialog, "getOpenFileName", return_value=(pertama, "")):
            self.halaman.handle_change_photo()
        nama_pertama = self.halaman.photo_name
        with mock.patch.object(QFileDialog, "getOpenFileName", return_value=(kedua, "")):
            self.halaman.handle_change_photo()
        self.assertFalse(file_storage.berkas_ada("foto", nama_pertama))                # tidak jadi sampah
        self.assertTrue(file_storage.berkas_ada("foto", self.halaman.photo_name))

    def test_gagal_menyimpan_foto_menampilkan_pesan_dan_tidak_mengubah_pilihan(self):
        path = buat_png(os.path.join(self.tmp, "saya.png"))
        with mock.patch.object(QFileDialog, "getOpenFileName", return_value=(path, "")), \
                mock.patch.object(file_storage, "simpan_berkas", side_effect=OSError("disk penuh")):
            self.halaman.handle_change_photo()
        self.assertIn("Gagal menyimpan foto", pesan(self.halaman))
        self.assertEqual(self.halaman.photo_name, self.halaman.foto_awal)

    # ---- simpan
    def test_simpan_dengan_isian_kosong_ditolak(self):
        self.halaman.handle_save()
        self.assertIn("lengkapi semua data", pesan(self.halaman))
        self.assertEqual(len(self.disimpan), 0)

    def test_simpan_dengan_isian_tidak_valid_ditolak(self):
        self.isi_valid()
        self.halaman.username_input.setText("siti a!")
        self.halaman.handle_save()
        self.assertIn("Username hanya boleh", pesan(self.halaman))
        self.halaman.username_input.setText(self.username)
        self.halaman.bio_input.setPlainText("<b>")
        self.halaman.handle_save()
        self.assertIn("tanda < atau >", pesan(self.halaman))
        self.assertEqual(len(self.disimpan), 0)

    def test_simpan_berhasil_menyimpan_dan_memancarkan_sinyal(self):
        self.isi_valid()
        self.halaman.skills = ["Figma"]
        self.halaman.experiences = ["sertifikat.pdf"]
        self.halaman.handle_save()
        self.assertEqual(len(self.disimpan), 1)
        tersimpan = next(u for u in repository.muat_users() if u["email"] == self.user["email"])
        self.assertEqual((tersimpan["nama"], tersimpan["username"], tersimpan["prodi"]), ("Siti Aminah", self.username, "Sistem Informasi"))
        self.assertEqual((tersimpan["keahlian"], tersimpan["pengalaman"]), (["Figma"], ["sertifikat.pdf"]))

    def test_foto_lama_dihapus_setelah_foto_baru_tersimpan(self):
        lama = file_storage.simpan_berkas(buat_png(os.path.join(self.tmp, "lama.png")), "foto", "lama.png")
        self.user["foto"] = lama
        self.halaman.load_user()
        baru_path = buat_png(os.path.join(self.tmp, "baru.png"))
        with mock.patch.object(QFileDialog, "getOpenFileName", return_value=(baru_path, "")):
            self.halaman.handle_change_photo()
        self.assertTrue(file_storage.berkas_ada("foto", lama))                          # belum disimpan: lama masih ada
        self.isi_valid()
        self.halaman.handle_save()
        self.assertFalse(file_storage.berkas_ada("foto", lama))                         # sudah disimpan: lama dibuang
        self.assertTrue(file_storage.berkas_ada("foto", self.halaman.photo_name))

    def test_error_database_saat_simpan_tidak_membocorkan_detail(self):
        self.isi_valid()
        with mock.patch.object(data_store, "simpan_profil", side_effect=RuntimeError("no such table: users di /Users/x")):
            self.halaman.handle_save()
        self.assertNotIn("no such table", pesan(self.halaman))
        self.assertIn("kode:", pesan(self.halaman))
        self.assertEqual(len(self.disimpan), 0)

    def test_gagal_menyimpan_tidak_mengubah_data_di_memori(self):
        """Regresi: dulu memori diubah SEBELUM database menyimpan, jadi gagal simpan membuat layar dan database berbeda."""
        self.isi_valid()
        with mock.patch.object(data_store, "simpan_profil", side_effect=RuntimeError("gagal")):
            self.halaman.handle_save()
        self.assertEqual(data_store.current_user["nama"], "Penguji Unit")
        self.assertEqual(data_store.current_user["username"], "")
        self.assertFalse(data_store.username_exists(self.username))      # username tidak ikut 'terpakai' di memori


# ============================================================== Halaman lupa password / OTP / password baru
class TestAlurResetPassword(DasarTes):
    def setUp(self):
        super().setUp()
        self.lupa, self.otp, self.baru = JENDELA.forgot_page, JENDELA.otp_page, JENDELA.new_password_page
        for halaman in (self.lupa, self.otp, self.baru):
            halaman.on_show()
        data_store.reset_email = self.user["email"]

    def test_lupa_password_email_kosong_atau_salah_format_ditolak(self):
        terkirim = Rekam(self.lupa.email_submitted)
        for teks, harapan in (("", "lengkapi semua data"), ("bukan-email", "Format email tidak valid")):
            with self.subTest(teks=teks):
                self.lupa.email_input.setText(teks)
                self.lupa.handle_send()
                self.assertIn(harapan, pesan(self.lupa))
        self.assertEqual(len(terkirim), 0)

    def test_lupa_password_email_valid_dinormalkan_dan_dikirim(self):
        terkirim = Rekam(self.lupa.email_submitted)
        self.lupa.email_input.setText("  Budi@Kampus.AC.id ")
        self.lupa.handle_send()
        self.assertEqual(terkirim.hasil, [("budi@kampus.ac.id",)])

    def test_on_show_lupa_password_membersihkan_isian(self):
        self.lupa.email_input.setText("x@y.com")
        self.lupa.message_label.setText("sisa pesan")
        self.lupa.on_show()
        self.assertEqual((self.lupa.email_input.text(), pesan(self.lupa)), ("", ""))

    def test_kotak_otp_menerima_hanya_satu_digit_angka(self):
        kotak = self.otp.boxes[0]
        QTest.keyClicks(kotak, "a")
        self.assertEqual(kotak.text(), "")                       # huruf ditolak validator pada ketikan nyata
        QTest.keyClicks(kotak, "7")
        QTest.keyClicks(kotak, "8")
        self.assertEqual(kotak.text(), "7")                      # maksimal 1 karakter

    def test_backspace_pada_kotak_kosong_memancarkan_sinyal(self):
        rekam = Rekam(self.otp.boxes[1].backspace_on_empty)
        QTest.keyClick(self.otp.boxes[1], Qt.Key.Key_Backspace)
        self.assertEqual(len(rekam), 1)

    def test_backspace_pada_kotak_berisi_tidak_memancarkan_sinyal(self):
        self.otp.boxes[1].setText("5")
        rekam = Rekam(self.otp.boxes[1].backspace_on_empty)
        QTest.keyClick(self.otp.boxes[1], Qt.Key.Key_Backspace)
        self.assertEqual(len(rekam), 0)

    def test_mengetik_digit_memindahkan_fokus_ke_kotak_berikutnya(self):
        with mock.patch.object(self.otp.boxes[1], "setFocus") as fokus:
            self.otp.boxes[0].setText("4")
        fokus.assert_called_once()

    def test_kotak_terakhir_tidak_memindahkan_fokus_ke_mana_pun(self):
        for kotak in self.otp.boxes:
            with mock.patch.object(kotak, "setFocus") as fokus:
                pass
        with mock.patch.object(self.otp.boxes[0], "setFocus") as awal:
            self.otp.boxes[3].setText("9")
        awal.assert_not_called()

    def test_backspace_memindahkan_fokus_dan_mengosongkan_kotak_sebelumnya(self):
        self.otp.boxes[0].setText("3")
        with mock.patch.object(self.otp.boxes[0], "setFocus") as fokus:
            self.otp.handle_backspace(1)
        self.assertEqual(self.otp.boxes[0].text(), "")
        fokus.assert_called_once()
        self.otp.handle_backspace(0)                              # kotak pertama: tidak ada kotak sebelumnya, tidak error

    def test_kirim_otp_kurang_dari_empat_digit_ditolak(self):
        self.otp.boxes[0].setText("1")
        self.otp.handle_send()
        self.assertIn("lengkapi 4 digit", pesan(self.otp))

    def test_otp_salah_ditolak_dan_otp_benar_diterima(self):
        diverifikasi = Rekam(self.otp.otp_verified)
        kode, _ = keamanan_akun.buat_otp(self.user["email"])
        salah = "0000" if kode != "0000" else "1111"
        for kotak, digit in zip(self.otp.boxes, salah):
            kotak.setText(digit)
        self.otp.handle_send()
        self.assertIn("Sisa percobaan", pesan(self.otp))
        self.assertEqual(len(diverifikasi), 0)
        for kotak, digit in zip(self.otp.boxes, kode):
            kotak.setText(digit)
        self.otp.handle_send()
        self.assertEqual(len(diverifikasi), 1)

    def test_on_show_otp_membersihkan_kotak(self):
        self.otp.boxes[2].setText("5")
        self.otp.on_show()
        self.assertEqual([k.text() for k in self.otp.boxes], ["", "", "", ""])

    def test_password_baru_ditolak_untuk_kasus_salah(self):
        diperbarui = Rekam(self.baru.password_updated)
        kasus = (("kosong", "", "", "lengkapi semua data"),
                 ("lemah", "lemah", "lemah", "16 karakter"),
                 ("tidak sama", "Sandi-Kuat-Panjang-2026!", "Sandi-Kuat-Panjang-2027!", "Konfirmasi password tidak sama"))
        for nama, sandi, ulang, harapan in kasus:
            with self.subTest(nama):
                self.baru.password_input.input.setText(sandi)
                self.baru.confirm_input.input.setText(ulang)
                self.baru.handle_update()
                self.assertIn(harapan, pesan(self.baru))
        self.assertEqual(len(diperbarui), 0)

    def test_password_baru_tanpa_lolos_otp_ditolak(self):
        diperbarui = Rekam(self.baru.password_updated)
        self.baru.password_input.input.setText("Sandi-Baru-Panjang-2026!")
        self.baru.confirm_input.input.setText("Sandi-Baru-Panjang-2026!")
        self.baru.handle_update()
        self.assertIn("Sesi reset password sudah berakhir", pesan(self.baru))
        self.assertEqual(len(diperbarui), 0)

    def test_password_baru_berhasil_setelah_otp_benar(self):
        diperbarui = Rekam(self.baru.password_updated)
        kode, _ = keamanan_akun.buat_otp(self.user["email"])
        self.assertTrue(keamanan_akun.periksa_otp(self.user["email"], kode)[0])
        self.baru.password_input.input.setText("Sandi-Baru-Panjang-2026!")
        self.baru.confirm_input.input.setText("Sandi-Baru-Panjang-2026!")
        self.baru.handle_update()
        self.assertEqual(len(diperbarui), 1)
        self.assertIsNotNone(data_store.find_user(self.user["email"], "Sandi-Baru-Panjang-2026!"))


# ============================================================== MainWindow
class TestMainWindow(DasarTes):
    def halaman_aktif(self):
        return JENDELA.stack.currentWidget()

    def test_login_user_tanpa_biodata_diarahkan_ke_halaman_biodata(self):
        JENDELA.handle_login_success({"email": self.user["email"]})
        self.assertIs(self.halaman_aktif(), JENDELA.biodata_page)
        self.assertIs(data_store.current_user, self.user)

    def test_login_user_dengan_biodata_lengkap_diarahkan_ke_dashboard(self):
        self.user.update(username="lengkap_x", prodi="Informatika", universitas="UGM", domisili="Sleman")
        JENDELA.handle_login_success({"email": self.user["email"]})
        self.assertIs(self.halaman_aktif(), JENDELA.dashboard_page)

    def test_registrasi_berhasil_menuju_halaman_akun_dibuat(self):
        JENDELA.handle_register_success({"email": self.user["email"]})
        self.assertIs(self.halaman_aktif(), JENDELA.account_created_page)
        self.assertIs(data_store.current_user, self.user)

    def test_biodata_tersimpan_menuju_dashboard(self):
        self.user.update(username="tersimpan_x", prodi="DKV", universitas="UGM", domisili="Bantul")
        JENDELA.handle_biodata_saved(self.user)
        self.assertIs(self.halaman_aktif(), JENDELA.dashboard_page)

    def test_email_terdaftar_menampilkan_kode_otp_lalu_ke_halaman_otp(self):
        JENDELA.handle_email_submitted(self.user["email"])
        teks = PATCH_PESAN["information"].call_args[0][2]
        self.assertIn("Kode OTP kamu:", teks)
        self.assertIn("Berlaku 5 menit", teks)
        self.assertIs(self.halaman_aktif(), JENDELA.otp_page)

    def test_email_tidak_terdaftar_tidak_menampilkan_kode_tetapi_layar_tetap_lanjut(self):
        JENDELA.handle_email_submitted("hantu.tidak.ada@kampus.ac.id")
        teks = PATCH_PESAN["information"].call_args[0][2]
        self.assertNotIn("Kode OTP kamu:", teks)
        self.assertIs(self.halaman_aktif(), JENDELA.otp_page)               # layar tidak membedakan (anti user-enumeration)

    def test_login_admin_menampilkan_info(self):
        JENDELA.handle_admin_login()
        PATCH_PESAN["information"].assert_called_once()

    def test_logout_menghapus_user_menampilkan_splash_lalu_login(self):
        with mock.patch.object(modul_utama.QTimer, "singleShot") as pewaktu:
            JENDELA.handle_logout()
        self.assertIsNone(data_store.current_user)
        self.assertIs(self.halaman_aktif(), JENDELA.splash_page)
        jeda, tindakan = pewaktu.call_args[0]
        self.assertEqual(jeda, 1500)
        tindakan()
        self.assertIs(self.halaman_aktif(), JENDELA.login_page)

    def test_siapkan_penyimpanan_membuat_folder_dan_memulihkan_email_yang_diingat(self):
        settings_store.atur_banyak(ingat_email=True, email_terakhir="ingat@kampus.ac.id")
        data_store.remembered_email = ""
        try:
            modul_utama.siapkan_penyimpanan()
            self.assertEqual(data_store.remembered_email, "ingat@kampus.ac.id")
            self.assertTrue(os.path.isdir(file_storage.folder_jenis("foto")))
        finally:
            settings_store.reset()
            data_store.remembered_email = ""

    def test_ukuran_jendela_tersimpan_ke_pengaturan(self):
        JENDELA.resize(1234, 810)
        JENDELA.simpan_ukuran_jendela()
        try:
            self.assertEqual((settings_store.ambil("jendela_lebar"), settings_store.ambil("jendela_tinggi")), (1234, 810))
        finally:
            settings_store.reset()

    def test_muat_font_mengabaikan_berkas_non_ttf_dan_tidak_crash(self):
        folder_font = os.path.join(self.tmp, "fonts")
        tulis(os.path.join(folder_font, "catatan.txt"))
        tulis(os.path.join(folder_font, "rusak.ttf"), b"bukan font sungguhan")
        with mock.patch.object(config, "ASSETS_DIR", self.tmp):
            modul_utama.load_fonts()


if __name__ == "__main__":
    unittest.main(verbosity=2)
