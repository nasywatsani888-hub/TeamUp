# main.py — titik masuk aplikasi TeamUp
# MainWindow = "pusat listener": semua halaman mengirim signal ke sini,
# lalu MainWindow yang menentukan halaman berikutnya (loose coupling).
import gc
import os
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
import sys
from PySide6.QtCore import QEventLoop, Qt, QThreadPool, QTimer
from PySide6.QtGui import QFontDatabase, QPixmap
from PySide6.QtWidgets import QApplication, QMainWindow, QMessageBox, QSplashScreen, QStackedWidget

import config
import styles
import data_store
import disk_cache
import file_storage
import helpers
import preload
import settings_store
import workers
import keamanan_akun
import penanganan_error
from database import repository
from views.login_page import LoginPage
from views.register_page import RegisterPage
from views.success_page import SuccessPage
from views.biodata_page import BiodataPage
from views.reset_password_pages import ForgotPasswordPage, OtpPage, NewPasswordPage
from views.dashboard_page import DashboardPage
from views.splash_page import SplashPage


def load_fonts():
    """Muat semua file .ttf di assets/fonts (mis. Poppins) kalau ada."""
    fonts_dir = os.path.join(config.ASSETS_DIR, "fonts")
    if os.path.isdir(fonts_dir):
        for filename in os.listdir(fonts_dir):
            if filename.lower().endswith(".ttf"):
                QFontDatabase.addApplicationFont(os.path.join(fonts_dir, filename))


def siapkan_penyimpanan(lapor=None):
    """Pertemuan 11 — dijalankan SEKALI saat aplikasi mulai, sebelum jendela utama dibuat:
      1. buat folder data aplikasi (unggahan, cache, konfigurasi),
      2. buang cache disk yang basi / kebesaran,
      3. inisialisasi data_store & enkripsi kontak lama yang masih teks biasa,
      4. pulihkan email yang diingat (checkbox "Ingatkan saya") dari pengaturan.json."""
    def _lapor(teks):
        if lapor is not None:
            lapor(teks)

    _lapor("Menyiapkan folder data...")
    file_storage.siapkan_folder()
    _lapor("Membersihkan cache...")
    disk_cache.bersihkan()
    _lapor("Memuat data...")
    data_store.inisialisasi_data_store()
    _lapor("Mengamankan data kontak...")
    repository.amankan_kontak_lama()
    if settings_store.ambil("ingat_email"):
        data_store.remembered_email = settings_store.ambil("email_terakhir")


def _bidang_splash():
    """Kanvas polos untuk layar splash saat startup."""
    bidang = QPixmap(380, 110)
    bidang.fill(Qt.GlobalColor.white)
    return bidang


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(config.APP_NAME)
        # Ukuran jendela terakhir diingat di pengaturan.json (Pertemuan 11)
        self.resize(max(config.WINDOW_MIN_WIDTH, settings_store.ambil("jendela_lebar")),
                    max(config.WINDOW_MIN_HEIGHT, settings_store.ambil("jendela_tinggi")))
        self.setMinimumSize(config.WINDOW_MIN_WIDTH, config.WINDOW_MIN_HEIGHT)

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        # Buat semua halaman SATU kali (halaman pertama = yang tampil awal)
        self.login_page = LoginPage()
        self.register_page = RegisterPage()
        self.account_created_page = SuccessPage("Berhasil membuat akun!", "Lanjutkan")
        self.biodata_page = BiodataPage()
        self.forgot_page = ForgotPasswordPage()
        self.otp_page = OtpPage()
        self.new_password_page = NewPasswordPage()
        self.password_updated_page = SuccessPage("Password Berhasil di Perbarui!", "Kembali")
        self.dashboard_page = DashboardPage()
        self.splash_page = SplashPage()

        for page in (self.login_page, self.register_page, self.account_created_page,
                     self.biodata_page, self.forgot_page, self.otp_page,
                     self.new_password_page, self.password_updated_page, self.dashboard_page,
                     self.splash_page):
            self.stack.addWidget(page)

        self.connect_signals()

        # Preload foto & poster di latar belakang (lihat preload.py). Dimulai SETELAH semua halaman jadi
        # (singleShot(0) = "begitu event loop mulai berputar"), supaya tidak berebut CPU dengan
        # pembangunan halaman dan memperlambat startup. User masih di splash / login selama beberapa detik,
        # waktu yang cukup bagi worker untuk menyelesaikannya.
        QTimer.singleShot(0, preload.mulai)

    def connect_signals(self):
        # Tab Masuk | Daftar
        for page in (self.login_page, self.register_page):
            page.go_login.connect(lambda: self.show_page(self.login_page))
            page.go_register.connect(lambda: self.show_page(self.register_page))

        # Masuk
        self.login_page.login_success.connect(self.handle_login_success)
        self.login_page.forgot_password_clicked.connect(lambda: self.show_page(self.forgot_page))

        # Daftar -> Berhasil -> Lengkapi Biodata -> Beranda
        self.register_page.register_success.connect(self.handle_register_success)
        self.account_created_page.button_clicked.connect(lambda: self.show_page(self.biodata_page))
        self.biodata_page.biodata_saved.connect(self.handle_biodata_saved)

        # Lupa password -> OTP -> Password baru -> Berhasil -> Login
        self.forgot_page.email_submitted.connect(self.handle_email_submitted)
        self.forgot_page.back_clicked.connect(lambda: self.show_page(self.login_page))
        self.otp_page.otp_verified.connect(lambda: self.show_page(self.new_password_page))
        self.new_password_page.password_updated.connect(lambda: self.show_page(self.password_updated_page))
        self.password_updated_page.button_clicked.connect(lambda: self.show_page(self.login_page))

        # Dashboard
        self.dashboard_page.logout_requested.connect(self.handle_logout)

    def show_page(self, page):
        self.stack.setCurrentWidget(page)

    def closeEvent(self, event):
        """Aplikasi ditutup: batalkan worker aktif secara non-blocking lewat event loop Qt."""
        if getattr(self, "_sedang_menutup", False):
            event.ignore()
            return
        if workers.jumlah_aktif() > 0:
            self._sedang_menutup = True
            self.setEnabled(False)
            self.setWindowTitle(f"{config.APP_NAME} — Menutup...")
            workers.batalkan_semua()

            loop = QEventLoop(self)
            timer_cek = QTimer(self)
            timer_batas = QTimer(self)
            timer_batas.setSingleShot(True)
            lewat_batas = [False]

            def _periksa_selesai():
                if workers.jumlah_aktif() == 0:
                    loop.quit()

            def _habis_waktu():
                lewat_batas[0] = True
                loop.quit()

            timer_cek.timeout.connect(_periksa_selesai)
            timer_batas.timeout.connect(_habis_waktu)
            timer_cek.start(15)
            timer_batas.start(3000)
            _periksa_selesai()
            if workers.jumlah_aktif() > 0:
                loop.exec()
            timer_cek.stop()
            timer_batas.stop()

            if lewat_batas[0] and workers.jumlah_aktif() > 0:
                penanganan_error.laporkan(
                    TimeoutError(
                        f"Penutupan aplikasi melewati batas waktu; masih ada {workers.jumlah_aktif()} worker aktif."
                    ),
                    "closeEvent",
                )
            else:
                QThreadPool.globalInstance().waitForDone(50)
            self._sedang_menutup = False

        self.simpan_ukuran_jendela()
        super().closeEvent(event)

    def simpan_ukuran_jendela(self):
        """Simpan ukuran jendela. Saat maksimal, yang disimpan ukuran 'normal'-nya (sebelum dimaksimalkan)."""
        ukuran = self.normalGeometry().size() if self.isMaximized() else self.size()
        settings_store.atur_banyak(jendela_lebar=ukuran.width(), jendela_tinggi=ukuran.height(),
                                   jendela_maksimal=self.isMaximized())

    # --- Listener (slot) ---
    def handle_login_success(self, user_data):
        user = data_store.get_user(user_data["email"])   # record asli, bukan salinan signal
        data_store.current_user = user
        if data_store.is_biodata_complete(user):
            self.show_page(self.dashboard_page)
        else:
            self.show_page(self.biodata_page)   # login pertama: wajib lengkapi biodata

    def handle_register_success(self, user_data):
        data_store.current_user = data_store.get_user(user_data["email"])   # biodata disimpan ke akun ini
        self.show_page(self.account_created_page)

    def handle_biodata_saved(self, user_data):
        data_store.simpan_profil(user_data)
        data_store.current_user = data_store.get_user(user_data["email"])
        self.show_page(self.dashboard_page)   # ganti ke self.login_page kalau mau balik ke Login dulu

    def handle_email_submitted(self, email):
        kode, pesan = data_store.minta_otp(email)
        if kode:
            teks = (f"Kode OTP kamu: {kode}\n\nBerlaku {keamanan_akun.MASA_BERLAKU_OTP // 60} menit, "
                    f"maksimal {keamanan_akun.MAKS_PERCOBAAN_OTP} kali percobaan.\n\n"
                    "(Simulasi — aplikasi belum benar-benar mengirim email.)")
        else:
            teks = pesan                                  # tidak ada kode: tidak terdaftar / terlalu sering meminta
        QMessageBox.information(self, "Simulasi Email", teks)
        self.show_page(self.otp_page)

    def handle_logout(self):
        # Konfirmasi "Yakin mau keluar?" sudah dijawab di DashboardPage; di sini tinggal keluar
        data_store.reset_sesi_user()
        # Pembersihan manual: lepas cache gambar milik user lama, lalu paksa garbage collector
        # menyapu objek yang sudah tidak terpakai (aman dilakukan di sini karena user sedang menunggu splash).
        helpers.clear_image_cache()
        gc.collect()
        self.show_page(self.splash_page)                                    # logo TeamUp sebentar
        QTimer.singleShot(1500, lambda: self.show_page(self.login_page))    # lalu Halaman Login


if __name__ == "__main__":
    app = QApplication(sys.argv)
    penanganan_error.pasang_penanganan_global(app)
    load_fonts()
    app.setStyleSheet(styles.APP_STYLE)

    layar_awal = QSplashScreen(_bidang_splash())
    layar_awal.show()
    app.setQuitOnLastWindowClosed(False)
    status_app = {"jendela": None, "kode_keluar": 0}

    def _tampil_kemajuan(teks):
        layar_awal.showMessage(teks, Qt.AlignmentFlag.AlignCenter, Qt.GlobalColor.darkGreen)

    def _buka_jendela_utama():
        app.setQuitOnLastWindowClosed(True)
        jendela = MainWindow()
        status_app["jendela"] = jendela
        layar_awal.finish(jendela)
        if settings_store.ambil("jendela_maksimal"):
            jendela.showMaximized()
        else:
            jendela.show()

    def _gagal_startup(pesan):
        layar_awal.close()
        app.setQuitOnLastWindowClosed(True)
        QMessageBox.critical(None, config.APP_NAME, f"Gagal menyiapkan penyimpanan:\n{pesan}")
        status_app["kode_keluar"] = 1
        app.exit(1)

    _startup_ref = workers.jalankan_startup(
        siapkan_penyimpanan,
        saat_kemajuan=_tampil_kemajuan,
        saat_selesai=_buka_jendela_utama,
        saat_galat=_gagal_startup,
    )
    app.aboutToQuit.connect(workers.tunggu_selesai)   # pengaman kedua: keluar lewat Cmd+Q / app.quit() juga menunggu worker
    kode_keluar = app.exec()
    sys.exit(kode_keluar or status_app["kode_keluar"])
