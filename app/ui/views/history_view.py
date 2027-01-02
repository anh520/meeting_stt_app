
"""Màn hình quản lý lịch sử cuộc họp."""

import csv
from datetime import datetime, date

from PySide6.QtCore import Qt, Signal, QDate
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QLineEdit,
    QComboBox,
    QFrame,
    QScrollArea,
    QFileDialog,
    QMessageBox,
    QDateEdit,
)


class HistoryView(QWidget):
    """Hiển thị, tìm kiếm, lọc và quản lý lịch sử cuộc họp."""

    open_meeting_requested = Signal(str)
    rename_meeting_requested = Signal(str, str)
    delete_meeting_requested = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)

        self.meetings = []
        self.filtered_meetings = []

        self.current_page = 1
        self.page_size = 10
        self.total_pages = 1

        self.setup_ui()

    def setup_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(30, 28, 30, 25)
        main_layout.setSpacing(18)

        # =====================================
        # 1. TIÊU ĐỀ
        # =====================================

        header = QHBoxLayout()

        title_area = QVBoxLayout()
        title_area.setSpacing(5)

        title = QLabel("Lịch sử cuộc họp")
        title.setObjectName("pageTitle")

        self.count_label = QLabel("Đang tải lịch sử...")
        self.count_label.setObjectName("pageSubtitle")

        title_area.addWidget(title)
        title_area.addWidget(self.count_label)

        header.addLayout(title_area)
        header.addStretch()

        self.export_button = QPushButton("Xuất CSV")
        self.export_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.export_button.clicked.connect(self.export_csv)

        header.addWidget(self.export_button)
        self.upload_button = QPushButton("Tải tệp lên")
        self.record_button = QPushButton("Ghi âm mới")
        self.record_button.setObjectName("primaryButton")
        header.addWidget(self.upload_button)
        header.addWidget(self.record_button)
        main_layout.addLayout(header)

        # =====================================
        # 2. THANH TÌM KIẾM VÀ SẮP XẾP
        # =====================================

        search_layout = QHBoxLayout()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(
            "Tìm theo tên hoặc nội dung phiên âm..."
        )
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(
            self.reset_and_render
        )

        search_layout.addWidget(self.search_input, 1)

        self.sort_combo = QComboBox()
        self.sort_combo.addItem("Mới nhất", "new")
        self.sort_combo.addItem("Cũ nhất", "old")
        self.sort_combo.addItem(
            "Thời lượng dài nhất", "long"
        )
        self.sort_combo.currentIndexChanged.connect(
            self.reset_and_render
        )

        search_layout.addWidget(self.sort_combo)
        main_layout.addLayout(search_layout)

        # =====================================
        # 3. BỘ LỌC TRẠNG THÁI, NGÀY VÀ THÁNG
        # =====================================

        filter_layout = QHBoxLayout()
        filter_layout.setSpacing(10)

        status_title = QLabel("Trạng thái:")
        status_title.setObjectName("pageSubtitle")
        filter_layout.addWidget(status_title)

        self.status_combo = QComboBox()
        self.status_combo.addItem("Tất cả", "all")
        self.status_combo.addItem("Đã phiên âm", "done")
        self.status_combo.addItem("Chưa phiên âm", "pending")
        self.status_combo.currentIndexChanged.connect(
            self.reset_and_render
        )

        filter_layout.addWidget(self.status_combo)

        tag_title = QLabel("Thẻ:")
        tag_title.setObjectName("pageSubtitle")
        filter_layout.addWidget(tag_title)
        self.tag_filter = QComboBox()
        self.fill_tag_filter([])
        self.tag_filter.currentIndexChanged.connect(self.reset_and_render)
        filter_layout.addWidget(self.tag_filter)
        date_title = QLabel("Từ:")
        date_title.setObjectName("pageSubtitle")
        filter_layout.addWidget(date_title)

        self.start_date_edit = QDateEdit()
        self.start_date_edit.setCalendarPopup(True)
        self.start_date_edit.setDisplayFormat("dd/MM/yyyy")
        self.start_date_edit.setDate(QDate(2000, 1, 1))
        self.start_date_edit.dateChanged.connect(
            self.reset_and_render
        )

        filter_layout.addWidget(self.start_date_edit)

        end_title = QLabel("Đến:")
        end_title.setObjectName("pageSubtitle")
        filter_layout.addWidget(end_title)

        self.end_date_edit = QDateEdit()
        self.end_date_edit.setCalendarPopup(True)
        self.end_date_edit.setDisplayFormat("dd/MM/yyyy")
        self.end_date_edit.setDate(QDate.currentDate())
        self.end_date_edit.dateChanged.connect(
            self.reset_and_render
        )

        filter_layout.addWidget(self.end_date_edit)

        self.month_combo = QComboBox()
        self.month_combo.addItem("Tất cả tháng", "all")
        self.month_combo.currentIndexChanged.connect(
            self.reset_and_render
        )

        filter_layout.addWidget(self.month_combo)

        self.clear_filter_button = QPushButton("Xóa lọc")
        self.clear_filter_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.clear_filter_button.clicked.connect(
            self.clear_filters
        )

        filter_layout.addWidget(self.clear_filter_button)
        filter_layout.addStretch()

        main_layout.addLayout(filter_layout)

        # Nút lọc nhanh giống bản demo (thay cho ô "Trạng thái")
        status_title.hide()
        self.status_combo.hide()
        chips = QHBoxLayout()
        self.chips = []
        for index in range(self.status_combo.count()):
            chip = QPushButton(self.status_combo.itemText(index))
            chip.setObjectName("filterChip")
            chip.setCheckable(True)
            chip.setAutoExclusive(True)
            chip.setChecked(index == 0)
            chip.clicked.connect(
                lambda _=False, i=index: self.status_combo.setCurrentIndex(i))
            chips.addWidget(chip)
            self.chips.append(chip)
        self.status_combo.currentIndexChanged.connect(
            lambda i: self.chips[i].setChecked(True))
        # Nút trạng thái nằm cùng hàng với bộ lọc ngày tháng
        filter_layout.insertLayout(0, chips)
        filter_layout.setSpacing(6)
        tag_title.hide()
        for date_edit in (self.start_date_edit, self.end_date_edit):
            date_edit.setMinimumWidth(140)

        # =====================================
        # 4. DANH SÁCH CUỘC HỌP
        # =====================================

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)

        self.list_container = QWidget()

        self.list_layout = QVBoxLayout(self.list_container)
        self.list_layout.setContentsMargins(0, 0, 5, 0)
        self.list_layout.setSpacing(10)

        self.scroll_area.setWidget(self.list_container)
        main_layout.addWidget(self.scroll_area, 1)

        # =====================================
        # 5. THANH PHÂN TRANG
        # =====================================

        pagination_layout = QHBoxLayout()

        self.page_info_label = QLabel("Trang 1/1")
        self.page_info_label.setObjectName("pageSubtitle")

        pagination_layout.addWidget(self.page_info_label)
        pagination_layout.addStretch()

        page_size_label = QLabel("Số mục:")
        page_size_label.setObjectName("pageSubtitle")

        pagination_layout.addWidget(page_size_label)

        self.page_size_combo = QComboBox()
        self.page_size_combo.addItem("5", 5)
        self.page_size_combo.addItem("10", 10)
        self.page_size_combo.addItem("20", 20)

        # Mặc định hiển thị 10 cuộc họp mỗi trang
        self.page_size_combo.setCurrentIndex(1)

        self.page_size_combo.currentIndexChanged.connect(
        self.change_page_size
        )

        pagination_layout.addWidget(self.page_size_combo)

        self.previous_button = QPushButton("← Trước")
        self.previous_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.previous_button.clicked.connect(
            self.go_previous_page
        )

        pagination_layout.addWidget(self.previous_button)

        self.current_page_label = QLabel("1")
        self.current_page_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        self.current_page_label.setMinimumWidth(35)

        pagination_layout.addWidget(self.current_page_label)

        self.next_button = QPushButton("Sau →")
        self.next_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        self.next_button.clicked.connect(
            self.go_next_page
        )

        pagination_layout.addWidget(self.next_button)

        main_layout.addLayout(pagination_layout)

    # =====================================
    # NHẬN DỮ LIỆU
    # =====================================

    def set_meetings(self, meetings):
        """Nhận danh sách Meeting từ MainWindow."""

        self.meetings = list(meetings)
        self.current_page = 1

        self.refresh_month_options()
        self.fill_tag_filter(self.meetings)
        done = sum(bool(m.segments) for m in self.meetings)
        counts = (len(self.meetings), done, len(self.meetings) - done)
        for index, (chip, count) in enumerate(zip(self.chips, counts)):
            chip.setText(f"{self.status_combo.itemText(index)}  {count}")
            chip.setMinimumWidth(chip.sizeHint().width())
        self.render_meetings()

    def refresh_month_options(self):
        """Tạo danh sách tháng dựa trên dữ liệu cuộc họp."""

        current_month = self.month_combo.currentData()

        months = set()

        for meeting in self.meetings:
            meeting_date = self.parse_date(meeting.created_at)

            if meeting_date:
                months.add(meeting_date.strftime("%Y-%m"))

        self.month_combo.blockSignals(True)
        self.month_combo.clear()
        self.month_combo.addItem("Tất cả tháng", "all")

        for month in sorted(months, reverse=True):
            month_date = datetime.strptime(
                month, "%Y-%m"
            )

            label = month_date.strftime("%m/%Y")
            self.month_combo.addItem(label, month)

        index = self.month_combo.findData(current_month)

        if index >= 0:
            self.month_combo.setCurrentIndex(index)

        self.month_combo.blockSignals(False)

    # =====================================
    # HÀM HỖ TRỢ
    # =====================================

    @staticmethod
    def parse_date(value):
        """Chuyển ngày ISO thành date."""

        try:
            return datetime.fromisoformat(
                value.replace("Z", "+00:00")
            ).date()

        except (ValueError, TypeError, AttributeError):
            return None

    @staticmethod
    def format_date(value):
        try:
            return datetime.fromisoformat(
                value.replace("Z", "+00:00")
            ).strftime("%d/%m/%Y")

        except (ValueError, TypeError, AttributeError):
            return "Không rõ ngày"

    @staticmethod
    def format_duration(value):
        seconds = max(0, int(value or 0))

        if seconds >= 3600:
            return (
                f"{seconds // 3600} giờ "
                f"{(seconds % 3600) // 60:02d} phút"
            )

        return (
            f"{seconds // 60:02d} phút "
            f"{seconds % 60:02d} giây"
        )

    def clear_list(self):
        while self.list_layout.count():
            item = self.list_layout.takeAt(0)
            widget = item.widget()

            if widget is not None:
                widget.deleteLater()

    # =====================================
    # LỌC VÀ PHÂN TRANG
    # =====================================

    def reset_and_render(self, *args):
        """Đưa về trang đầu khi người dùng thay đổi bộ lọc."""

        self.current_page = 1
        self.render_meetings()

    def fill_tag_filter(self, meetings):
        current = self.tag_filter.currentData()
        tags = ["Công việc", "Học tập", "Dự án", "Khác"]
        tags += sorted({m.tag for m in meetings if m.tag} - set(tags))
        self.tag_filter.blockSignals(True)
        self.tag_filter.clear()
        self.tag_filter.addItem("Tất cả thẻ", "")
        for tag in tags:
            self.tag_filter.addItem(tag, tag)
        self.tag_filter.setCurrentIndex(max(0, self.tag_filter.findData(current)))
        self.tag_filter.blockSignals(False)

    def clear_filters(self):
        """Xóa các bộ lọc và trở về trạng thái ban đầu."""

        self.search_input.clear()

        self.status_combo.setCurrentIndex(0)
        self.sort_combo.setCurrentIndex(0)
        self.month_combo.setCurrentIndex(0)
        self.tag_filter.setCurrentIndex(0)

        self.start_date_edit.setDate(QDate(2000, 1, 1))
        self.end_date_edit.setDate(QDate.currentDate())

        self.current_page = 1
        self.render_meetings()

    def change_page_size(self):
        self.page_size = self.page_size_combo.currentData()
        self.current_page = 1
        self.render_meetings()

    def go_previous_page(self):
        if self.current_page > 1:
            self.current_page -= 1
            self.render_meetings()

    def go_next_page(self):
        if self.current_page < self.total_pages:
            self.current_page += 1
            self.render_meetings()

    def update_pagination(self, total_items):
        """Cập nhật trạng thái thanh phân trang."""

        self.total_pages = max(
            1,
            (total_items + self.page_size - 1) // self.page_size
        )

        self.current_page = min(
            self.current_page,
            self.total_pages
        )

        start = (
            (self.current_page - 1) * self.page_size + 1
            if total_items else 0
        )

        end = min(
            self.current_page * self.page_size,
            total_items
        )

        self.page_info_label.setText(
            f"Hiển thị {start}–{end} / {total_items} cuộc họp"
        )

        self.current_page_label.setText(
            str(self.current_page)
        )

        self.previous_button.setEnabled(
            self.current_page > 1
        )

        self.next_button.setEnabled(
            self.current_page < self.total_pages
        )

    # =====================================
    # HIỂN THỊ DANH SÁCH
    # =====================================

    def render_meetings(self, *args):
        """Lọc, sắp xếp, phân trang và vẽ danh sách."""

        keyword = self.search_input.text().strip().casefold()
        status = self.status_combo.currentData()
        sort_type = self.sort_combo.currentData()

        start_date = date.fromisoformat(
            self.start_date_edit.date().toString("yyyy-MM-dd")
        )

        end_date = date.fromisoformat(
            self.end_date_edit.date().toString("yyyy-MM-dd")
        )

        selected_month = self.month_combo.currentData()

        # Kiểm tra khoảng ngày hợp lệ
        if start_date > end_date:
            self.clear_list()
            self.count_label.setText(
                "Ngày bắt đầu không được sau ngày kết thúc."
            )
            self.update_pagination(0)
            self.export_button.setEnabled(False)
            return

        meetings = []

        for meeting in self.meetings:
            # Tìm kiếm theo tên và nội dung
            searchable_text = (
                f"{meeting.title or ''} "
                f"{meeting.transcript or ''}"
            ).casefold()

            tag = self.tag_filter.currentData()
            if tag and (meeting.tag or "") != tag:
                continue

            if keyword and keyword not in searchable_text:
                continue

            # Lọc trạng thái phiên âm
            has_transcript = bool(meeting.segments)

            if status == "done" and not has_transcript:
                continue

            if status == "pending" and has_transcript:
                continue

            # Lọc theo ngày
            meeting_date = self.parse_date(meeting.created_at)

            if meeting_date is None:
                continue

            if not (start_date <= meeting_date <= end_date):
                continue

            # Lọc theo tháng
            if selected_month != "all":
                month_value = meeting_date.strftime("%Y-%m")

                if month_value != selected_month:
                    continue

            meetings.append(meeting)

        # Sắp xếp
        if sort_type == "old":
            meetings.sort(key=lambda m: m.created_at)

        elif sort_type == "long":
            meetings.sort(
                key=lambda m: m.duration or 0,
                reverse=True
            )

        else:
            meetings.sort(
                key=lambda m: m.created_at,
                reverse=True
            )

        self.filtered_meetings = meetings

        self.count_label.setText(
            f"{len(self.meetings)} cuộc họp · "
            f"Đang hiển thị {len(meetings)} cuộc họp"
        )

        self.export_button.setEnabled(bool(meetings))

        # Cập nhật phân trang
        self.update_pagination(len(meetings))

        self.clear_list()

        if not meetings:
            empty = QLabel(
                "Không tìm thấy cuộc họp phù hợp."
                if self.meetings
                else "Lịch sử đang trống. "
                     "Các cuộc họp đã lưu sẽ xuất hiện tại đây."
            )

            empty.setAlignment(
                Qt.AlignmentFlag.AlignCenter
            )
            empty.setObjectName("pageSubtitle")
            empty.setMinimumHeight(180)

            self.list_layout.addWidget(empty)
            self.list_layout.addStretch()
            return

        # Chỉ hiển thị các mục thuộc trang hiện tại
        start_index = (
            self.current_page - 1
        ) * self.page_size

        end_index = start_index + self.page_size

        page_meetings = meetings[start_index:end_index]

        last_group = None
        for meeting in page_meetings:
            group = self.group_of(self.parse_date(meeting.created_at))
            if sort_type != "long" and group != last_group:
                heading = QLabel(group)
                heading.setObjectName("sectionTitle")
                self.list_layout.addWidget(heading)
                last_group = group
            self.list_layout.addWidget(
                self.create_meeting_row(meeting)
            )

        self.list_layout.addStretch()

    # =====================================
    # TẠO THẺ CUỘC HỌP
    # =====================================

    @staticmethod
    def group_of(day):
        age = (date.today() - day).days
        if age <= 0:
            return "Hôm nay"
        if age == 1:
            return "Hôm qua"
        if age < 7:
            return "Tuần này"
        return "Tháng này" if age < 30 else "Cũ hơn"

    def create_meeting_row(self, meeting):
        """Tạo một thẻ hiển thị thông tin cuộc họp."""

        card = QFrame()
        card.setObjectName("historyMeetingCard")

        layout = QHBoxLayout(card)
        layout.setContentsMargins(16, 13, 16, 13)
        layout.setSpacing(12)

        icon = QLabel("▤")
        icon.setObjectName("historyMeetingIcon")
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setFixedSize(42, 42)

        layout.addWidget(icon)

        info_layout = QVBoxLayout()
        info_layout.setSpacing(5)

        name_label = QLabel(
            meeting.title or "Cuộc họp không có tên"
        )
        name_label.setObjectName("historyMeetingTitle")
        name_label.setWordWrap(True)

        date_text = self.format_date(meeting.created_at)
        duration_text = self.format_duration(meeting.duration)

        meta_label = QLabel(
            f"{date_text}  ·  {duration_text}"
        )
        meta_label.setObjectName("historyMeetingMeta")

        info_layout.addWidget(name_label)
        info_layout.addWidget(meta_label)

        layout.addLayout(info_layout, 1)

        status_label = QLabel(
            "Đã phiên âm"
            if meeting.segments
            else "Chưa phiên âm"
        )

        status_label.setObjectName(
            "historyStatusDone"
            if meeting.segments
            else "historyStatusPending"
        )

        layout.addWidget(status_label)

        open_button = QPushButton("Xem")
        open_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        open_button.clicked.connect(
            lambda checked=False, mid=meeting.id:
            self.open_meeting_requested.emit(mid)
        )

        layout.addWidget(open_button)

        rename_button = QPushButton("Đổi tên")
        rename_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        rename_button.clicked.connect(
            lambda checked=False, mid=meeting.id,
                   old=meeting.title:
            self.rename_meeting_requested.emit(mid, old)
        )

        layout.addWidget(rename_button)

        delete_button = QPushButton("Xóa")
        delete_button.setCursor(
            Qt.CursorShape.PointingHandCursor
        )
        delete_button.clicked.connect(
            lambda checked=False, mid=meeting.id:
            self.delete_meeting_requested.emit(mid)
        )

        layout.addWidget(delete_button)

        return card

    # =====================================
    # XUẤT CSV
    # =====================================

    def export_csv(self):
        """Xuất toàn bộ kết quả đang lọc ra CSV."""

        if not self.filtered_meetings:
            QMessageBox.information(
                self,
                "Thông báo",
                "Không có cuộc họp để xuất."
            )
            return

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Xuất lịch sử cuộc họp",
            "lich_su_cuoc_hop.csv",
            "CSV (*.csv)"
        )

        if not path:
            return

        if not path.lower().endswith(".csv"):
            path += ".csv"

        try:
            with open(
                path,
                "w",
                newline="",
                encoding="utf-8-sig"
            ) as file:

                writer = csv.writer(file)

                writer.writerow([
                    "ID",
                    "Tên cuộc họp",
                    "Ngày tạo",
                    "Thời lượng (giây)",
                    "Trạng thái",
                    "Nội dung phiên âm"
                ])

                # Xuất toàn bộ kết quả đã lọc,
                # không chỉ trang đang mở.
                for meeting in self.filtered_meetings:
                    writer.writerow([
                        meeting.id,
                        meeting.title,
                        meeting.created_at,
                        meeting.duration,
                        (
                            "Đã phiên âm"
                            if meeting.segments
                            else "Chưa phiên âm"
                        ),
                        meeting.transcript
                    ])

            QMessageBox.information(
                self,
                "Xuất thành công",
                f"Đã xuất lịch sử cuộc họp:\n{path}"
            )

        except Exception as error:
            QMessageBox.warning(
                self,
                "Lỗi xuất CSV",
                f"Không thể xuất file:\n{error}"
            )
