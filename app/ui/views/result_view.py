
"""Trang Tóm tắt và kết quả cuộc họp của GhiHọp AI."""

from pathlib import Path
from datetime import datetime
from html import escape
import re
from app.ui import theme
from app.core.extras import export_pdf
from app.core.exporter import Exporter
from app.core.participants import (
    UNASSIGNED_COLOR, apply_participant_edit, assign_speakers,
    participants_summary, restore_state, snapshot_state,
    speaker_color_map
)
from app.core.storage import Storage
from app.core.transcript_utils import (
    analysis_transcript, format_timestamp, transcript_entries
)
from app.ui.views.participants_widgets import (
    ParticipantsDialog, SpeakerAssignDialog
)
from app.ui.workers import SummaryWorker

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QTextEdit, QPushButton, QLineEdit,
    QFrame, QScrollArea, QFileDialog, QMessageBox,
    QApplication, QSizePolicy
)




# Dùng chung một hàm định dạng với trang Ghi âm (xem transcript_utils.py)
# để mốc thời gian ở hai trang luôn giống nhau.
format_time = format_timestamp


def _readable(color):
    """Làm sáng màu tên người nói khi nền tối."""
    color = theme.c(color)
    return QColor(color).lighter(150).name() if theme.dark() else color


class ResultView(QWidget):

    # Phát ra sau khi người dùng lưu bản chỉnh sửa, để trang Ghi âm
    # hiển thị cùng nội dung (xem MainWindow.on_meeting_saved).
    delete_requested = Signal(str)
    meeting_saved = Signal(object)

    def __init__(self):
        super().__init__()

        self.meeting = None
        self.is_editing = False
        self.summary_worker = None
        # {tên người tham gia: màu nhãn}, cập nhật mỗi khi mở cuộc họp
        self._speaker_colors = {}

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

        # Thành phần tham dự (một dòng; sửa bằng nút "Người tham gia")
        self.participants_label = QLabel(participants_summary([]))
        self.participants_label.setObjectName("pageSubtitle")
        self.participants_label.setWordWrap(True)

        root.addWidget(self.participants_label)

        # Thanh công cụ
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        self.copy_button = QPushButton("Sao chép")
        self.pdf_button = QPushButton("PDF")
        self.docx_button = QPushButton("Word")
        self.srt_button = QPushButton(".srt")
        self.participants_button = QPushButton("Người tham gia")
        self.assign_button = QPushButton("Gán người nói")
        self.edit_button = QPushButton("Chỉnh sửa")
        self.ai_button = QPushButton("Phân tích AI")
        self.delete_button = QPushButton("Xóa")
        self.delete_button.clicked.connect(
            lambda: self.meeting and self.delete_requested.emit(self.meeting.id))
        self.ai_button.setObjectName("primaryButton")

        for button in (
            self.copy_button,
            self.pdf_button,
            self.delete_button,
            self.docx_button,
            self.srt_button,
            self.participants_button
        ):
            button.setObjectName("secondaryButton")
            toolbar.addWidget(button)

        toolbar.addWidget(self.ai_button)
        toolbar.addStretch()

        root.addLayout(toolbar)

        # PDF chưa được triển khai trong Exporter
        self.pdf_button.clicked.connect(lambda: self.export("pdf"))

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

        self.assign_button.setObjectName("editTextButton")
        self.assign_button.setCursor(Qt.CursorShape.PointingHandCursor)

        transcript_header.addWidget(transcript_title)
        transcript_header.addStretch()
        transcript_header.addWidget(self.assign_button)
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
        self.ai_button.clicked.connect(self.start_ai_analysis)

        self.srt_button.clicked.connect(
            lambda: self.export("srt")
        )

        self.docx_button.clicked.connect(
            lambda: self.export("docx")
        )

        self.edit_button.clicked.connect(
            self.toggle_edit
        )

        self.participants_button.clicked.connect(
            self.open_participants_dialog
        )

        self.assign_button.clicked.connect(
            self.open_assign_dialog
        )

        self.search_input.textChanged.connect(
            self.search_transcript
        )

        self._set_buttons_enabled(False)
        self._update_participant_controls()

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
        colors = getattr(self, "_speaker_colors", None) or {}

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
                    color: {theme.c("#1E293B")};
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

                color = colors.get(
                    " ".join(speaker.split()), UNASSIGNED_COLOR
                )

                html_parts.append(f"""
                    <div style="
                        margin-top: 4px;
                        font-family: Arial;
                    ">
                        <span style="
                            color: {theme.c("#64748B")};
                            font-size: 12px;
                            margin-right: 22px;
                        ">
                            {escape(timestamp)}
                        </span>

                        <span style="
                            color: {_readable(color)};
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


    def _render_transcript(self):
        """Vẽ toàn văn theo màu của chế độ sáng/tối hiện tại."""
        meeting = self.meeting

        # Hiển thị toàn văn
        speaker_colors = self._speaker_colors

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
                    speaker, UNASSIGNED_COLOR
                )

                html_parts.append(f"""
                    <div style="
                        margin-bottom: 18px;
                        font-family: Arial;
                    ">
                        <div>
                            <span style="
                                color: {theme.c("#64748B")};
                                font-size: 12px;
                                margin-right: 22px;
                            ">
                                {format_time(segment.start)}
                            </span>

                            <span style="
                                color: {_readable(color)};
                                font-weight: bold;
                                font-size: 14px;
                            ">
                                {escape(speaker)}
                            </span>
                        </div>

                        <div style="
                            margin-left: 64px;
                            margin-top: 5px;
                            color: {theme.c("#1E293B")};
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

    def refresh_theme(self):
        """Gọi sau khi đổi chế độ sáng/tối."""
        # Đang chỉnh sửa thì không vẽ lại, tránh mất chữ chưa lưu.
        if getattr(self, "meeting", None) is not None and not self.is_editing:
            self._render_transcript()

    def set_meeting(self, meeting):

        self.meeting = meeting
        self.setEnabled(True)
        self.pdf_button.setEnabled(meeting is not None)
        self.is_editing = False

        self._speaker_colors = speaker_color_map(meeting.participants)
        self.participants_label.setText(
            participants_summary(meeting.participants)
        )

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

        
        self._render_transcript()

        self.transcript_count.setText(
            f"{len(meeting.segments)} đoạn"
        )

        # Hiển thị kết quả AI đã lưu, nếu có.
        self.display_ai_results()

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
        
        self.ai_button.setEnabled(
        bool(
            meeting.edited_transcript
            if meeting.edited_transcript is not None
            else meeting.transcript
        )
    )

        self._update_participant_controls()

    # =========================================================
    # BẬT / TẮT NÚT
    # =========================================================

    def _set_buttons_enabled(self, enabled):

        self.copy_button.setEnabled(enabled)
        self.srt_button.setEnabled(enabled)
        self.docx_button.setEnabled(enabled)
        self.edit_button.setEnabled(enabled)

    def _update_participant_controls(self):
        """
        Bật/tắt nút Người tham gia và Gán người nói. Cả hai tắt khi đang
        chỉnh sửa toàn văn, để không lẫn với chữ đang soạn chưa lưu.
        """

        idle = self.meeting is not None and not self.is_editing

        self.participants_button.setEnabled(idle)
        self.assign_button.setEnabled(
            idle and bool(transcript_entries(self.meeting))
        )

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
            self._update_participant_controls()
    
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
        self._update_participant_controls()

        self.edit_button.setText("Chỉnh sửa")

        self.transcript_hint.setText(
            "Nội dung phiên âm đã được lưu thành công."
        )

        # Báo cho các trang khác biết nội dung vừa thay đổi.
        self.meeting_saved.emit(self.meeting)

        QMessageBox.information(
            self,
            "Lưu thành công",
            f"Nội dung cuộc họp đã được cập nhật.\n\n"
            f"Vị trí lưu:\n{saved_path}"
        )

    # =========================================================
    # NGƯỜI THAM GIA VÀ NGƯỜI NÓI
    # =========================================================

    def open_participants_dialog(self):
        """Mở hộp thoại sửa Thành phần tham dự của cuộc họp."""

        if self.meeting is None or self.is_editing:
            return

        dialog = ParticipantsDialog(
            self.meeting.participants,
            parent=self
        )

        dialog.exec()

        if not dialog.saved:
            return

        entries = dialog.entries()

        self._apply_speaker_change(
            lambda meeting: apply_participant_edit(meeting, entries),
            "Đã cập nhật danh sách người tham gia."
        )

    def open_assign_dialog(self):
        """Mở hộp thoại gán người nói cho từng dòng phiên âm."""

        if self.meeting is None or self.is_editing:
            return

        if not self.meeting.participants:
            QMessageBox.information(
                self,
                "Chưa có người tham gia",
                "Hãy thêm người tham gia trước (nút “Người tham gia”), "
                "rồi quay lại gán người nói cho từng dòng."
            )
            return

        entries = transcript_entries(self.meeting)

        if not entries:
            QMessageBox.information(
                self,
                "Chưa có nội dung",
                "Cuộc họp chưa có nội dung phiên âm để gán người nói."
            )
            return

        dialog = SpeakerAssignDialog(
            entries,
            self.meeting.participants,
            parent=self
        )

        dialog.exec()

        if not dialog.saved:
            return

        speakers = dialog.speakers()

        if speakers == [entry.speaker for entry in entries]:
            return

        self._apply_speaker_change(
            lambda meeting: assign_speakers(meeting, speakers),
            "Đã cập nhật người nói cho các dòng."
        )

    def _apply_speaker_change(self, change, message):
        """
        Áp dụng một thay đổi về người tham gia / người nói, lưu file rồi vẽ
        lại. Nếu lưu thất bại thì khôi phục như cũ để màn hình và file
        không lệch nhau.
        """

        meeting = self.meeting
        state = snapshot_state(meeting)

        try:
            change(meeting)
            Storage.save(meeting)

        except Exception as error:
            restore_state(meeting, state)

            QMessageBox.warning(
                self,
                "Không thể cập nhật",
                f"Không thể lưu thay đổi:\n{error}"
            )

            return False

        self.set_meeting(meeting)
        self.transcript_hint.setText(message)

        # Trang Ghi âm hiển thị cùng nội dung (xem MainWindow.on_meeting_saved)
        self.meeting_saved.emit(meeting)

        return True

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

        elif kind == "pdf":
            ext = "pdf"
            label = "Tài liệu PDF (*.pdf)"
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

            elif kind == "pdf":
                export_pdf(self.meeting, path)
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


    def start_ai_analysis(self):
        """Bắt đầu phân tích nội dung cuộc họp bằng OpenAI."""

        if self.meeting is None:
            QMessageBox.warning(
                self,
                "Chưa có cuộc họp",
                "Vui lòng mở một cuộc họp trước khi phân tích."
            )
            return

        # Ưu tiên nội dung đã chỉnh sửa nếu có; chưa chỉnh sửa mà đã gán
        # người nói thì gửi kèm tên người nói (xem analysis_transcript).
        transcript_text = analysis_transcript(self.meeting)

        if not transcript_text or not transcript_text.strip():
            QMessageBox.warning(
                self,
                "Chưa có nội dung",
                "Cuộc họp chưa có nội dung phiên âm để phân tích."
            )
            return

        # Không cho chạy hai tác vụ AI cùng lúc.
        if (
            self.summary_worker is not None
            and self.summary_worker.isRunning()
        ):
            QMessageBox.information(
                self,
                "Đang phân tích",
                "Vui lòng đợi AI hoàn thành tác vụ hiện tại."
            )
            return

        self.ai_button.setEnabled(False)
        self.ai_button.setText("Đang phân tích...")

        self.transcript_hint.setText(
            "AI đang phân tích nội dung cuộc họp. Vui lòng chờ..."
        )

        self.summary_worker = SummaryWorker(
            transcript_text,
            parent=self,
            participants=self.meeting.participants
        )

        self.summary_worker.status_changed.connect(
            self.update_ai_status
        )

        self.summary_worker.analysis_completed.connect(
            self.on_ai_analysis_completed
        )

        self.summary_worker.error_occurred.connect(
            self.on_ai_analysis_error
        )

        self.summary_worker.finished.connect(
            self.on_ai_worker_finished
        )

        self.summary_worker.start()

    def update_ai_status(self, message):
        """Cập nhật trạng thái phân tích AI."""

        self.transcript_hint.setText(message)

    def on_ai_analysis_completed(self, result):
        """Nhận kết quả AI và lưu vào cuộc họp."""

        try:
            self.meeting.summary = result.get("summary", "")
            self.meeting.key_points = result.get("key_points", [])
            self.meeting.action_items = result.get("action_items", [])

            # Hiển thị kết quả lên giao diện.
            self.display_ai_results()

            # Lưu kết quả vào JSON.
            saved_path = Storage.save(self.meeting)

            self.transcript_hint.setText(
                "AI đã phân tích và lưu kết quả thành công."
            )

            QMessageBox.information(
                self,
                "Phân tích thành công",
                f"Đã lưu kết quả phân tích AI.\n\n"
                f"Vị trí lưu:\n{saved_path}"
            )

        except Exception as error:
            QMessageBox.warning(
                self,
                "Lỗi lưu kết quả AI",
                f"Không thể lưu kết quả phân tích:\n{error}"
            )

    def on_ai_analysis_error(self, message):
        """Xử lý lỗi khi phân tích AI."""

        self.transcript_hint.setText(
            "Không thể hoàn thành phân tích AI."
        )

        QMessageBox.warning(
            self,
            "Lỗi phân tích AI",
            f"Đã xảy ra lỗi khi gọi Gemini::\n{message}"
        )

    def on_ai_worker_finished(self):
        """Khôi phục nút sau khi worker kết thúc."""

        self.ai_button.setEnabled(self.meeting is not None)
        self.ai_button.setText("Phân tích AI")

        self.summary_worker = None

    def display_ai_results(self):
        """Hiển thị tóm tắt, điểm chính và công việc."""

        if self.meeting is None:
            return

        # 1. Tóm tắt
        summary = self.meeting.summary or ""
        self.summary_text.setPlainText(
            summary if summary else "Chưa có bản tóm tắt AI."
        )

        # 2. Điểm chính
        key_points = self.meeting.key_points or []

        if key_points:
            points_text = "\n".join(
                f"• {point}" for point in key_points
            )
        else:
            points_text = "Chưa có dữ liệu điểm chính."

        self.points_text.setPlainText(points_text)

        # 3. Việc cần làm
        action_items = self.meeting.action_items or []

        if action_items:
            task_lines = []

            for index, item in enumerate(action_items, start=1):
                task = item.get("task", "Chưa xác định")
                assignee = item.get("assignee") or "Chưa xác định"
                deadline = item.get("deadline") or "Chưa xác định"

                task_lines.append(
                    f"{index}. {task}\n"
                    f"   Người phụ trách: {assignee}\n"
                    f"   Thời hạn: {deadline}"
                )

            tasks_text = "\n\n".join(task_lines)
        else:
            tasks_text = "Chưa có công việc cần làm."

        self.tasks_text.setPlainText(tasks_text)
