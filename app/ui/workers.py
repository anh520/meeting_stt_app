"""Các worker chạy nhận dạng âm thanh ở luồng nền."""
import queue
import threading
import traceback

from PySide6.QtCore import QThread, Signal

from app.core.live_chunker import SpeechChunker
from app.core.transcriber import Transcriber
from app.core.summarizer import MeetingSummarizer
from app.ui import i18n


class LiveTranscriptionWorker(QThread):
    """
    Phiên âm trực tiếp (BẢN NHÁP) trong lúc micro đang ghi.

    - Dùng chung Transcriber.transcribe_audio với phiên âm tệp: cùng cấu hình
      giải mã, cùng lọc im lặng (VAD), cùng lọc câu "ảo giác".
    - Cắt âm thanh tại chỗ nghỉ (SpeechChunker) thay vì chém ngang mỗi 5 giây.
    - Mỗi đoạn phát ra kèm mốc thời gian trên trục thời gian của bản ghi.

    Bản chính thức vẫn là kết quả phiên âm cả tệp. Khi nó hoàn tất, trang
    Ghi âm thay bản nháp bằng bản chính thức (RecordView.show_final_transcript).
    """

    # bắt đầu (giây), kết thúc (giây), nội dung
    segment_ready = Signal(float, float, str)
    status_changed = Signal(str)
    error_occurred = Signal(str)

    # Khối âm thanh ngắn hơn mức này (giây) thường chỉ là nhiễu lúc dừng ghi.
    MIN_CHUNK_SECONDS = 0.6

    def __init__(
        self,
        recorder,
        model_size="base",
        language="vi",
        sample_rate=16000,
        chunk_seconds=6,
        parent=None
    ):
        super().__init__(parent)

        self.recorder = recorder
        self.model_size = model_size
        self.language = language
        self.sample_rate = sample_rate
        self.chunk_seconds = chunk_seconds

        # Giữ hàng đợi của CHÍNH lần ghi này. Recorder tạo hàng đợi mới mỗi
        # lần bắt đầu ghi, nên nếu worker cũ chưa kịp kết thúc mà người dùng
        # ghi tiếp, nó sẽ không lấy nhầm âm thanh của lần ghi mới.
        self._queue = recorder.audio_queue

        # Ngôn ngữ đang dùng; ở chế độ tự nhận diện sẽ được khóa lại sau
        # lần nhận diện chắc chắn đầu tiên.
        self._language = language

        self._finish_requested = threading.Event()

    def finish_after_recording(self):
        """Báo worker xử lý nốt hàng đợi rồi kết thúc."""
        self._finish_requested.set()

    def _next_block(self):
        """Lấy khối âm thanh tiếp theo; None nếu hàng đợi đang trống."""
        wait = 0 if self._finish_requested.is_set() else 0.25

        try:
            return self._queue.get(timeout=wait)
        except queue.Empty:
            return None

    def run(self):
        try:
            self.status_changed.emit(
                "Đang tải mô hình AI để phiên âm trực tiếp..."
            )

            transcriber = Transcriber(model_size=self.model_size)
            transcriber.load_model()

            chunker = SpeechChunker(
                sample_rate=self.sample_rate,
                target_seconds=self.chunk_seconds
            )

            self.status_changed.emit(
                "Đang lắng nghe và nhận dạng lời nói..."
            )

            while True:
                block = self._next_block()

                chunks = (
                    chunker.feed(block) if block is not None else []
                )

                finishing = (
                    self._finish_requested.is_set()
                    and self._queue.empty()
                )

                # Kết thúc ghi âm: xử lý nốt phần âm thanh còn lại.
                if finishing:
                    chunks.extend(chunker.flush())

                for chunk in chunks:
                    self._transcribe_chunk(transcriber, chunk)

                if finishing:
                    break

        except Exception as error:
            self.error_occurred.emit(str(error))

    def _transcribe_chunk(self, transcriber, chunk):
        """Phiên âm một đoạn và phát từng câu kèm mốc thời gian."""
        if len(chunk.samples) < int(
            self.sample_rate * self.MIN_CHUNK_SECONDS
        ):
            return

        samples = chunk.samples
        if self.sample_rate == 48000:  # Whisper cần 16 kHz
            samples = samples[:len(samples) // 3 * 3].reshape(-1, 3).mean(axis=1)
        segments, info = transcriber.transcribe_audio(
            samples,
            language=self._language
        )

        # Chế độ tự nhận diện: khóa ngôn ngữ sau lần nhận diện chắc chắn
        # đầu tiên, vì đoạn ngắn rất dễ bị nhận nhầm ngôn ngữ.
        if segments and self._language is None:
            detected = getattr(info, "language", None)
            probability = getattr(info, "language_probability", 0.0) or 0.0

            if detected and probability >= 0.6:
                self._language = detected

        for segment in segments:
            self.segment_ready.emit(
                chunk.start_time + segment.start,
                chunk.start_time + segment.end,
                segment.text
            )


class TranscriptionWorker(QThread):
    """Phiên âm một tệp âm thanh đã hoàn chỉnh."""

    status_changed = Signal(str)
    transcription_completed = Signal(object, float)
    error_occurred = Signal(str)

    def __init__(
        self,
        audio_path,
        model_size="base",
        language="vi",
        parent=None
    ):
        super().__init__(parent)

        self.audio_path = audio_path
        self.model_size = model_size
        self.language = language

    def run(self):
        try:
            self.status_changed.emit(
                "Đang tải mô hình AI..."
            )

            transcriber = Transcriber(
                model_size=self.model_size
            )

            transcriber.load_model()

            self.status_changed.emit(
                "Đang phiên âm âm thanh..."
            )

            segments, duration = transcriber.transcribe_file(
                self.audio_path,
                language=self.language
            )

            self.transcription_completed.emit(
                segments,
                float(duration)
            )

        except Exception as error:
            self.error_occurred.emit(str(error))


class SummaryWorker(QThread):
    """Phân tích nội dung cuộc họp bằng OpenAI API."""

    status_changed = Signal(str)
    analysis_completed = Signal(object)
    error_occurred = Signal(str)

    def __init__(self, transcript, parent=None, participants=None):
        super().__init__(parent)

        self.transcript = transcript
        # Người tham gia (không bắt buộc): giúp AI ghi đúng tên người phụ trách.
        self.participants = list(participants or [])
        self.language = i18n.language()

    def run(self):
        try:
            self.status_changed.emit(
                "Đang chuẩn bị phân tích nội dung cuộc họp..."
            )

            # Khởi tạo bộ phân tích AI.
            summarizer = MeetingSummarizer()

            self.status_changed.emit(
                "AI đang tạo bản tóm tắt và trích xuất thông tin..."
            )

            # Gửi văn bản phiên âm đến OpenAI API.
            result = summarizer.analyze(
                self.transcript,
                participants=self.participants,
                language=self.language
            )

            # Kiểm tra kết quả trả về.
            if not isinstance(result, dict):
                raise ValueError(
                    "Dữ liệu phân tích trả về không hợp lệ."
                )

            self.status_changed.emit(
                "Đã phân tích nội dung cuộc họp thành công."
            )

            self.analysis_completed.emit(result)

        except Exception as error:
            error_details = traceback.format_exc()

            with open(
                "ai_error.log",
                "w",
                encoding="utf-8"
            ) as file:
                file.write(error_details)

            self.error_occurred.emit(
                f"{type(error).__name__}: {error}"
            )
