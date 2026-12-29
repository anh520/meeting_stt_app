"""
live_chunker.py

Chia luồng âm thanh micro thành các đoạn ngắn để phiên âm trực tiếp.

Cắt cố định mỗi 5 giây sẽ chém ngang một từ đang nói và làm chữ bị méo.
Ở đây bộ đệm chỉ được cắt tại chỗ YÊN LẶNG NHẤT trong vài giây cuối, nên
các đoạn thường kết thúc ở chỗ nghỉ giữa hai câu. Không dùng ngưỡng âm
lượng cố định (mỗi micro mỗi khác); luôn chọn điểm nhỏ nhất có được.

Việc lọc im lặng thật sự vẫn do VAD của faster-whisper đảm nhiệm bên trong
Transcriber.transcribe_audio; bộ này chỉ chọn chỗ cắt.

Không import PySide6. Chỉ cần numpy.
"""

from dataclasses import dataclass

import numpy as np


@dataclass(eq=False)
class AudioChunk:
    """Một đoạn âm thanh đã cắt."""

    start_time: float        # giây, tính từ đầu bản ghi
    samples: np.ndarray      # float32, một kênh (mono)


def _to_mono_float32(block):
    """Đưa một khối âm thanh về mảng float32 một chiều."""
    block = np.asarray(block, dtype=np.float32)

    if block.ndim > 1:
        block = block.mean(axis=1)

    return block.reshape(-1)


class SpeechChunker:
    """
    Gom các khối âm thanh nhỏ của micro thành các đoạn dài tối đa
    target_seconds, cắt tại chỗ yên lặng nhất của search_seconds cuối.

    Không để mất hay lặp mẫu âm thanh nào: nối tất cả các đoạn trả về
    (kể cả flush) sẽ ra đúng luồng âm thanh đã đưa vào.
    """

    def __init__(
        self,
        sample_rate=16000,
        target_seconds=6.0,
        search_seconds=3.0,
        frame_seconds=0.1
    ):
        if sample_rate <= 0:
            raise ValueError("sample_rate phải lớn hơn 0.")

        if target_seconds <= 0:
            raise ValueError("target_seconds phải lớn hơn 0.")

        self.sample_rate = int(sample_rate)
        self.target = max(1, int(target_seconds * self.sample_rate))
        self.frame = max(1, int(frame_seconds * self.sample_rate))

        # Vùng tìm chỗ cắt là [target - search, target] của bộ đệm. Giới hạn
        # search <= target / 2 để mọi đoạn luôn dài ít nhất khoảng một nửa
        # target, dù tham số truyền vào thế nào.
        self.search = min(
            int(search_seconds * self.sample_rate),
            self.target // 2
        )

        self._buffer = np.empty(0, dtype=np.float32)
        self._emitted = 0  # số mẫu đã trả ra

    def feed(self, block):
        """
        Nhận một khối âm thanh mới.

        Trả về danh sách các AudioChunk đã đủ dài (thường là rỗng).
        """
        block = _to_mono_float32(block)

        if block.size:
            self._buffer = np.concatenate((self._buffer, block))

        chunks = []

        while len(self._buffer) >= self.target:
            chunks.append(self._take(self._find_cut_point()))

        return chunks

    def flush(self):
        """Lấy nốt phần âm thanh còn lại khi kết thúc ghi âm."""
        if len(self._buffer) == 0:
            return []

        return [self._take(len(self._buffer))]

    def _take(self, count):
        """Tách count mẫu đầu của bộ đệm thành một đoạn."""
        chunk = AudioChunk(
            start_time=self._emitted / self.sample_rate,
            samples=self._buffer[:count].copy()
        )

        self._buffer = self._buffer[count:]
        self._emitted += count

        return chunk

    def _find_cut_point(self):
        """Chọn vị trí yên lặng nhất trong đoạn cuối [target - search, target]."""
        low = max(0, self.target - self.search)
        window = self._buffer[low:self.target]
        frame_count = len(window) // self.frame

        # Vùng tìm quá ngắn để so sánh: cắt đúng độ dài mục tiêu.
        if frame_count < 3:
            return self.target

        frames = window[:frame_count * self.frame].reshape(
            frame_count, self.frame
        ).astype(np.float64)

        energy = np.sqrt(np.mean(frames ** 2, axis=1))

        # Làm mượt 3 khung liên tiếp để cắt vào GIỮA chỗ nghỉ
        # thay vì sát mép của nó.
        smooth = np.convolve(energy, np.ones(3) / 3.0, mode="valid")
        centre_frame = int(np.argmin(smooth)) + 1

        cut = low + centre_frame * self.frame + self.frame // 2

        return min(max(cut, 1), self.target)
