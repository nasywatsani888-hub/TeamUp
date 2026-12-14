# main_admin.py — Titik Masuk Aplikasi Mandiri Khusus Administrator TeamUp
import gc
import os
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
import sys

# Pastikan folder proyek ada di sys.path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# Muat variabel lingkungan (.env) untuk kunci HMAC dan konfigurasi
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(BASE_DIR, ".env"))
except ImportError:
    pass

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFontDatabase, QPixmap
from PySide6.QtWidgets import QApplication, QMainWindow, QDialog, QMessageBox, QSplashScreen, QStackedWidget

import config
import styles
import data_store
import disk_cache
import file_storage
import helpers
import settings_store
import workers
import penanganan_error
from database import repository
from views.admin_login_page import AdminLoginPage
from views.admin_dashboard_page import AdminDashboardPage
from views.admin_verification_page import AdminVerificationPage
from views.admin_review_detail_page import AdminReviewDetailPage
from views.admin_history_page import AdminHistoryPage
from views.admin_help_page import AdminHelpPage
from views.admin_dialogs import AdminModalDialog
from views.splash_page import SplashPage


def load_fonts():
    """Muat font dari folder assets jika ada."""
    fonts_dir = os.path.join(config.ASSETS_DIR, "fonts")
    if os.path.isdir(fonts_dir):
        for filename in os.listdir(fonts_dir):
            if filename.lower().endswith(".ttf"):
                QFontDatabase.addApplicationFont(os.path.join(fonts_dir, filename))


def siapkan_penyimpanan(lapor=None):
    """Pertemuan 11 — persiapan penyimpanan lokal, cache, migrasi, dan konfigurasi."""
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
    """Kanvas polos untuk layar splash saat startup panel admin."""
    bidang = QPixmap(380, 110)
    bidang.fill(Qt.GlobalColor.white)
    return bidang


class AdminMainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(config.APP_NAME)
        # Ukuran jendela admin disimpan terpisah agar tidak menimpa ukuran aplikasi user
        self.resize(max(config.WINDOW_MIN_WIDTH, settings_store.ambil("admin_jendela_lebar")),
                    max(config.WINDOW_MIN_HEIGHT, settings_store.ambil("admin_jendela_tinggi")))
        self.setMinimumSize(config.WINDOW_MIN_WIDTH, config.WINDOW_MIN_HEIGHT)

        # Stacked Widget untuk navigasi halaman admin
        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        # Inisialisasi seluruh halaman panel administrator
        self.login_page = AdminLoginPage()
        self.dashboard_page = AdminDashboardPage()
        self.antrian_page = AdminVerificationPage()
        self.detail_review_page = AdminReviewDetailPage()
        self.riwayat_page = AdminHistoryPage()
        self.help_page = AdminHelpPage()
        self.splash_page = SplashPage()
        self._review_origin = self.antrian_page

        for page in (self.login_page, self.dashboard_page, self.antrian_page,
                     self.detail_review_page, self.riwayat_page, self.help_page,
                     self.splash_page):
            self.stack.addWidget(page)

        # Hubungkan sinyal navigasi
        self.connect_signals()

        # Tampilkan halaman login pertama kali
        self.show_page(self.login_page)

    def connect_signals(self):
        # 1. Login
        self.login_page.admin_login_success.connect(self.handle_login_success)

        # 2. Dashboard
        self.dashboard_page.antrian_clicked.connect(lambda: self.show_page(self.antrian_page))
        self.dashboard_page.riwayat_clicked.connect(lambda: self.show_page(self.riwayat_page))
        self.dashboard_page.logout_clicked.connect(self.handle_logout)
        self.dashboard_page.bantuan_clicked.connect(self.handle_bantuan)

        # 3. Antrian Verifikasi
        self.antrian_page.dashboard_clicked.connect(lambda: self.show_page(self.dashboard_page))
        self.antrian_page.riwayat_clicked.connect(lambda: self.show_page(self.riwayat_page))
        self.antrian_page.logout_clicked.connect(self.handle_logout)
        self.antrian_page.bantuan_clicked.connect(self.handle_bantuan)
        self.antrian_page.tinjau_clicked.connect(lambda p: self.handle_tinjau_lomba(p, "antrian"))

        # 4. Detail Tinjauan Lomba
        self.detail_review_page.back_clicked.connect(lambda: self.show_page(self._review_origin))
        self.detail_review_page.action_completed.connect(lambda: self.show_page(self._review_origin))
        self.detail_review_page.dashboard_clicked.connect(lambda: self.show_page(self.dashboard_page))
        self.detail_review_page.riwayat_clicked.connect(lambda: self.show_page(self.riwayat_page))
        self.detail_review_page.logout_clicked.connect(self.handle_logout)
        self.detail_review_page.bantuan_clicked.connect(self.handle_bantuan)

        # 5. Riwayat Verifikasi
        self.riwayat_page.dashboard_clicked.connect(lambda: self.show_page(self.dashboard_page))
        self.riwayat_page.antrian_clicked.connect(lambda: self.show_page(self.antrian_page))
        self.riwayat_page.logout_clicked.connect(self.handle_logout)
        self.riwayat_page.bantuan_clicked.connect(self.handle_bantuan)
        self.riwayat_page.tinjau_clicked.connect(lambda p: self.handle_tinjau_lomba(p, "riwayat"))

        # 6. Pusat Bantuan (Help Page)
        self.help_page.dashboard_clicked.connect(lambda: self.show_page(self.dashboard_page))
        self.help_page.antrian_clicked.connect(lambda: self.show_page(self.antrian_page))
        self.help_page.riwayat_clicked.connect(lambda: self.show_page(self.riwayat_page))
        self.help_page.logout_clicked.connect(self.handle_logout)
        self.help_page.cancel_clicked.connect(self.handle_bantuan_batal)

    def show_page(self, page):
        self.stack.setCurrentWidget(page)
        if hasattr(page, "on_show"):
            page.on_show()

    def handle_tinjau_lomba(self, post, origin="antrian"):
        self._review_origin = self.riwayat_page if origin == "riwayat" else self.antrian_page
        self.detail_review_page.load_post(post, dari=origin)
        self.show_page(self.detail_review_page)

    def closeEvent(self, event):
        """Simpan ukuran jendela saat ditutup agar konsisten saat dibuka kembali."""
        self.simpan_ukuran_jendela()
        super().closeEvent(event)

    def simpan_ukuran_jendela(self):
        """Simpan ukuran jendela normal/maksimal admin ke pengaturan.json."""
        ukuran = self.normalGeometry().size() if self.isMaximized() else self.size()
        settings_store.atur_banyak(admin_jendela_lebar=ukuran.width(),
                                   admin_jendela_tinggi=ukuran.height(),
                                   admin_jendela_maksimal=self.isMaximized())

    def handle_bantuan(self):
        self.previous_page = self.stack.currentWidget()
        self.show_page(self.help_page)

    def handle_bantuan_batal(self):
        kembali_ke = getattr(self, "previous_page", self.dashboard_page)
        if kembali_ke == self.help_page or kembali_ke == self.login_page:
            kembali_ke = self.dashboard_page
        self.show_page(kembali_ke)

    def handle_login_success(self, user_data):
        data_store.current_user = user_data
        self.show_page(self.dashboard_page)

    def handle_logout(self):
        dlg = AdminModalDialog(
            mode="logout",
            title="Konfirmasi Keluar",
            subtitle="Sesi administrator akan berakhir",
            message="Apakah Anda yakin ingin keluar dari Panel Administrator TeamUp?",
            confirm_text="Ya, Keluar",
            cancel_text="Batal",
            parent=self
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            data_store.reset_sesi_user()
            helpers.clear_image_cache()
            gc.collect()
            self.show_page(self.splash_page)
            QTimer.singleShot(1500, lambda: self.show_page(self.login_page))


def main():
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

    def _buka_panel_admin():
        app.setQuitOnLastWindowClosed(True)
        # Pisahkan log agar tidak bentrok dengan aplikasi pengguna di Windows
        admin_log_path = os.path.join(penanganan_error.folder_log(), "teamup_admin.log")
        penanganan_error.setup_logging(log_file=admin_log_path)

        window = AdminMainWindow()
        status_app["jendela"] = window
        layar_awal.finish(window)
        if settings_store.ambil("admin_jendela_maksimal"):
            window.showMaximized()
        else:
            window.show()

    def _gagal_startup(pesan):
        layar_awal.close()
        app.setQuitOnLastWindowClosed(True)
        QMessageBox.critical(None, config.APP_NAME, f"Gagal menyiapkan penyimpanan:\n{pesan}")
        status_app["kode_keluar"] = 1
        app.exit(1)

    _startup_ref = workers.jalankan_startup(
        siapkan_penyimpanan,
        saat_kemajuan=_tampil_kemajuan,
        saat_selesai=_buka_panel_admin,
        saat_galat=_gagal_startup,
    )
    kode_keluar = app.exec()
    sys.exit(kode_keluar or status_app["kode_keluar"])


if __name__ == "__main__":
    main()
