"""
Kiểm tra số liệu của biểu đồ "Thời lượng họp (7 ngày)" trên Trang chủ
(app/core/stats.py): gom thời lượng theo ngày, ranh giới 7 ngày, dữ liệu hỏng
và các hàm định dạng nhãn.

Chạy từ thư mục gốc dự án:

    python -m pytest tests/test_thong_ke_tuan.py -v

Không cần PySide6, GPU, micro hay khóa API. Phần VẼ cột (weekly_chart.py) và
việc nối vào Trang chủ KHÔNG được kiểm tra ở đây: cần mở app xem bằng mắt, xem
danh sách thử tay trong hướng dẫn kèm theo gói cập nhật.

Các phép thử không phụ thuộc múi giờ của máy chạy test.
"""

import math
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.models import Meeting  # noqa: E402
from app.core.stats import (  # noqa: E402
    DayStat,
    format_duration_short,
    meeting_records,
    parse_day,
    scaled_height,
    weekday_label,
    weekday_name,
    weekly_stats,
)

# Thứ Ba. Khung 7 ngày: Thứ Tư 23/12 ... Thứ Ba 29/12.
TODAY = date(2026, 12, 29)
FIRST_DAY = date(2026, 12, 23)


def by_day(stats):
    """{ngày: (giây, số cuộc họp)} của các ngày có dữ liệu."""
    return {
        item.day: (item.seconds, item.meetings)
        for item in stats
        if item.seconds or item.meetings
    }


# ---------------------------------------------------------------------------
# parse_day
# ---------------------------------------------------------------------------
class TestParseDay:
    def test_iso_string_with_microseconds(self):
        # Đúng dạng Meeting.created_at: datetime.now().isoformat()
        assert parse_day("2026-12-29T09:15:42.123456") == TODAY

    def test_iso_string_without_fraction(self):
        assert parse_day("2026-12-29T09:15:42") == TODAY

    def test_date_only_string(self):
        assert parse_day("2026-12-29") == TODAY

    def test_surrounding_whitespace_is_ignored(self):
        assert parse_day("  2026-12-29T09:15:42  ") == TODAY

    def test_datetime_object_gives_its_date(self):
        assert parse_day(datetime(2026, 12, 29, 23, 59, 59)) == TODAY

    def test_date_object_is_returned_as_is(self):
        assert parse_day(TODAY) == TODAY

    def test_first_and_last_instant_of_a_day(self):
        assert parse_day("2026-12-29T00:00:00") == TODAY
        assert parse_day("2026-12-29T23:59:59.999999") == TODAY

    @pytest.mark.parametrize(
        "value",
        [
            None,
            "",
            "   ",
            "hôm qua",
            "2026-13-45",
            "29/12/2026",
            20261229,
            1.5,
            [],
            {},
            b"2026-12-29",
        ],
    )
    def test_unreadable_values_give_none(self, value):
        assert parse_day(value) is None

    def test_aware_datetime_is_converted_to_local_day(self):
        # Giờ máy -> mốc có múi giờ -> đọc lại phải ra đúng ngày cũ,
        # bất kể máy đặt múi giờ nào (dùng 12 giờ trưa để tránh giờ chuyển).
        local = datetime(2026, 12, 29, 12, 0, 0)
        aware = local.astimezone()

        assert parse_day(aware) == TODAY
        assert parse_day(aware.isoformat()) == TODAY

    def test_aware_value_from_a_far_zone_is_moved_to_local_time(self):
        # 23:00 ngày 29/12 ở UTC-12 là 11:00 UTC ngày 30/12; 01:00 ngày 29/12
        # ở UTC+14 là 11:00 UTC ngày 28/12. Ngày đúng là ngày theo giờ máy
        # (khác ngày ghi trong chuỗi ở hầu hết múi giờ).
        west = datetime(2026, 12, 29, 23, 0, 0, tzinfo=timezone(timedelta(hours=-12)))
        east = datetime(2026, 12, 29, 1, 0, 0, tzinfo=timezone(timedelta(hours=14)))

        for moment in (west, east):
            expected = moment.astimezone().date()

            assert parse_day(moment) == expected
            assert parse_day(moment.isoformat()) == expected

    def test_aware_string_lands_on_a_neighbouring_day(self):
        # Không biết múi giờ của máy: 12:00 UTC chỉ có thể là 29 hoặc 30/12.
        assert parse_day("2026-12-29T12:00:00+00:00") in {
            date(2026, 12, 29),
            date(2026, 12, 30),
        }


# ---------------------------------------------------------------------------
# weekly_stats
# ---------------------------------------------------------------------------
class TestWeeklyStats:
    def test_always_seven_days_oldest_first_ending_today(self):
        for records in (None, [], [("rác", "rác")]):
            stats = weekly_stats(records, TODAY)

            assert len(stats) == 7
            assert [item.day for item in stats] == [
                date(2026, 12, 23),
                date(2026, 12, 24),
                date(2026, 12, 25),
                date(2026, 12, 26),
                date(2026, 12, 27),
                date(2026, 12, 28),
                date(2026, 12, 29),
            ]
            assert all(item.seconds == 0 and item.meetings == 0 for item in stats)

    def test_items_are_day_stats(self):
        stats = weekly_stats([("2026-12-29T09:00:00", 60)], TODAY)

        assert all(isinstance(item, DayStat) for item in stats)
        assert stats[-1] == DayStat(TODAY, 60, 1)

    def test_sums_seconds_and_counts_meetings_per_day(self):
        records = [
            ("2026-12-29T08:00:00", 1800),
            ("2026-12-29T14:30:00.5", 900),
            ("2026-12-28T10:00:00", 3600),
            ("2026-12-23T09:00:00", 45),
        ]

        assert by_day(weekly_stats(records, TODAY)) == {
            date(2026, 12, 29): (2700, 2),
            date(2026, 12, 28): (3600, 1),
            date(2026, 12, 23): (45, 1),
        }

    def test_days_without_meetings_are_zero(self):
        stats = weekly_stats([("2026-12-26T10:00:00", 100)], TODAY)

        zero_days = [item.day for item in stats if not item.meetings]

        assert len(zero_days) == 6
        assert date(2026, 12, 26) not in zero_days

    @pytest.mark.parametrize(
        "created_at, expected_day",
        [
            ("2026-12-22T23:59:59.999999", None),    # trước khung 1 giây
            ("2026-12-23T00:00:00", date(2026, 12, 23)),
            ("2026-12-29T23:59:59.999999", date(2026, 12, 29)),
            ("2026-12-30T00:00:00", None),           # sang ngày mai
        ],
    )
    def test_window_boundaries(self, created_at, expected_day):
        stats = weekly_stats([(created_at, 600)], TODAY)

        if expected_day is None:
            assert by_day(stats) == {}
        else:
            assert by_day(stats) == {expected_day: (600, 1)}

    def test_old_and_future_meetings_are_ignored(self):
        records = [
            ("2026-01-05T10:00:00", 5000),
            ("2025-12-29T10:00:00", 5000),
            ("2027-06-01T10:00:00", 5000),
            ("2026-12-29T10:00:00", 70),
        ]

        assert by_day(weekly_stats(records, TODAY)) == {TODAY: (70, 1)}

    def test_meeting_belongs_to_the_day_it_was_saved(self):
        # Lưu lúc 23:50 ngày 28/12, dài 2 giờ: tính hết vào 28/12.
        records = [("2026-12-28T23:50:00", 7200)]

        assert by_day(weekly_stats(records, TODAY)) == {
            date(2026, 12, 28): (7200, 1),
        }

    def test_default_today_is_the_current_day(self):
        before = date.today()
        stats = weekly_stats([])
        after = date.today()

        assert len(stats) == 7
        assert stats[-1].day in {before, after}
        assert (stats[-1].day - stats[0].day).days == 6

    def test_today_may_be_a_datetime(self):
        stats = weekly_stats(
            [("2026-12-29T09:00:00", 30)], datetime(2026, 12, 29, 23, 59, 59)
        )

        assert stats[-1] == DayStat(TODAY, 30, 1)

    @pytest.mark.parametrize(
        "days, first_day",
        [
            (1, date(2026, 12, 29)),
            (3, date(2026, 12, 27)),
            (7, date(2026, 12, 23)),
            (30, date(2026, 11, 30)),
            (0, date(2026, 12, 29)),     # không hợp lệ -> ít nhất 1 ngày
            (-5, date(2026, 12, 29)),
        ],
    )
    def test_days_parameter(self, days, first_day):
        stats = weekly_stats([], TODAY, days=days)

        assert len(stats) == max(1, days)
        assert stats[0].day == first_day
        assert stats[-1].day == TODAY

    def test_days_parameter_changes_which_meetings_count(self):
        records = [
            ("2026-12-29T10:00:00", 10),
            ("2026-12-27T10:00:00", 20),
            ("2026-12-23T10:00:00", 40),
        ]

        assert sum(i.seconds for i in weekly_stats(records, TODAY, days=1)) == 10
        assert sum(i.seconds for i in weekly_stats(records, TODAY, days=3)) == 30
        assert sum(i.seconds for i in weekly_stats(records, TODAY, days=7)) == 70

    @pytest.mark.parametrize(
        "record",
        [
            None,
            5,
            "x",
            ("chỉ có một phần tử",),
            ("2026-12-29T10:00:00", 60, "thừa"),
            (None, 60),
            ("không phải ngày", 60),
            ("2026-13-99T10:00:00", 60),
            (20261229, 60),
        ],
    )
    def test_malformed_records_are_skipped(self, record):
        records = [record, ("2026-12-29T10:00:00", 60)]

        # Bản ghi hỏng bị bỏ qua; bản ghi tốt bên cạnh vẫn được tính một lần.
        assert by_day(weekly_stats(records, TODAY)) == {TODAY: (60, 1)}

    @pytest.mark.parametrize(
        "duration",
        [None, "abc", "", -5, -0.1, 0, 0.0, math.nan, math.inf, -math.inf, [], {}],
    )
    def test_bad_duration_counts_the_meeting_with_zero_seconds(self, duration):
        stats = weekly_stats([("2026-12-29T10:00:00", duration)], TODAY)

        assert stats[-1] == DayStat(TODAY, 0, 1)

    def test_numeric_string_duration_is_accepted(self):
        stats = weekly_stats([("2026-12-29T10:00:00", "90")], TODAY)

        assert stats[-1].seconds == 90

    def test_each_meeting_duration_is_floored_before_adding(self):
        # Cùng cách tính với thẻ "Tổng thời lượng": int() từng cuộc họp.
        records = [
            ("2026-12-29T09:00:00", 59.9),
            ("2026-12-29T10:00:00", 59.9),
        ]

        assert weekly_stats(records, TODAY)[-1] == DayStat(TODAY, 118, 2)

    def test_accepts_any_iterable_of_records(self):
        generator = (
            ("2026-12-29T10:00:00", seconds) for seconds in (10, 20, 30)
        )

        assert weekly_stats(generator, TODAY)[-1] == DayStat(TODAY, 60, 3)
        assert weekly_stats((("2026-12-29T10:00:00", 5),), TODAY)[-1].seconds == 5

    def test_does_not_modify_its_input(self):
        records = [("2026-12-29T10:00:00", 60)]
        snapshot = list(records)

        weekly_stats(records, TODAY)

        assert records == snapshot


# ---------------------------------------------------------------------------
# meeting_records
# ---------------------------------------------------------------------------
class TestMeetingRecords:
    def test_pairs_created_at_with_duration(self):
        meeting = Meeting(
            title="Họp tuần",
            created_at="2026-12-29T09:00:00.5",
            duration=125.5,
        )

        assert meeting_records([meeting]) == [("2026-12-29T09:00:00.5", 125.5)]

    @pytest.mark.parametrize("meetings", [None, [], ()])
    def test_nothing_to_report(self, meetings):
        assert meeting_records(meetings) == []

    def test_object_without_attributes_gives_empty_values(self):
        records = meeting_records([SimpleNamespace()])

        assert records == [(None, 0)]
        assert by_day(weekly_stats(records, TODAY)) == {}

    def test_keeps_input_order(self):
        meetings = [
            Meeting(title="B", created_at="2026-12-28T10:00:00", duration=2),
            Meeting(title="A", created_at="2026-12-29T10:00:00", duration=1),
        ]

        assert [r[1] for r in meeting_records(meetings)] == [2, 1]

    def test_end_to_end_with_meeting_objects(self):
        meetings = [
            Meeting(title="Sáng", created_at="2026-12-29T08:00:00.1", duration=1500.9),
            Meeting(title="Chiều", created_at="2026-12-29T15:00:00.2", duration=2000),
            Meeting(title="Hôm qua", created_at="2026-12-28T09:00:00", duration=65),
            Meeting(title="Cũ", created_at="2026-11-01T09:00:00", duration=9999),
            Meeting(title="Chưa có thời lượng", created_at="2026-12-27T09:00:00"),
        ]

        stats = weekly_stats(meeting_records(meetings), TODAY)

        assert by_day(stats) == {
            date(2026, 12, 29): (3500, 2),
            date(2026, 12, 28): (65, 1),
            date(2026, 12, 27): (0, 1),
        }


# ---------------------------------------------------------------------------
# Định dạng nhãn
# ---------------------------------------------------------------------------
class TestFormatDurationShort:
    @pytest.mark.parametrize(
        "seconds, expected",
        [
            (0, "0p"),
            (1, "1s"),
            (45, "45s"),
            (59, "59s"),
            (60, "1p"),
            (119, "1p"),
            (120, "2p"),
            (754, "12p"),
            (3599, "59p"),
            (3600, "1h00"),
            (3725, "1h02"),
            (3900, "1h05"),
            (12059, "3h20"),
            (36000, "10h00"),
        ],
    )
    def test_table(self, seconds, expected):
        assert format_duration_short(seconds) == expected

    @pytest.mark.parametrize(
        "value", [None, "abc", -5, -1, math.nan, math.inf, 0.4, []]
    )
    def test_unusable_values_show_zero(self, value):
        assert format_duration_short(value) == "0p"

    def test_fractions_are_floored(self):
        assert format_duration_short(59.9) == "59s"
        assert format_duration_short(119.99) == "1p"
        assert format_duration_short(3599.99) == "59p"

    def test_matches_the_total_duration_card_from_one_hour(self):
        # Thẻ "Tổng thời lượng": f"{hours}h{minutes:02d}", phút làm tròn xuống.
        for total in range(3600, 400000, 997):
            hours, remainder = divmod(total, 3600)
            minutes = remainder // 60

            assert format_duration_short(total) == f"{hours}h{minutes:02d}"


class TestWeekdayLabels:
    # Thứ Hai 28/12/2026 ... Chủ nhật 03/01/2027
    DAYS = [date(2026, 12, 28) + timedelta(days=n) for n in range(7)]

    def test_short_labels_monday_to_sunday(self):
        assert [weekday_label(day) for day in self.DAYS] == [
            "T2", "T3", "T4", "T5", "T6", "T7", "CN",
        ]

    def test_full_names_monday_to_sunday(self):
        assert [weekday_name(day) for day in self.DAYS] == [
            "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm",
            "Thứ Sáu", "Thứ Bảy", "Chủ nhật",
        ]

    def test_the_week_range_is_what_we_think_it_is(self):
        assert self.DAYS[0] == date(2026, 12, 28)
        assert self.DAYS[-1] == date(2027, 1, 3)

    def test_labels_follow_the_calendar_across_year_end(self):
        assert weekday_label(date(2026, 12, 31)) == "T5"
        assert weekday_label(date(2027, 1, 1)) == "T6"

    def test_accepts_datetime_too(self):
        assert weekday_label(datetime(2026, 12, 29, 23, 59)) == "T3"


class TestScaledHeight:
    @pytest.mark.parametrize(
        "value, peak, max_height, expected",
        [
            (0, 100, 72, 0),
            (-5, 100, 72, 0),
            (50, 0, 72, 0),
            (50, -10, 72, 0),
            (100, 100, 72, 72),
            (50, 100, 72, 36),
            (1, 2, 72, 36),
            (1, 3, 72, 24),
            (1, 7, 72, 10),
            (2, 7, 72, 21),             # 20,57 -> làm tròn lên, không cắt bỏ
            (3, 7, 72, 31),             # 30,86
            (1, 5, 72, 14),             # 14,4  -> làm tròn xuống
            (150, 100, 72, 72),         # vượt đỉnh: không cao quá mức tối đa
        ],
    )
    def test_table(self, value, peak, max_height, expected):
        assert scaled_height(value, peak, max_height) == expected

    def test_tiny_positive_value_keeps_a_visible_minimum(self):
        assert scaled_height(1, 100000, 72) == 4
        assert scaled_height(1, 100000, 72, min_height=6) == 6

    def test_zero_never_gets_the_minimum(self):
        assert scaled_height(0, 100000, 72, min_height=6) == 0

    def test_maximum_wins_over_minimum(self):
        assert scaled_height(1, 100, 3, min_height=4) == 3

    def test_heights_never_decrease_as_the_value_grows(self):
        heights = [scaled_height(value, 1000, 72) for value in range(0, 1001, 10)]

        assert heights[0] == 0
        assert heights[-1] == 72
        assert heights == sorted(heights)
        assert all(0 <= height <= 72 for height in heights)


# ---------------------------------------------------------------------------
# Phần tính toán không được kéo PySide6 vào
# ---------------------------------------------------------------------------
def test_stats_module_does_not_import_pyside6():
    code = (
        "import sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "import app.core.stats\n"
        "bad = sorted(m for m in sys.modules if m.split('.')[0] == 'PySide6')\n"
        "assert not bad, bad\n"
    )

    result = subprocess.run(
        [sys.executable, "-I", "-c", code, str(ROOT)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60,
    )

    assert result.returncode == 0, result.stderr
