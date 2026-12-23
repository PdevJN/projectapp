from datetime import date

import pytest

from projectapp.dateinput import (
    SHORTCUT_LABELS,
    YearRule,
    parse_date_input,
    parse_date_range,
    parse_time_input,
    shortcut_dates,
)

TODAY = date(2026, 10, 12)  # 月曜


@pytest.mark.parametrize(
    "text, expected",
    [
        ("2026-10-15", "2026-10-15"),
        ("2026/1/5", "2026-01-05"),
        ("20261015", "2026-10-15"),
        ("10/15", "2026-10-15"),
        ("1015", "2026-10-15"),
        ("  10/15 ", "2026-10-15"),
        ("10/12", "2026-10-12"),  # 今日と同じ日は、翌年にしない
    ],
)
def test_parse_date_input_reads_the_short_forms(text: str, expected: str) -> None:
    assert parse_date_input(text, TODAY, YearRule.PLAN) == expected


@pytest.mark.parametrize(
    "today, text, expected",
    [
        (date(2026, 12, 23), "12/1", "2026-12-01"),  # 少し前の開始は、今年のまま
        (date(2026, 12, 23), "10/24", "2026-10-24"),  # ちょうど 60 日前
        (date(2026, 12, 23), "10/23", "2027-10-23"),  # 61 日前は、次に来る年
        (date(2026, 12, 23), "1/5", "2027-01-05"),
        (date(2027, 1, 5), "12/28", "2026-12-28"),  # 年明けに、前の年の暮れ
        (date(2026, 6, 1), "12/20", "2026-12-20"),  # 近い過去より、先の予定
        (date(2028, 3, 1), "2/29", "2028-02-29"),
        (date(2027, 10, 1), "2/29", "2028-02-29"),
    ],
)
def test_a_plan_keeps_the_last_60_days_and_otherwise_comes_next(
    today: date, text: str, expected: str
) -> None:
    assert parse_date_input(text, today, YearRule.PLAN) == expected


@pytest.mark.parametrize(
    "not_before, text, expected",
    [
        (date(2027, 1, 5), "12/28", "2027-12-28"),  # 開始より前にしない
        (date(2027, 1, 5), "1/5", "2027-01-05"),  # 開始と同じ日はよい
        (date(2026, 12, 1), "12/20", "2026-12-20"),
        (date(2026, 3, 1), "5/1", "2027-05-01"),  # 開始が古くても、60 日より前にしない
    ],
)
def test_a_plan_is_not_read_before_the_given_day(
    not_before: date, text: str, expected: str
) -> None:
    today = date(2026, 12, 23)
    assert parse_date_input(text, today, YearRule.PLAN, not_before) == expected


@pytest.mark.parametrize(
    "today, text, expected",
    [
        (date(2027, 1, 5), "12/28", "2026-12-28"),
        (date(2027, 1, 5), "1/5", "2027-01-05"),  # 今日は今年
        (date(2027, 1, 5), "1/6", "2026-01-06"),
        (date(2026, 12, 23), "3/1", "2026-03-01"),
        (date(2029, 1, 5), "2/29", "2028-02-29"),
    ],
)
def test_a_past_date_is_the_latest_one_up_to_today(
    today: date, text: str, expected: str
) -> None:
    assert parse_date_input(text, today, YearRule.PAST) == expected


def test_this_year_never_moves_the_year() -> None:
    assert parse_date_input("10/01", TODAY, YearRule.THIS_YEAR) == "2026-10-01"
    assert parse_date_input("12/31", TODAY, YearRule.THIS_YEAR) == "2026-12-31"


def test_a_full_date_never_rolls() -> None:
    assert parse_date_input("2026-10-01", TODAY, YearRule.PLAN) == "2026-10-01"


@pytest.mark.parametrize(
    "text", ["", "abc", "2026-1", "10/", "13/01", "1032", "2026-02-30", "10-15"]
)
def test_unreadable_dates_are_none(text: str) -> None:
    assert parse_date_input(text, TODAY, YearRule.PLAN) is None


def test_leap_day_needs_a_leap_year() -> None:
    assert parse_date_input("2/29", date(2027, 10, 1), YearRule.THIS_YEAR) is None
    assert parse_date_input("2/29", date(2026, 10, 1), YearRule.PLAN) is None
    assert parse_date_input("2/29", date(2027, 10, 1), YearRule.PAST) is None


@pytest.mark.parametrize(
    "today, next_monday",
    [
        (date(2026, 10, 12), date(2026, 10, 19)),  # 月曜は +7 日
        (date(2026, 10, 14), date(2026, 10, 19)),  # 水曜
        (date(2026, 10, 18), date(2026, 10, 19)),  # 日曜は翌日
    ],
)
def test_shortcut_dates(today: date, next_monday: date) -> None:
    dates = shortcut_dates(today)
    assert list(dates) == list(SHORTCUT_LABELS)
    assert dates["today"] == today
    assert dates["tomorrow"] == date.fromordinal(today.toordinal() + 1)
    assert dates["next-monday"] == next_monday


@pytest.mark.parametrize(
    "text, expected",
    [
        ("9", "09:00"),
        ("17", "17:00"),
        ("930", "09:30"),
        ("0930", "09:30"),
        ("1730", "17:30"),
        ("9:30", "09:30"),
        ("09:05", "09:05"),
        (" 9 ", "09:00"),
    ],
)
def test_parse_time_input_reads_the_short_forms(text: str, expected: str) -> None:
    assert parse_time_input(text) == expected


@pytest.mark.parametrize(
    "text", ["", "abc", "24", "24:00", "9:60", "975", "9:5", "12345", "9:3:0"]
)
def test_unreadable_times_are_none(text: str) -> None:
    assert parse_time_input(text) is None


def test_full_width_digits_and_symbols_are_read_like_half_width() -> None:
    assert parse_date_input("１０/１５", TODAY, YearRule.PLAN) == "2026-10-15"
    assert parse_date_input("１０１５", TODAY, YearRule.PLAN) == "2026-10-15"
    assert (
        parse_date_input("２０２６－１０－１５", TODAY, YearRule.PLAN) == "2026-10-15"
    )
    assert parse_time_input("９３０") == "09:30"
    assert parse_time_input("１０：３０") == "10:30"
    assert parse_time_input("２４：００") is None


@pytest.mark.parametrize(
    "start, end, expected",
    [
        ("12/28", "1/3", ("2026-12-28", "2027-01-03")),  # 年をまたぐ
        ("1/2", "1/3", ("2027-01-02", "2027-01-03")),
        ("12/1", "12/5", ("2026-12-01", "2026-12-05")),
        ("12/1", "12/1", ("2026-12-01", "2026-12-01")),
        ("10/26", "10/10", ("2026-10-26", "2026-10-10")),  # 打ち間違いは逆のまま
        ("2026-12-28", "6/26", ("2026-12-28", "2027-06-26")),  # ちょうど 180 日
        ("2026-12-28", "6/27", ("2026-12-28", "2026-06-27")),  # 181 日
        ("2027-12-28", "2/29", ("2027-12-28", "2028-02-29")),
        ("2025-03-01", "3/5", ("2025-03-01", "2025-03-05")),  # 開始の年に合わせる
        ("12/28", "2026-01-03", ("2026-12-28", "2026-01-03")),  # 年つきは動かさない
        ("", "1/3", (None, "2027-01-03")),
        ("12/28", "abc", ("2026-12-28", None)),
        ("9999-12-31", "1/3", ("9999-12-31", "9999-01-03")),
    ],
)
def test_a_range_reads_the_end_from_the_start(
    start: str, end: str, expected: tuple[str | None, str | None]
) -> None:
    assert parse_date_range(start, end, date(2026, 12, 24)) == expected
