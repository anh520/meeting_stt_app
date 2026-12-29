"""Ghi âm micro và cung cấp các khối âm thanh cho nhận dạng trực tiếp.
Không phụ thuộc PySide6.
"""
from pathlib import Path
import queue
import threading

import sounddevice as sd
import soundfile as sf


class Recorder:
    """Ghi WAV đồng thời đưa các khối âm thanh vào hàng đợi."""

    def __init__(self, sample_rate=16000, channels=1):
        self.sample_rate = sample_rate
        self.channels = channels
        self.stream = None
        self.audio_file = None
        self.output_path = None
        self.is_recording = False
        self.is_paused = False
        self.is_active = False
        self.current_level = 0.0
        self.recorded_frames = 0
        self.lock = threading.Lock()
        self.audio_queue = queue.Queue()

    def start(self, output_path):
        if self.is_active:
            raise RuntimeError("Đang có phiên ghi âm hoạt động.")

        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.output_path = str(path)
        self.audio_queue = queue.Queue()
        self.current_level = 0.0
        self.recorded_frames = 0
        self.is_recording = True
        self.is_paused = False
        self.is_active = True

        try:
            self.audio_file = sf.SoundFile(
                self.output_path, mode="w",
                samplerate=self.sample_rate,
                channels=self.channels,
                subtype="PCM_16"
            )
            self.stream = sd.InputStream(
                samplerate=self.sample_rate,
                channels=self.channels,
                dtype="float32",
                callback=self._audio_callback
            )
            self.stream.start()
        except Exception:
            self._cleanup()
            raise
        return self.output_path

    def _audio_callback(self, indata, frames, time_info, status):
        if status:
            print(f"Trạng thái âm thanh: {status}")

        with self.lock:
            if self.is_recording and self.audio_file is not None:
                audio = indata.copy()
                self.audio_file.write(audio)
                self.recorded_frames += frames
                rms = (audio ** 2).mean() ** 0.5
                self.current_level = float(rms)
                # Worker nhận bản sao độc lập, không truy cập tệp đang ghi.
                self.audio_queue.put(audio)

    def get_audio_chunk(self, timeout=0.25):
        """Lấy một khối âm thanh; trả None nếu hết thời gian chờ."""
        try:
            return self.audio_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    def pause(self):
        if not self.is_active or self.is_paused:
            return
        with self.lock:
            self.is_recording = False
            self.is_paused = True

    def resume(self):
        if not self.is_active or not self.is_paused:
            return
        with self.lock:
            self.is_paused = False
            self.is_recording = True

    def stop(self):
        if not self.is_active:
            return self.output_path

        with self.lock:
            self.is_recording = False

        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
            self.stream = None

        with self.lock:
            if self.audio_file is not None:
                self.audio_file.close()
                self.audio_file = None
            self.is_active = False
            self.is_paused = False
            self.current_level = 0.0

        return self.output_path

    def get_duration(self):
        return self.recorded_frames / self.sample_rate

    def get_level(self):
        with self.lock:
            return self.current_level

    def _cleanup(self):
        try:
            if self.stream is not None:
                self.stream.stop()
                self.stream.close()
        except Exception:
            pass
        self.stream = None
        if self.audio_file is not None:
            try:
                self.audio_file.close()
            except Exception:
                pass
        self.audio_file = None
        self.is_recording = False
        self.is_paused = False
        self.is_active = False
