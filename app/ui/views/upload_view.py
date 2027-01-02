"""Màn hình tải tệp âm thanh lên và chuẩn bị phiên âm."""

from pathlib import Path

from PySide6.QtCore import Qt, Signal, QUrl, QTimer, QRegularExpression
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QFrame, QFileDialog,
    QLineEdit, QComboBox,
    QProgressBar, QMessageBox, QSizePolicy
)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer


class DropZone(QFrame):
    """Khung hỗ trợ kéo thả tệp âm thanh."""

    file_dropped = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("uploadDropZone")
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if not urls:
            return

        path = urls[0].toLocalFile()
        if path:
            self.file_dropped.emit(path)
        event.acceptProposedAction()


class SpeakerInput(QLineEdit):
    """Ô nhập số người nói (1-20), luôn hiển thị con số đang chọn."""

    valueChanged = Signal(int)
    MINIMUM = 1
    MAXIMUM = 20

    def __init__(self, value=2, parent=None):
        super().__init__(parent)
        self._value = value
        self.setText(str(value))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setValidator(QRegularExpressionValidator(
            QRegularExpression("[1-9]|1[0-9]|20"), self
        ))
        self.editingFinished.connect(self._commit)

    def value(self):
        return self._value

    def setValue(self, value):
        value = min(max(int(value), self.MINIMUM), self.MAXIMUM)
        changed = value != self._value
        self._value = value
        self.setText(str(value))
        if changed:
            self.valueChanged.emit(value)

    def stepBy(self, step):
        self.setValue(self._value + step)

    def _commit(self):
        if self.text():
            self.setValue(int(self.text()))

    def focusInEvent(self, event):
        super().focusInEvent(event)
        QTimer.singleShot(0, self.selectAll)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        # Ô bị xóa trống thì hiện lại số trước đó.
        self.setText(str(self._value))


class UploadView(QWidget):
    """Giao diện tải tệp, nghe thử và gửi yêu cầu phiên âm."""

    cancel_requested = Signal()
    transcribe_requested = Signal(str, str, object, str, int)
    # audio_path, meeting_title, language, model_size, speaker_count

    SUPPORTED_EXTENSIONS = {".mp3", ".wav", ".m4a", ".flac", ".ogg"}
    MAX_FILE_SIZE_MB = 500

    def __init__(self):
        super().__init__()

        self.selected_file = None
        self.is_processing = False

        self.audio_output = QAudioOutput(self)
        self.player = QMediaPlayer(self)
        self.player.setAudioOutput(self.audio_output)

        self.setup_ui()
        self.connect_signals()

    def setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 8, 0, 8)
        root.setSpacing(10)

        # Hai cột: tệp âm thanh bên trái, thông tin cuộc họp bên phải
        body = QHBoxLayout()
        body.setSpacing(12)
        file_column = QVBoxLayout()
        file_column.setSpacing(10)

        # Tiêu đề
        title = QLabel("Tải tệp âm thanh lên")
        title.setObjectName("uploadPageTitle")

        subtitle = QLabel(
            "Chọn bản ghi cuộc họp để chuyển thành văn bản "
            "có mốc thời gian và tạo biên bản."
        )
        subtitle.setObjectName("uploadPageSubtitle")
        subtitle.setWordWrap(True)

        root.addWidget(title)
        root.addWidget(subtitle)

        # Khu vực chọn tệp
        self.drop_zone = DropZone()
        
        self.drop_zone.setMinimumHeight(170)
        
        drop_layout = QVBoxLayout(self.drop_zone)
        drop_layout.setContentsMargins(20, 12, 20, 12)
        drop_layout.setSpacing(8)

        upload_icon = QLabel("⇧")
        upload_icon.setObjectName("uploadCloudIcon")
        upload_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)

        drop_title = QLabel("Kéo thả tệp âm thanh vào đây")
        drop_title.setObjectName("uploadDropTitle")
        drop_title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        drop_hint = QLabel(
            "Hỗ trợ MP3, WAV, M4A, FLAC, OGG. "
            f"Dung lượng tối đa {self.MAX_FILE_SIZE_MB} MB."
        )
        drop_hint.setObjectName("uploadHint")
        drop_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        drop_hint.setWordWrap(True)

        self.choose_button = QPushButton("Chọn tệp từ máy")
        self.choose_button.setObjectName("primaryButton")
        self.choose_button.setCursor(Qt.CursorShape.PointingHandCursor)

        drop_layout.addStretch()
        drop_layout.addWidget(upload_icon)
        drop_layout.addWidget(drop_title)
        drop_layout.addWidget(drop_hint)
        drop_layout.addWidget(self.choose_button, alignment=Qt.AlignmentFlag.AlignCenter)
        drop_layout.addStretch()
        file_column.addWidget(self.drop_zone, 1)

        # Thông tin tệp sau khi chọn
        self.file_card = QFrame()
        self.file_card.setObjectName("uploadFileCard")
        file_layout = QVBoxLayout(self.file_card)
        file_layout.setContentsMargins(18, 16, 18, 16)
        file_layout.setSpacing(12)

        file_header = QHBoxLayout()
        self.file_icon = QLabel("♫")
        self.file_icon.setObjectName("uploadFileIcon")

        file_text_layout = QVBoxLayout()
        self.file_name_label = QLabel("Chưa có tệp")
        self.file_name_label.setObjectName("uploadFileName")
        self.file_meta_label = QLabel("")
        self.file_meta_label.setObjectName("uploadHint")
        file_text_layout.addWidget(self.file_name_label)
        file_text_layout.addWidget(self.file_meta_label)

        self.change_button = QPushButton("Chọn tệp khác")
        self.change_button.setObjectName("secondaryButton")

        file_header.addWidget(self.file_icon)
        file_header.addLayout(file_text_layout, 1)
        file_header.addWidget(self.change_button)
        file_layout.addLayout(file_header)

        self.player_status = QLabel("Bạn có thể nghe thử tệp trước khi phiên âm.")
        self.player_status.setObjectName("uploadHint")
        file_layout.addWidget(self.player_status)

        audio_controls = QHBoxLayout()
        self.play_button = QPushButton("▶  Phát")
        self.play_button.setObjectName("secondaryButton")
        self.stop_button = QPushButton("■  Dừng")
        self.stop_button.setObjectName("secondaryButton")
        audio_controls.addWidget(self.play_button)
        audio_controls.addWidget(self.stop_button)
        audio_controls.addStretch()
        file_layout.addLayout(audio_controls)

        self.waveform = QFrame()
        self.waveform.setObjectName("uploadWaveform")
        wave_layout = QHBoxLayout(self.waveform)
        wave_layout.setContentsMargins(12, 8, 12, 8)
        wave_layout.setSpacing(4)
        # Dạng sóng minh họa. Không phải dữ liệu biên độ thực của tệp.
        heights = [12, 20, 28, 17, 34, 23, 13, 29, 38, 20, 15, 31,
                   24, 12, 35, 26, 17, 30, 21, 37, 14, 25, 32, 18,
                   28, 12, 22, 34, 16, 27, 19, 31, 13, 24, 36, 18]
        for height in heights:
            bar = QFrame()
            bar.setObjectName("uploadWaveBar")
            bar.setFixedWidth(5)
            bar.setFixedHeight(height)
            wave_layout.addWidget(bar, alignment=Qt.AlignmentFlag.AlignVCenter)
        file_layout.addWidget(self.waveform)
        file_column.addWidget(self.file_card)
        self.file_card.hide()
        body.addLayout(file_column, 1)

        
        # Thông tin cuộc họp
        form_card = QFrame()
        form_card.setObjectName("uploadFormCard")

        form_layout = QVBoxLayout(form_card)
        form_layout.setContentsMargins(18, 14, 18, 14)
        form_layout.setSpacing(10)

        form_title = QLabel("Thông tin cuộc họp")
        form_title.setObjectName("uploadSectionTitle")
        form_layout.addWidget(form_title)

        # ==================================
        # 1. KHỞI TẠO CÁC TRƯỜNG THÔNG TIN
        # ==================================

        # Tên cuộc họp
        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("Nhập tên cuộc họp")
        self.title_input.setText("Cuộc họp mới")

        # Ngôn ngữ
        self.language_combo = QComboBox()
        self.language_combo.addItem("Tiếng Việt", "vi")
        self.language_combo.addItem("Tiếng Anh", "en")
        self.language_combo.addItem("Tự động nhận diện", "auto")

        # Mô hình Whisper
        self.model_combo = QComboBox()
        self.model_combo.addItem("Tiny - Nhanh", "tiny")
        self.model_combo.addItem("Base - Cân bằng", "base")
        self.model_combo.addItem("Small - Chính xác hơn", "small")
        self.model_combo.addItem("Medium - Độ chính xác cao", "medium")
        self.model_combo.setCurrentIndex(2)

        # Số người nói
        self.speaker_spin = SpeakerInput(2)

        speaker_box = QWidget()
        speaker_row = QHBoxLayout(speaker_box)
        speaker_row.setContentsMargins(0, 0, 0, 0)
        speaker_row.setSpacing(6)
        minus_button = QPushButton("−")
        plus_button = QPushButton("+")
        for button, step in ((minus_button, -1), (plus_button, 1)):
            button.setObjectName("stepButton")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(
                lambda _=False, s=step: self.speaker_spin.stepBy(s)
            )
        speaker_row.addWidget(minus_button)
        speaker_row.addWidget(self.speaker_spin, 1)
        speaker_row.addWidget(plus_button)

        # Thẻ cuộc họp
        self.tag_combo = QComboBox()
        self.tag_combo.setEditable(True)
        self.tag_combo.addItems([
            "Công việc",
            "Học tập",
            "Dự án",
            "Khác"
        ])

        # ==================================
        # 2. SẮP XẾP THEO BỐ CỤC 2 CỘT
        # ==================================

        form_grid = QGridLayout()
        form_grid.setHorizontalSpacing(18)
        form_grid.setVerticalSpacing(8)

        # Tên cuộc họp chiếm toàn bộ chiều ngang
        form_grid.addWidget(
            self._field("Tên cuộc họp", self.title_input),
            0, 0, 1, 2
        )

        # Hàng thứ hai
        form_grid.addWidget(
            self._field("Ngôn ngữ", self.language_combo),
            1, 0, 1, 2
        )

        form_grid.addWidget(
            self._field("Mô hình nhận dạng", self.model_combo),
            2, 0, 1, 2
        )

        # Hàng thứ ba
        form_grid.addWidget(
            self._field("Thẻ", self.tag_combo),
            3, 0
        )

        form_grid.addWidget(
            self._field("Số người nói (nhập từ 1 đến 20)", speaker_box),
            3, 1
        )

        form_grid.setColumnStretch(0, 1)
        form_grid.setColumnStretch(1, 1)

        form_layout.addLayout(form_grid)
        form_layout.addStretch()
        body.addWidget(form_card, 1)
        root.addLayout(body, 1)


        # Trạng thái và nút bắt đầu
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.hide()
        root.addWidget(self.progress)

        bottom = QHBoxLayout()
        self.status_label = QLabel("Vui lòng chọn một tệp âm thanh.")
        self.status_label.setObjectName("uploadHint")

        self.transcribe_button = QPushButton("▶  Bắt đầu phiên âm")
        self.transcribe_button.setObjectName("primaryButton")
        self.transcribe_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.transcribe_button.setEnabled(False)

        bottom.addWidget(self.status_label, 1)
        bottom.addWidget(self.transcribe_button)
        self.delete_button = QPushButton("✕  Xóa tệp")
        self.delete_button.setMinimumHeight(46)
        self.delete_button.setEnabled(False)
        self.delete_button.clicked.connect(self.delete_or_cancel)
        bottom.addWidget(self.delete_button)
        self.busy = False
        root.addLayout(bottom)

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

    def connect_signals(self):
        self.choose_button.clicked.connect(self.choose_file)
        self.change_button.clicked.connect(self.choose_file)
        self.drop_zone.file_dropped.connect(self.load_file)
        self.play_button.clicked.connect(self.play_audio)
        self.stop_button.clicked.connect(self.stop_audio)
        self.transcribe_button.clicked.connect(self.start_transcription)
        self.player.errorOccurred.connect(self.handle_player_error)

    def choose_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Chọn tệp âm thanh",
            "",
            "Tệp âm thanh (*.mp3 *.wav *.m4a *.flac *.ogg)"
        )
        if file_path:
            self.load_file(file_path)

    def load_file(self, file_path):
        path = Path(file_path)
        if not path.is_file():
            self.show_error("Không tìm thấy tệp đã chọn.")
            return

        if path.suffix.lower() not in self.SUPPORTED_EXTENSIONS:
            self.show_error("Định dạng tệp chưa được hỗ trợ.")
            return

        size_mb = path.stat().st_size / (1024 * 1024)
        if size_mb > self.MAX_FILE_SIZE_MB:
            self.show_error(
                f"Tệp vượt quá giới hạn {self.MAX_FILE_SIZE_MB} MB."
            )
            return

        if path.stat().st_size == 0:
            self.show_error("Tệp âm thanh đang rỗng.")
            return

        self.stop_audio()
        self.selected_file = str(path.resolve())
        self.file_name_label.setText(path.name)
        self.file_meta_label.setText(f"{size_mb:.2f} MB · {path.suffix[1:].upper()}")
        self.player.setSource(QUrl.fromLocalFile(self.selected_file))

        self.file_card.show()
        self.delete_button.setEnabled(True)
        self.transcribe_button.setEnabled(True)
        self.status_label.setText("Đã chọn tệp. Hãy kiểm tra thông tin trước khi phiên âm.")

        # Luôn cập nhật tên cuộc họp theo file vừa chọn
        self.title_input.setText(path.stem)

        if getattr(self, "auto_transcribe", False) and self.progress.isHidden():
            self.start_transcription()

    def set_busy(self, busy):
        """Đang phiên âm tệp này: nút xóa trở thành nút hủy."""
        self.busy = busy
        self.delete_button.setText("✕  Hủy phiên âm" if busy else "✕  Xóa tệp")
        self.delete_button.setEnabled(busy or bool(self.selected_file))

    def delete_or_cancel(self):
        if self.busy:
            self.cancel_requested.emit()
            return
        # Chỉ bỏ tệp khỏi trang này, không xóa tệp gốc trên máy.
        self.stop_audio()
        self.player.setSource(QUrl())
        self.selected_file = None
        self.file_card.hide()
        self.title_input.setText("Cuộc họp mới")
        self.transcribe_button.setEnabled(False)
        self.delete_button.setEnabled(False)
        self.status_label.setText("Vui lòng chọn một tệp âm thanh.")

    def play_audio(self):
        if not self.selected_file:
            return
        self.player.play()
        self.player_status.setText("Đang phát âm thanh...")

    def stop_audio(self):
        self.player.stop()
        self.player_status.setText("Đã dừng phát âm thanh.")

    def handle_player_error(self, error, error_string):
        if error != QMediaPlayer.Error.NoError:
            self.player_status.setText(
                "Không thể phát thử tệp này. Bạn vẫn có thể thử phiên âm."
            )

    def start_transcription(self):
        if not self.selected_file:
            self.show_error("Bạn chưa chọn tệp âm thanh.")
            return

        meeting_title = self.title_input.text().strip()
        if not meeting_title:
            self.show_error("Vui lòng nhập tên cuộc họp.")
            self.title_input.setFocus()
            return

        language = self.language_combo.currentData()
        if language == "auto":
            # Transcriber hiện tại nhận mã ngôn ngữ cụ thể hoặc None.
            language = None

        model_size = self.model_combo.currentData()
        speaker_count = self.speaker_spin.value()

        self.transcribe_button.setEnabled(False)
        self.progress.show()
        self.status_label.setText("Đang chuẩn bị phiên âm...")
        self.transcribe_requested.emit(
            self.selected_file,
            meeting_title,
            language,
            model_size,
            speaker_count
        )

    def set_processing_finished(self, message="Phiên âm hoàn tất."):
        self.progress.hide()
        self.transcribe_button.setEnabled(bool(self.selected_file))
        self.status_label.setText(message)

    def set_processing_error(self, message):
        self.progress.hide()
        self.transcribe_button.setEnabled(bool(self.selected_file))
        self.status_label.setText("Phiên âm thất bại.")
        self.show_error(message)

    def show_error(self, message):
        QMessageBox.warning(self, "GhiHọp AI", message)
