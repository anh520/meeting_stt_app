"""Lưu/đọc lịch sử cuộc họp (JSON). Không import PySide6."""
"""Lưu/đọc lịch sử cuộc họp (JSON). Không import PySide6."""
import json
from app.core.models import Meeting
from app.utils.config import MEETINGS_DIR, ensure_dirs


class Storage:
    @staticmethod
    def save(meeting):
        ensure_dirs()
        path = MEETINGS_DIR / f"{meeting.id}.json"
        path.write_text(json.dumps(meeting.to_dict(), ensure_ascii=False, indent=2),
                        encoding="utf-8")
        return path

    @staticmethod
    def load_all():
        ensure_dirs()
        meetings = []
        for p in MEETINGS_DIR.glob("*.json"):
            meetings.append(Meeting.from_dict(json.loads(p.read_text(encoding="utf-8"))))
        return sorted(meetings, key=lambda m: m.created_at, reverse=True)

    @staticmethod
    def delete(meeting_id):
        """Xóa một cuộc họp khỏi bộ nhớ."""
        (MEETINGS_DIR / f"{meeting_id}.json").unlink(missing_ok=True)