"""Màn hình Cài đặt: lưu lựa chọn và áp dụng cho phiên âm."""
from PySide6.QtCore import QSettings, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QLabel, QComboBox,
                               QCheckBox, QFrame, QPushButton)

from app.utils.config import DATA_DIR, ensure_dirs


class SettingsView(QWidget):

    def __init__(self):
        super().__init__()
        self.store = QSettings("GhiHopAI", "meeting-stt-app")
        self.language_combo = QComboBox()
        self.model_combo = QComboBox()
        self.auto_transcribe = QCheckBox("Tự động phiên âm ngay sau khi chọn tệp")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(16)
        layout.addWidget(self._label("Cài đặt", "pageTitle"))
        layout.addWidget(self._label("Thay đổi được lưu tự động.", "pageSubtitle"))

        folder = QPushButton("Mở thư mục dữ liệu")
        folder.setObjectName("secondaryButton")
        folder.clicked.connect(self.open_data_folder)

        for heading, widgets in (
            ("Phiên âm", (self._label("Ngôn ngữ"), self.language_combo,
                          self._label("Mô hình nhận dạng"), self.model_combo,
                          self.auto_transcribe)),
            ("Dữ liệu", (self._label(f"Lưu tại: {DATA_DIR}"), folder)),
        ):
            card = QFrame()
            card.setObjectName("settingsCard")
            card.setMaximumWidth(720)
            box = QVBoxLayout(card)
            box.setContentsMargins(20, 16, 20, 16)
            box.setSpacing(8)
            box.addWidget(self._label(heading, "sectionTitle"))
            for widget in widgets:
                box.addWidget(widget)
            layout.addWidget(card)
        layout.addStretch()

    def _label(self, text, name=""):
        label = QLabel(text)
        label.setObjectName(name)
        label.setWordWrap(True)
        return label

    def bind(self, upload_view):
        """Đồng bộ hai chiều với trang Tải tệp (trang Ghi âm cũng đọc từ đó)."""
        for key, mine, theirs in (
            ("language", self.language_combo, upload_view.language_combo),
            ("model", self.model_combo, upload_view.model_combo),
        ):
            for i in range(theirs.count()):
                mine.addItem(theirs.itemText(i), theirs.itemData(i))
            saved = mine.findData(self.store.value(key, theirs.currentData()))
            index = saved if saved >= 0 else theirs.currentIndex()
            mine.setCurrentIndex(index)
            theirs.setCurrentIndex(index)
            mine.currentIndexChanged.connect(theirs.setCurrentIndex)
            theirs.currentIndexChanged.connect(mine.setCurrentIndex)
            mine.currentIndexChanged.connect(
                lambda _, k=key, c=mine: self.store.setValue(k, c.currentData()))

        auto = self.store.value("auto_transcribe", False, type=bool)
        self.auto_transcribe.setChecked(auto)
        upload_view.auto_transcribe = auto

        def toggle(checked):
            upload_view.auto_transcribe = checked
            self.store.setValue("auto_transcribe", checked)

        self.auto_transcribe.toggled.connect(toggle)

    def open_data_folder(self):
        ensure_dirs()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA_DIR)))
