"""
Kiểm tra phần "Người tham gia" của GhiHọp AI: danh sách người tham gia lưu
cùng cuộc họp, gán người nói cho từng dòng phiên âm, đổi tên/xóa người, mục
"Thành phần tham dự" trong file Word và tên người nói trong file .srt.

Chạy từ thư mục gốc dự án:

    python -m pytest tests/test_nguoi_tham_gia.py -v

Không cần PySide6, GPU, micro hay khóa API: phần kiểm tra SummaryWorker dùng
PySide6 thật nếu đã cài (chưa cài thì dùng QThread/Signal giả), phần kiểm tra
bộ phân tích AI dùng google.genai GIẢ nên không gọi mạng và không đọc .env.

Lưu ý: phần giao diện (cửa sổ, hộp thoại) KHÔNG được kiểm tra ở đây; xem
danh sách thử tay trong hướng dẫn kèm theo gói cập nhật.
"""

import importlib
import importlib.util
import json
import re
import sys
import types
from pathlib import Path

import pytest
from docx import Document

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core import participants as P  # noqa: E402
from app.core.exporter import Exporter  # noqa: E402
from app.core.models import Meeting, Participant, Segment  # noqa: E402
from app.core.transcript_utils import (  # noqa: E402
    TranscriptEntry,
    analysis_transcript,
    normalize_label,
    parse_edited_entries,
    parse_edited_text,
    relabel_entries,
    remap_labels,
    transcript_entries,
    transcript_rows,
)


def make_meeting(*texts, edited=None, participants=()):
    """Cuộc họp có các đoạn cách nhau 5 giây."""
    meeting = Meeting(title="Họp thử", audio_path="x.wav")

    for index, text in enumerate(texts):
        meeting.add_segment(Segment(index * 5.0, index * 5.0 + 4.0, text))

    meeting.edited_transcript = edited
    meeting.participants = list(participants)

    return meeting


EDITED = (
    "00:00 Người nói\n"
    "Xin chào mọi người.\n"
    "\n"
    "00:05 Người nói\n"
    "Hôm nay bàn về\n"
    "ngân sách.\n"
    "\n"
    "00:10 Người nói\n"
    "Tôi đồng ý.\n"
)


# ===========================================================================
# Participant và Meeting
# ===========================================================================

class TestParticipant:

    def test_gop_khoang_trang_thua(self):
        person = Participant("  Nguyễn   Văn \n A ", "  Chủ   trì ")

        assert person.name == "Nguyễn Văn A"
        assert person.role == "Chủ trì"

    def test_vai_tro_mac_dinh_rong(self):
        assert Participant("Lan").role == ""
        assert Participant("Lan", None).role == ""

    @pytest.mark.parametrize("name", ["", "   ", "\n\t"])
    def test_ten_rong_bi_tu_choi(self, name):
        with pytest.raises(ValueError):
            Participant(name)

    def test_ten_khong_phai_chuoi_bi_tu_choi(self):
        with pytest.raises(TypeError):
            Participant(123)

    def test_to_dict_va_from_dict(self):
        person = Participant("Lan", "Thư ký")

        assert person.to_dict() == {"name": "Lan", "role": "Thư ký"}
        assert Participant.from_dict(person.to_dict()) == person

    def test_from_dict_chap_nhan_chuoi_tron(self):
        assert Participant.from_dict("Minh") == Participant("Minh")


class TestMeetingSerialization:

    def roundtrip(self, meeting):
        """Giống Storage: ghi ra JSON rồi đọc lại."""
        text = json.dumps(meeting.to_dict(), ensure_ascii=False)
        return Meeting.from_dict(json.loads(text))

    def test_luu_va_doc_lai_nguoi_tham_gia(self):
        meeting = make_meeting(
            "A", participants=[Participant("Nguyễn Văn A", "Chủ trì"),
                               Participant("Trần Thị B")]
        )

        loaded = self.roundtrip(meeting)

        assert loaded.participants == meeting.participants

    def test_cuoc_hop_cu_chua_co_truong_nay(self):
        data = make_meeting("A").to_dict()
        del data["participants"]

        assert Meeting.from_dict(data).participants == []

    @pytest.mark.parametrize("raw", [None, "Lan", 5, {"name": "Lan"}])
    def test_truong_participants_sai_kieu_duoc_bo_qua(self, raw):
        data = make_meeting("A").to_dict()
        data["participants"] = raw

        assert Meeting.from_dict(data).participants == []

    def test_muc_hong_khong_lam_hong_ca_lich_su(self):
        data = make_meeting("A").to_dict()
        data["participants"] = [
            {"name": "Lan"}, {"role": "x"}, 5, None, "Minh",
            {"name": "   "}, {"name": "Hùng", "role": None},
        ]

        loaded = Meeting.from_dict(data)

        assert [p.name for p in loaded.participants] == ["Lan", "Minh", "Hùng"]

    def test_moi_cuoc_hop_co_danh_sach_rieng(self):
        first, second = Meeting(title="1"), Meeting(title="2")
        first.participants.append(Participant("Lan"))

        assert second.participants == []

    def test_doi_ten_cuoc_hop_khong_lam_mat_nguoi_tham_gia(self):
        # Luồng của trang Lịch sử: đọc -> đổi tiêu đề -> lưu lại.
        meeting = make_meeting("A", participants=[Participant("Lan", "Thư ký")])

        loaded = self.roundtrip(meeting)
        loaded.title = "Tên mới"
        loaded = self.roundtrip(loaded)

        assert loaded.participants == [Participant("Lan", "Thư ký")]


# ===========================================================================
# Tên, kiểm tra hợp lệ, màu
# ===========================================================================

class TestNames:

    def test_normalize_name(self):
        assert P.normalize_name("  Văn   A \n") == "Văn A"
        assert P.normalize_name(None) == ""

    @pytest.mark.parametrize("name", [
        "Người nói", "người nói", "NGƯỜI NÓI", "  Người   nói ",
    ])
    def test_nhan_cho_dong_chua_gan_la_ten_bi_cam(self, name):
        assert P.is_reserved_name(name)

    @pytest.mark.parametrize("name", ["Người nói 1", "Người", "Lan"])
    def test_ten_khac_khong_bi_cam(self, name):
        assert not P.is_reserved_name(name)

    def test_tu_cac_dong_nhap_bo_trong_va_ten_bi_cam(self):
        entries = [
            (None, "Lan", "Thư ký"), (None, "  ", ""),
            (None, "Người nói", ""), (None, "Minh", ""),
        ]

        people = P.participants_from_entries(entries)

        assert people == [Participant("Lan", "Thư ký"), Participant("Minh")]

    def test_ten_trung_duoc_them_hau_to_khong_phan_biet_hoa_thuong(self):
        people = P.participants_from_names(["Lan", "lan", "LAN", "Minh"])

        assert [p.name for p in people] == ["Lan", "lan (2)", "LAN (3)", "Minh"]

    def test_hau_to_khong_trung_voi_ten_co_san(self):
        people = P.participants_from_names(["Lan", "Lan (2)", "Lan"])

        assert [p.name for p in people] == ["Lan", "Lan (2)", "Lan (3)"]

    def test_validate_hop_le(self):
        assert P.validate_entries([(None, "Lan", ""), (None, "Minh", "")]) is None

    def test_validate_bo_qua_dong_trong(self):
        assert P.validate_entries([(None, "", ""), (None, "  ", "")]) is None

    def test_validate_ten_trung(self):
        error = P.validate_entries([(None, "Lan", ""), ("x", "  lan ", "")])

        assert error and "trùng" in error

    def test_validate_ten_bi_cam(self):
        error = P.validate_entries([(None, "Người nói", "")])

        assert error and "Người nói" in error


class TestColors:

    def test_bang_mau_khong_chua_mau_cua_dong_chua_gan(self):
        assert P.UNASSIGNED_COLOR not in P.SPEAKER_COLORS

    def test_cac_mau_khac_nhau_va_hop_le(self):
        assert len(set(P.SPEAKER_COLORS)) == len(P.SPEAKER_COLORS)
        assert all(re.fullmatch(r"#[0-9A-F]{6}", c) for c in P.SPEAKER_COLORS)

    def test_man_mau_theo_thu_tu_va_lap_lai(self):
        people = [Participant(f"Người {i}") for i in range(10)]

        colors = P.speaker_color_map(people)

        assert colors["Người 0"] == P.SPEAKER_COLORS[0]
        assert colors["Người 1"] == P.SPEAKER_COLORS[1]
        assert colors["Người 8"] == P.SPEAKER_COLORS[0]

    def test_danh_sach_rong(self):
        assert P.speaker_color_map([]) == {}
        assert P.speaker_color_map(None) == {}


class TestSummaryLine:

    def test_chua_co_ai(self):
        assert P.participants_summary([]) == "Chưa có danh sách người tham gia."

    def test_co_vai_tro(self):
        text = P.participants_summary(
            [Participant("Lan", "Thư ký"), Participant("Minh")]
        )

        assert text == "Người tham gia (2): Lan (Thư ký) · Minh"

    def test_danh_sach_dai_duoc_rut_gon(self):
        people = [Participant(f"P{i}") for i in range(9)]

        text = P.participants_summary(people, max_names=6)

        assert text.startswith("Người tham gia (9): P0 · P1")
        assert text.endswith("và 3 người khác")
        assert "P6" not in text

    def test_dung_gioi_han_thi_khong_co_phan_du(self):
        sau = [Participant(f"P{i}") for i in range(6)]
        bay = [Participant(f"P{i}") for i in range(7)]

        assert "và" not in P.participants_summary(sau, max_names=6)
        assert P.participants_summary(bay, max_names=6).endswith(
            "P5 · và 1 người khác"
        )


# ===========================================================================
# Đọc các dòng phiên âm (có người nói)
# ===========================================================================

def old_parse_edited_text(text):
    """Bản gốc của parse_edited_text trước khi có người nói (để so sánh)."""
    header = re.compile(r"^(\d{2}:\d{2}(?::\d{2})?)\s+(.+)$")
    rows, timestamp, body = [], "", []

    def flush():
        if body:
            rows.append((timestamp, " ".join(body)))
            body.clear()

    for line in (text or "").splitlines():
        line = line.strip()

        if not line:
            continue

        match = header.match(line)

        if match:
            flush()
            timestamp = match.group(1)
        else:
            body.append(line)

    flush()

    return rows


SAMPLES = [
    EDITED,
    "",
    None,
    "00:00 Người nói\nXin chào\nmọi người\n\n00:12 Người nói\nBắt đầu họp",
    "01:02:03 Lan\nGiờ thứ hai",
    "Dòng nằm trước mọi tiêu đề\n00:05 Người nói\nSau tiêu đề",
    "00:00 Người nói\n00:05 Minh\nTiêu đề đầu không có nội dung",
    "00:00 Lan\nA & B <c>\n00:07 Minh\nKết thúc",
    "00:00 Người nói\r\nXin chào\r\n00:04 Lan\r\nTạm biệt\r\n",
    "   00:00   Lan  \n   nội dung có khoảng trắng   \n",
]


class TestTranscriptEntries:

    @pytest.mark.parametrize("text", SAMPLES)
    def test_parse_edited_text_giu_nguyen_ket_qua_cu(self, text):
        assert parse_edited_text(text) == old_parse_edited_text(text)

    def test_doc_nguoi_noi_tu_tieu_de(self):
        text = "00:00 Lan\nXin chào\n00:05 Người nói\nBạn khỏe không\n00:09 Minh\nỔn"

        assert parse_edited_entries(text) == [
            TranscriptEntry("00:00", "Lan", "Xin chào"),
            TranscriptEntry("00:05", "", "Bạn khỏe không"),
            TranscriptEntry("00:09", "Minh", "Ổn"),
        ]

    def test_nhan_nguoi_noi_khong_phan_biet_hoa_thuong_la_chua_gan(self):
        assert parse_edited_entries("00:00 người nói\nA")[0].speaker == ""
        assert normalize_label("  NGƯỜI   NÓI ") == ""
        assert normalize_label("Người nói 1") == "Người nói 1"

    def test_ten_nhieu_khoang_trang_duoc_gop(self):
        assert parse_edited_entries("00:00 Văn    A\nX")[0].speaker == "Văn A"

    def test_noi_dung_truoc_moi_tieu_de_chua_gan(self):
        entries = parse_edited_entries("Mở đầu\n00:05 Lan\nTiếp")

        assert entries[0] == TranscriptEntry("", "", "Mở đầu")
        assert entries[1] == TranscriptEntry("00:05", "Lan", "Tiếp")

    def test_tu_segments(self):
        meeting = make_meeting("Xin chào.", "  ", "Tạm biệt.")
        meeting.segments[0].speaker = "Lan"
        meeting.segments[2].speaker = "Người nói"

        assert transcript_entries(meeting) == [
            TranscriptEntry("00:00", "Lan", "Xin chào."),
            TranscriptEntry("00:10", "", "Tạm biệt."),
        ]

    def test_ban_chinh_sua_duoc_uu_tien(self):
        meeting = make_meeting("cũ", edited="00:00 Minh\nmới")
        meeting.segments[0].speaker = "Lan"

        assert transcript_entries(meeting) == [
            TranscriptEntry("00:00", "Minh", "mới")
        ]

    def test_transcript_rows_van_la_cap_gio_va_noi_dung(self):
        meeting = make_meeting("Xin chào.", "Tạm biệt.")
        meeting.segments[0].speaker = "Lan"

        assert transcript_rows(meeting) == [
            ("00:00", "Xin chào."), ("00:05", "Tạm biệt."),
        ]


# ===========================================================================
# Ghi người nói vào bản toàn văn
# ===========================================================================

class TestRelabel:

    def test_chi_dong_tieu_de_bi_viet_lai(self):
        result = relabel_entries(EDITED, ["Lan", "", "Minh"])

        assert result == (
            "00:00 Lan\n"
            "Xin chào mọi người.\n"
            "\n"
            "00:05 Người nói\n"
            "Hôm nay bàn về\n"
            "ngân sách.\n"
            "\n"
            "00:10 Minh\n"
            "Tôi đồng ý.\n"
        )

    def test_khong_doi_gi_thi_noi_dung_giu_nguyen(self):
        assert relabel_entries(EDITED, ["", "", ""]) == EDITED

    def test_dong_cuoi_khong_co_xuong_dong(self):
        text = "00:00 Người nói\nA\n00:05 Người nói"

        assert relabel_entries("00:00 Người nói\nA", ["Lan"]) == "00:00 Lan\nA"
        # tiêu đề cuối cùng không có nội dung -> không phải một dòng phiên âm
        assert relabel_entries(text, ["Lan"]) == "00:00 Lan\nA\n00:05 Người nói"

    def test_giu_nguyen_ky_tu_xuong_dong_kieu_windows(self):
        text = "00:00 Người nói\r\nA\r\n"

        assert relabel_entries(text, ["Lan"]) == "00:00 Lan\r\nA\r\n"

    def test_tieu_de_co_khoang_trang_thua(self):
        assert relabel_entries("  00:00   Người nói  \nA", ["Lan"]) == "00:00 Lan\nA"

    def test_tieu_de_khong_co_noi_dung_khong_tinh_la_mot_dong(self):
        text = "00:00 Người nói\n00:05 Người nói\nB\n"

        # Chỉ có MỘT dòng phiên âm (B), nên chỉ cần một người nói.
        assert relabel_entries(text, ["Lan"]) == "00:00 Người nói\n00:05 Lan\nB\n"

    def test_dong_truoc_moi_tieu_de_chi_them_tieu_de_khi_duoc_gan(self):
        text = "Mở đầu\n00:05 Người nói\nTiếp\n"

        assert relabel_entries(text, ["", "Minh"]) == (
            "Mở đầu\n00:05 Minh\nTiếp\n"
        )
        assert relabel_entries(text, ["Lan", ""]) == (
            "00:00 Lan\nMở đầu\n00:05 Người nói\nTiếp\n"
        )

    def test_so_luong_khong_khop_bi_tu_choi(self):
        with pytest.raises(ValueError):
            relabel_entries(EDITED, ["Lan"])

    def test_doc_lai_ra_dung_nguoi_noi_da_gan(self):
        speakers = ["Lan", "", "Minh"]

        result = relabel_entries(EDITED, speakers)

        assert [e.speaker for e in parse_edited_entries(result)] == speakers
        assert [e.text for e in parse_edited_entries(result)] == [
            e.text for e in parse_edited_entries(EDITED)
        ]


class TestRemapLabels:

    def test_doi_ten(self):
        text = "00:00 Lan\nA\n00:05 Minh\nB\n"

        assert remap_labels(text, {"Lan": "Lan Anh"}) == (
            "00:00 Lan Anh\nA\n00:05 Minh\nB\n"
        )

    def test_bo_gan_ve_nguoi_noi(self):
        assert remap_labels("00:00 Lan\nA\n", {"Lan": ""}) == (
            "00:00 Người nói\nA\n"
        )

    def test_doi_cho_hai_ten_cho_nhau(self):
        text = "00:00 Lan\nA\n00:05 Minh\nB\n"

        assert remap_labels(text, {"Lan": "Minh", "Minh": "Lan"}) == (
            "00:00 Minh\nA\n00:05 Lan\nB\n"
        )

    def test_khong_co_gi_thay_doi_tra_ve_chinh_van_ban(self):
        text = "00:00 Lan\nA\n"

        assert remap_labels(text, {"Hùng": "X"}) is text
        assert remap_labels(text, {}) is text

    def test_tieu_de_khong_co_noi_dung_cung_duoc_doi(self):
        assert remap_labels("00:00 Lan\n00:05 Minh\nB\n", {"Lan": "X"}) == (
            "00:00 X\n00:05 Minh\nB\n"
        )

    def test_noi_dung_trung_ten_khong_bi_doi(self):
        text = "00:00 Lan\nLan nói rằng Lan sẽ làm.\n"

        assert remap_labels(text, {"Lan": "Hoa"}) == (
            "00:00 Hoa\nLan nói rằng Lan sẽ làm.\n"
        )


# ===========================================================================
# Gán người nói / sửa danh sách người tham gia
# ===========================================================================

class TestAssignSpeakers:

    def test_chua_chinh_sua_ghi_vao_segments(self):
        meeting = make_meeting("A", "B", "C")

        P.assign_speakers(meeting, ["Lan", "", "Minh"])

        assert [s.speaker for s in meeting.segments] == ["Lan", None, "Minh"]
        assert meeting.edited_transcript is None
        assert [e.speaker for e in transcript_entries(meeting)] == [
            "Lan", "", "Minh"
        ]

    def test_bo_qua_doan_rong_giong_cach_hien_thi(self):
        meeting = make_meeting("A", "   ", "C")

        P.assign_speakers(meeting, ["Lan", "Minh"])

        assert [s.speaker for s in meeting.segments] == ["Lan", None, "Minh"]

    def test_da_chinh_sua_ghi_vao_tieu_de_va_dong_bo_segments(self):
        meeting = make_meeting("A", "B", "C", edited=EDITED)

        P.assign_speakers(meeting, ["Lan", "Minh", "Lan"])

        assert [e.speaker for e in parse_edited_entries(meeting.edited_transcript)] == [
            "Lan", "Minh", "Lan"
        ]
        assert [s.speaker for s in meeting.segments] == ["Lan", "Minh", "Lan"]

    def test_chinh_sua_doi_so_dong_thi_khong_dong_bo_segments(self):
        meeting = make_meeting("A", "B", edited=EDITED)   # 2 đoạn, 3 dòng chữ

        P.assign_speakers(meeting, ["Lan", "Minh", "Lan"])

        assert [e.speaker for e in parse_edited_entries(meeting.edited_transcript)] == [
            "Lan", "Minh", "Lan"
        ]
        assert [s.speaker for s in meeting.segments] == [None, None]

    def test_sai_so_luong_bi_tu_choi_va_khong_sua_gi(self):
        meeting = make_meeting("A", "B")

        with pytest.raises(ValueError):
            P.assign_speakers(meeting, ["Lan"])

        assert [s.speaker for s in meeting.segments] == [None, None]

    def test_gan_lai_ten_nguoi_noi_mac_dinh_la_bo_gan(self):
        meeting = make_meeting("A")
        meeting.segments[0].speaker = "Lan"

        P.assign_speakers(meeting, ["Người nói"])

        assert meeting.segments[0].speaker is None


def people(*names):
    return [Participant(name) for name in names]


class TestApplyParticipantEdit:

    def assigned_meeting(self):
        meeting = make_meeting("A", "B", "C", participants=people("Lan", "Minh"))
        P.assign_speakers(meeting, ["Lan", "Minh", "Lan"])
        return meeting

    def speakers(self, meeting):
        return [e.speaker for e in transcript_entries(meeting)]

    def test_them_nguoi_moi(self):
        meeting = make_meeting("A", participants=people("Lan"))

        P.apply_participant_edit(
            meeting, [("Lan", "Lan", "Thư ký"), (None, "Hoa", "Chủ trì")]
        )

        assert meeting.participants == [
            Participant("Lan", "Thư ký"), Participant("Hoa", "Chủ trì")
        ]

    def test_doi_ten_cap_nhat_cac_dong_da_gan(self):
        meeting = self.assigned_meeting()

        P.apply_participant_edit(
            meeting, [("Lan", "Lan Anh", ""), ("Minh", "Minh", "")]
        )

        assert self.speakers(meeting) == ["Lan Anh", "Minh", "Lan Anh"]
        assert [p.name for p in meeting.participants] == ["Lan Anh", "Minh"]

    def test_xoa_nguoi_thi_dong_cua_ho_ve_nguoi_noi(self):
        meeting = self.assigned_meeting()

        P.apply_participant_edit(meeting, [("Minh", "Minh", "")])

        assert self.speakers(meeting) == ["", "Minh", ""]
        assert [p.name for p in meeting.participants] == ["Minh"]
        # Dòng bỏ gán trở về "chưa có người nói" (None) như lúc mới phiên âm.
        assert [s.speaker for s in meeting.segments] == [None, "Minh", None]

    def test_xoa_roi_them_lai_dung_ten_cu_thi_giu_viec_da_gan(self):
        meeting = self.assigned_meeting()

        P.apply_participant_edit(
            meeting, [("Minh", "Minh", ""), (None, "Lan", "Mới thêm")]
        )

        assert self.speakers(meeting) == ["Lan", "Minh", "Lan"]

    def test_doi_cho_hai_ten(self):
        meeting = self.assigned_meeting()

        P.apply_participant_edit(
            meeting, [("Lan", "Minh", ""), ("Minh", "Lan", "")]
        )

        assert self.speakers(meeting) == ["Minh", "Lan", "Minh"]

    def test_doi_ten_khi_da_co_ban_chinh_sua(self):
        meeting = make_meeting("A", "B", "C", edited=EDITED,
                               participants=people("Lan", "Minh"))
        P.assign_speakers(meeting, ["Lan", "Minh", "Lan"])

        P.apply_participant_edit(
            meeting, [("Lan", "Hoa", ""), ("Minh", "Minh", "")]
        )

        assert self.speakers(meeting) == ["Hoa", "Minh", "Hoa"]
        assert [s.speaker for s in meeting.segments] == ["Hoa", "Minh", "Hoa"]
        assert "Xin chào mọi người." in meeting.edited_transcript

    def test_chi_doi_vai_tro_khong_dong_den_nguoi_noi(self):
        meeting = self.assigned_meeting()
        before = self.speakers(meeting)

        P.apply_participant_edit(
            meeting, [("Lan", "Lan", "Chủ trì"), ("Minh", "Minh", "")]
        )

        assert self.speakers(meeting) == before
        assert meeting.participants[0].role == "Chủ trì"

    def test_xoa_het_moi_nguoi(self):
        meeting = self.assigned_meeting()

        P.apply_participant_edit(meeting, [])

        assert meeting.participants == []
        assert self.speakers(meeting) == ["", "", ""]
        assert [s.speaker for s in meeting.segments] == [None, None, None]

    def test_danh_sach_khong_hop_le_bi_tu_choi_va_khong_sua_gi(self):
        meeting = self.assigned_meeting()
        state = P.snapshot_state(meeting)

        with pytest.raises(ValueError):
            P.apply_participant_edit(
                meeting, [("Lan", "Lan", ""), (None, "lan", "")]
            )

        assert P.snapshot_state(meeting) == state

    def test_nhan_cua_nguoi_khong_co_trong_danh_sach_duoc_giu(self):
        # Người dùng tự gõ tên vào bản toàn văn, không phải người tham gia.
        meeting = make_meeting("A", edited="00:00 Khách mời\nA\n",
                               participants=people("Lan"))

        P.apply_participant_edit(meeting, [("Lan", "Hoa", "")])

        assert self.speakers(meeting) == ["Khách mời"]


class TestSnapshot:

    def test_khoi_phuc_lai_dung_trang_thai_truoc(self):
        meeting = make_meeting("A", "B", edited=EDITED,
                               participants=people("Lan"))
        meeting.segments[0].speaker = "Lan"
        state = P.snapshot_state(meeting)

        P.apply_participant_edit(meeting, [("Lan", "Hoa", ""), (None, "X", "")])
        P.assign_speakers(meeting, ["X", "X", "X"])
        P.restore_state(meeting, state)

        assert meeting.participants == [Participant("Lan")]
        assert meeting.edited_transcript == EDITED
        assert [s.speaker for s in meeting.segments] == ["Lan", None]

    def test_anh_chup_khong_bi_anh_huong_boi_thay_doi_sau_do(self):
        meeting = make_meeting("A", participants=people("Lan"))
        state = P.snapshot_state(meeting)

        meeting.participants[0].name = "Đã đổi"

        assert state[0][0].name == "Lan"


# ===========================================================================
# Nội dung gửi cho AI
# ===========================================================================

class TestAnalysisPrompt:

    LEGACY = "Hãy phân tích nội dung cuộc họp sau:\n\n"

    @pytest.mark.parametrize("participants", [None, [], ()])
    def test_khong_co_nguoi_tham_gia_giong_het_ban_cu(self, participants):
        assert P.build_analysis_prompt("abc", participants) == self.LEGACY + "abc"

    def test_co_danh_sach_nguoi_tham_gia(self):
        prompt = P.build_analysis_prompt(
            "abc", [Participant("Lan", "Thư ký"), Participant("Minh")]
        )

        assert "- Lan (Thư ký)\n- Minh" in prompt
        assert prompt.endswith(self.LEGACY + "abc")
        assert prompt.index("Lan") < prompt.index("abc")

    def test_chap_nhan_danh_sach_chuoi(self):
        prompt = P.build_analysis_prompt("abc", ["  Lan ", "Minh"])

        assert "- Lan\n- Minh" in prompt


class TestAnalysisTranscript:
    """Văn bản mà nút "Phân tích AI" gửi đi."""

    def test_chua_gan_ai_giu_nguyen_van_ban_cu(self):
        meeting = make_meeting("Xin chào.", "Bắt đầu họp.")

        assert analysis_transcript(meeting) == "Xin chào. Bắt đầu họp."
        assert analysis_transcript(meeting) == meeting.transcript

    def test_da_gan_nguoi_noi_thi_gui_kem_ten(self):
        meeting = make_meeting("Xin chào.", "Tôi gửi báo cáo.", "Đồng ý.",
                               participants=people("Lan", "Minh"))
        P.assign_speakers(meeting, ["Lan", "", "Minh"])

        assert analysis_transcript(meeting) == (
            "00:00 Lan\nXin chào.\n\n"
            "00:05 Người nói\nTôi gửi báo cáo.\n\n"
            "00:10 Minh\nĐồng ý."
        )

    def test_bo_qua_doan_trong(self):
        meeting = make_meeting("A", "   ", "B", participants=people("Lan"))
        P.assign_speakers(meeting, ["Lan", ""])

        assert analysis_transcript(meeting) == (
            "00:00 Lan\nA\n\n00:10 Người nói\nB"
        )

    def test_da_chinh_sua_thi_dung_ban_chinh_sua(self):
        meeting = make_meeting("A", "B", edited=EDITED,
                               participants=people("Lan"))

        assert analysis_transcript(meeting) == EDITED

    def test_ban_chinh_sua_da_gan_nguoi_noi_mang_ten_vao_tieu_de(self):
        meeting = make_meeting("A", "B", "C", edited=EDITED,
                               participants=people("Lan", "Minh"))
        P.assign_speakers(meeting, ["Lan", "Minh", "Lan"])

        text = analysis_transcript(meeting)

        assert text == meeting.edited_transcript
        assert "Lan" in text and "Minh" in text


# ===========================================================================
# Xuất Word và SRT
# ===========================================================================

def read_docx(path):
    document = Document(str(path))

    paragraphs = [p.text for p in document.paragraphs]
    tables = [
        [[cell.text for cell in row.cells] for row in table.rows]
        for table in document.tables
    ]

    return paragraphs, tables


class TestExportWord:

    def test_co_muc_thanh_phan_tham_du_truoc_noi_dung_phien_am(self, tmp_path):
        meeting = make_meeting(
            "Xin chào.",
            participants=[Participant("Nguyễn Văn A", "Chủ trì"),
                          Participant("Trần Thị B")],
        )

        path = tmp_path / "bien_ban.docx"
        Exporter.export_docx(meeting, path)
        paragraphs, tables = read_docx(path)

        assert "THÀNH PHẦN THAM DỰ" in paragraphs
        assert "NỘI DUNG PHIÊN ÂM" in paragraphs
        assert (paragraphs.index("THÀNH PHẦN THAM DỰ")
                < paragraphs.index("NỘI DUNG PHIÊN ÂM"))

        assert tables[0] == [
            ["STT", "Họ và tên", "Vai trò"],
            ["1", "Nguyễn Văn A", "Chủ trì"],
            ["2", "Trần Thị B", ""],
        ]
        assert tables[1][0] == ["Thời gian", "Người nói", "Nội dung"]

    def test_khong_ai_co_vai_tro_thi_bo_cot_vai_tro(self, tmp_path):
        meeting = make_meeting("A", participants=people("Lan", "Minh"))

        path = tmp_path / "a.docx"
        Exporter.export_docx(meeting, path)
        _, tables = read_docx(path)

        assert tables[0] == [
            ["STT", "Họ và tên"], ["1", "Lan"], ["2", "Minh"],
        ]

    def test_khong_co_nguoi_tham_gia_thi_khong_co_muc_nay(self, tmp_path):
        meeting = make_meeting("Xin chào.")

        path = tmp_path / "b.docx"
        Exporter.export_docx(meeting, path)
        paragraphs, tables = read_docx(path)

        assert "THÀNH PHẦN THAM DỰ" not in paragraphs
        assert len(tables) == 1
        assert tables[0][0] == ["Thời gian", "Người nói", "Nội dung"]

    def test_cot_nguoi_noi_hien_ten_da_gan(self, tmp_path):
        meeting = make_meeting("Xin chào.", "Tạm biệt.",
                               participants=people("Lan"))
        P.assign_speakers(meeting, ["Lan", ""])

        path = tmp_path / "c.docx"
        Exporter.export_docx(meeting, path)
        _, tables = read_docx(path)

        speakers = [row[1] for row in tables[-1][1:]]
        assert speakers == ["Lan", "Chưa xác định"]

    def test_ban_chinh_sua_mang_ten_nguoi_noi_trong_van_ban(self, tmp_path):
        meeting = make_meeting("A", "B", "C", edited=EDITED,
                               participants=people("Lan", "Minh"))
        P.assign_speakers(meeting, ["Lan", "Minh", "Lan"])

        path = tmp_path / "d.docx"
        Exporter.export_docx(meeting, path)
        _, tables = read_docx(path)

        body = tables[-1][1][0]
        assert "00:00 Lan" in body and "00:05 Minh" in body

    def test_vao_tong_so_nguoi_tham_gia_lon_van_xuat_duoc(self, tmp_path):
        meeting = make_meeting(
            "A", participants=people(*[f"Người {i}" for i in range(20)])
        )

        path = tmp_path / "e.docx"
        Exporter.export_docx(meeting, path)
        _, tables = read_docx(path)

        assert len(tables[0]) == 21     # 1 hàng tiêu đề + 20 người


class TestExportSrt:

    def test_co_ten_nguoi_noi_khi_da_gan(self, tmp_path):
        meeting = make_meeting("Xin chào.", "Tạm biệt.",
                               participants=people("Lan"))
        P.assign_speakers(meeting, ["Lan", ""])

        path = tmp_path / "a.srt"
        Exporter.export_srt(meeting, path)
        content = path.read_text(encoding="utf-8-sig")

        assert "Lan: Xin chào." in content
        assert "\nTạm biệt.\n" in content
        assert ": Tạm biệt." not in content


# ===========================================================================
# SummaryWorker chuyển danh sách người tham gia cho bộ phân tích AI
# ===========================================================================

def install_fake_qt(monkeypatch):
    """QThread và Signal giả, chỉ dùng khi máy chưa cài PySide6."""

    class BoundSignal:
        def __init__(self):
            self.slots = []

        def connect(self, slot):
            self.slots.append(slot)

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


class TestSummaryWorker:

    def make_summarizer(self, calls):
        class FakeSummarizer:
            def analyze(self, transcript, participants=None):
                calls.append((transcript, participants))
                return {"summary": "ok", "key_points": [], "action_items": []}

        return FakeSummarizer

    def test_chuyen_nguoi_tham_gia_cho_bo_phan_tich(self, workers, monkeypatch):
        calls = []
        monkeypatch.setattr(workers, "MeetingSummarizer",
                            self.make_summarizer(calls))
        results = []

        worker = workers.SummaryWorker(
            "nội dung", participants=[Participant("Lan", "Thư ký")]
        )
        worker.analysis_completed.connect(results.append)
        worker.run()

        assert calls == [("nội dung", [Participant("Lan", "Thư ký")])]
        assert results and results[0]["summary"] == "ok"

    def test_cach_goi_cu_van_chay(self, workers, monkeypatch):
        calls = []
        monkeypatch.setattr(workers, "MeetingSummarizer",
                            self.make_summarizer(calls))

        worker = workers.SummaryWorker("nội dung", parent=None)
        worker.run()

        assert calls == [("nội dung", [])]


# ===========================================================================
# MeetingSummarizer.analyze gửi danh sách người tham gia cho Gemini
# ===========================================================================

@pytest.fixture
def summarizer_module(monkeypatch):
    """
    Nạp app.core.summarizer với google.genai GIẢ: không gọi mạng, không cần
    khóa API thật (cũng không đọc file .env của bạn) và ghi lại nội dung đã
    gửi đi để so sánh.
    """
    sent = []

    class FakeModels:
        def generate_content(self, model, contents, config):
            sent.append({"model": model, "contents": contents})
            return types.SimpleNamespace(text=json.dumps(
                {"summary": "ok", "key_points": [], "action_items": []}
            ))

    class FakeClient:
        def __init__(self, api_key=None):
            self.models = FakeModels()

    class FakeConfig:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    genai = types.ModuleType("google.genai")
    genai.Client = FakeClient
    genai_types = types.ModuleType("google.genai.types")
    genai_types.GenerateContentConfig = FakeConfig
    genai.types = genai_types

    google = sys.modules.get("google")

    if google is None:
        google = types.ModuleType("google")
        google.__path__ = []
        monkeypatch.setitem(sys.modules, "google", google)

    monkeypatch.setattr(google, "genai", genai, raising=False)
    monkeypatch.setitem(sys.modules, "google.genai", genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", genai_types)

    fake_dotenv = types.ModuleType("dotenv")
    fake_dotenv.load_dotenv = lambda *args, **kwargs: False
    monkeypatch.setitem(sys.modules, "dotenv", fake_dotenv)

    if importlib.util.find_spec("pydantic") is None:
        fake_pydantic = types.ModuleType("pydantic")
        fake_pydantic.BaseModel = type("BaseModel", (), {})
        fake_pydantic.Field = lambda *args, **kwargs: None
        monkeypatch.setitem(sys.modules, "pydantic", fake_pydantic)

    monkeypatch.setenv("GEMINI_API_KEY", "khoa-thu-nghiem")
    monkeypatch.setenv("GEMINI_MODEL", "mo-hinh-gia")

    monkeypatch.delitem(sys.modules, "app.core.summarizer", raising=False)
    module = importlib.import_module("app.core.summarizer")

    yield module, sent

    sys.modules.pop("app.core.summarizer", None)


class TestSummarizerPrompt:

    TRANSCRIPT = "00:00 Lan\nChốt lịch họp vào thứ Sáu."

    def test_gui_danh_sach_nguoi_tham_gia_cho_gemini(self, summarizer_module):
        module, sent = summarizer_module
        people = [Participant("Lan", "Thư ký"), Participant("Minh")]

        result = module.MeetingSummarizer().analyze(
            self.TRANSCRIPT, participants=people
        )

        assert result["summary"] == "ok"
        assert len(sent) == 1
        assert sent[0]["model"] == "mo-hinh-gia"

        contents = sent[0]["contents"]

        assert contents == P.build_analysis_prompt(self.TRANSCRIPT, people)
        assert "- Lan (Thư ký)" in contents
        assert "- Minh" in contents
        assert contents.endswith(self.TRANSCRIPT)

    def test_khong_co_nguoi_tham_gia_giu_nguyen_noi_dung_cu(
        self, summarizer_module
    ):
        module, sent = summarizer_module

        module.MeetingSummarizer().analyze("Xin chào.")

        assert sent[0]["contents"] == (
            "Hãy phân tích nội dung cuộc họp sau:\n\nXin chào."
        )

    def test_ban_ghi_trong_van_bi_tu_choi(self, summarizer_module):
        module, sent = summarizer_module

        with pytest.raises(ValueError):
            module.MeetingSummarizer().analyze(
                "   ", participants=[Participant("Lan")]
            )

        assert sent == []
