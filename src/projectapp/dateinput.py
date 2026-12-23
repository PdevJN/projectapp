"""日付と時刻の入力の整形(省略形の読み取りと、ショートカットの日付)。NiceGUI に依存しない。"""

import re
import unicodedata
from datetime import date, timedelta
from enum import Enum, auto

DATE_FORMAT = "%Y-%m-%d"
SHORTCUT_LABELS = {"today": "今日", "tomorrow": "明日", "next-monday": "来週月"}
PLAN_PAST_DAYS = 60  # 予定の日付で、年を省いたときに過去として読む日数
RANGE_ROLL_DAYS = 180  # 期間の終了を翌年と読むのは、開始からこの日数まで(打ち間違いを長い期間にしない)


class YearRule(Enum):
    """年を省いた日付(`10/15`)の、年の決め方。"""

    THIS_YEAR = auto()  # 今年
    PLAN = auto()  # 60 日前より後で、最初に来る日(予定・締切)
    PAST = auto()  # 今日までで、いちばん近い日(実績)


def _make(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _month_day(
    today: date, month: int, day: int, rule: YearRule, not_before: date | None
) -> date | None:
    """年を省いた日付の年を、規則で決める。その年にない日(2/29)は、もう一方の候補の年で読む。"""
    if rule is YearRule.THIS_YEAR:
        return _make(today.year, month, day)
    if rule is YearRule.PAST:
        years = (today.year, today.year - 1)
        days = (_make(y, month, day) for y in years)
        return next((d for d in days if d is not None and d <= today), None)
    floor = today - timedelta(days=PLAN_PAST_DAYS)
    if not_before is not None:
        floor = max(floor, not_before)
    days = (_make(y, month, day) for y in (floor.year, floor.year + 1))
    return next((d for d in days if d is not None and d >= floor), None)


def parse_date_input(
    text: str, today: date, rule: YearRule, not_before: date | None = None
) -> str | None:
    """日付の省略形を `YYYY-MM-DD` にする。全角の数字・記号も読む。読めないとき、存在しない日付のときは None。
    not_before は PLAN だけで使い、年を省いた日付をその日より前に読まない。"""
    value = unicodedata.normalize("NFKC", text).strip()
    found: date | None
    if m := re.fullmatch(r"([0-9]{4})[-/]([0-9]{1,2})[-/]([0-9]{1,2})", value):
        found = _make(int(m[1]), int(m[2]), int(m[3]))
    elif m := re.fullmatch(r"([0-9]{4})([0-9]{2})([0-9]{2})", value):
        found = _make(int(m[1]), int(m[2]), int(m[3]))
    elif m := re.fullmatch(r"([0-9]{1,2})/([0-9]{1,2})", value):
        found = _month_day(today, int(m[1]), int(m[2]), rule, not_before)
    elif m := re.fullmatch(r"([0-9]{2})([0-9]{2})", value):
        found = _month_day(today, int(m[1]), int(m[2]), rule, not_before)
    else:
        return None
    return found.strftime(DATE_FORMAT) if found else None


def parse_date_range(
    start: str, end: str, today: date
) -> tuple[str | None, str | None]:
    """期間の両端を読む。開始は PLAN、年を省いた終了は開始と同じ年で読む。
    開始より前になるときは、翌年で RANGE_ROLL_DAYS に収まる場合だけ翌年にする。"""
    first = parse_date_input(start, today, YearRule.PLAN)
    if first is None:
        return None, parse_date_input(end, today, YearRule.PLAN)
    begins = date.fromisoformat(first)
    last = parse_date_input(end, begins, YearRule.THIS_YEAR)
    if (last is None or last < first) and begins.year < date.max.year:
        next_year = date(begins.year + 1, 1, 1)
        rolled = parse_date_input(end, next_year, YearRule.THIS_YEAR)
        limit = begins + timedelta(days=RANGE_ROLL_DAYS)
        if rolled is not None and begins <= date.fromisoformat(rolled) <= limit:
            last = rolled
    return first, last


def shortcut_dates(today: date) -> dict[str, date]:
    """ショートカットの日付。来週月は、今日が属する週(月曜始まり)の次の週の月曜。"""
    return {
        "today": today,
        "tomorrow": today + timedelta(days=1),
        "next-monday": today + timedelta(days=7 - today.weekday()),
    }


def parse_time_input(text: str) -> str | None:
    """時刻の省略形(`9`・`930`・`0930`・`9:30`)を `HH:MM` にする。全角も読む。読めないとき、範囲外のときは None。"""
    value = unicodedata.normalize("NFKC", text).strip()
    if m := re.fullmatch(r"([0-9]{1,2}):([0-9]{2})", value):
        hour, minute = int(m[1]), int(m[2])
    elif m := re.fullmatch(r"[0-9]{1,2}", value):
        hour, minute = int(value), 0
    elif m := re.fullmatch(r"([0-9]{1,2})([0-9]{2})", value):
        hour, minute = int(m[1]), int(m[2])
    else:
        return None
    if hour > 23 or minute > 59:
        return None
    return f"{hour:02d}:{minute:02d}"
