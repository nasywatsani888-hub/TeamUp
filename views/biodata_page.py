# views/biodata_page.py — halaman Lengkapi Biodata
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtWidgets import (QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QTextEdit, QVBoxLayout, QWidget)
from views.auth_page import AuthPage
from views.loading_button import LoadingButton
import helpers
import data_store
import penanganan_error
import styles
import sizes
import config
import validasi


class BiodataPage(AuthPage):
    biodata_saved = Signal(dict)

    def __init__(self):
        super().__init__()
        self.skills = []

        # Kerapatan layout disesuaikan agar pas di layar tanpa scrolling
        self.form_layout.setSpacing(4)
        self.content_layout.setContentsMargins(20, 2, 20, 2)
        self.right_layout.setContentsMargins(0, 0, 10, 4)

        FIELD_SIZE = (sizes.LOGIN_FIELD_WIDTH, sizes.LOGIN_FIELD_HEIGHT)

        self.add_title("Ayo lengkapi biodata!", title_size=sizes.LOGIN_TITLE_FONT)
        self.form_layout.addSpacing(6)

        input_style = f"""
QLineEdit {{
    background-color: white; border: 1px solid {config.COLOR_BORDER};
    border-radius: 10px; padding: 0 16px;
}}
QLineEdit:focus {{ border: 1px solid {config.COLOR_PRIMARY}; }}
"""
        # Nama Lengkap
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("Nama lengkap Anda")
        self.name_input.setStyleSheet(input_style)
        self.add_field("Nama lengkap", self.name_input, label_size=sizes.LOGIN_LABEL_FONT, field_size=FIELD_SIZE, spacing=4)

        # Username
        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("contoh: AGBell")
        self.username_input.setStyleSheet(input_style)
        self.add_field("Username", self.username_input, label_size=sizes.LOGIN_LABEL_FONT, field_size=FIELD_SIZE, spacing=4)

        # Program studi & Universitas (bersebelahan, total selebar 320px)
        row_box = QWidget()
        row_box.setFixedWidth(sizes.LOGIN_FIELD_WIDTH)
        row = QHBoxLayout(row_box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)

        self.prodi_input = QLineEdit()
        self.prodi_input.setPlaceholderText("Program studi")
        self.prodi_input.setStyleSheet(input_style)
        self.prodi_input.setFixedHeight(sizes.LOGIN_FIELD_HEIGHT)

        self.univ_input = QLineEdit()
        self.univ_input.setPlaceholderText("Universitas")
        self.univ_input.setStyleSheet(input_style)
        self.univ_input.setFixedHeight(sizes.LOGIN_FIELD_HEIGHT)

        for text, widget in (("Program studi", self.prodi_input), ("Universitas", self.univ_input)):
            col = QVBoxLayout()
            col.setContentsMargins(0, 0, 0, 0)
            col.setSpacing(4)
            col.addWidget(helpers.make_label(text, sizes.LOGIN_LABEL_FONT))
            col.addWidget(widget)
            row.addLayout(col)

        self.form_layout.addWidget(row_box, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.form_layout.addSpacing(4)

        # Domisili
        self.domisili_input = QLineEdit()
        self.domisili_input.setPlaceholderText("Kota domisili")
        self.domisili_input.setStyleSheet(input_style)
        self.add_field("Domisili", self.domisili_input, label_size=sizes.LOGIN_LABEL_FONT, field_size=FIELD_SIZE, spacing=4)

        # Bio (opsional)
        bio_box = QWidget()
        bio_box.setFixedWidth(sizes.LOGIN_FIELD_WIDTH)
        bio_layout = QVBoxLayout(bio_box)
        bio_layout.setContentsMargins(0, 0, 0, 0)
        bio_layout.setSpacing(4)
        bio_layout.addWidget(helpers.make_label("Bio (opsional)", sizes.LOGIN_LABEL_FONT))
        self.bio_input = QTextEdit()
        self.bio_input.setFixedHeight(48)
        self.bio_input.setStyleSheet(f"""
QTextEdit {{
    background-color: white; border: 1px solid {config.COLOR_BORDER};
    border-radius: 10px; padding: 6px 12px; font-size: 13px;
}}
QTextEdit:focus {{ border: 1px solid {config.COLOR_PRIMARY}; }}
""")
        bio_layout.addWidget(self.bio_input)
        self.form_layout.addWidget(bio_box, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.form_layout.addSpacing(4)

        # Keahlian (opsional)
        skills_box = QWidget()
        skills_box.setFixedWidth(sizes.LOGIN_FIELD_WIDTH)
        skills_col = QVBoxLayout(skills_box)
        skills_col.setContentsMargins(0, 0, 0, 0)
        skills_col.setSpacing(4)
        skills_col.addWidget(helpers.make_label("Keahlian (opsional)", sizes.LOGIN_LABEL_FONT))

        skills_row = QHBoxLayout()
        skills_row.setContentsMargins(0, 0, 0, 0)
        self.chips_layout = QHBoxLayout()
        self.chips_layout.setContentsMargins(0, 0, 0, 0)
        self.chips_layout.setSpacing(6)
        self.add_skill_button = helpers.make_outline_button("+ Tambah")
        skills_row.addLayout(self.chips_layout)
        skills_row.addWidget(self.add_skill_button)
        skills_row.addStretch()
        skills_col.addLayout(skills_row)
        self.form_layout.addWidget(skills_box, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.message_label = helpers.make_message_label()
        self.form_layout.addWidget(self.message_label)

        # Tombol Simpan & Masuk (selebar 320px seperti Daftar & Masuk)
        self.save_button = LoadingButton("Simpan & Masuk")
        self.save_button.setStyleSheet(f"""
QPushButton {{
    background-color: {config.COLOR_PRIMARY}; color: white; border: none;
    border-radius: 10px; padding: 0 16px; font-size: {sizes.LOGIN_BUTTON_FONT}px; font-weight: bold;
}}
QPushButton:hover {{ background-color: {config.COLOR_PRIMARY_HOVER}; }}
QPushButton:disabled {{ background-color: {config.COLOR_PRIMARY_HOVER}; color: rgba(255, 255, 255, 210); }}
""")
        self.save_button.setFixedSize(*FIELD_SIZE)
        self.save_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.form_layout.addWidget(self.save_button, alignment=Qt.AlignmentFlag.AlignHCenter)

        self.add_skill_button.clicked.connect(self.handle_add_skill)
        self.save_button.clicked.connect(self.handle_save)

    def handle_add_skill(self):
        text, ok = QInputDialog.getText(self, "Tambah Keahlian", "Nama keahlian (mis. UI/UX Design):")
        text = text.strip()
        if ok and text != "" and text not in self.skills:
            self.skills.append(text)
            self.refresh_skills()

    def refresh_skills(self):
        # Kosongkan chip lama, lalu buat ulang dari daftar self.skills
        while self.chips_layout.count():
            item = self.chips_layout.takeAt(0)
            item.widget().deleteLater()
        for skill in self.skills:
            chip = QLabel(skill)
            chip.setStyleSheet(styles.CHIP_STYLE)
            self.chips_layout.addWidget(chip)

    def handle_save(self):
        name = validasi.bersihkan_teks(self.name_input.text())
        username = validasi.bersihkan_teks(self.username_input.text()).lstrip("@")
        prodi = validasi.bersihkan_teks(self.prodi_input.text())
        univ = validasi.bersihkan_teks(self.univ_input.text())
        domisili = validasi.bersihkan_teks(self.domisili_input.text())
        bio = validasi.bersihkan_teks(self.bio_input.toPlainText(), satu_baris=False)

        if name == "" or username == "" or prodi == "" or univ == "" or domisili == "":
            helpers.show_error(self.message_label, "Mohon lengkapi semua data terlebih dahulu.")
            return
        pesan = (validasi.periksa_nama(name) or validasi.periksa_username(username)
                 or validasi.periksa_teks(prodi, "Program studi", "prodi")
                 or validasi.periksa_teks(univ, "Universitas", "universitas")
                 or validasi.periksa_teks(domisili, "Domisili", "domisili")
                 or validasi.periksa_teks(bio, "Bio", "bio"))
        if pesan:
            helpers.show_error(self.message_label, pesan)
            return
        if data_store.username_exists(username, data_store.current_user):
            helpers.show_error(self.message_label, "Username sudah dipakai, coba yang lain.")
            return

        self.save_button.start_loading("Menyimpan...")

        def _do_save():
            user = dict(data_store.current_user)      # salinan: memori baru berubah SETELAH database berhasil menyimpan
            user["nama"] = name
            user["username"] = username
            user["prodi"] = prodi
            user["universitas"] = univ
            user["domisili"] = domisili
            user["bio"] = bio
            user["keahlian"] = list(self.skills)
            try:
                data_store.simpan_profil(user)
                self.save_button.stop_loading()
                self.biodata_saved.emit(user)
            except Exception as e:
                self.save_button.stop_loading()
                helpers.show_error(self.message_label, penanganan_error.laporkan(e, "simpan biodata"))

        QTimer.singleShot(250, _do_save)

    def on_show(self):
        user = data_store.current_user
        self.name_input.setText(user["nama"] if user else "")
        self.username_input.clear()
        self.prodi_input.clear()
        self.univ_input.clear()
        self.domisili_input.clear()
        self.bio_input.clear()
        self.skills = []
        self.refresh_skills()
        self.message_label.setText("")
        self.save_button.stop_loading()
