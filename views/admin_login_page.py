# views/admin_login_page.py — Halaman Masuk Khusus Administrator
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtWidgets import QLineEdit
from views.auth_page import AuthPage
from views.loading_button import LoadingButton
import config
import sizes
import styles
import helpers
import data_store
import hak_akses
import keamanan_akun
import penanganan_error


LOGIN_FIELD = (sizes.LOGIN_FIELD_WIDTH, sizes.LOGIN_FIELD_HEIGHT)


class AdminLoginPage(AuthPage):
    admin_login_success = Signal(dict)

    def __init__(self):
        super().__init__()
        # Judul sama persis dengan halaman masuk user (tanpa tab toggle Masuk | Daftar)
        self.add_title("Hai, selamat datang kembali!", title_size=sizes.LOGIN_TITLE_FONT)
        self.form_layout.addSpacing(20)

        input_style = f"""
QLineEdit {{
    background-color: white; border: 1px solid {config.COLOR_BORDER};
    border-radius: 10px; padding: 0 16px;
}}
QLineEdit:focus {{ border: 1px solid {config.COLOR_PRIMARY}; }}
"""

        self.email_input = QLineEdit()
        self.email_input.setPlaceholderText("nama@email.com")
        self.email_input.setStyleSheet(input_style)
        self.add_field("Email", self.email_input, label_size=sizes.LOGIN_LABEL_FONT, field_size=LOGIN_FIELD)

        self.password_input = helpers.PasswordField("Masukkan password")
        self.add_field("Password", self.password_input, label_size=sizes.LOGIN_LABEL_FONT, field_size=LOGIN_FIELD)
        self.password_input.input.setStyleSheet("border: none; background: transparent; padding: 0 8px 0 16px;")

        self.message_label = helpers.make_message_label()
        self.form_layout.addWidget(self.message_label)

        # Tombol Masuk standar (sama persis dengan tombol Masuk di halaman user)
        self.login_button = LoadingButton("Masuk")
        self.login_button.setStyleSheet(f"""
QPushButton {{
    background-color: {config.COLOR_PRIMARY}; color: white; border: none;
    border-radius: 10px; padding: 0 16px; font-size: {sizes.LOGIN_BUTTON_FONT}px; font-weight: bold;
}}
QPushButton:hover {{ background-color: {config.COLOR_PRIMARY_HOVER}; }}
QPushButton:disabled {{ background-color: {config.COLOR_PRIMARY_HOVER}; color: rgba(255, 255, 255, 210); }}
""")
        self.login_button.setFixedSize(sizes.LOGIN_FIELD_WIDTH, sizes.LOGIN_FIELD_HEIGHT)
        self.login_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.form_layout.addWidget(self.login_button, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.login_button.clicked.connect(self.handle_login)

    def handle_login(self):
        email = self.email_input.text().strip()
        password = self.password_input.text()

        if email == "" or password == "":
            helpers.show_error(self.message_label, "Mohon lengkapi semua data terlebih dahulu.")
            return

        boleh, sisa_detik = keamanan_akun.cek_boleh_login(email)
        if not boleh:
            helpers.show_error(self.message_label, keamanan_akun.pesan_kunci(sisa_detik))
            return

        self.login_button.start_loading("Memproses...")

        def _do_auth():
            try:
                user = data_store.find_user(email, password)
                if not user:
                    terkunci, sisa_coba, durasi = keamanan_akun.catat_gagal(email)
                    self.login_button.stop_loading()
                    if terkunci:
                        helpers.show_error(self.message_label, keamanan_akun.pesan_kunci(durasi))
                    else:
                        helpers.show_error(self.message_label, f"Email atau password salah. Sisa percobaan: {sisa_coba} kali.")
                    return

                # Verifikasi hak akses administrator
                if not hak_akses.adalah_admin(email):
                    keamanan_akun.catat_gagal(email)
                    self.login_button.stop_loading()
                    helpers.show_error(self.message_label, "Akses ditolak: Akun ini tidak memiliki hak administrator.")
                    return

                keamanan_akun.catat_berhasil(email)
                self.login_button.stop_loading()
                self.admin_login_success.emit(user)
            except Exception as e:
                self.login_button.stop_loading()
                helpers.show_error(self.message_label, penanganan_error.laporkan(e, "login admin"))

        QTimer.singleShot(250, _do_auth)

    def on_show(self):
        self.email_input.clear()
        self.password_input.clear()
        self.message_label.setText("")
        self.login_button.stop_loading()
