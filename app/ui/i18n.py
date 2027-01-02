"""Dịch giao diện Việt / Anh. Chuỗi gốc là tiếng Việt, bản dịch ở lang_en.json."""
import json
import re
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QAbstractButton, QComboBox, QLabel, QLineEdit,
    QTabWidget, QTableWidget, QTextEdit
)

store = QSettings("GhiHopAI", "meeting-stt-app")
EN = json.loads((Path(__file__).parent / "lang_en.json").read_text(encoding="utf-8"))
PATTERNS = [
    (re.compile("(.*?)".join(map(re.escape, vi.split("{}"))), re.S), en)
    for vi, en in EN.items() if "{}" in vi
]
ROLE = 306  # Qt.UserRole (256) + 50


def language():
    return store.value("ui_language", "vi")


def tr(text):
    if language() != "en" or not text:
        return text
    core = text.strip()
    result = EN.get(core)
    if result is None:
        for pattern, template in PATTERNS:
            match = pattern.fullmatch(core)
            if match:
                result = template.format(*match.groups())
                break
    return text if result is None else text.replace(core, result)


def _sync(current, saved):
    """saved = (gốc, đang hiển thị). Trả về saved mới."""
    source = saved[0] if saved and current == saved[1] else current
    return [source, tr(source)]


def _apply(widget, key, getter, setter):
    current = getter()
    saved = _sync(current, widget.property(key))
    widget.setProperty(key, saved)
    if saved[1] != current:
        setter(saved[1])


def refresh():
    for w in QApplication.allWidgets():
        _apply(w, "i18n_tip", w.toolTip, w.setToolTip)
        if w.isWindow():
            _apply(w, "i18n_title", w.windowTitle, w.setWindowTitle)
        if isinstance(w, (QLabel, QAbstractButton)):
            _apply(w, "i18n_text", w.text, w.setText)
        elif isinstance(w, (QLineEdit, QTextEdit)):
            _apply(w, "i18n_hint", w.placeholderText, w.setPlaceholderText)
        elif isinstance(w, QTabWidget):
            for i in range(w.count()):
                _apply(w, f"i18n_tab{i}", lambda: w.tabText(i), lambda t: w.setTabText(i, t))
        elif isinstance(w, QComboBox) and not w.isEditable() and not w.property("noTranslate"):
            for i in range(w.count()):
                current = w.itemText(i)
                saved = _sync(current, w.itemData(i, ROLE))
                w.setItemData(i, saved, ROLE)
                if saved[1] != current:
                    w.setItemText(i, saved[1])
        elif isinstance(w, QTableWidget):
            for i in range(w.columnCount()):
                item = w.horizontalHeaderItem(i)
                if item:
                    saved = _sync(item.text(), item.data(ROLE))
                    item.setData(ROLE, saved)
                    if saved[1] != item.text():
                        item.setText(saved[1])


def start(parent):
    """Quét định kỳ để dịch cả chữ mới xuất hiện và hộp thoại."""
    timer = QTimer(parent)
    timer.timeout.connect(refresh)
    timer.start(200)
    refresh()


def set_language(code):
    store.setValue("ui_language", code)
    refresh()
