"""
participants.py

Logic về "Thành phần tham dự" và "người nói" của cuộc họp.

Ứng dụng chưa có chức năng tự nhận diện người nói (Whisper chỉ chuyển giọng
nói thành chữ, không biết ai đang nói). Vì vậy:

- Danh sách người tham gia do NGƯỜI DÙNG nhập (họ tên + vai trò).
- Người dùng gán từng dòng phiên âm cho một người trong danh sách.
- Dòng chưa gán hiển thị là "Người nói" như trước đây.

Người nói của một dòng được lưu ở hai nơi, luôn được giữ khớp nhau:
- segment.speaker : khi cuộc họp CHƯA có bản chỉnh sửa;
- dòng tiêu đề "MM:SS Tên" trong edited_transcript : khi ĐÃ có bản chỉnh sửa.

Không import PySide6.
"""

import unicodedata

from app.core.models import Participant
from app.core.transcript_utils import (
    DEFAULT_SPEAKER,
    normalize_label,
    relabel_entries,
    remap_labels,
    transcript_entries,
)


# ---------------------------------------------------------------------------
# MÀU CỦA NHÃN NGƯỜI NÓI
# ---------------------------------------------------------------------------
# Dòng chưa gán giữ màu xanh dương như trước đây; bảng màu của người tham gia
# KHÔNG chứa màu này để hai trường hợp không bị nhầm với nhau.
UNASSIGNED_COLOR = "#2563EB"

SPEAKER_COLORS = (
    "#0F766E",  # xanh ngọc
    "#7C3AED",  # tím
    "#DB2777",  # hồng
    "#C2410C",  # cam đậm
    "#4D7C0F",  # xanh lá ô liu
    "#B91C1C",  # đỏ
    "#A16207",  # vàng đậm
    "#475569",  # xám xanh
)


def color_for_index(index):
    """Màu của người tham gia thứ `index` (đếm từ 0); quá 8 người thì lặp lại."""
    return SPEAKER_COLORS[index % len(SPEAKER_COLORS)]


def speaker_color_map(participants):
    """{tên người tham gia: màu} theo thứ tự trong danh sách."""
    return {
        participant.name: color_for_index(index)
        for index, participant in enumerate(participants or [])
    }


# ---------------------------------------------------------------------------
# TÊN NGƯỜI THAM GIA
# ---------------------------------------------------------------------------
def _key(text):
    """Khóa so sánh tên: không phân biệt hoa/thường, chuẩn hóa dấu tiếng Việt."""
    return unicodedata.normalize("NFC", text or "").casefold()


def normalize_name(text):
    """Bỏ khoảng trắng thừa (kể cả xuống dòng) trong tên."""
    return " ".join(str(text or "").split())


def is_reserved_name(name):
    """
    "Người nói" là nhãn của dòng chưa gán nên không thể là tên một người,
    nếu không dòng chưa gán và dòng gán cho người đó sẽ lẫn vào nhau.
    """
    return _key(normalize_name(name)) == _key(DEFAULT_SPEAKER)


def participants_from_entries(entries):
    """
    Tạo danh sách Participant từ các (origin, name, role).

    Bỏ dòng trống và tên bị cấm; tên trùng (không phân biệt hoa/thường)
    được thêm hậu tố " (2)", " (3)", ... để mỗi người có một nhãn riêng.
    """
    seen = set()
    result = []

    for _origin, name, role in entries:
        name = normalize_name(name)

        if not name or is_reserved_name(name):
            continue

        candidate = name
        number = 1

        while _key(candidate) in seen:
            number += 1
            candidate = f"{name} ({number})"

        seen.add(_key(candidate))
        result.append(Participant(candidate, role))

    return result


def participants_from_names(names):
    """Tạo danh sách Participant (không có vai trò) từ danh sách tên."""
    return participants_from_entries((None, name, "") for name in names)


def clone_participants(participants):
    """Bản sao danh sách, để cuộc họp không dùng chung đối tượng với nơi khác."""
    return [
        Participant(participant.name, participant.role)
        for participant in (participants or [])
    ]


def participant_label(participant):
    """"Họ tên (Vai trò)" hoặc chỉ "Họ tên" nếu không có vai trò."""
    if isinstance(participant, str):
        return normalize_name(participant)

    if participant.role:
        return f"{participant.name} ({participant.role})"

    return participant.name


def participants_summary(participants, max_names=6):
    """Một dòng mô tả danh sách, dùng ở đầu trang Tóm tắt."""
    if not participants:
        return "Chưa có danh sách người tham gia."

    labels = [participant_label(item) for item in participants]
    text = f"Người tham gia ({len(labels)}): " + " · ".join(labels[:max_names])

    if len(labels) > max_names:
        text += f" · và {len(labels) - max_names} người khác"

    return text


def validate_entries(entries):
    """
    Kiểm tra danh sách (origin, name, role) người dùng vừa nhập.

    Trả về câu báo lỗi (tiếng Việt) hoặc None nếu hợp lệ.
    """
    seen = {}

    for _origin, name, _role in entries:
        name = normalize_name(name)

        if not name:
            continue

        if is_reserved_name(name):
            return (
                f"“{name}” là nhãn dành cho các dòng chưa gán người nói, "
                "hãy đặt một tên khác."
            )

        key = _key(name)

        if key in seen:
            return (
                f"Tên “{name}” bị trùng. Mỗi người tham gia cần một tên "
                "khác nhau để gán người nói không bị nhầm."
            )

        seen[key] = name

    return None


# ---------------------------------------------------------------------------
# GHI NGƯỜI NÓI VÀO CUỘC HỌP
# ---------------------------------------------------------------------------
def remap_speakers(meeting, mapping):
    """
    Đổi/bỏ người nói đã gán: mapping là {tên cũ: tên mới}; tên mới rỗng
    nghĩa là bỏ gán (dòng trở về "Người nói"). Áp dụng đồng thời, nên đổi
    chỗ hai tên cho nhau vẫn đúng.
    """
    if not mapping:
        return

    for segment in meeting.segments:
        label = normalize_label(segment.speaker)

        if label in mapping:
            segment.speaker = normalize_label(mapping[label]) or None

    if meeting.edited_transcript is not None:
        meeting.edited_transcript = remap_labels(
            meeting.edited_transcript, mapping
        )


def apply_participant_edit(meeting, entries):
    """
    Cập nhật danh sách người tham gia của cuộc họp theo (origin, name, role).

    origin là tên cũ của dòng đó (None nếu là người mới thêm).
    - Người bị đổi tên: các dòng đã gán cho họ đổi theo tên mới.
    - Người bị xóa: các dòng đã gán cho họ trở về "Người nói".
    - Xóa rồi thêm lại đúng tên cũ: các dòng đã gán được giữ nguyên.
    Gây ValueError nếu danh sách không hợp lệ (xem validate_entries).
    """
    entries = list(entries)

    error = validate_entries(entries)

    if error:
        raise ValueError(error)

    entries = [
        (origin, normalize_name(name), role)
        for origin, name, role in entries
        if normalize_name(name)
    ]

    new_names_without_origin = {
        _key(name) for origin, name, _role in entries if origin is None
    }

    mapping = {}

    for old in meeting.participants:
        target = None

        for origin, name, _role in entries:
            if origin == old.name:
                target = name
                break

        if target is None:
            # Bị xóa; nếu có người MỚI trùng tên thì giữ nguyên việc đã gán.
            target = old.name if _key(old.name) in new_names_without_origin else ""

        if target != old.name:
            mapping[old.name] = target

    remap_speakers(meeting, mapping)

    meeting.participants = [
        Participant(name, role) for _origin, name, role in entries
    ]


def assign_speakers(meeting, speakers):
    """
    Gán người nói cho từng dòng phiên âm của cuộc họp.

    speakers[i] ứng với dòng thứ i của transcript_entries(meeting)
    ("" = chưa gán). Gây ValueError nếu số lượng không khớp.
    """
    speakers = [normalize_label(speaker) for speaker in speakers]

    if len(speakers) != len(transcript_entries(meeting)):
        raise ValueError("Số người nói không khớp số dòng phiên âm.")

    spoken = [
        segment for segment in meeting.segments
        if (segment.text or "").strip()
    ]

    if meeting.edited_transcript is None:
        for segment, speaker in zip(spoken, speakers):
            segment.speaker = speaker or None
        return

    meeting.edited_transcript = relabel_entries(
        meeting.edited_transcript, speakers
    )

    # Giữ SRT (đọc từ segments) khớp với bản chỉnh sửa. Chỉ làm được khi bản
    # chỉnh sửa vẫn còn đúng từng đoạn như lúc phiên âm.
    if len(spoken) == len(speakers):
        for segment, speaker in zip(spoken, speakers):
            segment.speaker = speaker or None


def snapshot_state(meeting):
    """Chụp lại phần liên quan tới người nói để khôi phục nếu lưu thất bại."""
    return (
        clone_participants(meeting.participants),
        [segment.speaker for segment in meeting.segments],
        meeting.edited_transcript,
    )


def restore_state(meeting, state):
    """Khôi phục trạng thái đã chụp bằng snapshot_state()."""
    participants, speakers, edited = state

    meeting.participants = clone_participants(participants)
    meeting.edited_transcript = edited

    for segment, speaker in zip(meeting.segments, speakers):
        segment.speaker = speaker


# ---------------------------------------------------------------------------
# GỢI Ý CHO AI TÓM TẮT
# ---------------------------------------------------------------------------
def build_analysis_prompt(transcript, participants=None):
    """
    Nội dung gửi cho AI. Khi đã biết danh sách người tham gia, AI được dặn
    dùng đúng tên trong danh sách khi ghi "Người phụ trách".
    """
    prompt = "Hãy phân tích nội dung cuộc họp sau:\n\n" + transcript

    labels = [participant_label(item) for item in (participants or [])]
    labels = [label for label in labels if label]

    if not labels:
        return prompt

    roster = "\n".join(f"- {label}" for label in labels)

    return (
        "Danh sách người tham gia cuộc họp:\n"
        f"{roster}\n\n"
        "Nếu bản ghi nêu rõ ai phụ trách một công việc, hãy ghi đúng tên "
        "như trong danh sách trên. Không tự suy đoán người phụ trách.\n\n"
        + prompt
    )
