
"""
models.py
Quản lý cấu trúc dữ liệu của ứng dụng GhiHọp AI.

Lưu ý:
- Không import PySide6.
- Không xử lý giao diện.
- Chỉ quản lý dữ liệu cuộc họp và đoạn hội thoại.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
import uuid


@dataclass
class Segment:
    """
    Đại diện cho một đoạn hội thoại được phiên âm.
    """

    start: float
    end: float
    text: str
    speaker: Optional[str] = None

    def __post_init__(self):
        if self.start < 0:
            raise ValueError("Thời gian bắt đầu không hợp lệ.")

        if self.end < self.start:
            raise ValueError("Thời gian kết thúc phải lớn hơn thời gian bắt đầu.")

        if not isinstance(self.text, str):
            raise TypeError("Nội dung hội thoại phải là chuỗi.")

    def to_dict(self):
        """Chuyển Segment thành dictionary."""

        return {
            "start": self.start,
            "end": self.end,
            "text": self.text,
            "speaker": self.speaker
        }

    @classmethod
    def from_dict(cls, data):
        """Khôi phục Segment từ dictionary."""

        return cls(
            start=float(data["start"]),
            end=float(data["end"]),
            text=data["text"],
            speaker=data.get("speaker")
        )


@dataclass
class Participant:
    """
    Một người tham gia cuộc họp (mục "Thành phần tham dự" của biên bản).

    - name: họ tên; cũng chính là nhãn "người nói" hiển thị trên các dòng
      phiên âm đã được gán cho người này.
    - role: vai trò / chức vụ (Chủ trì, Thư ký, ...); có thể để trống.
    """

    name: str
    role: str = ""

    def __post_init__(self):
        if not isinstance(self.name, str):
            raise TypeError("Tên người tham gia phải là chuỗi.")

        # Gộp khoảng trắng thừa để so khớp tên ổn định.
        self.name = " ".join(self.name.split())

        if not self.name:
            raise ValueError("Tên người tham gia không được để trống.")

        self.role = " ".join(str(self.role or "").split())

    def to_dict(self):
        """Chuyển Participant thành dictionary."""

        return {
            "name": self.name,
            "role": self.role
        }

    @classmethod
    def from_dict(cls, data):
        """
        Khôi phục Participant từ dictionary.

        Chấp nhận cả một chuỗi trơn (chỉ có tên).
        """

        if isinstance(data, str):
            return cls(name=data)

        return cls(
            name=data["name"],
            role=data.get("role", "")
        )


def _load_participants(raw):
    """
    Đọc danh sách người tham gia từ dữ liệu JSON.

    Cuộc họp cũ chưa có trường này, và một mục hỏng không được làm hỏng
    việc tải cả lịch sử, nên mục không hợp lệ được bỏ qua.
    """

    if not isinstance(raw, list):
        return []

    participants = []

    for item in raw:
        try:
            participants.append(Participant.from_dict(item))
        except (KeyError, TypeError, ValueError, AttributeError):
            continue

    return participants


@dataclass
class Meeting:
    """
    Đại diện cho một cuộc họp.
    """

    title: str
    audio_path: str = ""

    id: str = field(
        default_factory=lambda: str(uuid.uuid4())
    )

    created_at: str = field(
        default_factory=lambda: datetime.now().isoformat()
    )

    duration: float = 0.0

    segments: list[Segment] = field(
        default_factory=list
    )
    
    # Lưu toàn văn sau khi người dùng chỉnh sửa.
    # None nghĩa là cuộc họp chưa có bản chỉnh sửa riêng.
    edited_transcript: Optional[str] = None
    
    # Kết quả phân tích từ AI
    summary: str = ""

    key_points: list[str] = field(
        default_factory=list
    )

    action_items: list[dict] = field(
        default_factory=list
    )

    # Loại cuộc họp: Công việc, Buổi học, ...
    tag: str = ""

    # Thành phần tham dự (người dùng nhập; xem app/core/participants.py)
    participants: list[Participant] = field(
        default_factory=list
    )

    def add_segment(self, segment: Segment):
        """Thêm một đoạn hội thoại vào cuộc họp."""

        if not isinstance(segment, Segment):
            raise TypeError("Dữ liệu phải là đối tượng Segment.")

        self.segments.append(segment)

    @property
    def transcript(self):
        """Ghép các đoạn hội thoại thành văn bản hoàn chỉnh."""

        return " ".join(
            segment.text for segment in self.segments
        )

    def to_dict(self):
        """Chuyển toàn bộ cuộc họp thành dictionary."""

        return {
            "id": self.id,
            "title": self.title,
            "audio_path": self.audio_path,
            "created_at": self.created_at,
            "duration": self.duration,
            "segments": [
                segment.to_dict()
                for segment in self.segments
            ],
            "edited_transcript": self.edited_transcript,
            "tag": self.tag,
            "summary": self.summary,
            "key_points": self.key_points,
            "action_items": self.action_items,
            "participants": [
                participant.to_dict()
                for participant in self.participants
            ]
        }

    @classmethod
    def from_dict(cls, data):
        """Khôi phục Meeting từ dictionary."""

        meeting = cls(
            id=data["id"],
            title=data["title"],
            audio_path=data.get("audio_path", ""),
            created_at=data["created_at"],
            duration=float(data.get("duration", 0.0))
        )

        meeting.segments = [
            Segment.from_dict(item)
            for item in data.get("segments", [])
        ]

        meeting.edited_transcript = data.get("edited_transcript")

        # Khôi phục kết quả phân tích AI
        meeting.tag = data.get("tag", "")
        if meeting.tag == "Buổi học":  # đã gộp vào "Học tập"
            meeting.tag = "Học tập"
        meeting.summary = data.get("summary", "")
        meeting.key_points = data.get("key_points", [])
        meeting.action_items = data.get("action_items", [])

        # Cuộc họp lưu từ phiên bản cũ không có trường này.
        meeting.participants = _load_participants(
            data.get("participants")
        )

        return meeting
