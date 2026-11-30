# views/admin_verification_page.py — Halaman Antrian Verifikasi Administrator
import os
import sqlite3
from datetime import datetime
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap, QPainter, QPainterPath
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, 
                               QLabel, QPushButton, QFrame, QScrollArea)
import config
import penanganan_error
import file_storage
from database import db, repository
from views.admin_sidebar import AdminSidebar


logger = penanganan_error.dapatkan_logger("admin_verification")


def resolve_poster_path(post):
    """Mencari path berkas poster asli kompetisi:
    1. Folder unggahan lokal user (file_storage)
    2. Folder assets/poster/ bawaan aplikasi
    3. Pemetaan cerdas kata kunci judul kompetisi
    """
    poster_dir = os.path.join(config.ASSETS_DIR, "poster")
    unggah_dir = file_storage.folder_jenis("poster")

    poster_nama = post.get("poster") or post.get("gambar") or ""
    if isinstance(poster_nama, list) and poster_nama:
        poster_nama = poster_nama[0]

    if poster_nama:
        for base_dir in (unggah_dir, poster_dir):
            path = os.path.join(base_dir, poster_nama)
            if os.path.exists(path):
                return path
            base = os.path.splitext(poster_nama)[0]
            for ext in (".jpg", ".png", ".jpeg", ".webp"):
                alt = os.path.join(base_dir, base + ext)
                if os.path.exists(alt):
                    return alt

    # 2. Pemetaan cerdas berdasarkan kata kunci judul kompetisi
    judul = (post.get("judul") or "").lower()
    if "ui" in judul or "ux" in judul or "informatic" in judul:
        candidate = os.path.join(poster_dir, "informatic.jpg")
    elif "hackathon" in judul or "kampus" in judul or "zack" in judul:
        candidate = os.path.join(poster_dir, "zackhaton.jpg")
    elif "business" in judul or "case" in judul or "bisnis" in judul:
        candidate = os.path.join(poster_dir, "PST BISNISN LOMBA.jpg")
    elif "essay" in judul or "ilmiah" in judul:
        candidate = os.path.join(poster_dir, "essay.jpg")
    elif "robot" in judul or "code" in judul:
        candidate = os.path.join(poster_dir, "robotik.jpg")
    elif "byteon" in judul or "coding" in judul:
        candidate = os.path.join(poster_dir, "byteon.png")
    else:
        candidate = os.path.join(poster_dir, "informatic.jpg")
    
    if os.path.exists(candidate):
        return candidate
    return ""


def make_poster_thumbnail(post, size=64):
    """Membuat widget thumbnail poster dengan sudut melengkung halus (border-radius 8px)."""
    poster_path = resolve_poster_path(post)
    lbl = QLabel()
    lbl.setFixedSize(size, size)
    lbl.setStyleSheet("border-radius: 8px; border: 1px solid #E2E8F0; background-color: #DEF0CA;")
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    
    if poster_path and os.path.exists(poster_path):
        pm = QPixmap(poster_path)
        if not pm.isNull():
            scaled = pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            out = QPixmap(size, size)
            out.fill(Qt.GlobalColor.transparent)
            painter = QPainter(out)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            path = QPainterPath()
            path.addRoundedRect(0, 0, size, size, 8, 8)
            painter.setClipPath(path)
            x = (size - scaled.width()) // 2
            y = (size - scaled.height()) // 2
            painter.drawPixmap(x, y, scaled)
            painter.end()
            lbl.setPixmap(out)
            return lbl
            
    # Fallback jika berkas belum tersedia
    lbl.setText("POSTER")
    lbl.setStyleSheet("font-size: 10px; font-weight: bold; color: #4D7C0F; background-color: #DEF0CA; border-radius: 8px;")
    return lbl


class AdminVerificationPage(QWidget):
    tinjau_clicked = Signal(dict)
    dashboard_clicked = Signal()
    riwayat_clicked = Signal()
    logout_clicked = Signal()
    bantuan_clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setStyleSheet("background-color: #FFFFFF;")

        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Sidebar (Aktif pada menu "Antrian Verifikasi")
        self.sidebar = AdminSidebar(active_menu="antrian")
        self.sidebar.dashboard_clicked.connect(self.dashboard_clicked.emit)
        self.sidebar.riwayat_clicked.connect(self.riwayat_clicked.emit)
        self.sidebar.logout_clicked.connect(self.logout_clicked.emit)
        self.sidebar.bantuan_clicked.connect(self.bantuan_clicked.emit)
        root_layout.addWidget(self.sidebar)

        # 2. Konten Utama (Kanan)
        content_area = QWidget()
        content_area.setStyleSheet("background-color: #FFFFFF;")
        content_layout = QVBoxLayout(content_area)
        content_layout.setContentsMargins(36, 28, 36, 28)
        content_layout.setSpacing(16)

        # Header Halaman
        self.lbl_title = QLabel("Antrian Verifikasi")
        self.lbl_title.setStyleSheet("font-size: 26px; font-weight: 800; color: #0A3981; background: transparent;")
        content_layout.addWidget(self.lbl_title)

        self.lbl_subtitle = QLabel("0 lomba menunggu ditinjau")
        self.lbl_subtitle.setStyleSheet("font-size: 13px; font-weight: 600; color: #1E293B; background: transparent;")
        content_layout.addWidget(self.lbl_subtitle)
        content_layout.addSpacing(10)

        # Area Scroll untuk Daftar Kartu Antrian
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        self.list_container = QWidget()
        self.list_container.setStyleSheet("background: transparent;")
        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 0, 0)
        self.list_layout.setSpacing(14)
        self.list_layout.setAlignment(Qt.AlignmentFlag.AlignTop)

        scroll.setWidget(self.list_container)
        content_layout.addWidget(scroll, 1)

        root_layout.addWidget(content_area, 1)

    def on_show(self):
        """Muat ulang data antrian setiap kali halaman dibuka."""
        self.refresh_data()

    def refresh_data(self):
        # Bersihkan isi kartu lama
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        # Ambil postingan dengan status 'Ditangguhkan' dari database
        items = []
        gagal_muat = False
        try:
            with db.koneksi() as conn:
                cur = conn.cursor()
                cur.execute("""
                    SELECT p.*, u.nama AS pembuat, u.email AS email_pembuat
                    FROM postingan p
                    JOIN users u ON u.id = p.user_id
                    WHERE p.status = 'Ditangguhkan'
                    ORDER BY p.dibuat_pada DESC;
                """)
                rows = cur.fetchall()
                for r in rows:
                    items.append(dict(r))
        except sqlite3.Error:
            logger.exception("Verifikasi admin: gagal memuat antrian")
            gagal_muat = True

        # Perbarui subtitle jumlah antrian
        count = len(items)
        if count == 0:
            self.lbl_subtitle.setText("Antrian gagal dimuat" if gagal_muat else "Tidak ada lomba yang menunggu ditinjau")
            empty_lbl = QLabel("Antrian verifikasi gagal dimuat. Coba lagi nanti." if gagal_muat
                               else "Belum ada antrian verifikasi saat ini.")
            empty_lbl.setStyleSheet("font-size: 15px; font-weight: 600; color: #94A3B8; padding: 40px 0;")
            empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.list_layout.addWidget(empty_lbl)
            return

        self.lbl_subtitle.setText(f"{count} lomba menunggu ditinjau")

        # Buat kartu untuk setiap kompetisi dalam antrian
        for post in items:
            card = self._buat_kartu_antrian(post)
            self.list_layout.addWidget(card)

    def _buat_kartu_antrian(self, post):
        card = QFrame()
        card.setMinimumHeight(88)
        card.setStyleSheet("""
QFrame {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
}
""")
        layout = QHBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(16)

        # 1. Poster Thumbnail
        poster_widget = make_poster_thumbnail(post, size=64)
        layout.addWidget(poster_widget)

        # 2. Metadata Lomba
        meta_layout = QVBoxLayout()
        meta_layout.setSpacing(4)
        meta_layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        lbl_judul = QLabel(post.get("judul", "Lomba Tanpa Judul"))
        lbl_judul.setStyleSheet("font-size: 15px; font-weight: bold; color: #0A3981; border: none; background: transparent;")
        meta_layout.addWidget(lbl_judul)

        pembuat = post.get("pembuat") or "Pengguna"
        # Hitung waktu pengajuan relatif
        waktu_str = "Baru saja"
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
            except Exception:
                waktu_str = "2 jam lalu"

        lbl_meta = QLabel(f"Diajukan oleh {pembuat}   •   {waktu_str}")
        lbl_meta.setStyleSheet("font-size: 13px; color: #475569; border: none; background: transparent;")
        meta_layout.addWidget(lbl_meta)

        layout.addLayout(meta_layout, 1)

        # 3. Tombol Tinjau
        btn_tinjau = QPushButton("Tinjau")
        btn_tinjau.setMinimumSize(100, 36)
        btn_tinjau.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_tinjau.setStyleSheet("""
QPushButton {
    background-color: #FFFFFF;
    border: 1.5px solid #8CC63F;
    border-radius: 18px;
    color: #4D7C0F;
    font-size: 13px;
    font-weight: bold;
}
QPushButton:hover {
    background-color: #F7FEE7;
    border: 1.5px solid #65A30D;
}
""")
        btn_tinjau.clicked.connect(lambda checked=False, p=post: self.tinjau_clicked.emit(p))
        layout.addWidget(btn_tinjau)

        return card
