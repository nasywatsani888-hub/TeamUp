# views/admin_sidebar.py — Komponen Bilah Sisi (Sidebar) Panel Administrator
import os
from PySide6.QtCore import Qt, Signal, QPointF
from PySide6.QtGui import QColor, QPixmap, QPainter, QPen, QPainterPath, QIcon
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, 
                               QLabel, QPushButton, QFrame)
import config
import helpers


def make_logout_icon(size=16, color="#0F2E6B"):
    """Ikon keluar (pintu + panah keluar) berwarna gelap."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    p.drawLine(8, 3, 3, 3)
    p.drawLine(3, 3, 3, 13)
    p.drawLine(3, 13, 8, 13)
    p.drawLine(6, 8, 13, 8)
    p.drawLine(10, 5, 13, 8)
    p.drawLine(10, 11, 13, 8)
    p.end()
    return QIcon(pm)


def make_phone_icon(size=16, color="#0F2E6B"):
    """Ikon telepon monokrom rapi untuk tombol bantuan."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(color), 1.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    path = QPainterPath()
    path.moveTo(4, 3)
    path.lineTo(6, 3)
    path.lineTo(7, 5)
    path.lineTo(5.5, 6.5)
    path.cubicTo(6.5, 8.5, 8.5, 10.5, 10.5, 11.5)
    path.lineTo(12, 10)
    path.lineTo(14, 11)
    path.lineTo(14, 13)
    path.cubicTo(9, 14, 3, 8, 3, 3)
    p.drawPath(path)
    p.end()
    return QIcon(pm)


class AdminSidebar(QFrame):
    dashboard_clicked = Signal()
    antrian_clicked = Signal()
    riwayat_clicked = Signal()
    logout_clicked = Signal()
    bantuan_clicked = Signal()

    def __init__(self, active_menu="dashboard"):
        super().__init__()
        self.setMinimumWidth(215)
        self.setMaximumWidth(260)
        self.setStyleSheet("background-color: #8CC63F; border: none;")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 22, 18, 22)
        layout.setSpacing(14)

        # Logo TeamUp (langsung di latar hijau)
        logo_box = QWidget()
        logo_box.setStyleSheet("background: transparent;")
        l_row = QHBoxLayout(logo_box)
        l_row.setContentsMargins(0, 0, 0, 0)
        l_row.setSpacing(8)

        if os.path.exists(os.path.join(config.ASSETS_DIR, "logo.png")):
            l_icon = helpers.make_image("logo.png", 46)
            l_icon.setStyleSheet("background: transparent;")
            l_row.addWidget(l_icon)

        t_box = QWidget()
        t_box.setStyleSheet("background: transparent;")
        tl = QVBoxLayout(t_box)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(2)

        l_name = QLabel('<span style="color:#005288;">Team</span><span style="color:#029BE5;">Up</span>')
        l_name.setStyleSheet("font-size: 24px; font-weight: 800; background: transparent;")

        l_tag = QLabel("FIND YOUR PEOPLE, BUILD<br>YOUR TEAM")
        l_tag.setStyleSheet("font-size: 6.5px; font-weight: bold; color: #FFFFFF; background: transparent; line-height: 110%;")

        tl.addWidget(l_name)
        tl.addWidget(l_tag)
        l_row.addWidget(t_box)
        layout.addWidget(logo_box)

        layout.addSpacing(16)

        # Menu 1: Dashboard
        self.btn_dashboard = self._buat_tombol_menu("Dashboard", active_menu == "dashboard")
        self.btn_dashboard.clicked.connect(self.dashboard_clicked.emit)
        layout.addWidget(self.btn_dashboard)

        # Menu 2: Antrian Verifikasi
        self.btn_antrian = self._buat_tombol_menu("Antrian Verifikasi", active_menu == "antrian")
        self.btn_antrian.clicked.connect(self.antrian_clicked.emit)
        layout.addWidget(self.btn_antrian)

        # Menu 3: Riwayat
        self.btn_riwayat = self._buat_tombol_menu("Riwayat", active_menu == "riwayat")
        self.btn_riwayat.clicked.connect(self.riwayat_clicked.emit)
        layout.addWidget(self.btn_riwayat)

        layout.addStretch()

        # Tombol Keluar
        self.btn_keluar = QPushButton("Keluar")
        self.btn_keluar.setIcon(make_logout_icon(16, "#0F2E6B"))
        self.btn_keluar.setMinimumHeight(38)
        self.btn_keluar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_keluar.setStyleSheet("""
QPushButton {
    background-color: #FFFFFF; color: #0F172A; font-weight: bold; font-size: 13px;
    border-radius: 19px; border: none; padding-left: 12px;
}
QPushButton:hover { background-color: #FEE2E2; color: #DC2626; }
""")
        self.btn_keluar.clicked.connect(self.logout_clicked.emit)
        layout.addWidget(self.btn_keluar)

        # Tombol Pusat Bantuan
        self.btn_bantuan = QPushButton("Pusat Bantuan")
        self.btn_bantuan.setIcon(make_phone_icon(16, "#0F2E6B"))
        self.btn_bantuan.setMinimumHeight(38)
        self.btn_bantuan.setCursor(Qt.CursorShape.PointingHandCursor)
        if active_menu == "bantuan":
            self.btn_bantuan.setStyleSheet("""
QPushButton {
    background-color: #FFB300; color: #0F172A; font-weight: bold; font-size: 13px;
    border-radius: 19px; border: none; padding-left: 12px;
}
""")
        else:
            self.btn_bantuan.setStyleSheet("""
QPushButton {
    background-color: #FFFFFF; color: #0F172A; font-weight: bold; font-size: 13px;
    border-radius: 19px; border: none; padding-left: 12px;
}
QPushButton:hover { background-color: #F1F5F9; }
""")
        self.btn_bantuan.clicked.connect(self.bantuan_clicked.emit)
        layout.addWidget(self.btn_bantuan)

    def _buat_tombol_menu(self, judul, is_active):
        btn = QPushButton(judul)
        btn.setMinimumHeight(40)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if is_active:
            btn.setStyleSheet("""
QPushButton {
    background-color: #FFB300; color: #0F172A; font-weight: bold; font-size: 14px;
    border-radius: 20px; border: none;
}
""")
        else:
            btn.setStyleSheet("""
QPushButton {
    background-color: #FFFFFF; color: #0F172A; font-weight: bold; font-size: 13px;
    border-radius: 20px; border: none;
}
QPushButton:hover { background-color: #F1F5F9; }
""")
        return btn
