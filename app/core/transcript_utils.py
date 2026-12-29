"""
transcript_utils.py

Các hàm dùng CHUNG cho trang Ghi âm (phiên âm trực tiếp) và trang Tóm tắt
(Toàn văn), để hai nơi luôn hiển thị cùng một nội dung:

- format_timestamp : định dạng mốc thời gian MM:SS hoặc HH:MM:SS.
- is_hallucination : nhận ra các câu Whisper "bịa" ra khi gặp im lặng.
- clean_segments   : lọc đoạn rỗng / "ảo giác" khỏi kết quả phiên âm.
- parse_edited_text, transcript_rows : các dòng (mốc thời gian, nội dung)
  mà một cuộc họp đang hiển thị.
- parse_edited_entries, transcript_entries : như trên nhưng có thêm NGƯỜI NÓI
  của từng dòng; relabel_entries, remap_labels : ghi người nói trở lại vào
  bản toàn văn đã chỉnh sửa mà không đụng tới nội dung.

Không import PySide6.
"""

import re
import unicodedata
from dataclasses import dataclass


def format_timestamp(seconds):
    """Chuyển giây thành MM:SS hoặc HH:MM:SS."""
    seconds = max(0, int(seconds or 0))

    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    secs = seconds % 60

    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"

    return f"{minutes:02d}:{secs:02d}"


def _normalize(text):
    """Chữ thường, bỏ dấu câu, gộp khoảng trắng (giữ nguyên dấu tiếng Việt)."""
    text = unicodedata.normalize("NFC", text or "").lower()
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


# ---------------------------------------------------------------------------
# LỌC "ẢO GIÁC" CỦA WHISPER
# ---------------------------------------------------------------------------
# Khi gặp đoạn im lặng hoặc tạp âm, Whisper thường "bịa" ra những câu học từ
# phụ đề video YouTube, ví dụ: "Hãy subscribe cho kênh Ghiền Mì Gõ Để không
# bỏ lỡ những video hấp dẫn".
#
# Danh sách dưới đây CỐ Ý ngắn và chặt để không xóa nhầm lời nói thật trong
# cuộc họp. Văn bản được chuẩn hóa trước khi so khớp (chữ thường, bỏ dấu câu).
# Muốn chặn thêm một câu, chỉ cần thêm một dòng vào danh sách.

# Loại đoạn NGẮN (xem _MAX_WORDS) có chứa một trong các mẫu này.
_HALLUCINATION_PATTERNS = [
    re.compile(unicodedata.normalize("NFC", pattern))
    for pattern in (
        r"ghiền mì gõ",
        r"subscribe cho kênh",
        r"bỏ lỡ (những )?video",
        r"\bamara org\b",
        r"\bsubtitles? by\b",
    )
]

# Chỉ loại khi TOÀN BỘ đoạn trùng khớp (các câu chào kết thúc video).
_HALLUCINATION_WHOLE = frozenset(
    _normalize(sentence)
    for sentence in (
        "Cảm ơn các bạn đã theo dõi",
        "Cảm ơn các bạn đã xem video",
        "Hẹn gặp lại các bạn trong những video tiếp theo",
        "Hẹn gặp lại các bạn trong video tiếp theo",
        "Hẹn gặp lại các bạn trong video sau",
        "Thanks for watching",
        "Thank you for watching",
    )
)

# Đoạn dài hơn số từ này được coi là lời nói thật, không kiểm tra theo mẫu.
_MAX_WORDS = 25


def is_hallucination(text):
    """
    True nếu đoạn văn KHÔNG phải lời nói thật: rỗng, chỉ có dấu câu,
    hoặc là một câu "ảo giác" quen thuộc của Whisper.
    """
    normalized = _normalize(text)

    if not normalized:
        return True

    if normalized in _HALLUCINATION_WHOLE:
        return True

    if len(normalized.split()) > _MAX_WORDS:
        return False

    return any(
        pattern.search(normalized)
        for pattern in _HALLUCINATION_PATTERNS
    )


def clean_segments(segments):
    """
    Bỏ các đoạn rỗng hoặc "ảo giác" khỏi kết quả phiên âm.

    Trả về danh sách MỚI; không sửa danh sách đầu vào. Phiên âm tệp và
    phiên âm trực tiếp đều gọi hàm này nên cho cùng một kết quả lọc.
    """
    return [
        segment
        for segment in segments
        if not is_hallucination(segment.text)
    ]


# ---------------------------------------------------------------------------
# CÁC DÒNG HIỂN THỊ CỦA MỘT CUỘC HỌP
# ---------------------------------------------------------------------------
# Dòng tiêu đề trong bản đã chỉnh sửa có dạng "MM:SS Người nói". Mẫu này
# GIỐNG HỆT mẫu trong ResultView.format_transcript_html để hai trang đọc
# bản chỉnh sửa theo cùng một cách.
_HEADER_RE = re.compile(r"^(\d{2}:\d{2}(?::\d{2})?)\s+(.+)$")

# Nhãn của dòng CHƯA gán cho ai (cả hai trang đang hiển thị nhãn này).
DEFAULT_SPEAKER = "Người nói"


@dataclass(frozen=True)
class TranscriptEntry:
    """Một dòng phiên âm: mốc thời gian, người nói ("" = chưa gán), nội dung."""

    timestamp: str
    speaker: str
    text: str


def _fold(text):
    return unicodedata.normalize("NFC", text or "").casefold()


def normalize_label(label):
    """
    Gộp khoảng trắng của nhãn người nói. Nhãn "Người nói" (hoặc rỗng) nghĩa
    là CHƯA gán nên trả về chuỗi rỗng.
    """
    label = " ".join((label or "").split())

    if _fold(label) == _fold(DEFAULT_SPEAKER):
        return ""

    return label


def _line_ending(raw_line):
    """Ký tự xuống dòng ở cuối một dòng lấy từ splitlines(keepends=True)."""
    content = raw_line.splitlines()
    return raw_line[len(content[0]):] if content else raw_line


def _scan_edited(text):
    """
    Chia bản toàn văn đã chỉnh sửa thành các nhóm "tiêu đề + nội dung".

    Trả về (lines, groups):
    - lines : các dòng gốc, còn nguyên ký tự xuống dòng.
    - groups: mỗi nhóm là dict gồm header_index (None với phần nội dung nằm
      trước mọi tiêu đề), timestamp, speaker, body (các dòng nội dung đã
      strip) và first_body_index.
    """
    lines = (text or "").splitlines(keepends=True)
    groups = []
    current = None

    for index, raw in enumerate(lines):
        line = raw.strip()

        if not line:
            continue

        match = _HEADER_RE.match(line)

        if match:
            current = {
                "header_index": index,
                "timestamp": match.group(1),
                "speaker": normalize_label(match.group(2)),
                "body": [],
                "first_body_index": None,
            }
            groups.append(current)
            continue

        if current is None:
            current = {
                "header_index": None,
                "timestamp": "",
                "speaker": "",
                "body": [],
                "first_body_index": None,
            }
            groups.append(current)

        current["body"].append(line)

        if current["first_body_index"] is None:
            current["first_body_index"] = index

    return lines, groups


def parse_edited_entries(text):
    """
    Tách bản toàn văn đã chỉnh sửa thành các dòng TranscriptEntry.

    Dòng "MM:SS Người nói" mở một đoạn mới; các dòng sau nó là nội dung của
    đoạn đó. Tiêu đề không có nội dung đi kèm bị bỏ qua. Nội dung nằm trước
    mọi tiêu đề có mốc thời gian rỗng và chưa gán người nói.
    """
    _, groups = _scan_edited(text)

    return [
        TranscriptEntry(
            group["timestamp"],
            group["speaker"],
            " ".join(group["body"])
        )
        for group in groups
        if group["body"]
    ]


def parse_edited_text(text):
    """Như parse_edited_entries nhưng chỉ trả (mốc thời gian, nội dung)."""
    return [
        (entry.timestamp, entry.text)
        for entry in parse_edited_entries(text)
    ]


def transcript_entries(meeting):
    """
    Các dòng (mốc thời gian, người nói, nội dung) mà cuộc họp đang hiển thị.

    Ưu tiên bản người dùng đã chỉnh sửa; nếu chưa có thì lấy từ segments.
    """
    edited = getattr(meeting, "edited_transcript", None)

    if edited is not None:
        return parse_edited_entries(edited)

    entries = []

    for segment in meeting.segments:
        text = (segment.text or "").strip()

        if text:
            entries.append(
                TranscriptEntry(
                    format_timestamp(segment.start),
                    normalize_label(getattr(segment, "speaker", None)),
                    text
                )
            )

    return entries


def transcript_rows(meeting):
    """Như transcript_entries nhưng chỉ trả (mốc thời gian, nội dung)."""
    return [
        (entry.timestamp, entry.text)
        for entry in transcript_entries(meeting)
    ]


def analysis_transcript(meeting):
    """
    Văn bản gửi cho AI phân tích.

    - Đã chỉnh sửa toàn văn: dùng bản chỉnh sửa (tên người nói nằm ở các
      dòng tiêu đề "MM:SS Tên").
    - Chưa chỉnh sửa mà đã gán người nói cho một số dòng: gửi từng dòng dạng
      "MM:SS Tên" rồi đến nội dung, để AI biết ai nói câu nào.
    - Chưa gán ai: giữ nguyên văn bản như trước đây.
    """
    edited = getattr(meeting, "edited_transcript", None)

    if edited is not None:
        return edited

    entries = transcript_entries(meeting)

    if not any(entry.speaker for entry in entries):
        return meeting.transcript

    return "\n\n".join(
        f"{entry.timestamp} {entry.speaker or DEFAULT_SPEAKER}\n{entry.text}"
        for entry in entries
    )


def relabel_entries(text, speakers):
    """
    Ghi người nói của từng dòng vào bản toàn văn đã chỉnh sửa.

    speakers[i] là người nói của dòng thứ i trong parse_edited_entries(text)
    ("" = chưa gán). Chỉ dòng tiêu đề được viết lại; mọi nội dung khác giữ
    nguyên từng ký tự. Dòng nằm trước mọi tiêu đề chỉ được thêm tiêu đề
    "00:00 <tên>" khi thật sự được gán cho ai đó.
    """
    lines, groups = _scan_edited(text)
    targets = [group for group in groups if group["body"]]

    if len(speakers) != len(targets):
        raise ValueError("Số người nói không khớp số dòng phiên âm.")

    result = list(lines)
    inserts = []

    for group, speaker in zip(targets, speakers):
        speaker = normalize_label(speaker)
        index = group["header_index"]

        if index is None:
            if speaker:
                inserts.append(
                    (group["first_body_index"], f"00:00 {speaker}\n")
                )
            continue

        label = speaker or DEFAULT_SPEAKER
        result[index] = (
            f"{group['timestamp']} {label}{_line_ending(lines[index])}"
        )

    # Chèn từ dưới lên để các chỉ số phía trên không bị lệch.
    for index, header in sorted(inserts, reverse=True):
        result.insert(index, header)

    return "".join(result)


def remap_labels(text, mapping):
    """
    Đổi nhãn người nói trên MỌI dòng tiêu đề theo mapping.

    mapping là {nhãn cũ: nhãn mới}; nhãn mới rỗng nghĩa là bỏ gán. Trả về
    chính `text` nếu không có gì thay đổi.
    """
    if not mapping:
        return text

    lines, groups = _scan_edited(text)
    result = list(lines)
    changed = False

    for group in groups:
        index = group["header_index"]

        if index is None or group["speaker"] not in mapping:
            continue

        label = normalize_label(mapping[group["speaker"]]) or DEFAULT_SPEAKER
        result[index] = (
            f"{group['timestamp']} {label}{_line_ending(lines[index])}"
        )
        changed = True

    return "".join(result) if changed else text
