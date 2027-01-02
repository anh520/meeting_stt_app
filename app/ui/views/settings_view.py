"""Cài đặt theo bố cục bản demo: mỗi nhóm là một thẻ gồm các hàng."""
from PySide6.QtCore import QSettings, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                               QCheckBox, QFrame, QPushButton, QFileDialog,
                               QMessageBox, QScrollArea)

from PySide6.QtWidgets import QSizePolicy
from app.ui import i18n
from PySide6.QtWidgets import QLineEdit
from app.core import account, extras
from app.core.storage import Storage
from app.ui import theme
from app.utils.config import DATA_DIR, ensure_dirs


class Switch(QCheckBox):
    """Công tắc gạt."""

    def __init__(self):
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def sizeHint(self):
        return QSize(40, 22)

    def hitButton(self, position):
        return self.rect().contains(position)

    def paintEvent(self, _event):
        colors = theme.palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(colors["brand" if self.isChecked() else "line"]))
        p.drawRoundedRect(0, 0, 40, 22, 11, 11)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(21 if self.isChecked() else 3, 3, 16, 16)


class SettingsView(QWidget):
    data_changed = Signal()
    profile_changed = Signal()
    theme_requested = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.store = QSettings("GhiHopAI", "meeting-stt-app")
        self.language_combo, self.model_combo = QComboBox(), QComboBox()
        self.mode_combo, self.quality_combo = QComboBox(), QComboBox()
        self.auto_transcribe, self.live_switch = Switch(), Switch()

        self.mode_combo.addItems(["Sáng", "Tối"])
        self.mode_combo.activated.connect(
            lambda i: self.theme_requested.emit(i == 1, None))
        self.quality_combo.addItem("Chuẩn", 16000)
        self.quality_combo.addItem("Cao", 48000)
        self.quality_combo.setCurrentIndex(max(0, self.quality_combo.findData(
            self.store.value("sample_rate", 16000, type=int))))
        self.quality_combo.currentIndexChanged.connect(
            lambda _: self.store.setValue("sample_rate", self.quality_combo.currentData()))
        self.live_switch.setChecked(self.store.value("live", True, type=bool))
        self.live_switch.toggled.connect(lambda on: self.store.setValue("live", on))

        self.ui_language_combo = QComboBox()
        self.ui_language_combo.setProperty("noTranslate", True)
        self.ui_language_combo.addItem("Tiếng Việt", "vi")
        self.ui_language_combo.addItem("English", "en")
        self.ui_language_combo.setCurrentIndex(int(i18n.language() == "en"))
        self.ui_language_combo.activated.connect(
            lambda _: i18n.set_language(self.ui_language_combo.currentData()))

        swatches = QWidget()
        dots = QHBoxLayout(swatches)
        dots.setContentsMargins(0, 0, 0, 0)
        dots.setSpacing(10)
        self.accent_buttons = {}
        for name in theme.ACCENTS:
            button = QPushButton()
            button.setCheckable(True)
            button.setAutoExclusive(True)
            button.setFixedSize(28, 28)
            button.setToolTip(name)
            button.clicked.connect(
                lambda _=False, n=name: self.theme_requested.emit(None, n))
            dots.addWidget(button)
            self.accent_buttons[name] = button
        dots.addStretch()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        page = QWidget()
        scroll.setWidget(page)
        outer.addWidget(scroll)
        self.column = QVBoxLayout(page)
        self.column.setContentsMargins(30, 26, 30, 30)
        self.column.setSpacing(8)
        self.column.addWidget(self._label("Cài đặt", "pageTitle"))

        rows = []
        for key, title in account.FIELDS:
            field = QLineEdit(account.get(key))
            field.setPlaceholderText(title)
            field.setMinimumWidth(180)
            field.setMaximumWidth(420)
            field.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            field.editingFinished.connect(
                lambda k=key, f=field: (account.put(k, f.text().strip()),
                                        self.profile_changed.emit()))
            rows.append((title, "", field))
        self._group("Thông tin người dùng", rows, "Thông tin chỉ lưu trên máy này.")
        self._group("Ghi âm và phiên âm", [
            ("Ngôn ngữ phiên âm", "Ngôn ngữ dùng để chuyển giọng nói thành văn bản.", self.language_combo),
            ("Mô hình nhận dạng", "Mô hình lớn chính xác hơn nhưng chậm hơn.", self.model_combo),
            ("Tự động phiên âm khi ghi âm", "", self.live_switch),
            ("Tự động phiên âm sau khi chọn tệp", "", self.auto_transcribe),
            ("Chất lượng âm thanh", "Cao: ghi âm 48 kHz, tệp lớn hơn.", self.quality_combo)])
        self._group("Giao diện", [
            ("Ngôn ngữ giao diện", "", self.ui_language_combo),
            ("Chế độ hiển thị", "", self.mode_combo),
            ("Màu chủ đạo", "", swatches)])
        self._group("Dữ liệu và quyền riêng tư", [
            ("Xuất toàn bộ dữ liệu", "Lưu tất cả cuộc họp dưới dạng JSON.",
             self._button("Xuất JSON", self.backup_data)),
            ("Khôi phục dữ liệu", "Nạp lại các cuộc họp từ tệp JSON đã xuất.",
             self._button("Khôi phục", self.restore_data)),
            ("Thư mục dữ liệu", str(DATA_DIR), self._button("Mở", self.open_data_folder)),
            ("Xóa toàn bộ lịch sử", "Xóa mọi cuộc họp đã lưu trên máy này.",
             self._button("Xóa tất cả", self.clear_data, "dangerAction"))],
            "Dữ liệu lưu trên máy này. Khi phân tích AI, văn bản được gửi tới Google Gemini.")
        self.column.addStretch()
        self.sync_theme()

    def _label(self, text, name=""):
        label = QLabel(text)
        label.setObjectName(name)
        label.setWordWrap(True)
        return label

    def _button(self, text, action, name=""):
        button = QPushButton(text)
        button.setObjectName(name)
        button.clicked.connect(action)
        return button

    def _group(self, heading, rows, note=""):
        self.column.addSpacing(14)
        self.column.addWidget(self._label(heading, "settingsHeading"))
        if note:
            self.column.addWidget(self._label(note, "settingsNote"))
        card = QFrame()
        card.setObjectName("settingsCard")
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        box = QVBoxLayout(card)
        box.setContentsMargins(1, 1, 1, 1)
        box.setSpacing(0)
        for number, (title, note_text, control) in enumerate(rows):
            if number:
                line = QFrame()
                line.setObjectName("settingsLine")
                line.setFixedHeight(1)
                box.addWidget(line)
            row = QHBoxLayout()
            row.setContentsMargins(20, 13, 20, 13)
            text = QVBoxLayout()
            text.setSpacing(2)
            text.addWidget(self._label(title, "rowTitle"))
            if note_text:
                text.addWidget(self._label(note_text, "settingsNote"))
            row.addLayout(text, 1)
            row.addWidget(control, 1 if isinstance(control, QLineEdit) else 0)
            box.addLayout(row)
        self.column.addWidget(card)

    def sync_theme(self):
        self.mode_combo.setCurrentIndex(int(theme.dark()))
        ring = theme.palette()["ink"]
        for name, button in self.accent_buttons.items():
            button.setChecked(name == theme.accent())
            color = theme.ACCENTS[name][theme.dark()]
            border = ring if name == theme.accent() else color
            # Đặt thẳng, không đổi màu theo chủ đề
            theme.raw_style(button, f"QPushButton {{ background: {color}; border: 2px solid {border};"
                                    " border-radius: 14px; padding: 0; min-width: 24px; max-width: 24px; min-height: 24px; max-height: 24px; }")

    def bind(self, upload_view):
        """Đồng bộ hai chiều với trang Tải tệp (Cài đặt đặt mặc định cho trang Tải tệp)."""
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
            mine.currentIndexChanged.connect(
                lambda _, k=key, c=mine: self.store.setValue(k, c.currentData()))

        auto = self.store.value("auto_transcribe", False, type=bool)
        self.auto_transcribe.setChecked(auto)
        upload_view.auto_transcribe = auto

        def toggle(checked):
            upload_view.auto_transcribe = checked
            self.store.setValue("auto_transcribe", checked)

        self.auto_transcribe.toggled.connect(toggle)

    def _run(self, action, done):
        try:
            count = action()
        except Exception as error:
            QMessageBox.warning(self, "Lỗi", str(error))
            return
        self.data_changed.emit()
        QMessageBox.information(self, "Hoàn tất", done.format(count))

    def backup_data(self):
        path, _ = QFileDialog.getSaveFileName(self, "Sao lưu", "ghihop-backup.json", "JSON (*.json)")
        if path:
            self._run(lambda: extras.backup(path), "Đã sao lưu {} cuộc họp.")

    def restore_data(self):
        path, _ = QFileDialog.getOpenFileName(self, "Khôi phục", "", "JSON (*.json)")
        if path:
            self._run(lambda: extras.restore(path), "Đã khôi phục {} cuộc họp.")

    def clear_data(self):
        yes = QMessageBox.StandardButton.Yes
        if QMessageBox.question(
                self, "Xóa toàn bộ",
                "Xóa mọi cuộc họp trong lịch sử? Không thể hoàn tác (tệp ghi âm được giữ lại).",
                yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No) != yes:
            return

        def remove_all():
            meetings = Storage.load_all()
            for m in meetings:
                Storage.delete(m.id)
            return len(meetings)

        self._run(remove_all, "Đã xóa {} cuộc họp.")

    def open_data_folder(self):
        ensure_dirs()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(DATA_DIR)))
