# views/admin_dashboard_page.py — Halaman Beranda / Dashboard Administrator
import os
from PySide6.QtCore import Qt, Signal, QPointF
from PySide6.QtGui import QColor, QPixmap, QPainter, QPen, QPainterPath, QIcon
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, 
                               QLabel, QPushButton, QFrame, QGraphicsDropShadowEffect)
import config
import helpers
import styles
from database import db


def make_clock_icon(size=18, color="#37C65A"):
    """Ikon lingkaran jam hijau untuk judul Aktivitas Terbaru."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 1.8)
    p.setPen(pen)
    p.drawEllipse(1, 1, size - 2, size - 2)
    c = size / 2.0
    p.drawLine(QPointF(c, c), QPointF(c, 4))
    p.drawLine(QPointF(c, c), QPointF(c + 4, c + 2))
    p.end()
    lbl = QLabel()
    lbl.setPixmap(pm)
    lbl.setStyleSheet("background: transparent;")
    return lbl


def make_logout_icon(size=16, color="#0F2E6B"):
    """Ikon keluar (pintu + panah keluar) berwarna gelap."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 1.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    p.setPen(pen)
    # Bingkai pintu
    p.drawLine(8, 3, 3, 3)
    p.drawLine(3, 3, 3, 13)
    p.drawLine(3, 13, 8, 13)
    # Panah ke kanan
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


class StatCard(QFrame):
    def __init__(self, title, count_text, bar_color):
        super().__init__()
        self.setFixedHeight(95)
        self.setStyleSheet("""
QFrame#CardFrame {
    background-color: #DEF0CA;
    border-radius: 16px;
    border: none;
}
""")
        self.setObjectName("CardFrame")

        # Bayangan halus di bawah kartu sesuai desain
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(10)
        shadow.setColor(QColor(0, 0, 0, 15))
        shadow.setOffset(0, 2)
        self.setGraphicsEffect(shadow)

        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 16, 0)
        main_layout.setSpacing(8)

        # Garis aksen kiri berwarna
        bar = QFrame()
        bar.setFixedWidth(8)
        bar.setStyleSheet(f"""
background-color: {bar_color};
border-top-left-radius: 16px;
border-bottom-left-radius: 16px;
border-top-right-radius: 0px;
border-bottom-right-radius: 0px;
""")
        main_layout.addWidget(bar)

        content = QVBoxLayout()
        content.setContentsMargins(8, 12, 8, 12)
        content.setSpacing(4)
        content.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.lbl_title = QLabel(title)
        self.lbl_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_title.setStyleSheet("font-size: 13px; font-weight: bold; color: #1E293B; background: transparent;")
        content.addWidget(self.lbl_title)

        self.lbl_count = QLabel(str(count_text))
        self.lbl_count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_count.setStyleSheet("font-size: 32px; font-weight: 800; color: #0F172A; background: transparent;")
        content.addWidget(self.lbl_count)

        main_layout.addLayout(content)

    def set_count(self, count):
        if isinstance(count, int):
            self.lbl_count.setText(f"{count:,}".replace(",", "."))
        else:
            self.lbl_count.setText(str(count))


class AdminDashboardPage(QWidget):
    logout_clicked = Signal()
    antrian_clicked = Signal()
    riwayat_clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setStyleSheet("background-color: #FFFFFF;")

        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # === 1. SIDEBAR KIRI (HIJAU KHAS TEAMUP) ===
        sidebar = QFrame()
        sidebar.setFixedWidth(215)
        sidebar.setStyleSheet("background-color: #8CC63F; border: none;")
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(18, 22, 18, 22)
        sb_layout.setSpacing(14)

        # Logo langsung di atas latar belakang hijau (tanpa kotak putih)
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
        sb_layout.addWidget(logo_box)

        sb_layout.addSpacing(16)

        # Menu: Dashboard (Aktif / Oranye-Kuning)
        self.btn_dashboard = QPushButton("Dashboard")
        self.btn_dashboard.setFixedHeight(40)
        self.btn_dashboard.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_dashboard.setStyleSheet("""
QPushButton {
    background-color: #FFB300; color: #0F172A; font-weight: bold; font-size: 14px;
    border-radius: 20px; border: none;
}
""")
        sb_layout.addWidget(self.btn_dashboard)

        # Menu: Antrian Verifikasi
        self.btn_antrian = QPushButton("Antrian Verifikasi")
        self.btn_antrian.setFixedHeight(40)
        self.btn_antrian.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_antrian.setStyleSheet("""
QPushButton {
    background-color: #FFFFFF; color: #0F172A; font-weight: bold; font-size: 13px;
    border-radius: 20px; border: none;
}
QPushButton:hover { background-color: #F1F5F9; }
""")
        self.btn_antrian.clicked.connect(self.antrian_clicked.emit)
        sb_layout.addWidget(self.btn_antrian)

        # Menu: Riwayat
        self.btn_riwayat = QPushButton("Riwayat")
        self.btn_riwayat.setFixedHeight(40)
        self.btn_riwayat.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_riwayat.setStyleSheet("""
QPushButton {
    background-color: #FFFFFF; color: #0F172A; font-weight: bold; font-size: 13px;
    border-radius: 20px; border: none;
}
QPushButton:hover { background-color: #F1F5F9; }
""")
        self.btn_riwayat.clicked.connect(self.riwayat_clicked.emit)
        sb_layout.addWidget(self.btn_riwayat)

        sb_layout.addStretch()

        # Tombol Keluar
        self.btn_keluar = QPushButton("Keluar")
        self.btn_keluar.setIcon(make_logout_icon(16, "#0F2E6B"))
        self.btn_keluar.setFixedHeight(38)
        self.btn_keluar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_keluar.setStyleSheet("""
QPushButton {
    background-color: #FFFFFF; color: #0F172A; font-weight: bold; font-size: 13px;
    border-radius: 19px; border: none; padding-left: 12px;
}
QPushButton:hover { background-color: #FEE2E2; color: #DC2626; }
""")
        self.btn_keluar.clicked.connect(self.logout_clicked.emit)
        sb_layout.addWidget(self.btn_keluar)

        # Tombol Pusat Bantuan
        self.btn_bantuan = QPushButton("Pusat Bantuan")
        self.btn_bantuan.setIcon(make_phone_icon(16, "#0F2E6B"))
        self.btn_bantuan.setFixedHeight(38)
        self.btn_bantuan.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_bantuan.setStyleSheet("""
QPushButton {
    background-color: #FFFFFF; color: #0F172A; font-weight: bold; font-size: 13px;
    border-radius: 19px; border: none; padding-left: 12px;
}
QPushButton:hover { background-color: #F1F5F9; }
""")
        sb_layout.addWidget(self.btn_bantuan)

        root_layout.addWidget(sidebar)

        # === 2. KONTEN UTAMA (KANAN) ===
        content_area = QWidget()
        content_area.setStyleSheet("background-color: #FFFFFF;")
        content_layout = QVBoxLayout(content_area)
        content_layout.setContentsMargins(36, 28, 36, 28)
        content_layout.setSpacing(20)

        # Header Sapaan
        lbl_welcome = QLabel("Halo, sobat TeamUP!")
        lbl_welcome.setStyleSheet("font-size: 26px; font-weight: 800; color: #0A3981; background: transparent;")
        content_layout.addWidget(lbl_welcome)

        # 4 Kartu Statistik (Disetujui, Menunggu Verifikasi, Ditolak, Total Pengguna)
        stats_row = QHBoxLayout()
        stats_row.setSpacing(16)

        self.card_disetujui = StatCard("Disetujui", 0, "#37C65A")
        self.card_menunggu = StatCard("Menunggu Verifikasi", 0, "#FEBE20")
        self.card_ditolak = StatCard("Ditolak", 0, "#FE0003")
        self.card_users = StatCard("Total Pengguna", 0, "#0678CE")

        stats_row.addWidget(self.card_disetujui)
        stats_row.addWidget(self.card_menunggu)
        stats_row.addWidget(self.card_ditolak)
        stats_row.addWidget(self.card_users)
        content_layout.addLayout(stats_row)

        content_layout.addSpacing(6)

        # Header Aktivitas Terbaru (ikon jam bulat hijau)
        act_header = QHBoxLayout()
        act_header.setSpacing(8)
        act_header.addWidget(make_clock_icon(18, "#37C65A"))
        lbl_act_title = QLabel("Aktivitas Terbaru")
        lbl_act_title.setStyleSheet("font-size: 15px; font-weight: bold; color: #0F172A; background: transparent;")
        act_header.addWidget(lbl_act_title)
        act_header.addStretch()
        content_layout.addLayout(act_header)

        # Container Aktivitas (hijau lembut #DEF0CA sesuai desain)
        self.act_box = QFrame()
        self.act_box.setStyleSheet("background-color: #DEF0CA; border-radius: 16px; border: none;")
        self.act_layout = QVBoxLayout(self.act_box)
        self.act_layout.setContentsMargins(20, 18, 20, 18)
        self.act_layout.setSpacing(12)

        content_layout.addWidget(self.act_box)
        content_layout.addStretch()

        root_layout.addWidget(content_area, 1)

    def on_show(self):
        """Segarkan data statistik dan aktivitas setiap kali halaman ditampilkan."""
        self.refresh_data()

    def refresh_data(self):
        # 1. Update Kartu Statistik
        counts = {"disetujui": 0, "ditangguhkan": 0, "ditolak": 0, "total_user": 0}
        try:
            with db.koneksi() as conn:
                cur = conn.cursor()
                cur.execute("SELECT status, COUNT(*) FROM postingan GROUP BY status;")
                for st, count in cur.fetchall():
                    if st == "Disetujui":
                        counts["disetujui"] = count
                    elif st == "Ditangguhkan":
                        counts["ditangguhkan"] = count
                    elif st == "Ditolak":
                        counts["ditolak"] = count
                cur.execute("SELECT COUNT(*) FROM users;")
                counts["total_user"] = cur.fetchone()[0]
        except Exception:
            pass

        self.card_disetujui.set_count(counts["disetujui"])
        self.card_menunggu.set_count(counts["ditangguhkan"])
        self.card_ditolak.set_count(counts["ditolak"])
        self.card_users.set_count(counts["total_user"])

        # 2. Update Aktivitas Terbaru
        while self.act_layout.count():
            item = self.act_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        activities = []
        try:
            with db.koneksi() as conn:
                cur = conn.cursor()
                cur.execute("""
                    SELECT judul, status, dibuat_pada FROM postingan 
                    WHERE status IN ('Disetujui', 'Ditolak', 'Revisi')
                    ORDER BY dibuat_pada DESC LIMIT 4;
                """)
                rows = cur.fetchall()
                for r in rows:
                    st = r["status"]
                    judul = r["judul"]
                    if st == "Disetujui":
                        activities.append(f"Menyetujui “{judul}”")
                    elif st == "Ditolak":
                        activities.append(f"Menolak “{judul}”")
                    elif st == "Revisi":
                        activities.append(f"Meminta revisi “{judul}”")
        except Exception:
            pass

        if not activities:
            activities = [
                "Menyetujui “UI/UX Nasional 2026”",
                "Menolak “Lomba Essay Ilmiah”",
                "Meminta revisi “Hackthon Kampus 2026”"
            ]

        for act in activities:
            lbl = QLabel(act)
            lbl.setFixedHeight(40)
            lbl.setStyleSheet("""
background-color: #FFFFFF; color: #0F172A; font-weight: 600; font-size: 13px;
border-radius: 20px; padding: 0 20px;
""")
            self.act_layout.addWidget(lbl)
