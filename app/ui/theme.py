"""Bảng màu lấy từ bản HTML demo: sáng/tối và 4 màu chủ đạo."""
import re
from pathlib import Path
from PySide6.QtCore import QSettings, Qt, QTranslator
from PySide6.QtWidgets import QApplication, QWidget

LIGHT = dict(bg="#F2F3F8", panel="#FFFFFF", ink="#15162B", ink2="#5A5D78", ink3="#8E91AA",
             line="#E4E6F0", on="#FFFFFF", rec="#D8353F", recsoft="#FCE9EA", ok="#1B8A5A",
             oksoft="#E1F4EB", warn="#B8730F", warnsoft="#FFF3C4")
DARK = dict(bg="#0E0F1F", panel="#171830", ink="#EDEEF8", ink2="#A4A7C4", ink3="#7377A0",
            line="#272A4A", on="#0E0F1F", rec="#FF6670", recsoft="#3A1B26", ok="#4FD39B",
            oksoft="#14352A", warn="#F0B35A", warnsoft="#4A4220")
ACCENTS = {"Chàm": ("#3A36D6", "#8B88FF"), "Lục": ("#0E8F7E", "#3FD0BC"),
           "Hồng": ("#B4469A", "#F08CD2"), "Hổ phách": ("#B8730F", "#F0B35A")}
ROLES = {
    "brand": "3A36D6 5A36D6 4338CA 4038D8 2925B5 7773E8 2563EB",
    "soft": "ECEBFD F5F4FE F1F0FE E4E0F7 E9E7FC F8F7FF FCFBFF E1DFFE DCDAFE E9EDFF E5F1FF",
    "mid": "C7C3F2 C7C1F5 C9C7F4 B9B8E8 A9A7EE",
    "ink": "15162B 172554 26334D 172033 17182D 1E293B 30324D 343650",
    "ink2": "5A5D78 53617D 64748B", "ink3": "8E91AA A9AABD A5A7B8 A9AEC1 94A3B8",
    "line": "E4E6F0 D5D6E2 C9CAD8 E3E5F0 E0E3EF DFE3EF DDE2F0",
    "bg": "F2F3F8 F0F1F6 F3F4F8 EEF0F6", "panel": "FFFFFF",
    "rec": "DC3545 C82333 D8353F", "recsoft": "FCE8EA", "ok": "168451 15945A 1B8A5A",
    "oksoft": "E2F5EC", "warn": "A66A12", "warnsoft": "FFF3DC"}
LOOKUP = {"#" + h: role for role, group in ROLES.items() for h in group.split()}
store = QSettings("GhiHopAI", "meeting-stt-app")
_original = QWidget.setStyleSheet


def dark():
    return store.value("dark", False, type=bool)


def accent():
    name = store.value("accent", "Chàm")
    return name if name in ACCENTS else "Chàm"


def palette():
    p = dict(DARK if dark() else LIGHT)
    p["brand"] = ACCENTS[accent()][dark()]
    for name, ratio in (("soft", 0.11), ("mid", 0.4)):
        a, b = p["brand"], p["panel"]
        p[name] = "#" + "".join(
            f"{round(int(a[i:i+2], 16) * ratio + int(b[i:i+2], 16) * (1 - ratio)):02X}"
            for i in (1, 3, 5))
    return p


def c(color):
    return palette().get(LOOKUP.get(color.upper()), color)


def convert(css):
    # Chữ trắng trên nền màu phải đổi khác với nền trắng
    css = re.sub(r"(?<![-\w])color:\s*(#FFFFFF|white)\b", "color: @on", css, flags=re.I)
    css = re.sub(r"#[0-9a-fA-F]{6}\b", lambda m: c(m[0]), css)
    return css.replace("@on", palette()["on"])


def _themed(widget, css):
    widget._css = css
    _original(widget, convert(css))


QWidget.setStyleSheet = _themed


def raw_style(widget, css):
    _original(widget, css)
    if hasattr(widget, "_css"):
        del widget._css


class _Vietnamese(QTranslator):
    """Đổi chữ trên nút hộp thoại chuẩn của Qt."""
    WORDS = {"&Yes": "Có", "&No": "Không", "OK": "Đồng ý", "Cancel": "Hủy",
             "&Cancel": "Hủy", "Save": "Lưu", "&Save": "Lưu"}

    def isEmpty(self):
        return False

    def translate(self, context, source, disambiguation=None, n=-1):
        if store.value("ui_language", "vi") == "en":
            return source
        return self.WORDS.get(source, "")


def apply():
    app = QApplication.instance()
    css = (Path(__file__).parent / "styles.qss").read_text(encoding="utf-8")
    app.setStyleSheet(convert(css))
    if not hasattr(app, "_vi"):
        app._vi = _Vietnamese()
        app.installTranslator(app._vi)
    # Thanh tiêu đề Windows theo chế độ sáng/tối (Qt 6.8 trở lên)
    hints = app.styleHints()
    if hasattr(hints, "setColorScheme"):
        hints.setColorScheme(Qt.ColorScheme.Dark if dark() else Qt.ColorScheme.Light)
    for widget in app.allWidgets():
        if hasattr(widget, "_css"):
            _original(widget, convert(widget._css))
        widget.update()
