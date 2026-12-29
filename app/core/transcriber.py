
"""
transcriber.py

Chịu trách nhiệm chuyển đổi âm thanh
thành văn bản bằng faster-whisper.

Không import PySide6.
"""

#from pathlib import Path

#from app.core.models import Segment

import os
import sys
from pathlib import Path

from app.core.models import Segment
from app.core.transcript_utils import clean_segments


# Giữ các handle để Windows tiếp tục tìm thấy DLL.
_DLL_DIRECTORY_HANDLES = []


def register_cuda_dll_directories():
    """Đăng ký thư mục DLL của NVIDIA trong môi trường ảo."""

    site_packages = (
        Path(sys.prefix) / "Lib" / "site-packages" / "nvidia"
    )

    dll_directories = [
        site_packages / "cublas" / "bin",
        site_packages / "cudnn" / "bin",
    ]

    for directory in dll_directories:
        if directory.is_dir():
            handle = os.add_dll_directory(str(directory))
            _DLL_DIRECTORY_HANDLES.append(handle)
            print(f"Đã đăng ký CUDA DLL: {directory}")
        else:
            print(f"Không tìm thấy thư mục DLL: {directory}")


class Transcriber:
    """
    Lớp xử lý phiên âm âm thanh.
    """

    SUPPORTED_EXTENSIONS = {
        ".mp3",
        ".wav",
        ".m4a",
        ".flac",
        ".ogg"
    }

    def __init__(
        self,
        model_size="base",
        device="cuda",
        compute_type="float16"
    ):

        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type

        # Xác định thư mục gốc dự án
        project_root = Path(__file__).resolve().parents[2]

        # Thư mục lưu mô hình AI
        self.model_dir = project_root / "models"

        # Chưa tải mô hình khi khởi tạo
        self.model = None

    def load_model(self):
        """
        Tải mô hình Whisper.
        Chỉ tải một lần trong mỗi đối tượng.
        """

        if self.model is None:

            # Đăng ký thư mục CUDA trước khi nạp CTranslate2.
            register_cuda_dll_directories()

            from faster_whisper import WhisperModel

            self.model_dir.mkdir(
                parents=True,
                exist_ok=True
            )

            print("Đang tải mô hình Whisper...")

            self.model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
                download_root=str(self.model_dir)
            )

            print("Đã tải mô hình thành công!")

        return self.model

    # Tham số giải mã dùng CHUNG cho phiên âm tệp và phiên âm trực tiếp.
    # Trước đây phiên âm trực tiếp dùng beam_size=1 và tắt VAD nên chữ khác
    # hẳn bản cuối; nay cả hai đi qua transcribe_audio() với cùng cấu hình.
    DECODE_OPTIONS = {
        "task": "transcribe",

        "beam_size": 5,
        "best_of": 5,
        "temperature": 0.0,

        "condition_on_previous_text": False,

        "vad_filter": True,
        "vad_parameters": {
            "min_silence_duration_ms": 500,
            "speech_pad_ms": 200
        }
    }

    def transcribe_audio(self, audio, language="vi"):
        """
        Phiên âm một tệp (đường dẫn) hoặc một mảng âm thanh numpy
        (float32, một kênh, 16 kHz).

        Đây là nơi DUY NHẤT gọi model.transcribe(). Phiên âm tệp và phiên âm
        trực tiếp đều đi qua đây nên luôn cùng cấu hình giải mã, cùng lọc
        im lặng (VAD) và cùng lọc câu "ảo giác" (clean_segments).

        Trả về (danh sách Segment, info). Mốc thời gian tính từ đầu `audio`.
        """

        model = self.load_model()

        raw_segments, info = model.transcribe(
            audio,
            language=language,
            **self.DECODE_OPTIONS
        )

        results = []

        for item in raw_segments:
            text = item.text.strip()

            if not text:
                continue

            start = max(float(item.start), 0.0)
            end = max(float(item.end), start)

            results.append(
                Segment(start=start, end=end, text=text)
            )

        return clean_segments(results), info

    def transcribe_file(self, audio_path, language="vi"):
        """
        Phiên âm tệp âm thanh bằng Faster-Whisper.

        language:
            "vi"  : Tiếng Việt
            "en"  : Tiếng Anh
            None  : Tự động nhận diện ngôn ngữ
        """

        audio_path = Path(audio_path)

        # 1. Kiểm tra tệp âm thanh
        if not audio_path.exists():
            raise FileNotFoundError(
                f"Không tìm thấy tệp: {audio_path}"
            )

        if not audio_path.is_file():
            raise ValueError("Đường dẫn không phải là một tệp.")

        if audio_path.suffix.lower() not in self.SUPPORTED_EXTENSIONS:
            raise ValueError(
                f"Định dạng không được hỗ trợ: {audio_path.suffix}"
            )

        if audio_path.stat().st_size == 0:
            raise ValueError("Tệp âm thanh đang rỗng.")

        # 2. Tải mô hình
        self.load_model()

        print("Đang tiến hành phiên âm...")
        print(f"Ngôn ngữ: {language or 'Tự động nhận diện'}")
        print(f"Mô hình: {self.model_size}")
        print(f"Thiết bị: {self.device}")

        # 3. Phiên âm (cùng bộ giải mã với phiên âm trực tiếp)
        results, info = self.transcribe_audio(
            str(audio_path),
            language=language
        )

        # 4. Lấy thời lượng
        duration = float(info.duration or 0.0)

        print("Phiên âm hoàn tất!")

        return results, duration
