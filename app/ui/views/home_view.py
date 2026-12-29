
"""Trang chủ GhiHọp AI - Desktop Dashboard."""

from datetime import datetime

from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QSizePolicy, QToolButton
from app.ui.icons import pixmap
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QPushButton,
    QFrame,
    QScrollArea,
    QCheckBox,
)

from app.ui.views.weekly_chart import WeeklyDurationChart


class HomeView(QWidget):

    # Tín hiệu điều hướng
    open_record_requested = Signal()
    open_upload_requested = Signal()
    open_history_requested = Signal()

    def __init__(self):
        super().__init__()

        self.setup_ui()

    def setup_ui(self):
        self.setObjectName("homeView")

        # Vùng cuộn nội dung
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setObjectName("homeScroll")

        self.content = QWidget()
        self.content.setObjectName("homeContent")

        self.main_layout = QVBoxLayout(self.content)
        self.main_layout.setContentsMargins(25, 22, 25, 25)
        self.main_layout.setSpacing(18)

        # Hàng 1: Lời chào và ngày hiện tại
        self.main_layout.addWidget(self.create_header())

        # Hàng 2: Bốn thẻ thống kê
        self.main_layout.addWidget(self.create_stats())

        # Hàng 3: Thao tác nhanh và biểu đồ
        middle_layout = QGridLayout()
        middle_layout.setHorizontalSpacing(16)
        middle_layout.setVerticalSpacing(14)

        middle_layout.addWidget(
            self.create_quick_actions(), 0, 0
        )
        middle_layout.addWidget(
            self.create_weekly_chart(), 0, 1
        )

        middle_layout.setColumnStretch(0, 5)
        middle_layout.setColumnStretch(1, 4)

        self.main_layout.addLayout(middle_layout)

        # Hàng 4: Cuộc họp gần đây và việc cần làm
        bottom_layout = QGridLayout()
        bottom_layout.setHorizontalSpacing(16)
        bottom_layout.setVerticalSpacing(14)

        bottom_layout.addWidget(
            self.create_recent_meetings(), 0, 0
        )
        bottom_layout.addWidget(
            self.create_todos(), 0, 1
        )

        bottom_layout.setColumnStretch(0, 5)
        bottom_layout.setColumnStretch(1, 4)

        self.main_layout.addLayout(bottom_layout)
        self.main_layout.addStretch()

        self.scroll.setWidget(self.content)

        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.addWidget(self.scroll)

    # =================================================
    # HEADER
    # =================================================

    def create_header(self):
        container = QWidget()
        layout = QHBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        left_layout = QVBoxLayout()
        left_layout.setSpacing(5)

        title = QLabel("Chào mừng đến với GhiHọp AI 👋")
        title.setObjectName("homeTitle")

        subtitle = QLabel(
            "Ghi âm, phiên âm và tóm tắt cuộc họp "
            "bằng trí tuệ nhân tạo."
        )
        subtitle.setObjectName("homeSubtitle")

        left_layout.addWidget(title)
        left_layout.addWidget(subtitle)

        layout.addLayout(left_layout)
        layout.addStretch()

        # Ngày hiện tại
        self.date_label = QLabel()
        self.date_label.setObjectName("homeDateLabel")
        self.date_label.setText(
            datetime.now().strftime("%d/%m/%Y")
        )

        layout.addWidget(self.date_label, alignment=Qt.AlignmentFlag.AlignTop)

        return container

    # =================================================
    # STATISTICS
    # =================================================

    def create_stats(self):
        container = QWidget()
        layout = QGridLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setHorizontalSpacing(14)
        layout.setVerticalSpacing(12)

        self.stat_labels = {}

        stats = [
            ("meetings", "👥", "0", "Cuộc họp", "purple"),
            ("duration", "◷", "0h00", "Tổng thời lượng", "blue"),
            ("transcribed", "▤", "0", "Đã phiên âm", "indigo"),
            ("todos", "☑", "0", "Việc cần làm", "green"),
        ]

        for index, (key, icon, value, title, color) in enumerate(stats):
            card = self.create_stat_card(
                key, icon, value, title, color
            )
            layout.addWidget(card, 0, index)
            layout.setColumnStretch(index, 1)

        return container

    def create_stat_card(self, key, icon, value, title, color):
        card = QFrame()
        card.setObjectName("homeStatCard")
        card.setMinimumHeight(112)

        card_layout = QHBoxLayout(card)
        card_layout.setContentsMargins(15, 13, 15, 13)
        card_layout.setSpacing(12)

        icon_label = QLabel()
        name, tint = {"purple": ("users", "#6D3FC4"), "blue": ("clock", "#1F63C6"),
                      "green": ("tick", "#1B8A5A")}.get(color, ("doc", "#3A36D6"))
        icon_label.setPixmap(pixmap(name, tint, 26))
        icon_label.setObjectName(f"homeStatIcon_{color}")
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_label.setFixedSize(60, 60)

        text_layout = QVBoxLayout()
        text_layout.setSpacing(0)
        text_layout.addStretch()

        value_label = QLabel(value)
        value_label.setObjectName("homeStatValue")

        title_label = QLabel(title)
        title_label.setObjectName("homeStatTitle")

        text_layout.addWidget(value_label)
        text_layout.addWidget(title_label)
        text_layout.addStretch()

        card_layout.addWidget(icon_label)
        card_layout.addLayout(text_layout, 1)

        self.stat_labels[key] = value_label

        return card

    def update_stats(
        self,
        meetings=0,
        duration="0h00",
        transcribed=0,
        todos=0
    ):
        """Cập nhật thống kê bằng dữ liệu thực tế."""

        self.stat_labels["meetings"].setText(str(meetings))
        self.stat_labels["duration"].setText(str(duration))
        self.stat_labels["transcribed"].setText(str(transcribed))
        self.stat_labels["todos"].setText(str(todos))

    # =================================================
    # QUICK ACTIONS
    # =================================================

    def create_quick_actions(self):
        card = QFrame()
        card.setObjectName("homeSectionCard")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 18)
        layout.setSpacing(13)

        title = QLabel("Thao tác nhanh")
        title.setObjectName("homeSectionTitle")

        layout.addWidget(title)

        buttons_layout = QHBoxLayout()
        buttons_layout.setSpacing(12)

        self.record_button = QToolButton()
        self.record_button.setText(
            "Ghi âm cuộc họp\n"
            "Ghi âm trực tiếp và phiên âm"
        )
        self.record_button.setObjectName("homeActionButton")
        self.record_button.setMinimumHeight(125)
        self.record_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.record_button.setIcon(QIcon(pixmap("mic", "#3A36D6", 28)))
        self.record_button.setIconSize(QSize(28, 28))
        self.record_button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.record_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.record_button.clicked.connect(
            self.open_record_requested.emit
        )

        self.upload_button = QToolButton()
        self.upload_button.setText(
            "Tải tệp âm thanh\n"
            "Chuyển đổi file MP3, WAV, M4A..."
        )
        self.upload_button.setObjectName("homeActionButton")
        self.upload_button.setMinimumHeight(125)
        self.upload_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.upload_button.setIcon(QIcon(pixmap("upload", "#3A36D6", 28)))
        self.upload_button.setIconSize(QSize(28, 28))
        self.upload_button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self.upload_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.upload_button.clicked.connect(
            self.open_upload_requested.emit
        )

        buttons_layout.addWidget(self.record_button)
        buttons_layout.addWidget(self.upload_button)

        layout.addLayout(buttons_layout)

        return card

    # =================================================
    # WEEKLY CHART
    # =================================================

    def create_weekly_chart(self):
        card = QFrame()
        card.setObjectName("homeSectionCard")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 18)
        layout.setSpacing(10)

        title = QLabel("Thời lượng họp (7 ngày)")
        title.setObjectName("homeSectionTitle")

        layout.addWidget(title)

        # Biểu đồ cột theo ngày; chưa có dữ liệu thì tự hiện dòng
        # "Biểu đồ sẽ hiển thị khi có dữ liệu cuộc họp."
        self.weekly_chart = WeeklyDurationChart()

        layout.addWidget(self.weekly_chart)

        return card

    def set_weekly_chart(self, records):
        """
        Cập nhật biểu đồ 7 ngày bằng các cặp (created_at, duration) của mọi
        cuộc họp đã lưu (xem app.core.stats.meeting_records).
        """

        self.weekly_chart.set_records(records)

    # =================================================
    # RECENT MEETINGS
    # =================================================

    def create_recent_meetings(self):
        card = QFrame()
        card.setObjectName("homeSectionCard")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(10)

        header = QHBoxLayout()

        title = QLabel("Cuộc họp gần đây")
        title.setObjectName("homeSectionTitle")

        view_all = QPushButton("Xem tất cả  →")
        view_all.setObjectName("homeTextButton")
        view_all.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        view_all.clicked.connect(
            self.open_history_requested.emit
        )

        header.addWidget(title)
        header.addStretch()
        header.addWidget(view_all)

        layout.addLayout(header)

        self.meetings_layout = QVBoxLayout()
        self.meetings_layout.setSpacing(0)

        self.meeting_empty_label = QLabel(
            "Chưa có cuộc họp nào.\n"
            "Hãy ghi âm hoặc tải tệp âm thanh đầu tiên."
        )
        self.meeting_empty_label.setObjectName(
            "homeEmptyMessage"
        )
        self.meeting_empty_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        self.meeting_empty_label.setMinimumHeight(115)
        self.meeting_empty_label.setWordWrap(True)

        self.meetings_layout.addWidget(
            self.meeting_empty_label
        )

        layout.addLayout(self.meetings_layout)

        return card

    def set_recent_meetings(self, meetings):
        """Hiển thị tối đa 5 cuộc họp gần đây."""

        self.clear_layout(self.meetings_layout)

        if not meetings:
            self.meeting_empty_label = QLabel(
                "Chưa có cuộc họp nào.\n"
                "Hãy ghi âm hoặc tải tệp âm thanh đầu tiên."
            )
            self.meeting_empty_label.setObjectName(
                "homeEmptyMessage"
            )
            self.meeting_empty_label.setAlignment(
                Qt.AlignmentFlag.AlignCenter
            )
            self.meeting_empty_label.setMinimumHeight(115)
            self.meeting_empty_label.setWordWrap(True)

            self.meetings_layout.addWidget(
                self.meeting_empty_label
            )
            return

        for meeting in meetings[:5]:
            row = QFrame()
            row.setObjectName("homeMeetingRow")

            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(5, 9, 5, 9)
            row_layout.setSpacing(10)

            icon = QLabel("▤")
            icon.setObjectName("homeMeetingIcon")
            icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
            icon.setFixedSize(38, 38)

            information_layout = QVBoxLayout()
            information_layout.setSpacing(3)

            name = QLabel(meeting.get("title", "Cuộc họp"))
            name.setObjectName("homeMeetingName")

            detail = QLabel(
                f'{meeting.get("date", "")}  ·  '
                f'{meeting.get("duration", "")}'
            )
            detail.setObjectName("homeMeetingDetail")

            information_layout.addWidget(name)
            information_layout.addWidget(detail)

            status = QLabel(meeting.get("status", "Chưa xử lý"))
            status.setObjectName("homeMeetingStatus")
            status.setAlignment(Qt.AlignmentFlag.AlignCenter)

            row_layout.addWidget(icon)
            row_layout.addLayout(information_layout, 1)
            row_layout.addWidget(status)

            self.meetings_layout.addWidget(row)

    # =================================================
    # TODOS
    # =================================================

    def create_todos(self):
        card = QFrame()
        card.setObjectName("homeSectionCard")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 15, 18, 15)
        layout.setSpacing(10)

        header = QHBoxLayout()

        title = QLabel("Việc cần làm")
        title.setObjectName("homeSectionTitle")

        header.addWidget(title)
        header.addStretch()

        layout.addLayout(header)

        self.todos_layout = QVBoxLayout()
        self.todos_layout.setSpacing(5)

        self.todo_empty_label = QLabel(
            "Chưa có công việc nào.\n"
            "Các việc cần làm từ cuộc họp sẽ hiển thị tại đây."
        )
        self.todo_empty_label.setObjectName(
            "homeEmptyMessage"
        )
        self.todo_empty_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        self.todo_empty_label.setMinimumHeight(115)
        self.todo_empty_label.setWordWrap(True)

        self.todos_layout.addWidget(self.todo_empty_label)
        layout.addLayout(self.todos_layout)

        return card

    def set_todos(self, todos):
        """Hiển thị danh sách công việc."""

        self.clear_layout(self.todos_layout)

        if not todos:
            self.todo_empty_label = QLabel(
                "Chưa có công việc nào.\n"
                "Các việc cần làm từ cuộc họp sẽ hiển thị tại đây."
            )
            self.todo_empty_label.setObjectName(
                "homeEmptyMessage"
            )
            self.todo_empty_label.setAlignment(
                Qt.AlignmentFlag.AlignCenter
            )
            self.todo_empty_label.setMinimumHeight(115)
            self.todo_empty_label.setWordWrap(True)

            self.todos_layout.addWidget(self.todo_empty_label)
            return

        for todo in todos[:5]:
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(2, 5, 2, 5)
            row_layout.setSpacing(8)

            checkbox = QCheckBox(todo.get("title", "Công việc"))
            checkbox.setObjectName("homeTodoCheck")
            checkbox.setChecked(
                bool(todo.get("completed", False))
            )

            deadline = QLabel(todo.get("deadline", ""))
            deadline.setObjectName("homeTodoDeadline")

            row_layout.addWidget(checkbox, 1)
            row_layout.addWidget(deadline)

            self.todos_layout.addWidget(row)

    # =================================================
    # HELPER
    # =================================================

    def clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)

            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

            child_layout = item.layout()
            if child_layout is not None:
                self.clear_layout(child_layout)
