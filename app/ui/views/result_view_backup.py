
"""Trang Tóm tắt và kết quả cuộc họp của GhiHọp AI."""

from pathlib import Path
from datetime import datetime
from html import escape
import re
from app.core.exporter import Exporter
from app.core.storage import Storage

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QTextEdit, QPushButton, QLineEdit,
    QFrame, QScrollArea, QFileDialog, QMessageBox,
    QApplication, QSizePolicy
)




def format_time(seconds):
    """Chuyển giây thành MM:SS hoặc HH:MM:SS."""
    seconds = max(0, int(seconds or 0))

    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60

    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"

    return f"{minutes:02d}:{secs:02d}"


class ResultView(QWidget):

    def __init__(self):
        super().__init__()

        self.meeting = None
        self.is_editing = False

        self.setup_ui()

    # =========================================================
    # GIAO DIỆN
    # =========================================================

    def setup_ui(self):

        self.setObjectName("resultPage")

        root = QVBoxLayout(self)
        root.setContentsMargins(30, 24, 30, 24)
        root.setSpacing(14)

        # Tiêu đề cuộc họp
        self.title_label = QLabel("Kết quả cuộc họp")
        self.title_label.setObjectName("pageTitle")

        self.meta_label = QLabel(
            "Chưa có cuộc họp nào được phiên âm."
        )
        self.meta_label.setObjectName("pageSubtitle")

        root.addWidget(self.title_label)
        root.addWidget(self.meta_label)

        # Thanh công cụ
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        self.copy_button = QPushButton("Sao chép")
        self.pdf_button = QPushButton("PDF")
        self.docx_button = QPushButton("Word")
        self.srt_button = QPushButton(".srt")
        self.edit_button = QPushButton("Chỉnh sửa")

        for button in (
            self.copy_button,
            self.pdf_button,
            self.docx_button,
            self.srt_button
        ):
            button.setObjectName("secondaryButton")
            toolbar.addWidget(button)

        toolbar.addStretch()

        root.addLayout(toolbar)

        # PDF chưa được triển khai trong Exporter
        self.pdf_button.setEnabled(False)
        self.pdf_button.setToolTip(
            "Chức năng xuất PDF sẽ được bổ sung ở bước sau."
        )

        # Khu vực nội dung hai cột
        content_layout = QHBoxLayout()
        content_layout.setSpacing(16)

        # -----------------------------------------------------
        # CỘT TRÁI: TÓM TẮT
        # -----------------------------------------------------

        left_column = QVBoxLayout()
        left_column.setSpacing(14)

        # Card tóm tắt
        summary_card = self.create_card()

        summary_layout = QVBoxLayout(summary_card)
        summary_layout.setContentsMargins(18, 16, 18, 16)
        summary_layout.setSpacing(10)

        summary_title = QLabel("Tóm tắt")
        summary_title.setObjectName("cardTitle")

        self.summary_text = QTextEdit()
        self.summary_text.setObjectName("summaryText")
        self.summary_text.setReadOnly(True)
        self.summary_text.setMinimumHeight(120)
        self.summary_text.setPlaceholderText(
            "Tóm tắt AI sẽ được hiển thị tại đây "
            "sau khi hoàn thành chức năng xử lý."
        )

        summary_layout.addWidget(summary_title)
        summary_layout.addWidget(self.summary_text)

        # Card điểm chính
        points_card = self.create_card()

        points_layout = QVBoxLayout(points_card)
        points_layout.setContentsMargins(18, 16, 18, 16)
        points_layout.setSpacing(10)

        points_title = QLabel("Điểm chính")
        points_title.setObjectName("cardTitle")

        self.points_text = QTextEdit()
        self.points_text.setObjectName("summaryText")
        self.points_text.setReadOnly(True)
        self.points_text.setMinimumHeight(120)
        self.points_text.setPlaceholderText(
            "Các ý chính của cuộc họp sẽ được hiển thị tại đây."
        )

        points_layout.addWidget(points_title)
        points_layout.addWidget(self.points_text)

        # Card việc cần làm
        tasks_card = self.create_card()

        tasks_layout = QVBoxLayout(tasks_card)
        tasks_layout.setContentsMargins(18, 16, 18, 16)
        tasks_layout.setSpacing(10)

        tasks_title = QLabel("Việc cần làm")
        tasks_title.setObjectName("cardTitle")

        self.tasks_text = QTextEdit()
        self.tasks_text.setObjectName("summaryText")
        self.tasks_text.setReadOnly(True)
        self.tasks_text.setMinimumHeight(110)
        self.tasks_text.setPlaceholderText(
            "Công việc, người phụ trách và thời hạn "
            "sẽ được hiển thị tại đây."
        )

        tasks_layout.addWidget(tasks_title)
        tasks_layout.addWidget(self.tasks_text)

        left_column.addWidget(summary_card)
        left_column.addWidget(points_card)
        left_column.addWidget(tasks_card)
        left_column.addStretch()

        # -----------------------------------------------------
        # CỘT PHẢI: TOÀN VĂN
        # -----------------------------------------------------

        right_card = self.create_card()

        right_layout = QVBoxLayout(right_card)
        right_layout.setContentsMargins(18, 16, 18, 16)
        right_layout.setSpacing(12)

        # Tiêu đề Toàn văn và nút Chỉnh sửa
        transcript_header = QHBoxLayout()
        transcript_header.setSpacing(8)

        transcript_title = QLabel("Toàn văn")
        transcript_title.setObjectName("cardTitle")

        self.transcript_count = QLabel("0 đoạn")
        self.transcript_count.setObjectName("pageSubtitle")

        self.edit_button.setObjectName("editTextButton")
        self.edit_button.setCursor(Qt.CursorShape.PointingHandCursor)

        transcript_header.addWidget(transcript_title)
        transcript_header.addStretch()
        transcript_header.addWidget(self.edit_button)

        right_layout.addLayout(transcript_header)

        # Tìm kiếm nội dung
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText(
            "Tìm trong bản ghi..."
        )
        self.search_input.setObjectName("searchInput")

        right_layout.addWidget(self.search_input)

        # Nội dung phiên âm
        self.transcript = QTextEdit()
        self.transcript.setObjectName("transcriptBox")
        self.transcript.setPlaceholderText(
            "Nội dung phiên âm của cuộc họp..."
        )
        self.transcript.setMinimumHeight(400)

        right_layout.addWidget(self.transcript, 1)

        # Chú thích
        self.transcript_hint = QLabel(
            "Nội dung được hiển thị theo mốc thời gian và người nói."
        )
        self.transcript_hint.setObjectName("pageSubtitle")

        right_layout.addWidget(self.transcript_hint)

        content_layout.addLayout(left_column, 5)
        content_layout.addWidget(right_card, 4)

        root.addLayout(content_layout, 1)

        # =====================================================
        # KẾT NỐI SỰ KIỆN
        # =====================================================

        self.copy_button.clicked.connect(self.copy_text)

        self.srt_button.clicked.connect(
            lambda: self.export("srt")
        )

        self.docx_button.clicked.connect(
            lambda: self.export("docx")
        )

        self.edit_button.clicked.connect(
            self.toggle_edit
        )

        self.search_input.textChanged.connect(
            self.search_transcript
        )

        self._set_buttons_enabled(False)

    # =========================================================
    # TẠO CARD
    # =========================================================

    def create_card(self):

        card = QFrame()
        card.setObjectName("resultCard")
        card.setFrameShape(QFrame.Shape.NoFrame)

        card.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred
        )

        return card

    # =========================================================
    # HIỂN THỊ DỮ LIỆU CUỘC HỌP
    # =========================================================


    def format_transcript_html(self, text):
        """Định dạng văn bản phiên âm theo một mẫu thống nhất."""

        lines = (text or "").splitlines()
        html_parts = []
        body_lines = []

        def add_body():
            if not body_lines:
                return

            body_text = "<br>".join(
                escape(line) for line in body_lines
            )

            html_parts.append(f"""
                <div style="
                    margin-left: 64px;
                    margin-top: 5px;
                    margin-bottom: 18px;
                    color: #1E293B;
                    font-family: Arial;
                    font-size: 14px;
                    line-height: 1.6;
                ">
                    {body_text}
                </div>
            """)

            body_lines.clear()

        for line in lines:
            line = line.strip()

            if not line:
                continue

            # Nhận diện dòng chứa thời gian và người nói.
            match = re.match(
                r"^(\d{2}:\d{2}(?::\d{2})?)\s+(.+)$",
                line
            )

            if match:
                add_body()

                timestamp = match.group(1)
                speaker = match.group(2)

                speaker_colors = {
                    "Văn A": "#2563EB",
                    "Thị B": "#0F766E",
                    "Văn C": "#7C3AED",
                }

                color = speaker_colors.get(
                    speaker, "#2563EB"
                )

                html_parts.append(f"""
                    <div style="
                        margin-top: 4px;
                        font-family: Arial;
                    ">
                        <span style="
                            color: #64748B;
                            font-size: 12px;
                            margin-right: 22px;
                        ">
                            {escape(timestamp)}
                        </span>

                        <span style="
                            color: {color};
                            font-weight: bold;
                            font-size: 14px;
                        ">
                            {escape(speaker)}
                        </span>
                    </div>
                """)

            else:
                body_lines.append(line)

        add_body()

        return "".join(html_parts) or (
            "Chưa có nội dung phiên âm."
        )


    def set_meeting(self, meeting):

        self.meeting = meeting
        self.is_editing = False

        self.title_label.setText(meeting.title)

        # Ngày giờ cuộc họp
        try:
            created = datetime.fromisoformat(
                meeting.created_at
            )
            date_text = created.strftime("%d/%m/%Y · %H:%M")
        except (ValueError, TypeError):
            date_text = str(meeting.created_at or "")

        self.meta_label.setText(
            f"{date_text}   ·   "
            f"{format_time(meeting.duration)}   ·   "
            f"{len(meeting.segments)} đoạn phiên âm"
        )

        
        # Hiển thị toàn văn
        speaker_colors = {
            "Văn A": "#2563EB",
            "Thị B": "#0F766E",
            "Văn C": "#7C3AED",
        }

        # Nếu cuộc họp đã được chỉnh sửa thì hiển thị
        # nội dung đã lưu, không ghi đè bằng HTML ban đầu.
        if meeting.edited_transcript is not None:
            # Nội dung đã chỉnh sửa: dùng chung bộ định dạng.
            self.transcript.setHtml(
                self.format_transcript_html(
                    meeting.edited_transcript
                )
            )

        else:
            # Nội dung phiên âm ban đầu.
            html_parts = []

            for segment in meeting.segments:
                speaker = segment.speaker or "Người nói"
                color = speaker_colors.get(
                    speaker, "#2563EB"
                )

                html_parts.append(f"""
                    <div style="
                        margin-bottom: 18px;
                        font-family: Arial;
                    ">
                        <div>
                            <span style="
                                color: #64748B;
                                font-size: 12px;
                                margin-right: 22px;
                            ">
                                {format_time(segment.start)}
                            </span>

                            <span style="
                                color: {color};
                                font-weight: bold;
                                font-size: 14px;
                            ">
                                {escape(speaker)}
                            </span>
                        </div>

                        <div style="
                            margin-left: 64px;
                            margin-top: 5px;
                            color: #1E293B;
                            font-size: 14px;
                            line-height: 1.6;
                        ">
                            {escape(segment.text.strip())}
                        </div>
                    </div>
                """)

            self.transcript.setHtml(
                "".join(html_parts)
                or "Chưa có nội dung phiên âm."
            )

        self.transcript_count.setText(
            f"{len(meeting.segments)} đoạn"
        )

        # Chưa có AI nên không hiển thị dữ liệu giả
        self.summary_text.clear()
        self.points_text.clear()
        self.tasks_text.clear()

        self.summary_text.setPlaceholderText(
            "Chưa có bản tóm tắt AI. "
            "Chức năng sẽ được triển khai ở giai đoạn tiếp theo."
        )

        self.points_text.setPlaceholderText(
            "Chưa có dữ liệu điểm chính."
        )

        self.tasks_text.setPlaceholderText(
            "Chưa có dữ liệu công việc cần làm."
        )

        self.transcript.setReadOnly(True)
        self.edit_button.setText("Chỉnh sửa")

        self.search_input.clear()

        self._set_buttons_enabled(
            bool(meeting.segments)
        )

    # =========================================================
    # BẬT / TẮT NÚT
    # =========================================================

    def _set_buttons_enabled(self, enabled):

        self.copy_button.setEnabled(enabled)
        self.srt_button.setEnabled(enabled)
        self.docx_button.setEnabled(enabled)
        self.edit_button.setEnabled(enabled)

    # =========================================================
    # CHỈNH SỬA TOÀN VĂN
    # =========================================================

    def toggle_edit(self):

        if self.meeting is None:
            return

        # BẬT CHẾ ĐỘ CHỈNH SỬA
        if not self.is_editing:

            self.is_editing = True
            self.transcript.setReadOnly(False)
    
            self.edit_button.setText("Lưu chỉnh sửa")
    
            self.transcript_hint.setText(
                "Bạn đang chỉnh sửa nội dung phiên âm. "
                "Hãy nhấn Lưu chỉnh sửa sau khi hoàn tất."
            )

            return

        # LƯU NỘI DUNG ĐÃ CHỈNH SỬA
        edited_text = self.transcript.toPlainText()

        try:
            # Lưu toàn bộ văn bản tự do
            self.meeting.edited_transcript = edited_text

            # Ghi cuộc họp vào file JSON
            saved_path = Storage.save(self.meeting)
            
            # Hiển thị lại theo định dạng thống nhất sau khi lưu.
            self.transcript.setHtml(
                self.format_transcript_html(edited_text)
            )

        except Exception as error:

            QMessageBox.warning(
                self,
                "Lỗi lưu chỉnh sửa",
                f"Không thể lưu nội dung cuộc họp:\n{error}"
            )

            return

        # Chỉ thoát chế độ chỉnh sửa khi lưu thành công
        self.is_editing = False
        self.transcript.setReadOnly(True)

        self.edit_button.setText("Chỉnh sửa")

        self.transcript_hint.setText(
            "Nội dung phiên âm đã được lưu thành công."
        )

        QMessageBox.information(
            self,
            "Lưu thành công",
            f"Nội dung cuộc họp đã được cập nhật.\n\n"
            f"Vị trí lưu:\n{saved_path}"
        )

    # =========================================================
    # TÌM KIẾM
    # =========================================================

    def search_transcript(self, keyword):

        cursor = self.transcript.textCursor()

        cursor.movePosition(
            cursor.MoveOperation.Start
        )

        self.transcript.setTextCursor(cursor)

        if not keyword.strip():
            return

        found = self.transcript.find(keyword)

        if not found:
            QMessageBox.information(
                self,
                "Tìm kiếm",
                "Không tìm thấy nội dung phù hợp."
            )

    # =========================================================
    # SAO CHÉP
    # =========================================================

    def copy_text(self):

        QApplication.clipboard().setText(
            self.transcript.toPlainText()
        )

        QMessageBox.information(
            self,
            "Sao chép",
            "Đã sao chép nội dung phiên âm."
        )

    # =========================================================
    # XUẤT FILE
    # =========================================================

    def export(self, kind):

        if self.meeting is None:
            return

        if kind == "srt":
            ext = "srt"
            label = "Phụ đề SRT (*.srt)"

        else:
            ext = "docx"
            label = "Tài liệu Word (*.docx)"

        default = f"{self.meeting.title}.{ext}"

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Lưu tệp",
            default,
            label
        )

        if not path:
            return

        if not path.lower().endswith("." + ext):
            path += "." + ext

        try:

            if kind == "srt":
                Exporter.export_srt(
                    self.meeting,
                    path
                )

            else:
                Exporter.export_docx(
                    self.meeting,
                    path
                )

            QMessageBox.information(
                self,
                "Xuất thành công",
                f"Đã lưu tệp:\n{Path(path)}"
            )

        except Exception as error:

            QMessageBox.warning(
                self,
                "Lỗi xuất tệp",
                f"Không thể xuất tệp:\n{error}"
            )
