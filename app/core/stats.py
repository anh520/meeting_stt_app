"""
stats.py

Số liệu cho Trang chủ (không import PySide6): thời lượng họp theo từng ngày
trong 7 ngày gần nhất, cùng các hàm định dạng dùng cho biểu đồ.

Mỗi cuộc họp được tính vào NGÀY LƯU (created_at, giờ máy) với thời lượng
(duration, tính bằng giây) của bản ghi âm / tệp âm thanh.
"""

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta


WEEKDAY_LABELS = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")

WEEKDAY_NAMES = (
    "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm",
    "Thứ Sáu", "Thứ Bảy", "Chủ nhật",
)


@dataclass(frozen=True)
class DayStat:
    """Một ngày trên biểu đồ: tổng thời lượng (giây) và số cuộc họp."""

    day: date
    seconds: int
    meetings: int


def parse_day(value):
    """
    Ngày (theo giờ máy) của một mốc thời gian dạng chuỗi ISO / datetime / date.
    Trả về None nếu không đọc được. Mốc có múi giờ được đổi về giờ máy.
    """
    if isinstance(value, datetime):
        moment = value
    elif isinstance(value, date):
        return value
    elif isinstance(value, str):
        try:
            moment = datetime.fromisoformat(value.strip())
        except ValueError:
            return None
    else:
        return None

    if moment.tzinfo is not None:
        try:
            moment = moment.astimezone().replace(tzinfo=None)
        except (OverflowError, OSError, ValueError):
            return None

    return moment.date()


def _clean_seconds(value):
    """Thời lượng hợp lệ (số giây nguyên, không âm); dữ liệu hỏng tính là 0."""
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        return 0

    if not math.isfinite(seconds) or seconds <= 0:
        return 0

    return int(seconds)


def meeting_records(meetings):
    """Rút từ các cuộc họp danh sách (created_at, duration) cho weekly_stats."""
    return [
        (getattr(meeting, "created_at", None), getattr(meeting, "duration", 0))
        for meeting in meetings or []
    ]


def weekly_stats(records, today=None, days=7):
    """
    Thời lượng họp theo ngày trong `days` ngày kết thúc ở hôm nay.

    records là các cặp (created_at, duration_giây). Kết quả luôn có đúng
    `days` phần tử DayStat, cũ nhất trước, ngày không có cuộc họp có
    seconds = meetings = 0. Cuộc họp ngoài khoảng đó (quá cũ hoặc ở tương lai)
    và dữ liệu không đọc được bị bỏ qua.
    """
    if today is None:
        today = date.today()
    elif isinstance(today, datetime):
        today = today.date()

    days = max(1, int(days))
    start = today - timedelta(days=days - 1)

    seconds_by_day = {}
    meetings_by_day = {}

    for record in records or []:
        try:
            created_at, duration = record
        except (TypeError, ValueError):
            continue

        day = parse_day(created_at)

        if day is None or day < start or day > today:
            continue

        seconds_by_day[day] = (
            seconds_by_day.get(day, 0) + _clean_seconds(duration)
        )
        meetings_by_day[day] = meetings_by_day.get(day, 0) + 1

    result = []

    for offset in range(days):
        day = start + timedelta(days=offset)
        result.append(
            DayStat(
                day,
                seconds_by_day.get(day, 0),
                meetings_by_day.get(day, 0),
            )
        )

    return result


def weekday_label(day):
    """Nhãn ngắn của thứ trong tuần: T2 ... T7, CN."""
    return WEEKDAY_LABELS[day.weekday()]


def weekday_name(day):
    """Tên đầy đủ của thứ trong tuần: Thứ Hai ... Chủ nhật."""
    return WEEKDAY_NAMES[day.weekday()]


def format_duration_short(seconds):
    """
    Thời lượng ngắn gọn: "45s", "12p", "1h05". Phút làm tròn xuống, cùng
    cách tính với thẻ "Tổng thời lượng" của Trang chủ.
    """
    seconds = _clean_seconds(seconds)

    if seconds == 0:
        return "0p"

    if seconds < 60:
        return f"{seconds}s"

    hours, remainder = divmod(seconds, 3600)
    minutes = remainder // 60

    if hours:
        return f"{hours}h{minutes:02d}"

    return f"{minutes}p"


def scaled_height(value, peak, max_height, min_height=4):
    """
    Chiều cao (pixel) của thanh có giá trị `value` khi thanh cao nhất
    (giá trị `peak`) cao `max_height`. Giá trị 0 trả về 0; giá trị dương
    nhưng quá nhỏ vẫn có chiều cao tối thiểu để còn nhìn thấy.
    """
    if value <= 0 or peak <= 0:
        return 0

    height = round(value / peak * max_height)

    return min(max_height, max(min_height, height))
