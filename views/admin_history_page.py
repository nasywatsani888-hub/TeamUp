# views/admin_history_page.py — Halaman Riwayat Verifikasi Administrator
import os
import sqlite3
from datetime import datetime
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, 
                               QLabel, QPushButton, QFrame, QScrollArea)
import penanganan_error
from database import db
from views.admin_sidebar import AdminSidebar
from views.admin_verification_page import make_poster_thumbnail


logger = penanganan_error.dapatkan_logger("admin_history")


class AdminHistoryPage(QWidget):
    dashboard_clicked = Signal()
    antrian_clicked = Signal()
    logout_clicked = Signal()
    bantuan_clicked = Signal()
    tinjau_clicked = Signal(dict)

    def __init__(self):
        super().__init__()
        self.setStyleSheet("background-color: #FFFFFF;")
        self.active_filter = "Semua"

        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Sidebar (Aktif pada menu "Riwayat")
        self.sidebar = AdminSidebar(active_menu="riwayat")
        self.sidebar.dashboard_clicked.connect(self.dashboard_clicked.emit)
        self.sidebar.antrian_clicked.connect(self.antrian_clicked.emit)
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
        self.lbl_title = QLabel("Riwayat Verifikasi")
        self.lbl_title.setStyleSheet("font-size: 26px; font-weight: 800; color: #0A3981; background: transparent;")
        content_layout.addWidget(self.lbl_title)

        self.lbl_subtitle = QLabel("0 lomba menunggu ditinjau")
        self.lbl_subtitle.setStyleSheet("font-size: 13px; font-weight: 600; color: #1E293B; background: transparent;")
        content_layout.addWidget(self.lbl_subtitle)
        content_layout.addSpacing(6)

        # Baris Tab Filter Kapsul (Semua, Ditangguhkan, Disetujui, Revisi, Ditolak, Ditarik)
        self.filter_row = QHBoxLayout()
        self.filter_row.setSpacing(10)
        self.filter_buttons = {}

        for filter_name in ["Semua", "Ditangguhkan", "Disetujui", "Revisi", "Ditolak", "Ditarik"]:
            btn = QPushButton(f"{filter_name} (0)")
            btn.setMinimumHeight(34)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, fn=filter_name: self._set_filter(fn))
            self.filter_buttons[filter_name] = btn
            self.filter_row.addWidget(btn)

        self.filter_row.addStretch()
        content_layout.addLayout(self.filter_row)
        content_layout.addSpacing(10)

        # Area Scroll untuk Daftar Kartu Riwayat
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
        """Segarkan data riwayat saat halaman ditampilkan."""
        self.refresh_data()

    def _set_filter(self, filter_name):
        self.active_filter = filter_name
        self.refresh_data()

    def refresh_data(self):
        # Ambil semua data postingan dari database
        all_items = []
        counts = {"Semua": 0, "Ditangguhkan": 0, "Disetujui": 0, "Revisi": 0, "Ditolak": 0, "Ditarik": 0}
        try:
            with db.koneksi() as conn:
                cur = conn.cursor()
                cur.execute("""
                    SELECT p.*, u.nama AS pembuat, u.email AS email_pembuat
                    FROM postingan p
                    JOIN users u ON u.id = p.user_id
                    ORDER BY p.dibuat_pada DESC;
                """)
                for r in cur.fetchall():
                    item = dict(r)
                    all_items.append(item)
                    st = item.get("status")
                    counts["Semua"] += 1
                    if st in counts:
                        counts[st] += 1
        except sqlite3.Error:
            logger.exception("Riwayat admin: gagal memuat postingan")

        # Perbarui teks tombol filter dan styling
        for fn, btn in self.filter_buttons.items():
            btn.setText(f"{fn} ({counts.get(fn, 0)})")
            if fn == self.active_filter:
                btn.setStyleSheet("""
QPushButton {
    background-color: #006699; color: white; font-weight: bold; font-size: 13px;
    border-radius: 17px; padding: 0 16px; border: none;
}
""")
            else:
                btn.setStyleSheet("""
QPushButton {
    background-color: #FFFFFF; color: #006699; font-weight: bold; font-size: 13px;
    border-radius: 17px; padding: 0 16px; border: 1.5px solid #006699;
}
QPushButton:hover { background-color: #F0F9FF; }
""")

        # Subtitle jumlah ditangguhkan
        pending_count = counts.get("Ditangguhkan", 0)
        self.lbl_subtitle.setText(f"{pending_count} lomba menunggu ditinjau")

        # Bersihkan tampilan kartu lama
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        # Filter item yang akan ditampilkan
        if self.active_filter == "Semua":
            filtered_items = all_items
        else:
            filtered_items = [p for p in all_items if p.get("status") == self.active_filter]

        if not filtered_items:
            empty_lbl = QLabel("Tidak ada unggahan")
            empty_lbl.setStyleSheet("font-size: 26px; font-weight: 700; color: #CBD5E1; padding: 60px 0;")
            empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.list_layout.addWidget(empty_lbl)
            return

        for post in filtered_items:
            card = self._buat_kartu_riwayat(post)
            self.list_layout.addWidget(card)

    def _buat_kartu_riwayat(self, post):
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
                logger.warning("Riwayat admin: format dibuat_pada tidak dikenali: %r", dibuat)

        lbl_meta = QLabel(f"Diajukan oleh {pembuat}   •   {waktu_str}")
        lbl_meta.setStyleSheet("font-size: 13px; color: #475569; border: none; background: transparent;")
        meta_layout.addWidget(lbl_meta)

        layout.addLayout(meta_layout, 1)

        # 3. Badge Status + Tombol Aksi
        status = post.get("status", "Ditangguhkan")
        if status == "Ditangguhkan":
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
        else:
            badge = QLabel(status)
            badge.setMinimumSize(100, 36)
            badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
            if status == "Disetujui":
                badge.setStyleSheet("border: 1.5px solid #37C65A; border-radius: 18px; color: #37C65A; font-weight: bold; font-size: 13px; background: white;")
            elif status == "Revisi":
                badge.setStyleSheet("border: 1.5px solid #FEBE20; border-radius: 18px; color: #D97706; font-weight: bold; font-size: 13px; background: white;")
            elif status == "Ditolak":
                badge.setStyleSheet("border: 1.5px solid #FE0003; border-radius: 18px; color: #DC2626; font-weight: bold; font-size: 13px; background: white;")
            elif status == "Ditarik":
                badge.setStyleSheet("border: 1.5px solid #94A3B8; border-radius: 18px; color: #475569; font-weight: bold; font-size: 13px; background: #F8FAFC;")
            else:
                badge.setStyleSheet("border: 1px solid #CBD5E1; border-radius: 18px; color: #64748B; font-size: 13px; background: white;")
            layout.addWidget(badge)

            btn_detail = QPushButton("Detail")
            btn_detail.setMinimumSize(88, 36)
            btn_detail.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_detail.setStyleSheet("""
QPushButton {
    background-color: #FFFFFF;
    border: 1.5px solid #006699;
    border-radius: 18px;
    color: #006699;
    font-size: 13px;
    font-weight: bold;
}
QPushButton:hover {
    background-color: #F0F9FF;
}
""")
            btn_detail.clicked.connect(lambda checked=False, p=post: self.tinjau_clicked.emit(p))
            layout.addWidget(btn_detail)

        return card
