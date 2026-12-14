# views/post_form_page.py — formulir Unggah Info Lomba (baru) dan Perbaiki Informasi Lomba (revisi)
import os
import time
from datetime import date
from PySide6.QtCore import QDate, QLocale, QPoint, QSize, Qt, Signal
from PySide6.QtWidgets import (QCalendarWidget, QCheckBox, QDateEdit, QDialog, QFileDialog, QFrame,
                               QGridLayout, QHBoxLayout, QLabel, QProgressBar,
                               QLineEdit, QPushButton, QScrollArea, QTextEdit, QVBoxLayout, QWidget)
from views.base_page import BasePage
from views.upload_dialog import DropZone, pola_filter
from views.loading_button import LoadingButton
import config
import data_store
import enkripsi
import file_storage
import helpers
import icons
import penanganan_error
import sizes
import styles
import validasi
import workers


UKURAN_POTONGAN = 1024 * 1024   # berkas disalin per 1 MB supaya progres & pembatalan bisa dicek di sela-sela


def salin_berkas(kontrol, daftar):
    """Dijalankan WORKER (thread lain). daftar = [(sumber, tujuan), ...].
    Menyalin per potongan sambil melapor progres. Kalau dibatalkan / gagal, berkas yang sudah
    terlanjur dibuat dihapus lagi -> tidak ada sampah setengah jadi. Tidak menyentuh widget / data_store.
    Tujuan berakhiran ".enc" (dokumen pendukung) ENKRIPSI saat disimpan, bukan disalin apa adanya."""
    total = sum(os.path.getsize(sumber) for sumber, _ in daftar) or 1
    selesai = 0
    dibuat = []
    berhasil = False
    try:
        for sumber, tujuan in daftar:
            os.makedirs(os.path.dirname(tujuan), exist_ok=True)
            dibuat.append(tujuan)
            if tujuan.endswith(".enc"):
                if kontrol.dibatalkan:
                    return None
                enkripsi.enkripsi_berkas(sumber, tujuan)          # atomik, diproses per 1 MB
                selesai += os.path.getsize(sumber)
                kontrol.laporkan(selesai * 100 // total)
                continue
            with open(sumber, "rb") as masuk, open(tujuan, "wb") as keluar:
                while True:
                    potongan = masuk.read(UKURAN_POTONGAN)
                    if not potongan:
                        break
                    if kontrol.dibatalkan:
                        return None
                    keluar.write(potongan)
                    selesai += len(potongan)
                    kontrol.laporkan(selesai * 100 // total)
        berhasil = True
        return [tujuan for _, tujuan in daftar]
    finally:
        if not berhasil:
            for tujuan in dibuat:
                if os.path.exists(tujuan):
                    os.remove(tujuan)


def nama_tampil(nama):
    """Nama berkas tersimpan -> nama yang enak dibaca user: '1699999_Proposal.pdf.enc' -> 'Proposal.pdf'."""
    if nama.endswith(".enc"):
        nama = nama[:-4]
    awal, _, sisa = nama.partition("_")
    return sisa if awal.isdigit() and sisa else nama


class FileField(QWidget):
    """Kotak 'Tarik atau pilih file' + keterangan format + pesan error.
    Format & ukuran diperiksa di sini (poster: PDF, maksimal 10 MB)."""

    def __init__(self, extensions, max_mb, hint):
        super().__init__()
        self.extensions = extensions
        self.max_mb = max_mb
        self.path = ""       # file baru yang dipilih user
        self.existing = ""   # nama file lama (mode revisi)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.zone = DropZone()
        self.zone.setMinimumHeight(sizes.POST_FORM_FILE_HEIGHT)
        self.zone.text_label.setStyleSheet("font-size: 12px;")
        layout.addWidget(self.zone)
        hint_label = QLabel(hint)
        hint_label.setProperty("role", "hint")
        layout.addWidget(hint_label)
        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet(f"color: {config.COLOR_ERROR}; font-size: 11px;")
        self.error_label.hide()
        layout.addWidget(self.error_label)

        # Signal & Slot: klik kotak -> dialog pilih file; seret file -> langsung diperiksa
        self.zone.clicked.connect(self.handle_browse)
        self.zone.file_chosen.connect(self.handle_file_chosen)

    def handle_browse(self):
        patterns = pola_filter(self.extensions)
        path, _ = QFileDialog.getOpenFileName(self, "Pilih File", "", f"File ({patterns})")
        if path:
            self.handle_file_chosen(path)

    def handle_file_chosen(self, path):
        ok, pesan = file_storage.periksa_berkas(path, self.extensions, self.max_mb)   # format, ukuran, kosong
        if not ok:
            self.show_error(pesan)
            return
        self.error_label.hide()
        self.path = path
        self.zone.text_label.setText(os.path.basename(path))

    def show_error(self, text):
        self.error_label.setText(text)
        self.error_label.show()

    def has_file(self):
        return bool(self.path or self.existing)

    def file_name(self):
        return os.path.basename(self.path) if self.path else self.existing

    def set_existing(self, name):
        self.path = ""
        self.existing = name
        self.error_label.hide()
        self.zone.text_label.setText(nama_tampil(name) if name else "Tarik atau pilih file")

    def clear(self):
        self.set_existing("")


class PostFormPage(BasePage):
    back_clicked = Signal()
    submitted = Signal(int, str)   # (id postingan, mode "baru" / "revisi")

    def __init__(self):
        super().__init__()
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.mode = "baru"
        self.post_id = None
        self.link_awal = ""   # link sebelum diperbaiki (mode revisi)
        self.sedang_mengirim = False   # True selama worker menyalin berkas
        self.token_kirim = None        # penanda pengiriman yang sedang berlaku (untuk mengabaikan hasil yang basi)
        self.worker = None             # worker penyalin berkas milik form ini (agar hanya ini yang dibatalkan)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content.setObjectName("PostForm")
        content.setStyleSheet(styles.POST_FORM_STYLE)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 22, sizes.CONTENT_MARGIN, 28)
        layout.setSpacing(14)
        scroll.setWidget(content)
        self.main_layout.addWidget(scroll)

        # ----- Judul halaman: panah kembali + judul + keterangan -----
        header = QHBoxLayout()
        header.setSpacing(12)
        self.back_button = QPushButton()
        self.back_button.setIcon(icons.make_icon("arrow-left", config.COLOR_NAVY, 24))
        self.back_button.setIconSize(QSize(24, 24))
        self.back_button.setStyleSheet(styles.BACK_BUTTON_STYLE)
        self.back_button.setCursor(Qt.CursorShape.PointingHandCursor)
        header.addWidget(self.back_button, alignment=Qt.AlignmentFlag.AlignTop)
        title_column = QVBoxLayout()
        title_column.setSpacing(2)
        self.title_label = QLabel("Unggah info lomba")
        self.title_label.setStyleSheet(f"font-size: 20px; font-weight: bold; color: {config.COLOR_NAVY};")
        subtitle = QLabel("Postingan akan diunggah setelah diverifikasi")
        subtitle.setStyleSheet("font-size: 11px;")
        title_column.addWidget(self.title_label)
        title_column.addWidget(subtitle)
        header.addLayout(title_column, 1)
        layout.addLayout(header)

        # ----- Dua kolom: Informasi Lomba | Detail pelaksanaan + Verifikasi penyelenggara -----
        columns = QGridLayout()
        columns.setHorizontalSpacing(36)
        columns.setVerticalSpacing(0)
        left = QVBoxLayout()
        left.setSpacing(6)
        right = QVBoxLayout()
        right.setSpacing(6)
        columns.addLayout(left, 0, 0, Qt.AlignmentFlag.AlignTop)
        columns.addLayout(right, 0, 1, Qt.AlignmentFlag.AlignTop)
        columns.setColumnStretch(0, 1)
        columns.setColumnStretch(1, 1)
        layout.addLayout(columns)

        # Kolom kiri
        left.addWidget(self.make_section("Informasi Lomba"))
        left.addWidget(self.make_field_label("Judul Lomba"))
        self.judul_input = QLineEdit()
        self.judul_input.setPlaceholderText("Contoh: Hackathon Kampus 2026")
        left.addWidget(self.judul_input)
        left.addWidget(self.make_field_label("Kategori (bisa pilih lebih dari satu)"))
        kat_grid = QGridLayout()
        kat_grid.setHorizontalSpacing(14)
        kat_grid.setVerticalSpacing(2)
        self.kategori_checks = {}
        for idx, kat in enumerate(data_store.KATEGORI_POSTINGAN):
            cb = QCheckBox(kat.replace("&", "&&"))
            cb.setCursor(Qt.CursorShape.PointingHandCursor)
            self.kategori_checks[kat] = cb
            kat_grid.addWidget(cb, idx // 2, idx % 2)
        left.addLayout(kat_grid)
        self.kategori_lainnya_input = QLineEdit()
        self.kategori_lainnya_input.setPlaceholderText("Tuliskan kategori lainnya (pisahkan dengan koma bila > 1)")
        self.kategori_lainnya_input.hide()
        left.addWidget(self.kategori_lainnya_input)
        self.kategori_checks["Lainnya"].toggled.connect(self._toggle_kategori_lainnya)

        left.addWidget(self.make_field_label("Deskripsi"))
        self.deskripsi_input = QTextEdit()
        self.deskripsi_input.setAcceptRichText(False)
        self.deskripsi_input.setFixedHeight(96)
        self.deskripsi_input.setPlaceholderText("Jelaskan lomba, peserta yang boleh ikut, dan ketentuan tim")
        left.addWidget(self.deskripsi_input)

        left.addWidget(self.make_field_label("Syarat & Ketentuan (opsional)"))
        self.syarat_input = QTextEdit()
        self.syarat_input.setAcceptRichText(False)
        self.syarat_input.setFixedHeight(84)
        self.syarat_input.setPlaceholderText("Tulis satu syarat per baris, misalnya:\nMahasiswa aktif S1/D3\nTim terdiri dari 2-4 orang")
        left.addWidget(self.syarat_input)

        left.addWidget(self.make_field_label("Poster Lomba"))
        ekstensi_teks = ", ".join(ext.lstrip(".").upper() for ext in config.POSTER_EXTENSIONS)
        self.poster_field = FileField(config.POSTER_EXTENSIONS, config.MAX_POSTER_SIZE_MB,
                                      f"Format {ekstensi_teks} • Maksimal {config.MAX_POSTER_SIZE_MB} MB")
        left.addWidget(self.poster_field)
        left.addStretch()

        # Kolom kanan
        right.addWidget(self.make_section("Detail pelaksanaan"))
        dates = QHBoxLayout()
        dates.setSpacing(12)
        tanggal_box, self.tanggal_input = self.make_date_picker()
        tenggat_box, self.tenggat_input = self.make_date_picker()
        for text, widget in (("Tanggal lomba", tanggal_box), ("Tenggat Lomba", tenggat_box)):
            column = QVBoxLayout()
            column.setSpacing(6)
            column.addWidget(self.make_field_label(text))
            column.addWidget(widget)
            dates.addLayout(column, 1)
        right.addLayout(dates)

        self.rentang_tanggal_cb = QCheckBox("Berlangsung beberapa hari")
        self.rentang_tanggal_cb.setCursor(Qt.CursorShape.PointingHandCursor)
        right.addWidget(self.rentang_tanggal_cb)
        self.selesai_container = QWidget()
        selesai_lay = QVBoxLayout(self.selesai_container)
        selesai_lay.setContentsMargins(0, 0, 0, 0)
        selesai_lay.setSpacing(6)
        selesai_lay.addWidget(self.make_field_label("Tanggal Selesai Lomba"))
        selesai_box, self.tanggal_selesai_input = self.make_date_picker()
        selesai_lay.addWidget(selesai_box)
        self.selesai_container.hide()
        right.addWidget(self.selesai_container)
        self.rentang_tanggal_cb.toggled.connect(self.selesai_container.setVisible)
        right.addWidget(self.make_field_label("Link Pendaftaran Resmi"))
        self.link_input = QLineEdit()
        self.link_input.setPlaceholderText("https://...")
        right.addWidget(self.link_input)
        right.addSpacing(10)
        right.addWidget(self.make_section("Verifikasi penyelenggara"))
        right.addWidget(self.make_field_label("Kontak resmi penyelenggara"))
        self.kontak_input = QLineEdit()
        self.kontak_input.setPlaceholderText("Nomor telepon atau email penyelenggara")
        right.addWidget(self.kontak_input)
        right.addWidget(self.make_field_label("Dokumen Pendukung (opsional)"))
        self.dokumen_field = FileField(config.ATTACHMENT_EXTENSIONS, config.MAX_ATTACHMENT_SIZE_MB,
                                       "Surat tugas / bukti resmi • PDF, PNG, JPG • Maksimal "
                                       f"{config.MAX_ATTACHMENT_SIZE_MB} MB")
        right.addWidget(self.dokumen_field)
        right.addStretch()

        # ----- Pesan + tombol kirim -----
        self.message_label = helpers.make_message_label()
        layout.addWidget(self.message_label)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setMinimumWidth(320)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setStyleSheet(styles.POST_PROGRESS_STYLE)
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar, alignment=Qt.AlignmentFlag.AlignHCenter)
        self.submit_button = LoadingButton("Kirim untuk verifikasi")
        self.submit_button.setStyleSheet(styles.POST_BLUE_BUTTON_STYLE)
        self.submit_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.submit_button.setMinimumWidth(320)
        layout.addWidget(self.submit_button, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch()

        # Signal & Slot
        self.back_button.clicked.connect(self.back_clicked)
        self.submit_button.clicked.connect(self.handle_submit)
        self.link_input.textEdited.connect(lambda: self.set_invalid(self.link_input, False))

    # ---------- Pembuat komponen kecil ----------
    def make_section(self, text):
        label = QLabel(text)
        label.setProperty("role", "section")
        return label

    def make_field_label(self, text):
        label = QLabel(text)
        label.setProperty("role", "field")
        return label

    def make_date_edit(self):
        edit = QDateEdit()
        edit.setCalendarPopup(False)
        edit.setButtonSymbols(QDateEdit.ButtonSymbols.NoButtons)
        edit.setFixedHeight(34)
        edit.setLocale(QLocale(QLocale.Language.Indonesian, QLocale.Country.Indonesia))
        edit.setDisplayFormat("d MMMM yyyy")
        edit.setDate(QDate.currentDate())
        return edit

    def make_date_picker(self):
        """QDateEdit + tombol ikon kalender eksplisit supaya mudah diubah di semua tema desktop."""
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        edit = self.make_date_edit()
        btn = QPushButton()
        btn.setIcon(icons.make_icon("calendar", config.COLOR_NAVY, 16))
        btn.setIconSize(QSize(16, 16))
        btn.setFixedSize(34, 34)
        btn.setToolTip("Pilih tanggal dari kalender")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(
            "QPushButton { background-color: #F3F8FD; border: 1px solid #B8C2CC; border-radius: 3px; }"
            "QPushButton:hover { background-color: #E3F1FB; border-color: #0A7BCB; }"
        )
        btn.clicked.connect(lambda _c=False, e=edit, b=btn: self._buka_kalender(e, b))
        row.addWidget(edit, 1)
        row.addWidget(btn)
        return box, edit

    def _buka_kalender(self, edit, anchor):
        popup = QDialog(self, Qt.WindowType.Popup)
        popup.setStyleSheet("""
QDialog { background-color: #FFFFFF; border: 1px solid #CBD6E2; border-radius: 8px; }
QCalendarWidget QWidget { alternate-background-color: #F8FAFC; background-color: #FFFFFF; color: #1F2937; }
QCalendarWidget QWidget#qt_calendar_navigationbar {
    background-color: #0F2E6B; border-top-left-radius: 6px; border-top-right-radius: 6px; padding: 4px;
}
QCalendarWidget QToolButton {
    color: #FFFFFF; font-weight: bold; font-size: 12px; background: transparent; border: none; padding: 4px 8px;
}
QCalendarWidget QToolButton:hover { background-color: rgba(255, 255, 255, 0.18); border-radius: 4px; }
QCalendarWidget QToolButton::menu-indicator { image: none; }
QCalendarWidget QMenu { background-color: #FFFFFF; color: #1F2937; border: 1px solid #CBD6E2; }
QCalendarWidget QSpinBox { background-color: #FFFFFF; color: #0F2E6B; border-radius: 3px; padding: 2px 6px; font-weight: bold; }
QCalendarWidget QAbstractItemView:enabled {
    background-color: #FFFFFF; color: #1F2937;
    selection-background-color: #0A7BCB; selection-color: #FFFFFF;
    font-size: 12px; outline: 0;
}
QCalendarWidget QAbstractItemView:disabled { color: #CBD5E1; }
""")
        lay = QVBoxLayout(popup)
        lay.setContentsMargins(6, 6, 6, 6)
        cal = QCalendarWidget()
        cal.setSelectedDate(edit.date())
        cal.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        cal.setMinimumSize(300, 230)
        cal.setLocale(QLocale(QLocale.Language.Indonesian, QLocale.Country.Indonesia))
        def _pilih(d):
            edit.setDate(d)
            popup.accept()
        cal.clicked.connect(_pilih)
        lay.addWidget(cal)
        popup.adjustSize()
        pos = anchor.mapToGlobal(QPoint(anchor.width() - popup.width(), anchor.height() + 4))
        screen = anchor.screen()
        if screen is not None:
            avail = screen.availableGeometry()
            x = max(avail.left() + 8, min(pos.x(), avail.right() - popup.width() - 8))
            y = max(avail.top() + 8, min(pos.y(), avail.bottom() - popup.height() - 8))
            pos = QPoint(x, y)
        popup.move(pos)
        popup.exec()

    def _toggle_kategori_lainnya(self, checked):
        self.kategori_lainnya_input.setVisible(checked)
        if checked:
            self.kategori_lainnya_input.setFocus()
        else:
            self.kategori_lainnya_input.clear()

    def _set_kategori_terpilih(self, teks):
        for cb in self.kategori_checks.values():
            cb.setChecked(False)
        self.kategori_lainnya_input.clear()
        self.kategori_lainnya_input.hide()
        lainnya = []
        for token in (t.strip() for t in str(teks or "").split(",") if t.strip()):
            if token in self.kategori_checks and token != "Lainnya":
                self.kategori_checks[token].setChecked(True)
            else:
                lainnya.append(token)
        if lainnya:
            self.kategori_checks["Lainnya"].setChecked(True)
            self.kategori_lainnya_input.setText(", ".join(lainnya))
            self.kategori_lainnya_input.show()

    def _get_kategori_terpilih(self):
        hasil = []
        for kat in data_store.KATEGORI_POSTINGAN:
            if not self.kategori_checks[kat].isChecked():
                continue
            if kat == "Lainnya":
                ekstra = validasi.bersihkan_teks(self.kategori_lainnya_input.text())
                if ekstra:
                    hasil.append(ekstra)
            else:
                hasil.append(kat)
        return ", ".join(hasil)

    def _set_tanggal_lomba(self, nilai):
        mulai = QDate.currentDate()
        selesai = mulai
        pakai_rentang = False
        if isinstance(nilai, str) and ".." in nilai:
            bagian = [b.strip() for b in nilai.split("..", 1)]
            try:
                d1 = date.fromisoformat(bagian[0])
                d2 = date.fromisoformat(bagian[1])
                mulai = QDate(d1.year, d1.month, d1.day)
                selesai = QDate(d2.year, d2.month, d2.day)
                pakai_rentang = (d1 != d2)
            except ValueError:
                pass
        elif isinstance(nilai, date):
            mulai = QDate(nilai.year, nilai.month, nilai.day)
            selesai = mulai
        self.tanggal_input.setDate(mulai)
        self.tanggal_selesai_input.setDate(selesai)
        self.rentang_tanggal_cb.setChecked(pakai_rentang)
        self.selesai_container.setVisible(pakai_rentang)

    def set_invalid(self, widget, value):
        """Warnai kolom merah muda (field yang perlu diperbaiki)."""
        widget.setProperty("invalid", value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    # ---------- Dibuka dari Dashboard ----------
    def show_new(self):
        self.mode = "baru"
        self.post_id = None
        self.link_awal = ""
        self.title_label.setText("Unggah info lomba")
        self.submit_button.setText("Kirim untuk verifikasi")
        self.judul_input.clear()
        self._set_kategori_terpilih("")
        self.deskripsi_input.clear()
        self.syarat_input.clear()
        self.poster_field.clear()
        self._set_tanggal_lomba(None)
        self.tenggat_input.setDate(QDate.currentDate())
        self.link_input.clear()
        self.kontak_input.clear()
        self.dokumen_field.clear()
        self.set_invalid(self.link_input, False)
        self.message_label.setText("")

    def show_revision(self, post_id):
        """Isi form dengan data postingan; kolom yang ditandai admin diwarnai merah muda."""
        post = data_store.get_postingan_by_id(post_id)
        self.mode = "revisi"
        self.post_id = post_id
        self.link_awal = post["link"]
        self.title_label.setText("Perbaiki Informasi Lomba")
        self.submit_button.setText("Kirim untuk verifikasi")
        self.judul_input.setText(post["judul"])
        self._set_kategori_terpilih(post["kategori"])
        self.deskripsi_input.setPlainText(post["deskripsi"])
        self.syarat_input.setPlainText(post.get("syarat", ""))
        self.poster_field.set_existing(post["poster"])
        self._set_tanggal_lomba(post["tanggal_lomba"])
        tenggat = post["tenggat_lomba"]
        if isinstance(tenggat, date):
            self.tenggat_input.setDate(QDate(tenggat.year, tenggat.month, tenggat.day))
        self.link_input.setText(post["link"])
        self.kontak_input.setText(post["kontak"])
        self.dokumen_field.set_existing(post["dokumen"])
        self.set_invalid(self.link_input, post["bagian_diperbaiki"] == "link")
        self.message_label.setText("")

    # ---------- Listener ----------
    def handle_submit(self):
        if self.sedang_mengirim:            # klik ganda saat berkas masih disalin: abaikan (jangan mulai worker kedua)
            return
        judul = validasi.bersihkan_teks(self.judul_input.text())
        if self.kategori_checks["Lainnya"].isChecked() and not validasi.bersihkan_teks(self.kategori_lainnya_input.text()):
            helpers.show_error(self.message_label, "Tuliskan nama kategori pada kolom Lainnya terlebih dahulu.")
            return
        kategori = self._get_kategori_terpilih()
        deskripsi = validasi.bersihkan_teks(self.deskripsi_input.toPlainText(), satu_baris=False)
        syarat = validasi.bersihkan_teks(self.syarat_input.toPlainText(), satu_baris=False)
        link = validasi.bersihkan_teks(self.link_input.text())
        kontak = validasi.bersihkan_teks(self.kontak_input.text())

        if not (judul and kategori and deskripsi and link and kontak and self.poster_field.has_file()):
            helpers.show_error(self.message_label, "Mohon lengkapi semua data terlebih dahulu.")
            return
        pesan = (validasi.periksa_teks(judul, "Judul lomba", "judul")
                 or validasi.periksa_teks(kategori, "Kategori", "kategori")
                 or validasi.periksa_teks(deskripsi, "Deskripsi", "deskripsi")
                 or (validasi.periksa_teks(syarat, "Syarat & ketentuan", "syarat") if syarat else "")
                 or validasi.periksa_url(link)                  # hanya https:// (revisi dosen)
                 or validasi.periksa_kontak(kontak))            # nomor telepon ATAU email yang valid
        if pesan:
            helpers.show_error(self.message_label, pesan)
            return
        tgl_mulai = self.tanggal_input.date().toPython()
        if self.rentang_tanggal_cb.isChecked():
            tgl_selesai = self.tanggal_selesai_input.date().toPython()
            if tgl_selesai < tgl_mulai:
                helpers.show_error(self.message_label, "Tanggal selesai lomba tidak boleh lebih awal dari tanggal mulai.")
                return
            tanggal_lomba = (tgl_mulai, tgl_selesai) if tgl_selesai != tgl_mulai else tgl_mulai
        else:
            tanggal_lomba = tgl_mulai
        if self.mode == "revisi" and link == self.link_awal and self.link_input.property("invalid"):
            helpers.show_error(self.message_label,
                               "Link pendaftaran belum diperbaiki. Mohon ubah sesuai catatan admin.")
            return

        # Berkas disalin oleh WORKER di thread lain, jadi jendela tetap bisa digerakkan / tidak "not responding"
        # walau berkasnya besar atau disimpan di disk yang lambat (flashdisk, drive jaringan, iCloud).
        nama_poster, tugas_poster = self.rencanakan_salin(self.poster_field, "poster")
        nama_dokumen, tugas_dokumen = self.rencanakan_salin(self.dokumen_field, "dokumen")
        data = {
            "judul": judul, "kategori": kategori, "deskripsi": deskripsi, "syarat": syarat,
            "tanggal_lomba": tanggal_lomba,
            "tenggat_lomba": self.tenggat_input.date().toPython(),
            "link": link, "kontak": kontak,
            "poster": nama_poster, "dokumen": nama_dokumen,
        }
        daftar = [tugas for tugas in (tugas_poster, tugas_dokumen) if tugas]
        if not daftar:                      # tidak ada berkas baru (mis. perbaikan tanpa ganti poster)
            self.selesaikan(data)
            return
        token = object()
        self.token_kirim = token
        self.set_mengirim(True)
        self.worker = workers.jalankan(
            salin_berkas, daftar,
            saat_progres=self.progress_bar.setValue,
            saat_selesai=lambda _hasil: self.selesaikan(data) if token is self.token_kirim else None,
            saat_galat=lambda pesan: self.gagal_kirim(pesan) if token is self.token_kirim else None)

    def rencanakan_salin(self, field, jenis):
        """Tentukan nama berkas tujuan (tanpa menyalin). jenis = "poster" / "dokumen" (menentukan subfolder
        di folder data aplikasi). Dokumen pendukung diberi akhiran .enc -> dienkripsi oleh salin_berkas.
        Mengembalikan (nama, (sumber, tujuan) atau None)."""
        if not field.path:
            return field.existing, None
        nama_baru = f"{int(time.time())}_{file_storage.nama_aman(os.path.basename(field.path))}"
        if jenis == "dokumen":
            nama_baru += ".enc"
        tujuan = file_storage.path_berkas(jenis, nama_baru)
        return nama_baru, (field.path, tujuan)

    def set_mengirim(self, sibuk):
        """Atur tampilan 'sedang mengirim': tombol dikunci supaya tidak terkirim dobel."""
        self.sedang_mengirim = sibuk
        self.back_button.setEnabled(not sibuk)
        if sibuk:
            self.submit_button.start_loading("Mengirim...")
        else:
            self.submit_button.stop_loading()
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(sibuk)
        if sibuk:
            self.message_label.setText("")

    def selesaikan(self, data):
        """Dipanggil di THREAD UI setelah semua berkas tersalin. Data bersama (data_store) hanya diubah di sini."""
        self.set_mengirim(False)
        try:
            if self.mode == "revisi":
                post = data_store.kirim_ulang_postingan(self.post_id, data)
            else:
                user = data_store.current_user
                data["penyelenggara"] = user["universitas"] if user and user.get("universitas") else "Penyelenggara"
                post = data_store.tambah_postingan(data)
            self.message_label.setText("")
            self.submitted.emit(post["id"], self.mode)
        except Exception as e:
            helpers.show_error(self.message_label, penanganan_error.laporkan(e, "kirim postingan"))

    def gagal_kirim(self, pesan):
        self.set_mengirim(False)
        if pesan != "dibatalkan":
            helpers.show_error(self.message_label, f"Gagal menyimpan berkas ({pesan}). Silakan coba lagi.")

    # Widget Lifecycle: meninggalkan halaman saat pengiriman jalan -> batalkan worker, buang hasilnya
    def on_hide(self):
        if self.sedang_mengirim:
            self.token_kirim = None         # hasil yang menyusul akan diabaikan
            if self.worker is not None:
                self.worker.batalkan()      # hanya worker milik form ini, bukan worker lain (mis. preload)
            self.set_mengirim(False)
