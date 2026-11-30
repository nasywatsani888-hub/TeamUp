# views/admin_review_detail_page.py — Halaman Detail Tinjauan Lomba Administrator
import os
from datetime import datetime
from PySide6.QtCore import Qt, Signal, QUrl
from PySide6.QtGui import QColor, QPixmap, QPainter, QPainterPath, QPen, QDesktopServices
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, 
                               QLabel, QPushButton, QFrame, QDialog)
import config
import penanganan_error
import data_store
import file_storage
from database import repository
from views.admin_sidebar import AdminSidebar
from views.admin_verification_page import resolve_poster_path
from views.admin_dialogs import AdminModalDialog, show_toast


logger = penanganan_error.dapatkan_logger("admin_review_detail")


def make_image_icon(size=32, color="#64748B"):
    """Ikon gambar foto/poster."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(color), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    # Kotak luar
    p.drawRoundedRect(3, 4, size - 6, size - 8, 4, 4)
    # Gunung / segitiga dalam
    path = QPainterPath()
    path.moveTo(6, 22)
    path.lineTo(13, 14)
    path.lineTo(18, 19)
    path.lineTo(22, 15)
    path.lineTo(26, 22)
    p.drawPath(path)
    # Lingkaran matahari
    p.drawEllipse(19, 8, 4, 4)
    p.end()
    lbl = QLabel()
    lbl.setPixmap(pm)
    lbl.setStyleSheet("background: transparent;")
    return lbl


def make_pdf_icon(size=32, color="#64748B"):
    """Ikon dokumen surat resmi (PDF)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(color), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    # Garis tepi dokumen terlipat
    path = QPainterPath()
    path.moveTo(6, 4)
    path.lineTo(19, 4)
    path.lineTo(26, 11)
    path.lineTo(26, 28)
    path.lineTo(6, 28)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(19, 4, 19, 11)
    p.drawLine(19, 11, 26, 11)
    p.end()
    lbl = QLabel()
    lbl.setPixmap(pm)
    lbl.setStyleSheet("background: transparent;")
    return lbl


class PosterPreviewDialog(QDialog):
    """Dialog modal untuk melihat pratinjau poster lomba ukuran penuh (sesuai desain acuan)."""
    def __init__(self, poster_path, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Pratinjau Poster Lomba")
        self.setModal(True)
        self.setStyleSheet("background-color: rgba(15, 23, 42, 0.85);")
        self.resize(520, 680)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        lbl_img = QLabel()
        lbl_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if poster_path and os.path.exists(poster_path):
            pm = QPixmap(poster_path)
            if not pm.isNull():
                scaled = pm.scaled(480, 600, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                lbl_img.setPixmap(scaled)
        if not lbl_img.pixmap():
            lbl_img.setText("Gambar poster tidak dapat dimuat.")
            lbl_img.setStyleSheet("color: white; font-size: 14px;")

        layout.addWidget(lbl_img)

        btn_tutup = QPushButton("Tutup Pratinjau")
        btn_tutup.setMinimumHeight(36)
        btn_tutup.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_tutup.setStyleSheet("""
QPushButton {
    background-color: white; color: #0F172A; font-weight: bold; font-size: 13px;
    border-radius: 18px; padding: 0 24px; border: none;
}
QPushButton:hover { background-color: #E2E8F0; }
""")
        btn_tutup.clicked.connect(self.accept)
        layout.addWidget(btn_tutup, alignment=Qt.AlignmentFlag.AlignCenter)


class AdminReviewDetailPage(QWidget):
    back_clicked = Signal()
    action_completed = Signal()
    dashboard_clicked = Signal()
    riwayat_clicked = Signal()
    logout_clicked = Signal()
    bantuan_clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setStyleSheet("background-color: #FFFFFF;")
        self.current_post = None

        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Sidebar (Aktif pada menu "Antrian Verifikasi")
        self.sidebar = AdminSidebar(active_menu="antrian")
        self.sidebar.dashboard_clicked.connect(self.dashboard_clicked.emit)
        self.sidebar.antrian_clicked.connect(self.back_clicked.emit)
        self.sidebar.riwayat_clicked.connect(self.riwayat_clicked.emit)
        self.sidebar.logout_clicked.connect(self.logout_clicked.emit)
        self.sidebar.bantuan_clicked.connect(self.bantuan_clicked.emit)
        root_layout.addWidget(self.sidebar)

        # 2. Konten Utama (Kanan)
        content_area = QWidget()
        content_area.setStyleSheet("background-color: #FFFFFF;")
        content_layout = QVBoxLayout(content_area)
        content_layout.setContentsMargins(36, 28, 36, 28)
        content_layout.setSpacing(18)

        # Tombol Kembali
        btn_back = QPushButton("← Kembali ke Antrian")
        btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_back.setStyleSheet("""
QPushButton {
    background: transparent; color: #0284C7; font-size: 13px; font-weight: bold; border: none; text-align: left;
}
QPushButton:hover { text-decoration: underline; color: #0369A1; }
""")
        btn_back.clicked.connect(self.back_clicked.emit)
        content_layout.addWidget(btn_back)

        # Judul & Meta Lomba
        self.lbl_judul = QLabel("Lomba UI/UX Nasional 2026")
        self.lbl_judul.setStyleSheet("font-size: 26px; font-weight: 800; color: #0A3981; background: transparent;")
        content_layout.addWidget(self.lbl_judul)

        self.lbl_meta = QLabel("Diajukan oleh Rangga Saputra   •   2 jam lalu")
        self.lbl_meta.setStyleSheet("font-size: 13px; color: #475569; background: transparent;")
        content_layout.addWidget(self.lbl_meta)
        content_layout.addSpacing(6)

        # Detail Isian Lomba (Kategori, Deadline, Deskripsi)
        detail_box = QVBoxLayout()
        detail_box.setSpacing(14)

        # Kategori
        lbl_kat_head = QLabel("Kategori")
        lbl_kat_head.setStyleSheet("font-size: 13px; color: #1E293B; font-weight: 600; background: transparent;")
        detail_box.addWidget(lbl_kat_head)

        self.lbl_kategori = QLabel("UI/UX Design")
        self.lbl_kategori.setStyleSheet("font-size: 15px; font-weight: 800; color: #0A3981; background: transparent;")
        detail_box.addWidget(self.lbl_kategori)

        # Deadline
        lbl_dl_head = QLabel("Deadline daftar")
        lbl_dl_head.setStyleSheet("font-size: 13px; color: #1E293B; font-weight: 600; background: transparent;")
        detail_box.addWidget(lbl_dl_head)

        self.lbl_deadline = QLabel("5 Oktober 2026")
        self.lbl_deadline.setStyleSheet("font-size: 15px; font-weight: 800; color: #0A3981; background: transparent;")
        detail_box.addWidget(self.lbl_deadline)

        # Deskripsi
        lbl_desk_head = QLabel("Deskripsi")
        lbl_desk_head.setStyleSheet("font-size: 13px; color: #1E293B; font-weight: 600; background: transparent;")
        detail_box.addWidget(lbl_desk_head)

        self.lbl_deskripsi = QLabel("Kompetisi merancang UI/UX aplikasi untuk mahasiswa se-Indonesia, diselenggarakan oleh HIMTI-ITB.")
        self.lbl_deskripsi.setWordWrap(True)
        self.lbl_deskripsi.setStyleSheet("font-size: 14px; font-weight: 700; color: #0A3981; background: transparent; line-height: 140%;")
        detail_box.addWidget(self.lbl_deskripsi)

        content_layout.addLayout(detail_box)
        content_layout.addSpacing(10)

        # Bagian Berkas Lampiran (Poster Lomba & Surat Resmi)
        attach_row = QHBoxLayout()
        attach_row.setSpacing(16)

        # Box 1: Poster Lomba (Dapat diklik untuk pratinjau penuh)
        self.box_poster = QFrame()
        self.box_poster.setMinimumHeight(95)
        self.box_poster.setCursor(Qt.CursorShape.PointingHandCursor)
        self.box_poster.setStyleSheet("""
QFrame {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 12px;
}
QFrame:hover {
    border: 1.5px solid #0284C7;
    background-color: #F8FAFC;
}
""")
        b_p_layout = QVBoxLayout(self.box_poster)
        b_p_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        b_p_layout.setSpacing(6)
        b_p_layout.addWidget(make_image_icon(32), alignment=Qt.AlignmentFlag.AlignCenter)
        lbl_p_text = QLabel("Poster Lomba")
        lbl_p_text.setStyleSheet("font-size: 12px; font-weight: 600; color: #334155; border: none; background: transparent;")
        b_p_layout.addWidget(lbl_p_text, alignment=Qt.AlignmentFlag.AlignCenter)
        self.box_poster.mousePressEvent = lambda e: self._buka_pratinjau_poster()
        attach_row.addWidget(self.box_poster)

        # Box 2: Surat Resmi
        self.box_doc = QFrame()
        self.box_doc.setMinimumHeight(95)
        self.box_doc.setCursor(Qt.CursorShape.PointingHandCursor)
        self.box_doc.setStyleSheet("""
QFrame {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 12px;
}
QFrame:hover {
    border: 1.5px solid #0284C7;
    background-color: #F8FAFC;
}
""")
        b_d_layout = QVBoxLayout(self.box_doc)
        b_d_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        b_d_layout.setSpacing(6)
        b_d_layout.addWidget(make_pdf_icon(32), alignment=Qt.AlignmentFlag.AlignCenter)
        lbl_d_text = QLabel("Surat Resmi")
        lbl_d_text.setStyleSheet("font-size: 12px; font-weight: 600; color: #334155; border: none; background: transparent;")
        b_d_layout.addWidget(lbl_d_text, alignment=Qt.AlignmentFlag.AlignCenter)
        self.box_doc.mousePressEvent = lambda e: self._buka_surat_resmi()
        attach_row.addWidget(self.box_doc)

        content_layout.addLayout(attach_row)
        content_layout.addStretch()

        # 3 Tombol Aksi Verifikasi (Setujui, Minta revisi, Tolak)
        action_row = QHBoxLayout()
        action_row.setSpacing(16)

        # Tombol Setujui (Hijau)
        btn_setujui = QPushButton("Setujui")
        btn_setujui.setMinimumHeight(42)
        btn_setujui.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_setujui.setStyleSheet("""
QPushButton {
    background-color: #2E9D53; color: white; font-size: 14px; font-weight: bold;
    border-radius: 10px; border: none;
}
QPushButton:hover { background-color: #238644; }
""")
        btn_setujui.clicked.connect(self._handle_setujui)
        action_row.addWidget(btn_setujui)

        # Tombol Minta Revisi (Kuning / Oranye)
        btn_revisi = QPushButton("Minta revisi")
        btn_revisi.setMinimumHeight(42)
        btn_revisi.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_revisi.setStyleSheet("""
QPushButton {
    background-color: #F59E0B; color: white; font-size: 14px; font-weight: bold;
    border-radius: 10px; border: none;
}
QPushButton:hover { background-color: #D97706; }
""")
        btn_revisi.clicked.connect(self._handle_revisi)
        action_row.addWidget(btn_revisi)

        # Tombol Tolak (Merah)
        btn_tolak = QPushButton("Tolak")
        btn_tolak.setMinimumHeight(42)
        btn_tolak.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_tolak.setStyleSheet("""
QPushButton {
    background-color: #DC2626; color: white; font-size: 14px; font-weight: bold;
    border-radius: 10px; border: none;
}
QPushButton:hover { background-color: #B91C1C; }
""")
        btn_tolak.clicked.connect(self._handle_tolak)
        action_row.addWidget(btn_tolak)

        content_layout.addLayout(action_row)

        root_layout.addWidget(content_area, 1)

    def load_post(self, post):
        """Memuat data spesifik postingan lomba untuk ditinjau."""
        self.current_post = post
        self.lbl_judul.setText(post.get("judul", "Lomba Tanpa Judul"))
        
        pembuat = post.get("pembuat") or "Pengguna"
        waktu_str = "2 jam lalu"
        dibuat = post.get("dibuat_pada")
        if dibuat:
            try:
                dt = datetime.strptime(dibuat.split(".")[0], "%Y-%m-%d %H:%M:%S")
                jam_lalu = int((datetime.now() - dt).total_seconds() // 3600)
                if jam_lalu >= 24:
                    waktu_str = f"{jam_lalu // 24} hari lalu"
                elif jam_lalu >= 1:
                    waktu_str = f"{jam_lalu} jam lalu"
                else:
                    menit = max(1, int((datetime.now() - dt).total_seconds() // 60))
                    waktu_str = f"{menit} menit lalu"
            except ValueError:
                logger.warning("Review admin: format dibuat_pada tidak dikenali: %r", dibuat)
        self.lbl_meta.setText(f"Diajukan oleh {pembuat}   •   {waktu_str}")

        self.lbl_kategori.setText(post.get("kategori") or "Umum")
        
        tenggat = post.get("tenggat_lomba")
        if tenggat:
            self.lbl_deadline.setText(str(tenggat))
        else:
            self.lbl_deadline.setText("Belum ditentukan")

        self.lbl_deskripsi.setText(post.get("deskripsi") or "Tidak ada deskripsi rinci.")

    def _buka_pratinjau_poster(self):
        if not self.current_post:
            return
        path = resolve_poster_path(self.current_post)
        dlg = PosterPreviewDialog(path, parent=self)
        dlg.exec()

    def _buka_surat_resmi(self):
        if not self.current_post:
            return
        dokumen = self.current_post.get("dokumen") or ""
        if dokumen:
            unggah_path = os.path.join(file_storage.folder_jenis("dokumen"), dokumen)
            if os.path.exists(unggah_path):
                QDesktopServices.openUrl(QUrl.fromLocalFile(unggah_path))
                return
        nama_tampil = dokumen or "surat_resmi.pdf"
        dlg = AdminModalDialog(
            mode="info",
            title="Dokumen Surat Resmi",
            subtitle="Lampiran verifikasi penyelenggara",
            message=f"Berkas lampiran: {nama_tampil}\n\nDokumen resmi dari penyelenggara lomba telah tersedia dalam data pengajuan.",
            confirm_text="Tutup",
            cancel_text="",
            parent=self.window()
        )
        dlg.exec()

    def _handle_setujui(self):
        if not self.current_post:
            return
        judul = self.current_post.get("judul", "")
        dlg = AdminModalDialog(
            mode="setujui",
            title="Konfirmasi Persetujuan",
            subtitle="Publikasikan lomba ke beranda",
            message=f"Apakah Anda yakin ingin MENYETUJUI pengajuan lomba “{judul}”?\nLomba akan langsung tampil aktif dan dapat dilihat oleh seluruh pengguna.",
            confirm_text="Ya, Setujui",
            cancel_text="Batal",
            parent=self.window()
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            try:
                current_admin = data_store.current_user.get("email") if data_store.current_user else "admin@teamup.com"
                repository.putuskan_postingan(
                    self.current_post["id"],
                    "Disetujui",
                    oleh=current_admin
                )
                show_toast(self, "Lomba Berhasil Disetujui!", f"“{judul}” kini aktif di beranda pengguna.", kind="setujui")
                self.action_completed.emit()
            except Exception as e:
                show_toast(self, "Gagal Menyetujui", str(e), kind="tolak")

    def _handle_revisi(self):
        if not self.current_post:
            return
        judul = self.current_post.get("judul", "")
        dlg = AdminModalDialog(
            mode="revisi",
            title="Minta Revisi Lomba",
            subtitle="Berikan catatan bagian yang perlu diperbaiki pengunggah",
            placeholder="Contoh: Mohon perjelas tanggal pelaksanaan dan perbarui poster lomba resolusi tinggi.",
            default_text="Mohon perjelas tanggal pelaksanaan dan perbarui poster lomba resolusi tinggi.",
            confirm_text="Kirim Catatan",
            cancel_text="Batal",
            parent=self.window()
        )
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_text:
            try:
                current_admin = data_store.current_user.get("email") if data_store.current_user else "admin@teamup.com"
                repository.putuskan_postingan(
                    self.current_post["id"],
                    "Revisi",
                    catatan_admin=dlg.result_text,
                    oleh=current_admin
                )
                show_toast(self, "Catatan Revisi Terkirim!", f"Permintaan revisi untuk “{judul}” telah diteruskan.", kind="revisi")
                self.action_completed.emit()
            except Exception as e:
                show_toast(self, "Gagal Mengirim Revisi", str(e), kind="tolak")

    def _handle_tolak(self):
        if not self.current_post:
            return
        judul = self.current_post.get("judul", "")
        dlg = AdminModalDialog(
            mode="tolak",
            title="Tolak Pengajuan Lomba",
            subtitle="Berikan alasan penolakan kompetisi ini",
            placeholder="Contoh: Informasi lomba tidak valid atau tidak memenuhi syarat.",
            default_text="Informasi lomba tidak valid atau tidak memenuhi syarat.",
            confirm_text="Tolak Lomba",
            cancel_text="Batal",
            parent=self.window()
        )
        if dlg.exec() == QDialog.DialogCode.Accepted and dlg.result_text:
            try:
                current_admin = data_store.current_user.get("email") if data_store.current_user else "admin@teamup.com"
                repository.putuskan_postingan(
                    self.current_post["id"],
                    "Ditolak",
                    alasan_singkat=dlg.result_text,
                    oleh=current_admin
                )
                show_toast(self, "Pengajuan Ditolak", f"Lomba “{judul}” telah ditolak dan dicatat di riwayat.", kind="tolak")
                self.action_completed.emit()
            except Exception as e:
                show_toast(self, "Gagal Menolak", str(e), kind="tolak")
