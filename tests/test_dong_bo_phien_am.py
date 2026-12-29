"""
Kiểm tra việc đồng bộ phiên âm trực tiếp (trang Ghi âm) với trang Tóm tắt.

Chạy từ thư mục gốc dự án:

    python -m pytest tests/test_dong_bo_phien_am.py -v

Không cần GPU, mô hình Whisper hay micro: bộ giải mã được thay bằng một mô
hình giả. Phần kiểm tra worker dùng PySide6 thật nếu đã cài, nếu chưa thì
dùng QThread/Signal giả nên vẫn chạy được.
"""

import importlib
import queue
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.live_chunker import SpeechChunker  # noqa: E402
from app.core.models import Meeting, Segment  # noqa: E402
from app.core.transcriber import Transcriber  # noqa: E402
from app.core.transcript_utils import (  # noqa: E402
    clean_segments,
    format_timestamp,
    is_hallucination,
    parse_edited_text,
    transcript_rows,
)

SR = 16000

# Câu "ảo giác" thật đã xuất hiện trong ảnh chụp màn hình của đồ án.
HALLUCINATION = (
    "Hãy subscribe cho kênh Ghiền Mì Gõ "
    "Để không bỏ lỡ những video hấp dẫn"
)


# ===========================================================================
# transcript_utils
# ===========================================================================

class TestFormatTimestamp:

    @pytest.mark.parametrize("seconds, expected", [
        (0, "00:00"),
        (59, "00:59"),
        (61, "01:01"),
        (12.9, "00:12"),
        (3599, "59:59"),
        (3600, "01:00:00"),
        (3725, "01:02:05"),
        (None, "00:00"),
        (-5, "00:00"),
    ])
    def test_format(self, seconds, expected):
        assert format_timestamp(seconds) == expected


class TestHallucination:

    def test_cau_trong_anh_chup_man_hinh_bi_loai(self):
        assert is_hallucination(HALLUCINATION)

    def test_khong_phan_biet_hoa_thuong_va_dau_cau(self):
        assert is_hallucination("hãy SUBSCRIBE cho kênh ghiền mì gõ!!!")

    @pytest.mark.parametrize("text", ["", "   ", "...", "-", None])
    def test_rong_hoac_chi_co_dau_cau_bi_loai(self, text):
        assert is_hallucination(text)

    @pytest.mark.parametrize("text", [
        "Cảm ơn các bạn đã theo dõi.",
        "Hẹn gặp lại các bạn trong những video tiếp theo!",
        "Thanks for watching!",
        "Subtitles by the Amara.org community",
    ])
    def test_cau_chao_ket_thuc_video_bi_loai(self, text):
        assert is_hallucination(text)

    @pytest.mark.parametrize("text", [
        "Hôm nay chúng ta họp về kế hoạch quý bốn.",
        "Chúng ta cần đăng ký kênh bán hàng mới trên Shopee trước thứ sáu.",
        "Cảm ơn các bạn đã theo dõi phần trình bày của tôi.",
        "Anh Nam sẽ gửi báo cáo doanh thu vào chiều mai.",
    ])
    def test_loi_noi_that_trong_cuoc_hop_duoc_giu(self, text):
        assert not is_hallucination(text)

    def test_doan_dai_chua_mau_van_duoc_giu(self):
        # Đoạn dài > 25 từ là lời nói thật, dù có chứa cụm từ trong danh sách.
        text = (
            "Trong buổi họp hôm nay chúng ta đã thống nhất rằng nhóm truyền "
            "thông sẽ làm một video giới thiệu sản phẩm và cuối video sẽ "
            "nhắc khán giả để không bỏ lỡ những video tiếp theo của công ty"
        )
        assert len(text.split()) > 25
        assert not is_hallucination(text)

    def test_clean_segments_giu_thu_tu_va_khong_sua_dau_vao(self):
        segments = [
            Segment(0.0, 2.0, "Xin chào mọi người."),
            Segment(2.0, 4.0, HALLUCINATION),
            Segment(4.0, 6.0, "..."),
            Segment(6.0, 8.0, "Bắt đầu họp thôi."),
        ]
        original = list(segments)

        cleaned = clean_segments(segments)

        assert [s.text for s in cleaned] == [
            "Xin chào mọi người.",
            "Bắt đầu họp thôi.",
        ]
        assert segments == original  # danh sách đầu vào không bị sửa


class TestTranscriptRows:

    def test_parse_ban_chinh_sua(self):
        text = (
            "00:00 Người nói\nXin chào\nmọi người\n\n"
            "00:12 Người nói\nBắt đầu họp"
        )
        assert parse_edited_text(text) == [
            ("00:00", "Xin chào mọi người"),
            ("00:12", "Bắt đầu họp"),
        ]

    def test_parse_gio_phut_giay_va_noi_dung_khong_co_tieu_de(self):
        assert parse_edited_text("01:02:03 Người nói\nabc") == [
            ("01:02:03", "abc")
        ]
        assert parse_edited_text("Dòng không có tiêu đề") == [
            ("", "Dòng không có tiêu đề")
        ]

    @pytest.mark.parametrize("text", ["", None, "\n\n  \n"])
    def test_parse_rong(self, text):
        assert parse_edited_text(text) == []

    def test_dong_hien_thi_lay_tu_segments(self):
        meeting = Meeting(title="Họp thử")
        meeting.add_segment(Segment(0.0, 3.0, "Xin chào."))
        meeting.add_segment(Segment(3.0, 5.0, "   "))      # rỗng: bỏ qua
        meeting.add_segment(Segment(65.0, 70.0, "Tiếp theo."))

        assert transcript_rows(meeting) == [
            ("00:00", "Xin chào."),
            ("01:05", "Tiếp theo."),
        ]

    def test_ban_chinh_sua_duoc_uu_tien_hon_segments(self):
        meeting = Meeting(title="Họp thử")
        meeting.add_segment(Segment(0.0, 3.0, "Xin chao."))
        meeting.edited_transcript = "00:00 Người nói\nXin chào."

        assert transcript_rows(meeting) == [("00:00", "Xin chào.")]

    def test_trang_ghi_am_va_trang_tom_tat_cung_noi_dung(self):
        """Điều kiện cốt lõi của lỗi gốc: cùng một cuộc họp thì hai trang
        phải hiển thị cùng các câu, cùng số lượng, cùng thứ tự."""
        segments = [
            Segment(0.0, 4.0, "Chúng ta bắt đầu họp."),
            Segment(4.0, 9.0, "Mục đầu tiên là ngân sách."),
            Segment(9.0, 12.0, "Anh Nam báo cáo."),
        ]
        meeting = Meeting(title="Họp thử")

        for segment in segments:
            meeting.add_segment(segment)

        rows = transcript_rows(meeting)

        assert [text for _, text in rows] == [s.text for s in segments]
        assert len(rows) == len(meeting.segments)


# ===========================================================================
# SpeechChunker
# ===========================================================================

def tone(seconds, rng):
    """Âm thanh giống tiếng nói: sóng sin cộng nhiễu."""
    n = int(seconds * SR)
    t = np.arange(n) / SR
    wave = 0.3 * np.sin(2 * np.pi * 220 * t) + 0.05 * rng.standard_normal(n)
    return wave.astype(np.float32)


def silence(seconds):
    return np.zeros(int(seconds * SR), dtype=np.float32)


def feed_in_blocks(chunker, audio, block_size):
    chunks = []

    for i in range(0, len(audio), block_size):
        chunks.extend(chunker.feed(audio[i:i + block_size]))

    return chunks


class TestSpeechChunker:

    @pytest.mark.parametrize("block_size", [160, 1000, 4096, 16000, 50000])
    def test_khong_mat_va_khong_lap_mau(self, block_size):
        rng = np.random.default_rng(1)
        audio = np.concatenate([
            tone(3.0, rng), silence(0.8), tone(4.0, rng),
            silence(0.8), tone(5.0, rng),
        ])
        chunker = SpeechChunker(SR)

        chunks = feed_in_blocks(chunker, audio, block_size)
        chunks.extend(chunker.flush())

        joined = np.concatenate([c.samples for c in chunks])
        assert np.array_equal(joined, audio)

    def test_moc_thoi_gian_bat_dau_cua_tung_doan(self):
        rng = np.random.default_rng(2)
        audio = tone(25.0, rng)
        chunker = SpeechChunker(SR)

        chunks = feed_in_blocks(chunker, audio, 1600)
        chunks.extend(chunker.flush())

        consumed = 0

        for chunk in chunks:
            assert chunk.start_time == pytest.approx(consumed / SR)
            consumed += len(chunk.samples)

        assert consumed == len(audio)

    def test_doan_khong_dai_hon_muc_tieu_va_khong_qua_ngan(self):
        rng = np.random.default_rng(3)
        chunker = SpeechChunker(SR, target_seconds=6.0)

        chunks = feed_in_blocks(chunker, tone(40.0, rng), 1600)

        assert chunks
        for chunk in chunks:
            assert 3.0 * SR <= len(chunk.samples) <= 6.0 * SR

    def test_cat_dung_cho_im_lang_thay_vi_cat_ngang_tu(self):
        rng = np.random.default_rng(4)
        # Khoảng lặng nằm ở 3.0-3.8 s và 7.8-8.6 s (tính từ đầu bản ghi).
        audio = np.concatenate([
            tone(3.0, rng), silence(0.8),
            tone(4.0, rng), silence(0.8),
            tone(6.0, rng),
        ])
        chunker = SpeechChunker(SR, target_seconds=6.0)

        chunks = feed_in_blocks(chunker, audio, 1600)

        assert len(chunks) >= 2
        assert 3.0 <= chunks[1].start_time <= 3.8   # điểm cắt thứ nhất
        assert 7.8 <= chunks[2].start_time <= 8.6   # điểm cắt thứ hai

    def test_noi_lien_tuc_van_cat_duoc(self):
        rng = np.random.default_rng(5)
        chunker = SpeechChunker(SR, target_seconds=6.0)

        chunks = feed_in_blocks(chunker, tone(20.0, rng), 4096)

        assert len(chunks) >= 3

    def test_toan_im_lang_khong_loi(self):
        chunker = SpeechChunker(SR, target_seconds=6.0)

        chunks = feed_in_blocks(chunker, silence(20.0), 1600)

        assert len(chunks) >= 3

    def test_chua_du_dai_thi_chua_cat_va_flush_tra_phan_con_lai(self):
        rng = np.random.default_rng(6)
        audio = tone(5.9, rng)
        chunker = SpeechChunker(SR, target_seconds=6.0)

        assert chunker.feed(audio) == []

        remainder = chunker.flush()

        assert len(remainder) == 1
        assert remainder[0].start_time == 0.0
        assert np.array_equal(remainder[0].samples, audio)
        assert chunker.flush() == []

    def test_nhan_khoi_hai_chieu_mot_kenh(self):
        rng = np.random.default_rng(7)
        mono = tone(2.0, rng)
        chunker = SpeechChunker(SR, target_seconds=6.0)

        chunker.feed(mono.reshape(-1, 1))   # dạng (số mẫu, 1) của sounddevice
        remainder = chunker.flush()

        assert np.array_equal(remainder[0].samples, mono)

    def test_tham_so_sai(self):
        with pytest.raises(ValueError):
            SpeechChunker(0)

        with pytest.raises(ValueError):
            SpeechChunker(SR, target_seconds=0)


# ===========================================================================
# Transcriber: một bộ giải mã dùng chung
# ===========================================================================

class FakeItem:
    def __init__(self, start, end, text):
        self.start = start
        self.end = end
        self.text = text


class FakeModel:
    """Mô hình giả: ghi lại mọi lần gọi transcribe()."""

    def __init__(self, items=(), duration=12.5):
        self.items = list(items)
        self.info = SimpleNamespace(
            duration=duration, language="vi", language_probability=0.99
        )
        self.calls = []

    def transcribe(self, audio, **kwargs):
        self.calls.append((audio, kwargs))
        return iter(self.items), self.info


def make_transcriber(model):
    transcriber = Transcriber(model_size="base")
    transcriber.model = model   # bỏ qua bước tải mô hình thật
    return transcriber


class TestSharedDecoder:

    def test_tep_va_mang_am_thanh_dung_cung_cau_hinh_giai_ma(self):
        model = FakeModel()
        transcriber = make_transcriber(model)

        transcriber.transcribe_audio("bai_hop.wav", language="vi")
        transcriber.transcribe_audio(np.zeros(SR, dtype=np.float32),
                                     language="vi")

        (_, file_options), (_, live_options) = model.calls

        assert file_options == live_options
        assert file_options == {**Transcriber.DECODE_OPTIONS, "language": "vi"}
        # Hai thông số từng khác nhau giữa bản trực tiếp và bản cuối:
        assert live_options["beam_size"] == 5
        assert live_options["vad_filter"] is True

    def test_cau_hinh_giai_ma_khong_doi_so_voi_ban_cu(self):
        """Giữ nguyên các tham số của phiên âm tệp trước khi sửa."""
        assert Transcriber.DECODE_OPTIONS == {
            "task": "transcribe",
            "beam_size": 5,
            "best_of": 5,
            "temperature": 0.0,
            "condition_on_previous_text": False,
            "vad_filter": True,
            "vad_parameters": {
                "min_silence_duration_ms": 500,
                "speech_pad_ms": 200,
            },
        }

    def test_loc_ao_giac_o_ca_hai_duong(self):
        items = [
            FakeItem(0.0, 2.0, " Chúng ta bắt đầu họp. "),
            FakeItem(2.0, 5.0, HALLUCINATION),
        ]
        transcriber = make_transcriber(FakeModel(items))

        from_file, _ = transcriber.transcribe_audio("a.wav")
        from_array, _ = transcriber.transcribe_audio(
            np.zeros(SR, dtype=np.float32)
        )

        assert [s.text for s in from_file] == ["Chúng ta bắt đầu họp."]
        assert [s.text for s in from_array] == ["Chúng ta bắt đầu họp."]

    def test_end_nho_hon_start_duoc_sua_thay_vi_gay_loi(self):
        items = [FakeItem(4.0, 3.9, "Đoạn lệch mốc")]
        transcriber = make_transcriber(FakeModel(items))

        segments, _ = transcriber.transcribe_audio("a.wav")

        assert segments[0].start == 4.0
        assert segments[0].end == 4.0

    def test_transcribe_file_tra_ve_doan_va_thoi_luong(self, tmp_path):
        audio_file = tmp_path / "ban_ghi.wav"
        audio_file.write_bytes(b"RIFF....WAVEfmt ")   # chỉ cần tệp không rỗng
        model = FakeModel(
            [FakeItem(0.0, 2.0, "Xin chào."), FakeItem(2.0, 4.0, HALLUCINATION)],
            duration=12.5,
        )
        transcriber = make_transcriber(model)

        segments, duration = transcriber.transcribe_file(audio_file)

        assert [s.text for s in segments] == ["Xin chào."]
        assert duration == 12.5
        assert model.calls[0][0] == str(audio_file)

    def test_transcribe_file_van_kiem_tra_tep(self, tmp_path):
        transcriber = make_transcriber(FakeModel())

        with pytest.raises(FileNotFoundError):
            transcriber.transcribe_file(tmp_path / "khong_co.wav")

        bad = tmp_path / "ghi_chu.txt"
        bad.write_text("x")

        with pytest.raises(ValueError):
            transcriber.transcribe_file(bad)


# ===========================================================================
# LiveTranscriptionWorker (chạy trực tiếp run(), không cần vòng lặp sự kiện Qt)
# ===========================================================================

def install_fake_qt(monkeypatch):
    """QThread và Signal giả, chỉ dùng khi máy chưa cài PySide6."""

    class BoundSignal:
        def __init__(self):
            self.slots = []

        def connect(self, slot):
            self.slots.append(slot)

        def disconnect(self, slot):
            self.slots.remove(slot)

        def emit(self, *args):
            for slot in list(self.slots):
                slot(*args)

    class Signal:
        def __init__(self, *types_):
            self.name = None

        def __set_name__(self, owner, name):
            self.name = name

        def __get__(self, instance, owner=None):
            if instance is None:
                return self

            return instance.__dict__.setdefault(
                "_signal_" + self.name, BoundSignal()
            )

    class QThread:
        def __init__(self, parent=None):
            pass

    package = types.ModuleType("PySide6")
    qtcore = types.ModuleType("PySide6.QtCore")
    qtcore.QThread = QThread
    qtcore.Signal = Signal
    package.QtCore = qtcore

    monkeypatch.setitem(sys.modules, "PySide6", package)
    monkeypatch.setitem(sys.modules, "PySide6.QtCore", qtcore)


@pytest.fixture
def workers(monkeypatch):
    """Nạp app.ui.workers (dùng Qt giả nếu cần)."""

    try:
        import PySide6.QtCore  # noqa: F401
    except ImportError:
        install_fake_qt(monkeypatch)

    try:
        import app.core.summarizer  # noqa: F401
    except Exception:
        fake = types.ModuleType("app.core.summarizer")
        fake.MeetingSummarizer = object
        monkeypatch.setitem(sys.modules, "app.core.summarizer", fake)

    monkeypatch.delitem(sys.modules, "app.ui.workers", raising=False)
    module = importlib.import_module("app.ui.workers")

    yield module

    sys.modules.pop("app.ui.workers", None)


class FakeTranscriber:
    """Thay Transcriber thật: mỗi đoạn trả về đúng một câu cố định."""

    instances = []
    fail_on_load = False

    def __init__(self, model_size="base", **kwargs):
        self.calls = []   # (số mẫu, ngôn ngữ)
        FakeTranscriber.instances.append(self)

    def load_model(self):
        if FakeTranscriber.fail_on_load:
            raise RuntimeError("không tải được mô hình")

    def transcribe_audio(self, audio, language="vi"):
        self.calls.append((len(audio), language))
        segment = Segment(0.2, 1.0, f"câu {len(self.calls)}")
        info = SimpleNamespace(language="vi", language_probability=0.95)
        return [segment], info


@pytest.fixture
def fake_engine(workers, monkeypatch):
    FakeTranscriber.instances = []
    FakeTranscriber.fail_on_load = False
    monkeypatch.setattr(workers, "Transcriber", FakeTranscriber)
    return FakeTranscriber


def run_worker(workers, audio, language="vi", block_size=1600,
               chunk_seconds=6):
    recorder = SimpleNamespace(audio_queue=queue.Queue())

    for i in range(0, len(audio), block_size):
        recorder.audio_queue.put(audio[i:i + block_size].reshape(-1, 1))

    worker = workers.LiveTranscriptionWorker(
        recorder=recorder,
        model_size="base",
        language=language,
        sample_rate=SR,
        chunk_seconds=chunk_seconds,
    )

    drafts, errors, statuses = [], [], []
    worker.segment_ready.connect(lambda s, e, t: drafts.append((s, e, t)))
    worker.error_occurred.connect(errors.append)
    worker.status_changed.connect(statuses.append)

    worker.finish_after_recording()
    worker.run()

    return worker, drafts, errors, statuses


class TestLiveWorker:

    def test_ban_nhap_co_moc_thoi_gian_theo_ban_ghi(self, workers,
                                                      fake_engine):
        rng = np.random.default_rng(8)
        audio = tone(20.0, rng)

        _, drafts, errors, _ = run_worker(workers, audio)

        transcriber = fake_engine.instances[0]

        assert errors == []
        assert len(drafts) == len(transcriber.calls) >= 3

        # Mốc bắt đầu tăng dần và đầu tiên là 0.2 s (câu giả bắt đầu ở 0.2 s).
        starts = [start for start, _, _ in drafts]
        assert starts[0] == pytest.approx(0.2)
        assert starts == sorted(starts)

        # Mốc của đoạn sau = tổng độ dài các đoạn trước + 0.2 s.
        consumed = 0

        for (start, end, _), (samples, _) in zip(drafts, transcriber.calls):
            assert start == pytest.approx(consumed / SR + 0.2)
            assert end == pytest.approx(consumed / SR + 1.0)
            consumed += samples

        # Không mất âm thanh nào: toàn bộ 20 s đã được phiên âm.
        assert consumed == len(audio)

    def test_phan_cuoi_duoc_xu_ly_khi_ket_thuc_ghi_am(self, workers,
                                                        fake_engine):
        rng = np.random.default_rng(9)
        audio = tone(7.0, rng)   # 1 đoạn đầy đủ + phần dư

        _, drafts, _, _ = run_worker(workers, audio)

        calls = fake_engine.instances[0].calls

        assert len(drafts) == 2
        assert sum(samples for samples, _ in calls) == len(audio)

    def test_bo_qua_phan_cuoi_qua_ngan(self, workers, fake_engine):
        rng = np.random.default_rng(10)

        _, drafts, _, _ = run_worker(workers, tone(0.3, rng))

        assert drafts == []
        assert fake_engine.instances[0].calls == []

    def test_khong_lay_nham_am_thanh_cua_lan_ghi_moi(self, workers,
                                                       fake_engine):
        """Recorder tạo hàng đợi mới mỗi lần ghi. Worker cũ chưa kịp kết thúc
        không được hút âm thanh của lần ghi mới."""
        rng = np.random.default_rng(11)
        recorder = SimpleNamespace(audio_queue=queue.Queue())
        recorder.audio_queue.put(tone(2.0, rng))

        worker = workers.LiveTranscriptionWorker(
            recorder=recorder, language="vi", sample_rate=SR
        )

        new_queue = queue.Queue()      # người dùng bấm ghi lần mới
        new_queue.put(tone(1.0, rng))
        recorder.audio_queue = new_queue

        worker.finish_after_recording()
        worker.run()

        assert new_queue.qsize() == 1                           # còn nguyên
        assert fake_engine.instances[0].calls[0][0] == 2 * SR   # chỉ lần cũ

    def test_tu_nhan_dien_ngon_ngu_khoa_sau_lan_chac_chan_dau_tien(
            self, workers, fake_engine):
        rng = np.random.default_rng(12)

        run_worker(workers, tone(20.0, rng), language=None)

        languages = [lang for _, lang in fake_engine.instances[0].calls]

        assert languages[0] is None
        assert set(languages[1:]) == {"vi"}

    def test_ngon_ngu_co_dinh_khong_bi_doi(self, workers, fake_engine):
        rng = np.random.default_rng(13)

        run_worker(workers, tone(20.0, rng), language="vi")

        languages = [lang for _, lang in fake_engine.instances[0].calls]

        assert set(languages) == {"vi"}

    def test_loi_tai_mo_hinh_duoc_bao_qua_tin_hieu(self, workers,
                                                    fake_engine):
        fake_engine.fail_on_load = True
        rng = np.random.default_rng(14)

        _, drafts, errors, _ = run_worker(workers, tone(2.0, rng))

        assert drafts == []
        assert errors == ["không tải được mô hình"]

    def test_chi_con_mot_khai_bao_live_worker(self, workers):
        source = Path(workers.__file__).read_text(encoding="utf-8")

        assert source.count("class LiveTranscriptionWorker") == 1
