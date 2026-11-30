# views/admin_dialogs.py — Dialog Modal & Notifikasi Toast Kustom Tema TeamUp
from PySide6.QtCore import Qt, QTimer, QPoint
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QLabel,
                               QPushButton, QFrame, QDialog, QTextEdit,
                               QGraphicsDropShadowEffect, QSizePolicy)


def make_badge_icon(mode="setujui", size=44):
    """Membuat ikon bulat modern sesuai jenis aksi (setujui, revisi, tolak, info, logout)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    palette = {
        "revisi": ("#FEF3C7", "#D97706"),
        "tolak": ("#FEE2E2", "#DC2626"),
        "logout": ("#FEE2E2", "#DC2626"),
        "setujui": ("#DCFCE7", "#16A34A"),
        "info": ("#E0F2FE", "#0284C7"),
    }
    bg_hex, fg_hex = palette.get(mode, ("#DCFCE7", "#16A34A"))

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(bg_hex))
    p.drawEllipse(0, 0, size, size)

    pen = QPen(QColor(fg_hex), 2.2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)

    s = size
    if mode == "revisi":
        # Ikon pensil sederhana
        p.drawLine(int(s * 0.32), int(s * 0.68), int(s * 0.42), int(s * 0.68))
        p.drawLine(int(s * 0.32), int(s * 0.68), int(s * 0.62), int(s * 0.34))
        p.drawLine(int(s * 0.42), int(s * 0.68), int(s * 0.70), int(s * 0.40))
        p.drawLine(int(s * 0.62), int(s * 0.34), int(s * 0.70), int(s * 0.40))
    elif mode in ("tolak", "logout"):
        # Ikon silang / keluar
        if mode == "tolak":
            m1, m2 = int(s * 0.34), int(s * 0.66)
            p.drawLine(m1, m1, m2, m2)
            p.drawLine(m2, m1, m1, m2)
        else:
            p.drawLine(int(s * 0.48), int(s * 0.32), int(s * 0.32), int(s * 0.32))
            p.drawLine(int(s * 0.32), int(s * 0.32), int(s * 0.32), int(s * 0.68))
            p.drawLine(int(s * 0.32), int(s * 0.68), int(s * 0.48), int(s * 0.68))
            p.drawLine(int(s * 0.44), int(s * 0.50), int(s * 0.70), int(s * 0.50))
            p.drawLine(int(s * 0.60), int(s * 0.40), int(s * 0.70), int(s * 0.50))
            p.drawLine(int(s * 0.60), int(s * 0.60), int(s * 0.70), int(s * 0.50))
    elif mode == "info":
        # Ikon tanda seru / info
        cx = s // 2
        p.drawLine(cx, int(s * 0.32), cx, int(s * 0.55))
        p.drawPoint(cx, int(s * 0.68))
    else:
        # Ikon centang
        p.drawLine(int(s * 0.30), int(s * 0.50), int(s * 0.45), int(s * 0.65))
        p.drawLine(int(s * 0.45), int(s * 0.65), int(s * 0.72), int(s * 0.36))

    p.end()
    lbl = QLabel()
    lbl.setPixmap(pm)
    lbl.setFixedSize(size, size)
    lbl.setStyleSheet("background: transparent;")
    return lbl


class AdminModalDialog(QDialog):
    """Dialog modal modern bertema TeamUp (tanpa frame Windows kaku)."""

    def __init__(self, mode="setujui", title="", subtitle="", message="",
                 placeholder="", default_text="", confirm_text="OK", cancel_text="Batal",
                 parent=None):
        super().__init__(parent)
        self.mode = mode
        self.result_text = ""

        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)

        # Tutupi seluruh area jendela induk dengan backdrop gelap transparan
        if parent is not None:
            top_left = parent.mapToGlobal(QPoint(0, 0))
            self.setGeometry(top_left.x(), top_left.y(), parent.width(), parent.height())
        else:
            self.resize(900, 600)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        backdrop = QWidget()
        backdrop.setStyleSheet("background-color: rgba(15, 23, 42, 0.45);")
        bd_layout = QVBoxLayout(backdrop)
        bd_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Kartu putih di tengah
        self.card = QFrame()
        self.card.setObjectName("TeamUpModalCard")
        self.card.setMinimumWidth(320)
        self.card.setMaximumWidth(480)
        self.card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.card.setStyleSheet("""
QFrame#TeamUpModalCard {
    background-color: #FFFFFF;
    border-radius: 18px;
    border: none;
}
""")
        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(28)
        shadow.setColor(QColor(0, 0, 0, 50))
        shadow.setOffset(0, 8)
        self.card.setGraphicsEffect(shadow)

        c_layout = QVBoxLayout(self.card)
        c_layout.setContentsMargins(28, 24, 28, 24)
        c_layout.setSpacing(14)

        # Baris header: Ikon + Judul & Subjudul
        h_row = QHBoxLayout()
        h_row.setSpacing(14)
        h_row.addWidget(make_badge_icon(mode, 44))

        t_col = QVBoxLayout()
        t_col.setSpacing(2)
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("font-size: 18px; font-weight: 800; color: #0A3981; background: transparent;")
        t_col.addWidget(lbl_title)

        if subtitle:
            lbl_sub = QLabel(subtitle)
            lbl_sub.setWordWrap(True)
            lbl_sub.setStyleSheet("font-size: 12px; color: #64748B; background: transparent;")
            t_col.addWidget(lbl_sub)

        h_row.addLayout(t_col, 1)
        c_layout.addLayout(h_row)

        # Isi konten: Input teks (untuk revisi/tolak) atau pesan konfirmasi/info
        if mode in ("revisi", "tolak"):
            self.input_edit = QTextEdit()
            self.input_edit.setPlaceholderText(placeholder)
            if default_text:
                self.input_edit.setPlainText(default_text)
            self.input_edit.setMinimumHeight(96)
            self.input_edit.setStyleSheet("""
QTextEdit {
    background-color: #F8FAFC;
    border: 1.5px solid #CBD5E1;
    border-radius: 10px;
    padding: 10px 12px;
    font-size: 13px;
    color: #0F172A;
}
QTextEdit:focus {
    border: 1.5px solid #0284C7;
    background-color: #FFFFFF;
}
""")
            c_layout.addWidget(self.input_edit)

            self.lbl_error = QLabel("")
            self.lbl_error.setStyleSheet("font-size: 12px; color: #DC2626; font-weight: 600; background: transparent;")
            self.lbl_error.hide()
            c_layout.addWidget(self.lbl_error)
        else:
            self.input_edit = None
            if message:
                lbl_msg = QLabel(message)
                lbl_msg.setWordWrap(True)
                lbl_msg.setMinimumWidth(280)
                lbl_msg.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.MinimumExpanding)
                lbl_msg.setStyleSheet("font-size: 13px; color: #334155; background: transparent;")
                c_layout.addWidget(lbl_msg)

        c_layout.addSpacing(4)

        # Baris tombol aksi
        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)
        btn_row.addStretch()

        if cancel_text:
            btn_cancel = QPushButton(cancel_text)
            btn_cancel.setMinimumSize(104, 38)
            btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_cancel.setStyleSheet("""
QPushButton {
    background-color: #FFFFFF;
    color: #64748B;
    font-weight: bold;
    font-size: 13px;
    border-radius: 19px;
    border: 1.5px solid #CBD5E1;
}
QPushButton:hover {
    background-color: #F1F5F9;
    color: #334155;
}
""")
            btn_cancel.clicked.connect(self.reject)
            btn_row.addWidget(btn_cancel)

        btn_colors = {
            "revisi": ("#F59E0B", "#D97706"),
            "tolak": ("#DC2626", "#B91C1C"),
            "logout": ("#DC2626", "#B91C1C"),
            "setujui": ("#2E9D53", "#238644"),
            "info": ("#0284C7", "#0369A1"),
        }
        bg_c, hov_c = btn_colors.get(mode, ("#0284C7", "#0369A1"))

        btn_confirm = QPushButton(confirm_text)
        btn_confirm.setMinimumHeight(38)
        btn_confirm.setMinimumWidth(124)
        btn_confirm.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_confirm.setStyleSheet(f"""
QPushButton {{
    background-color: {bg_c};
    color: #FFFFFF;
    font-weight: bold;
    font-size: 13px;
    border-radius: 19px;
    border: none;
    padding: 0 20px;
}}
QPushButton:hover {{
    background-color: {hov_c};
}}
""")
        btn_confirm.clicked.connect(self._on_confirm)
        btn_row.addWidget(btn_confirm)

        c_layout.addLayout(btn_row)
        bd_layout.addWidget(self.card, 0, Qt.AlignmentFlag.AlignCenter)
        root.addWidget(backdrop)

    def _on_confirm(self):
        if self.input_edit is not None:
            teks = self.input_edit.toPlainText().strip()
            if not teks:
                self.lbl_error.setText("Mohon isi catatan terlebih dahulu sebelum mengirim.")
                self.lbl_error.show()
                return
            self.result_text = teks
        self.accept()


class ToastNotification(QFrame):
    """Notifikasi toast melayang di pojok kanan atas jendela (tidak kaku, otomatis hilang)."""

    def __init__(self, parent, title, message="", kind="setujui", duration_ms=3200):
        super().__init__(parent)
        self.setObjectName("TeamUpToast")
        self.setMinimumWidth(280)
        self.setMaximumWidth(360)

        border_colors = {
            "setujui": "#37C65A",
            "revisi": "#F59E0B",
            "tolak": "#DC2626",
            "info": "#0284C7",
        }
        b_col = border_colors.get(kind, "#37C65A")

        self.setStyleSheet(f"""
QFrame#TeamUpToast {{
    background-color: #FFFFFF;
    border-radius: 14px;
    border: 1px solid #E2E8F0;
    border-left: 5px solid {b_col};
}}
""")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(20)
        shadow.setColor(QColor(0, 0, 0, 38))
        shadow.setOffset(0, 4)
        self.setGraphicsEffect(shadow)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(12)

        layout.addWidget(make_badge_icon(kind, 34))

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        lbl_t = QLabel(title)
        lbl_t.setStyleSheet("font-size: 13px; font-weight: 800; color: #0F172A; background: transparent; border: none;")
        text_col.addWidget(lbl_t)

        if message:
            lbl_m = QLabel(message)
            lbl_m.setWordWrap(True)
            lbl_m.setStyleSheet("font-size: 12px; color: #475569; background: transparent; border: none;")
            text_col.addWidget(lbl_m)

        layout.addLayout(text_col, 1)

        self.adjustSize()

        # Posisikan di pojok kanan atas jendela induk
        if parent is not None:
            x = max(16, parent.width() - self.width() - 24)
            y = 24
            self.move(x, y)

        self.show()
        self.raise_()

        QTimer.singleShot(duration_ms, self._tutup_halus)

    def _tutup_halus(self):
        try:
            self.deleteLater()
        except RuntimeError:
            pass


def show_toast(widget, title, message="", kind="setujui"):
    """Helper untuk memunculkan toast pada jendela utama (top-level window)."""
    target = widget.window() if widget is not None else None
    if target is not None:
        ToastNotification(target, title, message, kind=kind)
