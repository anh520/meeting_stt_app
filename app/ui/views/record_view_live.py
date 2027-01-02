
"""Trang ghi âm trực tiếp và tải tệp âm thanh."""

from datetime import datetime
from html import escape
from pathlib import Path

from collections import deque

from app.ui import theme
from PySide6.QtWidgets import QScrollArea

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtGui import QPainter, QColor, QPen

from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTabWidget, QFrame, QLineEdit,
    QComboBox, QSpinBox, QMessageBox, QGridLayout
)

from app.core.participants import UNASSIGNED_COLOR, speaker_color_map
from app.core.recorder import Recorder
from app.core.transcript_utils import format_timestamp, transcript_entries
from app.ui.views.participants_widgets import ParticipantsEditor
from app.ui.views.upload_view import UploadView
from app.ui.workers import LiveTranscriptionWorker

# Tiêu đề vùng phiên âm: "bản nháp" khi đang ghi, "bản chính thức" sau khi
# phiên âm bản ghi xong (lúc đó nội dung giống hệt trang Tóm tắt).
DRAFT_TITLE = "Phiên âm trực tiếp · bản nháp"
FINAL_TITLE = "Phiên âm · bản chính thức"


class WaveformWidget(QWidget):
    """Vẽ sóng âm thanh dựa trên âm lượng micro thực tế."""

    def __init__(self, parent=None):
        super().__init__(parent)

        self.setMinimumHeight(100)
        self.setMaximumHeight(130)

        self.levels = deque([0.0] * 50, maxlen=50)
        self.active = False

    def set_level(self, level):
        """Cập nhật mức âm lượng mới."""

        self.levels.append(max(0.0, min(1.0, level)))
        self.update()

    def set_active(self, active):
        self.active = active
        self.update()

    def reset(self):
        self.levels = deque([0.0] * 50, maxlen=50)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        width = self.width()
        height = self.height()

        center_y = height / 2
        bar_count = len(self.levels)

        bar_width = 4
        gap = 4

        total_width = bar_count * (bar_width + gap) - gap
        start_x = (width - total_width) / 2

        for i, level in enumerate(self.levels):
            # Khuếch đại mức âm lượng nhỏ của micro
            amplitude = min(1.0, level * 12)

            bar_height = 5 + amplitude * (height * 0.42)

            x = start_x + i * (bar_width + gap)
            y = center_y - bar_height / 2

            if self.active:
                color = QColor(theme.c("#4338CA"))
            else:
                color = QColor(theme.c("#B9B8E8"))

            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)

            painter.drawRoundedRect(
                int(x),
                int(y),
                bar_width,
                int(bar_height),
                3,
                3
            )

        painter.end()



class RecordView(QWidget):
    """Giao diện ghi âm và tải tệp."""

    cancel_requested = Signal()
    transcribe_requested = Signal(str, str, object, str, int)

    def __init__(self, upload_view=None):
        super().__init__()

        self.recorder = Recorder()
        self.live_worker = None
        self.live_transcript_labels = []
        # True khi bản chính thức đã hiển thị: bản nháp đến muộn bị bỏ qua.
        self._live_locked = False
        self.upload_view = upload_view or UploadView()

        self.recording_path = None
        self.busy = False
        self.elapsed_seconds = 0
        self.recording_state = "stopped"

        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.update_timer)
        
        self.waveform_timer = QTimer(self)
        self.waveform_timer.setInterval(50)
        self.waveform_timer.timeout.connect(self.update_waveform)
        
        self.setup_ui()
        self.waveform_timer.start()

    def setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 14, 20, 12)
        root.setSpacing(0)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("recordTabs")

        self.live_tab = self.create_live_tab()

        #self.tabs.addTab(self.live_tab, "🎙  Ghi trực tiếp")
        #self.tabs.addTab(self.upload_view, "⇧  Tải tệp lên")
        
        # Tạo vùng cuộn cho tab Ghi trực tiếp
        self.live_scroll = QScrollArea()
        self.live_scroll.setWidgetResizable(True)
        self.live_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.live_scroll.setWidget(self.live_tab)

        self.tabs.addTab(
            self.live_scroll,
            "Ghi trực tiếp"
        )

        #self.tabs.addTab(
        #    self.upload_view,
        #    "Tải tệp lên"
        #)
        
        # Tạo vùng cuộn riêng cho tab Tải tệp lên
        self.upload_scroll = QScrollArea()
        self.upload_scroll.setWidgetResizable(True)
        self.upload_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.upload_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.upload_scroll.setWidget(self.upload_view)

        self.tabs.addTab(
            self.upload_scroll,
            "⇧  Tải tệp lên"
        )

        root.addWidget(self.tabs, 1)

    
    def create_live_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 4)
        layout.setSpacing(8)

        # ==========================================
        # 1. TÊN CUỘC HỌP VÀ TRẠNG THÁI
        # ==========================================
        header = QHBoxLayout()

        self.live_meeting_title = QLineEdit("Cuộc họp mới")
        self.live_meeting_title.setPlaceholderText("Nhập tên cuộc họp")
        self.live_meeting_title.setMinimumWidth(420)

        self.record_status = QLabel("● Sẵn sàng ghi âm")
        self.record_status.setObjectName("recordStatusBadge")

        header.addWidget(self.live_meeting_title)
        header.addStretch()
        header.addWidget(self.record_status)

        layout.addLayout(header)

        # ==========================================
        # 2. BỘ ĐẾM THỜI GIAN VÀ WAVEFORM
        # ==========================================
        recorder_area = QFrame()
        recorder_area.setObjectName("recorderArea")

        recorder_layout = QVBoxLayout(recorder_area)
        recorder_layout.setContentsMargins(0, 0, 0, 0)
        recorder_layout.setSpacing(2)

        # 1. Tạo đồng hồ
        self.timer_label = QLabel("00:00:00")
        self.timer_label.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        self.timer_label.setObjectName("recordTimer")
        self.timer_label.setMinimumHeight(60)

        # 2. Tạo waveform
        self.waveform = WaveformWidget()
        self.waveform.setMinimumHeight(36)
        self.waveform.setMaximumHeight(48)

        # 3. Tạo thông báo
        self.record_hint = QLabel(
            "Nhấn Bắt đầu để ghi âm cuộc họp."
        )
        self.record_hint.setAlignment(
            Qt.AlignmentFlag.AlignCenter
        )
        self.record_hint.setObjectName("uploadHint")

        # 4. Đưa các thành phần vào layout
        recorder_layout.addWidget(self.timer_label)
        recorder_layout.addWidget(self.waveform)
        recorder_layout.addWidget(self.record_hint)

        layout.addWidget(recorder_area)
        # ==========================================
        # 3. NÚT ĐIỀU KHIỂN
        # ==========================================
        #controls = QHBoxLayout()
        #controls.setSpacing(14)

        #self.start_button = QPushButton("●  Bắt đầu")
        #self.start_button.setObjectName("primaryButton")

        #self.pause_button = QPushButton("Ⅱ  Tạm dừng")
        #self.pause_button.setObjectName("secondaryButton")
        #self.pause_button.setEnabled(False)

        #self.stop_button = QPushButton("■  Kết thúc")
        #self.stop_button.setObjectName("dangerButton")
        #self.stop_button.setEnabled(False)

        #controls.addStretch()
        #controls.addWidget(self.start_button)
        #controls.addWidget(self.pause_button)
        #controls.addWidget(self.stop_button)
        #controls.addStretch()
        
        # ----- Nút điều khiển ghi âm -----
        controls = QHBoxLayout()
        controls.setSpacing(16)

        # Nút bắt đầu
        self.start_button = QPushButton("●  Bắt đầu")
        self.start_button.setObjectName("primaryButton")
        self.start_button.setMinimumWidth(125)
        self.start_button.setFixedHeight(40)
        self.start_button.setMaximumHeight(48)

        # Nút tạm dừng
        self.pause_button = QPushButton("Ⅱ  Tạm dừng")
        self.pause_button.setObjectName("secondaryButton")
        self.pause_button.setMinimumWidth(125)
        self.pause_button.setFixedHeight(40)
        self.pause_button.setMaximumHeight(48)
        self.pause_button.setEnabled(False)

        # Nút kết thúc
        self.stop_button = QPushButton("■")
        self.stop_button.setObjectName("dangerButton")
        self.stop_button.setToolTip("Kết thúc ghi âm")
        self.stop_button.setFixedSize(48, 40)
        self.stop_button.setEnabled(False)

        # Sắp xếp nút
        controls.addStretch()
        controls.addWidget(self.start_button)
        controls.addWidget(self.pause_button)
        controls.addWidget(self.stop_button)
        controls.addStretch()

        layout.addLayout(controls)

        # ==========================================
        # 4. KHU VỰC PHIÊN ÂM VÀ NGƯỜI THAM GIA
        # ==========================================
        content_layout = QHBoxLayout()
        content_layout.setSpacing(12)

       # ----- Cột trái: Phiên âm trực tiếp -----
        transcript_card = QFrame()
        transcript_card.setObjectName("liveContentCard")

        transcript_layout = QVBoxLayout(transcript_card)
        transcript_layout.setContentsMargins(16, 12, 16, 12)
        transcript_layout.setSpacing(8)

        # Tiêu đề (đổi giữa "bản nháp" và "bản chính thức")
        self.transcript_title = QLabel(DRAFT_TITLE)
        self.transcript_title.setObjectName("uploadSectionTitle")

        transcript_layout.addWidget(self.transcript_title)

        # Vùng cuộn nội dung phiên âm
        self.transcript_scroll = QScrollArea()
        self.transcript_scroll.setWidgetResizable(True)
        self.transcript_scroll.setFrameShape(QFrame.Shape.NoFrame)

        self.transcript_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

        # Widget chứa các câu phiên âm
        self.transcript_content = QWidget()

        self.transcript_layout = QVBoxLayout(
            self.transcript_content
        )

        self.transcript_layout.setContentsMargins(0, 0, 0, 0)
        self.transcript_layout.setSpacing(16)

        # Nội dung mặc định khi chưa có phiên âm
        self.transcript_placeholder = QLabel(
            "Nội dung phiên âm sẽ xuất hiện tại đây "
            "khi hệ thống nhận diện được lời nói."
        )

        self.transcript_placeholder.setObjectName("uploadHint")
        self.transcript_placeholder.setWordWrap(True)

        self.transcript_layout.addWidget(
            self.transcript_placeholder
        )

        # Đẩy nội dung lên phía trên
        self.transcript_layout.addStretch()

        self.transcript_scroll.setWidget(
            self.transcript_content
        )

        # Thêm vùng cuộn vào thẻ
        transcript_layout.addWidget(
            self.transcript_scroll,
            1
        )

        # ----- Cột phải: Người tham gia -----
        participants_card = QFrame()
        participants_card.setObjectName("liveContentCard")
        participants_card.setMinimumWidth(280)

        participants_layout = QVBoxLayout(participants_card)
        participants_layout.setContentsMargins(14, 12, 14, 12)
        participants_layout.setSpacing(8)

        participants_title = QLabel("Người tham gia")
        participants_title.setObjectName("uploadSectionTitle")

        self.participants_count = QLabel("(2)")
        
        self.participants_count.setObjectName("uploadHint")

        participants_header = QHBoxLayout()
        participants_header.addWidget(participants_title)
        participants_header.addWidget(self.participants_count)
        participants_header.addStretch()

        # Danh sách người tham gia riêng của trang Ghi trực tiếp.
        self.participants_editor = ParticipantsEditor(show_roles=False)
        self.participants_editor.set_row_count(2, emit=False)
        self.participants_editor.row_count_changed.connect(
            self.on_participant_rows_changed
        )

        participants_layout.addLayout(participants_header)
        participants_layout.addWidget(self.participants_editor, 1)

        #content_layout.addWidget(transcript_card, 7)
        #content_layout.addWidget(participants_card, 3)

        #layout.addLayout(content_layout, 1)
        
        content_layout.addWidget(transcript_card, 65)
        content_layout.addWidget(participants_card, 35)

        layout.addLayout(content_layout, 1)

        # ==========================================
        # 5. TRẠNG THÁI PHIÊN ÂM
        # ==========================================
        self.status_label = QLabel( 
            "Bản ghi sẽ được lưu trong data/recordings."
        )
        self.status_label.setObjectName("uploadHint")
        self.status_label.setWordWrap(True)

        bottom_row = QHBoxLayout()
        bottom_row.addWidget(self.status_label, 1)
        layout.addLayout(bottom_row)

        # ==========================================
        # 6. NÚT PHIÊN ÂM SAU KHI KẾT THÚC
        # ==========================================
        self.transcribe_button = QPushButton(   
            "▶  Phiên âm bản ghi"
        )
        self.transcribe_button.setObjectName("primaryButton")
        self.transcribe_button.setFixedHeight(40)
        self.transcribe_button.setEnabled(False)

        bottom_row.addWidget(self.transcribe_button)

        self.delete_button = QPushButton("✕  Xóa bản ghi")
        self.delete_button.setFixedHeight(40)
        self.delete_button.setEnabled(False)
        self.delete_button.clicked.connect(self.delete_or_cancel)
        bottom_row.addWidget(self.delete_button)

        # ==========================================
        # 7. KẾT NỐI SỰ KIỆN
        # ==========================================
        self.start_button.clicked.connect(  
            self.start_recording
        )
        self.pause_button.clicked.connect(  
            self.pause_recording
        )
        self.stop_button.clicked.connect(   
            self.stop_recording
        )
        self.transcribe_button.clicked.connect( 
            self.start_transcription
        )

        return page
    
    
    def on_participant_rows_changed(self, count):
        self.participants_count.setText(f"({count})")

    def current_participants(self):
        """Người tham gia đã nhập tên (dòng trống bị bỏ qua)."""

        return self.participants_editor.participants()

    def sync_participants(self, meeting):
        """
        Hiển thị đúng danh sách người tham gia của cuộc họp vừa sửa ở trang
        Tóm tắt, để hai trang không nói hai điều khác nhau.
        """

        self.participants_editor.set_participants(
            meeting.participants,
            pad_to=self.participants_editor.row_count()
        )



    def _field(self, label_text, widget):
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        label = QLabel(label_text)
        label.setObjectName("uploadFieldLabel")

        layout.addWidget(label)
        layout.addWidget(widget)

        return container

    def open_upload_tab(self):
        self.tabs.setCurrentWidget(self.upload_scroll)

    def start_recording(self):
        """Bắt đầu thu âm từ micro."""

        if not self.live_meeting_title.text().strip():
            QMessageBox.warning(
                self, "Thiếu thông tin",
                "Vui lòng nhập tên cuộc họp."
            )
            return

        try:
            recording_dir = Path("data/recordings")
            recording_dir.mkdir(parents=True, exist_ok=True)

            #timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            
            #tránh trùng tên khi ghi âm
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            
            self.recording_path = str(
                recording_dir / f"meeting_{timestamp}.wav"
            )

            self.recorder.sample_rate = theme.store.value("sample_rate", 16000, type=int)
            self.recorder.start(self.recording_path)

            # Bắt đầu worker nhận dạng song song với quá trình thu âm.
            language = theme.store.value("language", "vi")
            if language == "auto":
                language = None
            model_size = theme.store.value("model", "base")

            self._detach_live_worker()
            self.clear_live_transcript()
            if theme.store.value("live", True, type=bool):
                self.live_worker = LiveTranscriptionWorker(
                    recorder=self.recorder,
                    model_size=model_size,
                    language=language,
                    sample_rate=self.recorder.sample_rate,
                    parent=self
                )
                self.live_worker.segment_ready.connect(self.append_live_segment)
                self.live_worker.status_changed.connect(self.status_label.setText)
                self.live_worker.error_occurred.connect(self.show_live_error)
                self.live_worker.start()

            self.elapsed_seconds = 0
            self.recording_state = "recording"
            self.delete_button.setEnabled(True)

            self.timer.start()
            
            self.waveform.reset()
            self.waveform.set_active(True)
            self.waveform_timer.start()

            self.record_status.setText("● Đang ghi âm")
            self.record_hint.setText("Micro đang hoạt động.")

            self.start_button.setEnabled(False)
            self.pause_button.setEnabled(True)
            self.stop_button.setEnabled(True)
            self.transcribe_button.setEnabled(False)

            self.status_label.setText("Đang ghi âm...")

        except Exception as error:
            self.recording_state = "stopped"

            QMessageBox.warning(
                self,
                "Không thể ghi âm",
                f"Không thể khởi động micro:\n{error}"
            )

    
    def pause_recording(self):
        """Tạm dừng hoặc tiếp tục ghi âm."""

        try:
            if self.recording_state == "recording":
                # Tạm dừng thu âm
                self.recorder.pause()
                self.recording_state = "paused"

                self.timer.stop()

                self.waveform_timer.stop()
                self.waveform.set_active(False)

                self.pause_button.setText("▶  Tiếp tục")

                # Cập nhật trạng thái giao diện
                self.record_status.setText("Ⅱ Đang tạm dừng")
                self.record_hint.setText(
                    "Bản ghi đang được tạm dừng."
                )

            elif self.recording_state == "paused":
                # Tiếp tục thu âm
                self.recorder.resume()
                self.recording_state = "recording"

                self.timer.start()

                self.waveform.set_active(True)
                self.waveform_timer.start()

                self.pause_button.setText("Ⅱ  Tạm dừng")

                # Cập nhật trạng thái giao diện
                self.record_status.setText("● Đang ghi âm")
                self.record_hint.setText(
                    "Micro đang hoạt động."
                )

        except Exception as error:
            QMessageBox.warning(
                self, "Lỗi ghi âm", str(error)
            )

    def stop_recording(self):
        """Kết thúc ghi âm và lưu tệp."""

        if self.recording_state == "stopped":
            return

        try:
            audio_path = self.recorder.stop()

            if self.live_worker is not None and self.live_worker.isRunning():
                self.live_worker.finish_after_recording()

            self.timer.stop()

            self.waveform_timer.stop()
            self.waveform.set_active(False)
            self.waveform.set_level(0)

            self.recording_state = "stopped"

            # Cập nhật trạng thái hoàn thành
            self.record_status.setText("✓ Đã hoàn thành ghi âm")
            self.record_hint.setText(
                "Bản ghi đã được lưu. Nhấn “Phiên âm bản ghi” "
                "để tạo bản chính thức."
            )

            self.start_button.setEnabled(True)
            self.pause_button.setEnabled(False)
            self.pause_button.setText("Ⅱ  Tạm dừng")
            self.stop_button.setEnabled(False)

            self.transcribe_button.setEnabled(bool(audio_path))
            self.status_label.setText(
                f"Đã lưu bản ghi: {audio_path}"
            )

        except Exception as error:
            QMessageBox.warning(
                self, "Lỗi lưu bản ghi", str(error)
            )

    def update_timer(self):
        """Cập nhật bộ đếm thời gian."""

        if self.recording_state == "recording":
            self.elapsed_seconds += 1

        hours, remainder = divmod(self.elapsed_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)

        self.timer_label.setText(
            f"{hours:02d}:{minutes:02d}:{seconds:02d}"
        )

    def start_transcription(self):
        """Gửi bản ghi micro sang chức năng phiên âm."""

        if self.recording_state != "stopped" or not self.recording_path:
            return

        title = self.live_meeting_title.text().strip()

        if not title:
            QMessageBox.warning(
                self,
                "Thiếu thông tin",
                "Vui lòng nhập tên cuộc họp."
            )
            return

        language = theme.store.value("language", "vi")

        if language == "auto":
            language = None

        model_size = theme.store.value("model", "base")
        speaker_count = int(self.participants_count.text().strip("()"))

        # Khóa nút trong khi gửi yêu cầu phiên âm
        self.transcribe_button.setEnabled(False)
        self.status_label.setText("Đang chuẩn bị phiên âm bản ghi...")

        # Gửi dữ liệu sang MainWindow
        self.transcribe_requested.emit(
            self.recording_path,
            title,
            language,
            model_size,
            speaker_count
        )

    def set_busy(self, busy):
        """Đang phiên âm bản ghi này: nút xóa trở thành nút hủy."""
        self.busy = busy
        self.delete_button.setText("✕  Hủy phiên âm" if busy else "✕  Xóa bản ghi")
        self.delete_button.setEnabled(busy or bool(self.recording_path))
        self.start_button.setEnabled(not busy and self.recording_state == "stopped")

    def delete_or_cancel(self):
        if self.busy:
            self.cancel_requested.emit()
            return

        # Bản đã phiên âm nằm trong Lịch sử: giữ tệp, chỉ dọn màn hình.
        saved = self._live_locked
        if not saved and QMessageBox.question(
            self, "Xác nhận xóa",
            "Xóa bản ghi này? Tệp ghi âm sẽ bị xóa khỏi máy."
        ) != QMessageBox.StandardButton.Yes:
            return

        if self.recording_state != "stopped":
            self.stop_recording()
            if self.recording_state != "stopped":
                return
        self._detach_live_worker()
        if self.live_worker is not None:
            try:
                self.live_worker.status_changed.disconnect(self.status_label.setText)
            except (TypeError, RuntimeError):
                pass

        if not saved:
            try:
                Path(self.recording_path).unlink(missing_ok=True)
            except OSError as error:
                QMessageBox.warning(self, "Lỗi xóa", str(error))
                return

        self.recording_path = None
        self.elapsed_seconds = 0
        self.update_timer()
        self.waveform.reset()
        self.clear_live_transcript()
        self.record_status.setText("● Sẵn sàng ghi âm")
        self.record_hint.setText("Nhấn Bắt đầu để ghi âm cuộc họp.")
        self.status_label.setText("Bản ghi sẽ được lưu trong data/recordings.")
        self.transcribe_button.setEnabled(False)
        self.delete_button.setEnabled(False)

    def set_processing_finished(self, message="Phiên âm hoàn tất."):
        self.transcribe_button.setEnabled(True)
        self.status_label.setText(message)

    def set_processing_error(self, message):
        self.transcribe_button.setEnabled(True)
        self.status_label.setText("Phiên âm thất bại.")

        QMessageBox.warning(
            self, "GhiHọp AI", message
        )

    def clear_live_transcript(self):
        """Xóa nội dung phiên âm của lần ghi âm mới."""
        self._live_locked = False
        self.transcript_title.setText(DRAFT_TITLE)
        while self.transcript_layout.count():
            item = self.transcript_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.live_transcript_labels = []
        self.transcript_placeholder = QLabel(
            "Đang chờ hệ thống nhận dạng lời nói..."
        )
        self.transcript_placeholder.setObjectName("uploadHint")
        self.transcript_placeholder.setWordWrap(True)
        self.transcript_layout.addWidget(self.transcript_placeholder)
        self.transcript_layout.addStretch()

    def append_live_segment(self, start, end, text):
        """Thêm một dòng bản nháp (kèm mốc thời gian) khi đang ghi âm."""
        # Bản chính thức đã hiển thị: bỏ qua bản nháp đến muộn.
        if self._live_locked:
            return

        self._add_transcript_row(format_timestamp(start), text)

    def _add_transcript_row(self, timestamp, text, scroll_to_end=True,
                            speaker="", color=None):
        """
        Thêm một dòng "mốc thời gian + [người nói:] nội dung" vào vùng phiên
        âm. Người nói chỉ hiển thị khi dòng đã được gán cho ai đó.
        """
        if self.transcript_placeholder is not None:
            self.transcript_placeholder.deleteLater()
            self.transcript_placeholder = None

        # Bỏ stretch cuối trước khi thêm câu mới.
        if self.transcript_layout.count():
            last_item = self.transcript_layout.itemAt(
                self.transcript_layout.count() - 1
            )
            if last_item is not None and last_item.spacerItem() is not None:
                self.transcript_layout.takeAt(self.transcript_layout.count() - 1)

        # Mốc thời gian màu xám, giống cách trang Tóm tắt hiển thị.
        body = escape(text)

        if speaker:
            body = (
                f'<span style="color:{escape(color or UNASSIGNED_COLOR)};'
                f'font-weight:bold;">{escape(speaker)}:</span>&nbsp;{body}'
            )

        if timestamp:
            body = (
                f'<span style="color:#64748B;">{escape(timestamp)}</span>'
                f"&nbsp;&nbsp;&nbsp;{body}"
            )

        label = QLabel(body)
        label.setTextFormat(Qt.TextFormat.RichText)
        label.setObjectName("liveTranscriptText")
        label.setWordWrap(True)
        self.transcript_layout.addWidget(label)
        self.live_transcript_labels.append(label)
        self.transcript_layout.addStretch()

        if scroll_to_end:
            self.transcript_scroll.verticalScrollBar().setValue(
                self.transcript_scroll.verticalScrollBar().maximum()
            )

    def show_final_transcript(self, meeting):
        """
        Thay bản nháp bằng bản phiên âm chính thức của cuộc họp.

        Các dòng lấy từ đúng đối tượng Meeting mà trang Tóm tắt đang hiển thị
        (transcript_entries), nên hai trang luôn có cùng nội dung. Sau khi gọi
        hàm này, bản nháp đến muộn từ worker cũ sẽ bị bỏ qua.
        """
        self.clear_live_transcript()  # xóa bản nháp
        self._live_locked = True
        self.transcript_title.setText(FINAL_TITLE)

        entries = transcript_entries(meeting)

        if not entries:
            self.transcript_placeholder.setText(
                "Chưa có nội dung phiên âm."
            )
            return

        colors = speaker_color_map(meeting.participants)

        for entry in entries:
            self._add_transcript_row(
                entry.timestamp,
                entry.text,
                scroll_to_end=False,
                speaker=entry.speaker,
                color=colors.get(entry.speaker, UNASSIGNED_COLOR)
            )

        self.transcript_scroll.verticalScrollBar().setValue(0)

    def _detach_live_worker(self):
        """
        Ngắt worker của lần ghi trước để bản nháp cũ đến muộn không
        chen vào vùng phiên âm của lần ghi mới.
        """
        if self.live_worker is None:
            return

        try:
            self.live_worker.segment_ready.disconnect(
                self.append_live_segment
            )
        except (TypeError, RuntimeError):
            # Đã ngắt từ trước, hoặc đối tượng Qt đã bị hủy.
            pass

    def show_live_error(self, message):
        self.status_label.setText("Không thể phiên âm trực tiếp.")
        QMessageBox.warning(
            self, "Lỗi phiên âm trực tiếp",
            f"Whisper không thể nhận dạng âm thanh:\n{message}"
        )

    def closeEvent(self, event):
        """Đảm bảo micro được đóng khi đóng trang."""

        if self.recording_state != "stopped":
            self.recorder.stop()
            self.timer.stop()
        if self.live_worker is not None and self.live_worker.isRunning():
            self.live_worker.finish_after_recording()
            self.live_worker.wait(3000)

        event.accept()

    def update_waveform(self):
        """Lấy âm lượng micro và cập nhật sóng."""

        if self.recording_state == "recording":
            level = self.recorder.get_level()
            self.waveform.set_level(level)