"""
participants_widgets.py

Các thành phần giao diện cho "Người tham gia":

- ParticipantsEditor  : danh sách có thể sửa (họ tên, vai trò tùy chọn). Dùng ở
                        thẻ "Người tham gia" của trang Ghi âm và trong hộp thoại.
- ParticipantsDialog  : hộp thoại quản lý Thành phần tham dự của một cuộc họp.
- SpeakerAssignDialog : hộp thoại gán người nói cho từng dòng phiên âm.

File này chỉ chứa giao diện; mọi xử lý dữ liệu nằm trong
app/core/participants.py (đã có kiểm thử riêng).
"""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QDialogButtonBox, QFrame,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
    QScrollArea, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget
)

from app.core.participants import (
    UNASSIGNED_COLOR,
    color_for_index,
    normalize_name,
    participants_from_entries,
    speaker_color_map,
    validate_entries,
)
from app.core.transcript_utils import DEFAULT_SPEAKER


# Màu của chấm tròn trước các dòng chưa nhập tên.
_EMPTY_DOT_COLOR = "#94A3B8"

_ADD_BUTTON_STYLE = """
QPushButton {
    background-color: #FFFFFF;
    color: #3A36D6;
    border: 1px dashed #B9B8E8;
    border-radius: 9px;
    padding: 8px 12px;
    font-weight: bold;
}
QPushButton:hover {
    background-color: #ECEBFD;
}
QPushButton:disabled {
    color: #B9B8E8;
}
"""

# Đặt rõ lề/đệm/chiều cao tối thiểu để kiểu dáng nút của trang cha
# (ví dụ "#resultPage QPushButton" có padding 14px) không làm méo nút nhỏ này.
_REMOVE_BUTTON_STYLE = """
QPushButton {
    background: transparent;
    color: #94A3B8;
    border: none;
    padding: 0px;
    margin: 0px;
    min-width: 0px;
    min-height: 0px;
    font-size: 14px;
}
QPushButton:hover {
    color: #DC3545;
}
"""

_TRANSPARENT_SCROLL_STYLE = """
QScrollArea#participantsScroll {
    background: transparent;
    border: none;
}
QScrollArea#participantsScroll > QWidget > QWidget {
    background: transparent;
}
"""

_TABLE_STYLE = """
QTableWidget {
    background-color: #FFFFFF;
    border: 1px solid #E4E6F0;
    border-radius: 8px;
    gridline-color: #EEF0F6;
}
QTableWidget::item:selected {
    background-color: #ECEBFD;
    color: #15162B;
}
QHeaderView::section {
    background-color: #F3F4F8;
    color: #30324D;
    border: none;
    padding: 6px;
    font-weight: bold;
}
"""


class _Row:
    """Một dòng trong ParticipantsEditor."""

    def __init__(self, widget, dot, name, role, remove, origin):
        self.widget = widget
        self.dot = dot
        self.name = name
        self.role = role
        self.remove = remove
        # Tên của người này trong cuộc họp lúc mở hộp thoại (None = người mới).
        self.origin = origin


class ParticipantsEditor(QWidget):
    """
    Danh sách người tham gia có thể sửa: mỗi dòng một ô họ tên (và ô vai trò
    nếu show_roles=True), nút xóa dòng, và nút thêm người ở dưới cùng.
    """

    MAX_ROWS = 20

    # Phát ra khi có bất kỳ thay đổi nào (gõ chữ, thêm, xóa).
    changed = Signal()
    # Phát ra khi số dòng thay đổi, kèm số dòng mới.
    row_count_changed = Signal(int)

    def __init__(self, show_roles=False, parent=None):
        super().__init__(parent)

        self.show_roles = show_roles
        self._rows = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        self._scroll = QScrollArea()
        self._scroll.setObjectName("participantsScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self._scroll.setStyleSheet(_TRANSPARENT_SCROLL_STYLE)

        host = QWidget()
        self._rows_layout = QVBoxLayout(host)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        self._rows_layout.setSpacing(8)
        # Đẩy các dòng lên trên; luôn là phần tử cuối của layout.
        self._rows_layout.addStretch(1)

        self._scroll.setWidget(host)

        self.add_button = QPushButton("＋  Thêm người tham gia")
        self.add_button.setStyleSheet(_ADD_BUTTON_STYLE)
        self.add_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_button.clicked.connect(self._on_add_clicked)

        layout.addWidget(self._scroll, 1)
        layout.addWidget(self.add_button)

        self._append_row("", "", None)
        self._refresh()

    # ------------------------------------------------------------------
    # DỮ LIỆU
    # ------------------------------------------------------------------

    def row_count(self):
        return len(self._rows)

    def entries(self):
        """
        Các (origin, họ tên, vai trò) của những dòng ĐÃ nhập tên, theo thứ tự.
        Dòng để trống bị bỏ qua.
        """
        result = []

        for row in self._rows:
            name = normalize_name(row.name.text())

            if not name:
                continue

            role = (
                normalize_name(row.role.text())
                if row.role is not None else ""
            )
            result.append((row.origin, name, role))

        return result

    def participants(self):
        """Danh sách Participant đã làm sạch (bỏ dòng trống, tên trùng thêm hậu tố)."""
        return participants_from_entries(self.entries())

    def set_participants(self, participants, pad_to=1):
        """
        Thay toàn bộ danh sách bằng `participants`, thêm dòng trống cho đủ
        `pad_to` dòng. Mỗi dòng nhớ tên gốc để biết ai bị đổi tên/xóa.
        """
        for row in self._rows:
            self._detach(row)

        self._rows = []

        for person in list(participants or [])[: self.MAX_ROWS]:
            self._append_row(person.name, person.role, person.name)

        wanted = min(max(int(pad_to), 1), self.MAX_ROWS)

        while len(self._rows) < wanted:
            self._append_row("", "", None)

        self._refresh()
        self.row_count_changed.emit(len(self._rows))
        self.changed.emit()

    def set_row_count(self, count, emit=True):
        """
        Thêm/bớt dòng ở CUỐI danh sách cho đủ `count` dòng (tối thiểu 1).
        Nội dung các dòng còn lại được giữ nguyên.
        """
        count = min(max(int(count), 1), self.MAX_ROWS)

        if count == len(self._rows):
            return

        while len(self._rows) < count:
            self._append_row("", "", None)

        while len(self._rows) > count:
            self._detach(self._rows.pop())

        self._refresh()

        if emit:
            self.row_count_changed.emit(len(self._rows))
            self.changed.emit()

    def add_row(self):
        """Thêm một dòng trống ở cuối. Trả về True nếu thêm được."""
        if len(self._rows) >= self.MAX_ROWS:
            return False

        self._append_row("", "", None)
        self._refresh()
        self.row_count_changed.emit(len(self._rows))
        self.changed.emit()

        return True

    # ------------------------------------------------------------------
    # XỬ LÝ NỘI BỘ
    # ------------------------------------------------------------------

    def _append_row(self, name, role, origin):
        widget = QWidget()

        row_layout = QHBoxLayout(widget)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(8)

        dot = QLabel("●")

        name_edit = QLineEdit()
        name_edit.setText(name)
        name_edit.setMaxLength(60)

        role_edit = None

        if self.show_roles:
            role_edit = QLineEdit()
            role_edit.setText(role)
            role_edit.setMaxLength(60)
            role_edit.setPlaceholderText("Vai trò (không bắt buộc)")

        remove = QPushButton("✕")
        remove.setToolTip("Xóa người này")
        remove.setFixedSize(28, 28)
        remove.setCursor(Qt.CursorShape.PointingHandCursor)
        remove.setStyleSheet(_REMOVE_BUTTON_STYLE)

        row_layout.addWidget(dot)
        row_layout.addWidget(name_edit, 3 if role_edit is not None else 1)

        if role_edit is not None:
            row_layout.addWidget(role_edit, 2)

        row_layout.addWidget(remove)

        row = _Row(widget, dot, name_edit, role_edit, remove, origin)
        self._rows.append(row)

        # Chèn TRƯỚC phần tử stretch ở cuối.
        self._rows_layout.insertWidget(
            self._rows_layout.count() - 1,
            widget
        )

        name_edit.textChanged.connect(self._on_text_changed)

        if role_edit is not None:
            role_edit.textChanged.connect(self._on_text_changed)

        remove.clicked.connect(
            lambda _checked=False, target=row: self._remove_row(target)
        )

        name_edit.returnPressed.connect(
            lambda target=row: self._focus_after(target)
        )

        return row

    def _detach(self, row):
        self._rows_layout.removeWidget(row.widget)
        row.widget.hide()
        row.widget.deleteLater()

    def _remove_row(self, row):
        if row not in self._rows:
            return

        # Luôn giữ ít nhất một dòng: dòng cuối cùng chỉ được xóa chữ.
        if len(self._rows) == 1:
            row.name.clear()

            if row.role is not None:
                row.role.clear()

            row.origin = None
            return

        self._rows.remove(row)
        self._detach(row)

        self._refresh()
        self.row_count_changed.emit(len(self._rows))
        self.changed.emit()

    def _on_add_clicked(self, _checked=False):
        self.add_row()

    def _focus_after(self, row):
        """
        Enter trong ô họ tên: nhảy sang ô họ tên của dòng kế tiếp. Đang ở
        dòng cuối đã có tên thì thêm một dòng mới rồi nhảy vào đó.
        """
        if row not in self._rows:
            return

        index = self._rows.index(row)

        if index + 1 < len(self._rows):
            self._rows[index + 1].name.setFocus()
            return

        if normalize_name(row.name.text()) and self.add_row():
            # Dòng mới chỉ hiện ra khi vòng lặp sự kiện chạy tiếp, nên đặt
            # tiêu điểm sau đó một nhịp.
            QTimer.singleShot(0, self._rows[-1].name.setFocus)

    def _on_text_changed(self, _text=""):
        self._refresh()
        self.changed.emit()

    def _refresh(self):
        """Đánh lại số thứ tự gợi ý, màu chấm tròn và trạng thái nút thêm."""
        named = 0

        for index, row in enumerate(self._rows, start=1):
            row.name.setPlaceholderText(f"Người nói {index}")

            if normalize_name(row.name.text()):
                color = color_for_index(named)
                named += 1
            else:
                color = _EMPTY_DOT_COLOR

            row.dot.setStyleSheet(
                f"color: {color}; font-size: 14px; background: transparent;"
            )

        self.add_button.setEnabled(len(self._rows) < self.MAX_ROWS)


class ParticipantsDialog(QDialog):
    """Hộp thoại sửa Thành phần tham dự (họ tên + vai trò) của một cuộc họp."""

    def __init__(self, participants, parent=None):
        super().__init__(parent)

        # True khi người dùng bấm Lưu và danh sách hợp lệ.
        self.saved = False

        self.setWindowTitle("Người tham gia cuộc họp")
        self.setModal(True)
        self.resize(660, 480)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        title = QLabel("Thành phần tham dự")
        title.setObjectName("cardTitle")

        hint = QLabel(
            "Nhập họ tên và vai trò (nếu có). Đổi tên ở đây cũng đổi tên "
            "trên các dòng đã gán trong toàn văn; xóa một người thì các dòng "
            "của họ quay về “Người nói”."
        )
        hint.setObjectName("pageSubtitle")
        hint.setWordWrap(True)

        self.editor = ParticipantsEditor(show_roles=True)
        self.editor.set_participants(participants, pad_to=1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Lưu")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Hủy")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addWidget(self.editor, 1)
        layout.addWidget(buttons)

    def entries(self):
        """Các (origin, họ tên, vai trò) người dùng đã nhập."""
        return self.editor.entries()

    def keyPressEvent(self, event):
        # Enter trong ô nhập chỉ để chuyển sang ô kế tiếp; không được tự
        # "Lưu" rồi đóng hộp thoại khi người dùng mới gõ dở danh sách.
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            return

        super().keyPressEvent(event)

    def accept(self):
        error = validate_entries(self.editor.entries())

        if error:
            QMessageBox.warning(self, "Danh sách chưa hợp lệ", error)
            return

        self.saved = True
        super().accept()


class SpeakerAssignDialog(QDialog):
    """
    Gán người nói cho từng dòng phiên âm: chọn một hoặc nhiều dòng (Shift /
    Ctrl), chọn người trong danh sách rồi bấm "Gán".
    """

    def __init__(self, entries, participants, parent=None):
        super().__init__(parent)

        # True khi người dùng bấm Lưu.
        self.saved = False

        self._entries = list(entries)
        self._speakers = [entry.speaker for entry in self._entries]
        self._names = [person.name for person in participants]
        self._colors = speaker_color_map(participants)

        self.setWindowTitle("Gán người nói")
        self.setModal(True)
        self.resize(900, 600)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)

        title = QLabel("Gán người nói cho từng dòng")
        title.setObjectName("cardTitle")

        hint = QLabel(
            "Chọn một hoặc nhiều dòng (giữ Shift hoặc Ctrl để chọn nhiều "
            "dòng), chọn người nói ở dưới rồi bấm “Gán”. Ứng dụng chưa tự "
            "nhận diện giọng nói của từng người nên bước này do bạn quyết định."
        )
        hint.setObjectName("pageSubtitle")
        hint.setWordWrap(True)

        self.table = QTableWidget(len(self._entries), 3)
        self.table.setHorizontalHeaderLabels(["Mốc", "Người nói", "Nội dung"])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.ExtendedSelection
        )
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.table.setShowGrid(False)
        self.table.setStyleSheet(_TABLE_STYLE)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)

        for row, entry in enumerate(self._entries):
            self.table.setItem(
                row, 0, QTableWidgetItem(entry.timestamp or "—")
            )

            self.table.setItem(row, 1, QTableWidgetItem(""))

            text_item = QTableWidgetItem(entry.text)
            text_item.setToolTip(entry.text)
            self.table.setItem(row, 2, text_item)

            self._paint_row(row)

        # Hàng điều khiển: chọn người + nút Gán
        controls = QHBoxLayout()
        controls.setSpacing(10)

        controls.addWidget(QLabel("Gán các dòng đã chọn cho:"))

        self.speaker_combo = QComboBox()
        self.speaker_combo.addItem("(Chưa gán)", "")

        for name in self._names:
            self.speaker_combo.addItem(name, name)

        # Mặc định chọn người đầu tiên (nếu có) để thao tác nhanh.
        if self._names:
            self.speaker_combo.setCurrentIndex(1)

        self.assign_button = QPushButton("Gán")
        # Enter sau khi chọn dòng = bấm "Gán" (không phải "Lưu và đóng").
        self.assign_button.setDefault(True)
        self.assign_button.clicked.connect(self._on_assign_clicked)

        self.progress_label = QLabel("")
        self.progress_label.setObjectName("pageSubtitle")

        controls.addWidget(self.speaker_combo, 1)
        controls.addWidget(self.assign_button)
        controls.addStretch()
        controls.addWidget(self.progress_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save
            | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Lưu")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Hủy")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout.addWidget(title)
        layout.addWidget(hint)
        layout.addWidget(self.table, 1)
        layout.addLayout(controls)
        layout.addWidget(buttons)

        self._update_progress()

    # ------------------------------------------------------------------

    def speakers(self):
        """Người nói của từng dòng, theo thứ tự các dòng ("" = chưa gán)."""
        return list(self._speakers)

    def selected_rows(self):
        """Chỉ số các dòng đang được chọn, tăng dần."""
        return sorted({item.row() for item in self.table.selectedItems()})

    def assign_rows(self, rows, speaker):
        """Gán `speaker` ("" = bỏ gán) cho các dòng trong `rows`."""
        for row in rows:
            if 0 <= row < len(self._speakers):
                self._speakers[row] = speaker
                self._paint_row(row)

        self._update_progress()

    def accept(self):
        self.saved = True
        super().accept()

    # ------------------------------------------------------------------

    def _on_assign_clicked(self, _checked=False):
        rows = self.selected_rows()

        if not rows:
            QMessageBox.information(
                self,
                "Chưa chọn dòng",
                "Hãy chọn ít nhất một dòng ở bảng phía trên."
            )
            return

        self.assign_rows(rows, self.speaker_combo.currentData() or "")

    def _paint_row(self, row):
        """Hiển thị người nói của dòng `row` (đậm + màu riêng khi đã gán)."""
        speaker = self._speakers[row]
        item = self.table.item(row, 1)

        item.setText(speaker or DEFAULT_SPEAKER)

        font = item.font()
        font.setBold(bool(speaker))
        item.setFont(font)

        if speaker:
            color = self._colors.get(speaker, UNASSIGNED_COLOR)
        else:
            color = "#94A3B8"

        item.setForeground(QBrush(QColor(color)))

    def _update_progress(self):
        assigned = sum(1 for speaker in self._speakers if speaker)

        self.progress_label.setText(
            f"Đã gán {assigned}/{len(self._speakers)} dòng"
        )
