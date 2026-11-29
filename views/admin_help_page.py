# views/admin_help_page.py — Halaman Pusat Bantuan Administrator (kartu "Hubungi Kami")
from PySide6.QtCore import Qt, QSize, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication, QFrame, QGraphicsDropShadowEffect,
                               QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget)
import config
import icons
import sizes
import styles
from views.admin_sidebar import AdminSidebar
from views.admin_dialogs import show_toast


def _add_shadow(widget):
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(18)
    shadow.setOffset(0, 4)
    shadow.setColor(QColor(0, 0, 0, 55))
    widget.setGraphicsEffect(shadow)


class AdminHelpPage(QWidget):
    dashboard_clicked = Signal()
    antrian_clicked = Signal()
    riwayat_clicked = Signal()
    logout_clicked = Signal()
    cancel_clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setStyleSheet("background-color: #FFFFFF;")

        root_layout = QHBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # 1. Sidebar (Aktif pada tombol "Pusat Bantuan")
        self.sidebar = AdminSidebar(active_menu="bantuan")
        self.sidebar.dashboard_clicked.connect(self.dashboard_clicked.emit)
        self.sidebar.antrian_clicked.connect(self.antrian_clicked.emit)
        self.sidebar.riwayat_clicked.connect(self.riwayat_clicked.emit)
        self.sidebar.logout_clicked.connect(self.logout_clicked.emit)
        root_layout.addWidget(self.sidebar)

        # 2. Konten Utama (Kanan)
        content_area = QWidget()
        content_area.setStyleSheet("background-color: #FFFFFF;")
        content_layout = QVBoxLayout(content_area)
        content_layout.setContentsMargins(36, 28, 36, 28)
        content_layout.setSpacing(16)

        lbl_title = QLabel("Pusat Bantuan")
        lbl_title.setStyleSheet("font-size: 26px; font-weight: 800; color: #0A3981; background: transparent;")
        content_layout.addWidget(lbl_title)

        # Kartu "Hubungi Kami" di tengah (identik dengan HelpPage User)
        card = QFrame()
        card.setObjectName("ModalCard")
        card.setStyleSheet(styles.MODAL_CARD_STYLE)
        card.setFixedWidth(sizes.HELP_CARD_WIDTH)
        _add_shadow(card)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(16, 16, 16, 24)
        card_layout.setSpacing(6)

        self.cancel_button = QPushButton("Batal")
        self.cancel_button.setStyleSheet(styles.CANCEL_SMALL_STYLE)
        self.cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_button.clicked.connect(self.cancel_clicked.emit)
        card_layout.addWidget(self.cancel_button, alignment=Qt.AlignmentFlag.AlignLeft)

        icon_label = QLabel()
        icon_label.setFixedSize(sizes.HELP_ICON_SIZE, sizes.HELP_ICON_SIZE)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setStyleSheet(styles.HELP_ICON_STYLE)
        icon_label.setPixmap(icons.make_icon("phone", config.COLOR_NAVY, 26).pixmap(26, 26))
        card_layout.addWidget(icon_label, alignment=Qt.AlignmentFlag.AlignHCenter)
        card_layout.addSpacing(6)

        title = QLabel("Hubungi Kami")
        title.setStyleSheet("font-size: 14px; font-weight: bold; color: #0F172A; background: transparent;")
        subtitle = QLabel("Tim Teknis & IT Support TeamUp")
        subtitle.setStyleSheet("font-size: 12px; color: #475569; background: transparent;")
        number = QLabel(config.HELP_PHONE)
        number.setStyleSheet(styles.HELP_NUMBER_STYLE)
        hours = QLabel(config.HELP_HOURS)
        hours.setStyleSheet("font-size: 10px; color: #64748B; background: transparent;")

        for label in (title, subtitle, number, hours):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card_layout.addWidget(label)

        self.call_button = QPushButton("  Telepon Sekarang")
        self.call_button.setIcon(icons.make_icon("phone", "white", 16))
        self.call_button.setIconSize(QSize(16, 16))
        self.call_button.setStyleSheet(styles.CALL_BUTTON_STYLE)
        self.call_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.call_button.clicked.connect(self.handle_call)
        card_layout.addSpacing(8)
        card_layout.addWidget(self.call_button)

        content_layout.addStretch(1)
        content_layout.addWidget(card, alignment=Qt.AlignmentFlag.AlignHCenter)
        content_layout.addStretch(2)

        root_layout.addWidget(content_area, 1)

    def handle_call(self):
        QApplication.clipboard().setText(config.HELP_PHONE)
        show_toast(
            self,
            "Nomor Kontak Disalin!",
            f"Nomor {config.HELP_PHONE} siap dihubungi lewat ponsel Anda.",
            kind="info"
        )
