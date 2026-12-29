"""Cấu hình chung của ứng dụng.

File này KHÔNG import PySide6 để core/, evaluation/ và tests/ đều dùng được.
Mọi đường dẫn, hằng số âm thanh, tên mô hình đặt ở đây để tránh "số ma thuật"
rải rác trong code.
"""
from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "GhiHọp AI"

# ---------------------------------------------------------------- Đường dẫn
BASE_DIR = Path(__file__).resolve().parents[2]      # thư mục meeting-stt-app/

MODELS_DIR = BASE_DIR / "models"                    # mô hình tải về (.gitignore)
WHISPER_CACHE_DIR = MODELS_DIR / "whisper"
HF_CACHE_DIR = MODELS_DIR / "huggingface"           # cache của PhoWhisper

DATA_DIR = BASE_DIR / "data"                        # dữ liệu sinh ra khi chạy (.gitignore)
RECORDINGS_DIR = DATA_DIR / "recordings"            # file ghi âm từ micro
MEETINGS_DIR = DATA_DIR / "meetings"                # lịch sử cuộc họp (JSON)
EXPORTS_DIR = DATA_DIR / "exports"                  # file .docx / .srt xuất ra

SAMPLE_AUDIO_DIR = BASE_DIR / "tests" / "sample_audio"
REFERENCES_DIR = BASE_DIR / "evaluation" / "references"   # bản chép tay đúng (cho WER)
RESULTS_CSV = BASE_DIR / "evaluation" / "results.csv"

# ---------------------------------------------------------------- Âm thanh
SAMPLE_RATE = 16_000            # Whisper yêu cầu 16 kHz
CHANNELS = 1                    # mono
SUPPORTED_EXTENSIONS = (".mp3", ".wav")
CHUNK_SECONDS = 15              # độ dài mỗi đoạn khi nhận dạng lúc đang ghi âm

# ---------------------------------------------------------------- Mô hình STT
LANGUAGE = "vi"

# Tên hiển thị -> thông tin để transcriber.py tải đúng mô hình.
# engine "whisper": dùng thư viện openai-whisper, name = tiny/base/small/medium/large
# engine "phowhisper": dùng transformers, name = id trên Hugging Face
MODEL_REGISTRY: dict[str, dict[str, str]] = {
    "whisper-base":     {"engine": "whisper",    "name": "base"},
    "whisper-small":    {"engine": "whisper",    "name": "small"},
    "phowhisper-base":  {"engine": "phowhisper", "name": "vinai/PhoWhisper-base"},
    "phowhisper-small": {"engine": "phowhisper", "name": "vinai/PhoWhisper-small"},
}
DEFAULT_MODEL = "whisper-base"  # nhẹ, chạy được trên máy không có GPU


# ---------------------------------------------------------------- Tiện ích
def ensure_dirs() -> None:
    """Tạo các thư mục cần thiết nếu chưa có."""
    for d in (WHISPER_CACHE_DIR, HF_CACHE_DIR,
              RECORDINGS_DIR, MEETINGS_DIR, EXPORTS_DIR):
        d.mkdir(parents=True, exist_ok=True)


def apply_environment() -> None:
    """Gọi 1 lần ở đầu chương trình, TRƯỚC khi import transformers/whisper,
    để mô hình được tải vào thư mục models/ thay vì thư mục người dùng."""
    ensure_dirs()
    os.environ.setdefault("HF_HOME", str(HF_CACHE_DIR))
