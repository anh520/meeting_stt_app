"""
weekly_chart.py

Biểu đồ cột "Thời lượng họp (7 ngày)" của Trang chủ.

Không dùng thư viện vẽ biểu đồ: mỗi ngày là một cột gồm nhãn thời lượng,
thanh màu và nhãn thứ. Số liệu do app/core/stats.py tính.
"""

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.core.stats import (
    format_duration_short,
    scaled_height,
    weekday_label,
    weekday_name,
    weekly_stats,
)


# Chưa có cuộc họp nào (giữ đúng dòng chữ cũ của Trang chủ).
EMPTY_MESSAGE = "Biểu đồ sẽ hiển thị khi có dữ liệu cuộc họp."

_BAR_COLOR = "#A9A7EE"
_TODAY_BAR_COLOR = "#3A36D6"
_BASELINE_COLOR = "#E4E6F0"
_TEXT_COLOR = "#64748B"
_TODAY_TEXT_COLOR = "#3A36D6"


def _clear_layout(layout):
    """Gỡ và xóa mọi thành phần (kể cả bố cục con) khỏi một layout."""
    while layout.count():
        item = layout.takeAt(0)

        widget = item.widget()
        if widget is not None:
            widget.deleteLater()

        child_layout = item.layout()
        if child_layout is not None:
            _clear_layout(child_layout)


class WeeklyDurationChart(QWidget):
    """Biểu đồ cột thời lượng họp theo ngày trong 7 ngày gần nhất."""

    BAR_MAX_HEIGHT = 72
    BAR_MIN_HEIGHT = 4
    BASELINE_HEIGHT = 3
    BAR_WIDTH = 26

    def __init__(self, parent=None):
        super().__init__(parent)

        self._records = []
        # Ngày của lần vẽ gần nhất; None khi chưa nhận dữ liệu nào.
        self._rendered_day = None

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(8)

        self._show_message(EMPTY_MESSAGE)

    # ------------------------------------------------------------------

    def set_records(self, records, today=None):
        """
        Nhận dữ liệu mới và vẽ lại. `records` là các cặp
        (created_at, duration_giây) của mọi cuộc họp đã lưu.
        """
        self._records = list(records or [])
        self._render(today or date.today())

    def showEvent(self, event):
        super().showEvent(event)

        # Mở lại Trang chủ sau khi sang ngày mới: dịch khung 7 ngày theo
        # ngày hiện tại, không cần đọc lại file.
        today = date.today()

        if self._rendered_day is not None and self._rendered_day != today:
            self._render(today)

    # ------------------------------------------------------------------

    def _render(self, today):
        self._rendered_day = today
        _clear_layout(self._layout)

        stats = weekly_stats(self._records, today)

        total_seconds = sum(item.seconds for item in stats)
        total_meetings = sum(item.meetings for item in stats)

        if total_seconds <= 0:
            if not self._records:
                text = EMPTY_MESSAGE
            elif total_meetings == 0:
                text = "Chưa có cuộc họp nào trong 7 ngày qua."
            else:
                text = (
                    "Các cuộc họp trong 7 ngày qua "
                    "chưa có thông tin thời lượng."
                )

            self._show_message(text)
            return

        peak = max(item.seconds for item in stats)

        columns = QHBoxLayout()
        columns.setSpacing(8)

        for item in stats:
            columns.addLayout(
                self._create_column(item, peak, item.day == today),
                1
            )

        self._layout.addLayout(columns)

        summary = QLabel(
            f"7 ngày qua: {total_meetings} cuộc họp · "
            f"{format_duration_short(total_seconds)}"
        )
        summary.setAlignment(Qt.AlignmentFlag.AlignCenter)
        summary.setStyleSheet(
            f"color: {_TEXT_COLOR}; font-size: 12px; background: transparent;"
        )

        self._layout.addWidget(summary)

    def _show_message(self, text):
        label = QLabel(text)
        label.setObjectName("homeChartPlaceholder")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setMinimumHeight(105)
        label.setWordWrap(True)

        self.message_label = label
        self._layout.addWidget(label)

    def _create_column(self, item, peak, is_today):
        """Một cột: nhãn thời lượng, thanh màu, nhãn thứ (từ trên xuống)."""
        column = QVBoxLayout()
        column.setSpacing(4)
        # Đẩy nội dung xuống đáy để chân các thanh luôn thẳng hàng.
        column.addStretch(1)

        weight = "bold" if is_today else "normal"
        text_color = _TODAY_TEXT_COLOR if is_today else _TEXT_COLOR

        value = QLabel(
            format_duration_short(item.seconds) if item.seconds else ""
        )
        value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        value.setStyleSheet(
            f"color: {text_color}; font-size: 11px; "
            f"font-weight: {weight}; background: transparent;"
        )

        height = scaled_height(
            item.seconds,
            peak,
            self.BAR_MAX_HEIGHT,
            self.BAR_MIN_HEIGHT
        )

        if height:
            color = _TODAY_BAR_COLOR if is_today else _BAR_COLOR
        else:
            height = self.BASELINE_HEIGHT
            color = _BASELINE_COLOR

        # Phải đặt cả chiều rộng: widget trơn không có kích thước gợi ý sẽ
        # bị bố cục co về 0 khi căn giữa.
        bar = QFrame()
        bar.setFixedSize(self.BAR_WIDTH, height)
        bar.setStyleSheet(
            f"QFrame {{ background-color: {color}; border-radius: 3px; }}"
        )

        name = QLabel(weekday_label(item.day))
        name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name.setStyleSheet(
            f"color: {text_color}; font-size: 11px; "
            f"font-weight: {weight}; background: transparent;"
        )

        tooltip = self._tooltip_text(item)

        for widget in (value, bar, name):
            widget.setToolTip(tooltip)

        column.addWidget(value)
        column.addWidget(bar, 0, Qt.AlignmentFlag.AlignHCenter)
        column.addWidget(name)

        return column

    @staticmethod
    def _tooltip_text(item):
        title = f"{weekday_name(item.day)} {item.day:%d/%m/%Y}"

        if not item.meetings:
            return f"{title}\nKhông có cuộc họp"

        return (
            f"{title}\n{item.meetings} cuộc họp · "
            f"{format_duration_short(item.seconds)}"
        )
