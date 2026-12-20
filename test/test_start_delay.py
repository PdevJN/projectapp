"""着工遅れ・停止の判定(要望 161)。2026-10-05 は月曜。"""

from collections.abc import Callable
from datetime import date, datetime, time, timedelta

import pytest

from projectapp.models import (
    Actual,
    Assignee,
    Member,
    WorkDay,
    Project,
    Section,
    Status,
    Task,
    TaskKind,
)
from projectapp.start_delay import (
    DelayKind,
    StartDelay,
    chip_texts,
    missed_workdays,
    reschedule_day,
    reschedule_target,
    start_delays,
)
from projectapp.timeline import Schedule, is_workday

NO_HOLIDAYS: dict[date, str] = {}


def delays(
    task: Task,
    now: datetime,
    *,
    grace: int = 0,
    holidays: dict[date, str] | None = None,
    others: list[Task] | None = None,
) -> list[StartDelay]:
    project = Project(
        "p",
        start_delay_grace=grace,
        sections=[Section("s", [*(others or []), task])],
    )
    h = holidays or NO_HOLIDAYS
    return start_delays(task, project, h, Schedule(project, h), now)


def task(
    start: datetime, *actuals: Actual, status: Status = Status.NOT_STARTED
) -> Task:
    return Task(
        "設計",
        planned_start=start,
        planned_end=start + timedelta(days=2),
        status=status,
        actuals=list(actuals),
    )


def day(n: int, hour: int = 9) -> datetime:
    """10/5(月)を n=0 とした日の hour 時。"""
    return datetime(2026, 10, 5, hour) + timedelta(days=n)


def open_rule(holidays: dict[date, str]) -> Callable[[date], bool]:
    return lambda d: is_workday(d, holidays)


# --- missed_workdays ---


def test_missed_workdays_counts_only_workdays_in_the_range() -> None:
    fri, mon = date(2026, 10, 2), date(2026, 10, 5)
    count = missed_workdays
    rule = open_rule(NO_HOLIDAYS)
    assert count(fri, mon, rule, include_first=True, include_last=False) == 1
    assert count(fri, mon, rule, include_first=False, include_last=False) == 0
    assert count(fri, mon, rule, include_first=True, include_last=True) == 2


def test_missed_workdays_skips_holidays_and_is_zero_for_a_reversed_range() -> None:
    holidays = {date(2026, 10, 6): "休"}
    mon, wed = date(2026, 10, 5), date(2026, 10, 7)
    rule = open_rule(holidays)
    assert missed_workdays(mon, wed, rule, include_first=True, include_last=False) == 1
    assert missed_workdays(wed, mon, rule, include_first=True, include_last=True) == 0


# --- 着工 ---


def test_a_start_one_workday_late_is_a_start_delay() -> None:
    result = delays(task(day(0, 12), Actual(day(1), day(1, 12))), day(3))
    assert result == [StartDelay(DelayKind.START, day(0, 12), day(1), 1)]


def test_a_start_on_the_planned_day_is_not_a_delay_even_if_the_time_is_later() -> None:
    assert delays(task(day(0, 9), Actual(day(0, 15), day(0, 17))), day(3)) == []


def test_a_weekend_start_picked_up_on_monday_is_not_a_delay() -> None:
    saturday = datetime(2026, 10, 3, 9)
    assert delays(task(saturday, Actual(day(0), day(0, 12))), day(3)) == []


def test_friday_to_monday_counts_one_workday() -> None:
    friday = datetime(2026, 10, 2, 9)
    result = delays(task(friday, Actual(day(0), day(0, 12))), day(3))
    assert [(d.kind, d.days) for d in result] == [(DelayKind.START, 1)]


def test_a_holiday_is_not_counted() -> None:
    holidays = {date(2026, 10, 6): "休"}
    result = delays(task(day(0), Actual(day(2), day(2, 12))), day(4), holidays=holidays)
    assert [(d.kind, d.days) for d in result] == [(DelayKind.START, 1)]


def test_the_grace_must_be_exceeded() -> None:
    late_one = task(day(0), Actual(day(1), day(1, 12)))
    assert delays(late_one, day(3), grace=1) == []
    late_two = task(day(0), Actual(day(2), day(2, 12)))
    assert [d.days for d in delays(late_two, day(4), grace=1)] == [2]


def test_a_predecessor_pushes_the_start_so_the_count_begins_there() -> None:
    first = Task(
        "先行",
        planned_start=day(0),
        planned_end=day(2, 15),
        planned_end_manual=True,
    )
    second = task(day(0), Actual(day(3), day(3, 12)))
    second.predecessors = [first.id]
    result = delays(second, day(5), others=[first])
    # 先行の完了(10/7)から数えるので、10/5 からの 3 日ではなく 1 日
    assert [(d.kind, d.days) for d in result] == [(DelayKind.START, 1)]


# --- 未着手 ---


def test_an_unstarted_task_past_its_start_is_a_delay_that_runs_until_now() -> None:
    result = delays(task(day(0)), day(2, 10))
    assert result == [StartDelay(DelayKind.UNSTARTED, day(0), day(2, 10), 2, True)]


def test_today_is_not_counted_for_an_unstarted_task() -> None:
    assert delays(task(day(0)), day(0, 15)) == []
    assert [d.days for d in delays(task(day(0)), day(1, 9))] == [1]


@pytest.mark.parametrize("status", [Status.RUNNING, Status.PAUSED, Status.DONE])
def test_other_statuses_without_actuals_are_not_unstarted(status: Status) -> None:
    assert delays(task(day(0), status=status), day(4)) == []


# --- 停止 ---


def test_a_missed_workday_between_intervals_is_a_stop() -> None:
    result = delays(
        task(day(0), Actual(day(0), day(0, 12)), Actual(day(2), day(2, 12))), day(3)
    )
    assert result == [StartDelay(DelayKind.STOP, day(0, 12), day(2), 1)]


def test_the_next_day_is_not_a_stop() -> None:
    result = delays(
        task(day(0), Actual(day(0), day(0, 12)), Actual(day(1), day(1, 12))), day(3)
    )
    assert result == []


def test_a_weekend_between_intervals_is_not_a_stop() -> None:
    result = delays(
        task(day(0), Actual(day(-3), day(-3, 12)), Actual(day(0), day(0, 12))), day(3)
    )
    assert [d.kind for d in result] == []


def test_a_paused_task_is_stopped_until_now() -> None:
    result = delays(
        task(day(0), Actual(day(0), day(0, 12)), status=Status.PAUSED), day(3, 10)
    )
    assert result == [StartDelay(DelayKind.STOP, day(0, 12), day(3, 10), 2, True)]


def test_a_running_task_with_a_closed_interval_is_not_stopped() -> None:
    result = delays(
        task(day(0), Actual(day(0), day(0, 12)), status=Status.RUNNING), day(3, 10)
    )
    assert result == []


def test_overlapping_or_reversed_intervals_do_not_raise_or_stop() -> None:
    reversed_ = task(day(0), Actual(day(2), day(2, 12)), Actual(day(0), day(0, 12)))
    assert [d.kind for d in delays(reversed_, day(3)) if d.kind is DelayKind.STOP] == []
    overlap = task(day(0), Actual(day(0), day(2)), Actual(day(1), day(1, 12)))
    assert [d.kind for d in delays(overlap, day(3)) if d.kind is DelayKind.STOP] == []


def test_a_start_delay_and_a_stop_can_both_be_reported() -> None:
    result = delays(
        task(day(0), Actual(day(1), day(1, 12)), Actual(day(3), day(3, 12))), day(5)
    )
    assert [d.kind for d in result] == [DelayKind.START, DelayKind.STOP]


# --- 対象外 ---


def test_a_checkpoint_has_no_delay() -> None:
    checkpoint = Task("節目", kind=TaskKind.CHECKPOINT, deadline=day(0))
    assert delays(checkpoint, day(4)) == []


def test_a_task_without_a_start_has_no_delay() -> None:
    assert delays(Task("日付なし"), day(4)) == []


# --- チップの文言 ---


def test_the_chip_texts_name_each_kind() -> None:
    result = chip_texts(
        [
            StartDelay(DelayKind.START, day(0, 12), day(2), 2),
            StartDelay(DelayKind.STOP, day(3, 12), day(5), 1),
            StartDelay(DelayKind.STOP, day(6, 12), day(8, 10), 1, True),
        ]
    )
    assert [(kind, text) for kind, text, _ in result] == [
        (DelayKind.START, "着工 +2日"),
        (DelayKind.STOP, "停止 +2日"),
    ]
    assert "10/05" in result[0][2] and "10/07" in result[0][2]
    assert result[1][2].count("\n") == 1  # 停止は区間ごとに 1 行
    assert "(今)" in result[1][2]


def test_the_unstarted_chip() -> None:
    [(kind, text, tip)] = chip_texts(
        [StartDelay(DelayKind.UNSTARTED, day(0), day(2, 10), 2, True)]
    )
    assert (kind, text) == (DelayKind.UNSTARTED, "未着手 +2日")
    assert "10/05" in tip


def test_reversed_intervals_use_the_earliest_start_for_the_start_delay() -> None:
    """手で編集したファイルで実績が逆順でも、最初の着手は一番早い開始(予定どおりなら遅れなし)。"""
    reversed_ = task(day(0), Actual(day(4), day(4, 12)), Actual(day(0), day(0, 12)))
    assert [
        d.kind for d in delays(reversed_, day(6)) if d.kind is DelayKind.START
    ] == []


# --- 個人の稼働日の上書き(要望 162) ---


def delays_with(
    members: list[Member], task: Task, now: datetime
) -> list[tuple[DelayKind, int]]:
    project = Project(
        "p", members=members, start_delay_grace=0, sections=[Section("s", [task])]
    )
    result = start_delays(
        task, project, NO_HOLIDAYS, Schedule(project, NO_HOLIDAYS), now
    )
    return [(d.kind, d.days) for d in result]


def crewed(start: datetime, names: list[str], *actuals: Actual) -> Task:
    t = task(start, *actuals)
    t.assignees = [Assignee(n) for n in names]
    return t


def off(*days: date) -> list[WorkDay]:
    return [WorkDay(d) for d in days]


def test_a_members_day_off_is_not_counted() -> None:
    member = Member("田中", work_days=off(date(2026, 10, 6)))
    t = crewed(day(0), ["田中"], Actual(day(2), day(2, 12)))
    assert delays_with([member], t, day(4)) == [(DelayKind.START, 1)]


def test_a_member_working_on_saturday_counts_it() -> None:
    sat = date(2026, 10, 10)
    member = Member("田中", work_days=[WorkDay(sat, time(9), time(17))])
    t = crewed(datetime(2026, 10, 9, 9), ["田中"], Actual(day(7), day(7, 12)))
    assert delays_with([member], t, day(9)) == [(DelayKind.START, 2)]
    assert delays_with([], t, day(9)) == [(DelayKind.START, 1)]


def test_a_day_counts_when_any_assignee_works() -> None:
    tanaka = Member("田中", work_days=off(date(2026, 10, 6)))
    suzuki = Member("鈴木")
    t = crewed(day(0), ["田中", "鈴木"], Actual(day(2), day(2, 12)))
    assert delays_with([tanaka, suzuki], t, day(4)) == [(DelayKind.START, 2)]


def test_a_day_when_every_assignee_is_off_is_not_counted() -> None:
    tanaka = Member("田中", work_days=off(date(2026, 10, 6)))
    suzuki = Member("鈴木", work_days=off(date(2026, 10, 6)))
    t = crewed(day(0), ["田中", "鈴木"], Actual(day(2), day(2, 12)))
    assert delays_with([tanaka, suzuki], t, day(4)) == [(DelayKind.START, 1)]


def test_a_task_without_assignees_uses_the_project_workdays() -> None:
    member = Member("田中", work_days=off(date(2026, 10, 6)))
    t = task(day(0), Actual(day(2), day(2, 12)))
    assert delays_with([member], t, day(4)) == [(DelayKind.START, 2)]


def test_an_assignee_missing_from_the_member_list_uses_the_project_workdays() -> None:
    t = crewed(day(0), ["不明"], Actual(day(2), day(2, 12)))
    assert delays_with([], t, day(4)) == [(DelayKind.START, 2)]


def test_the_crew_of_each_week_decides_the_workdays() -> None:
    tanaka = Member("田中", work_days=off(date(2026, 10, 6)))
    suzuki = Member("鈴木")
    t = crewed(day(0), ["田中", "鈴木"], Actual(day(2), day(2, 12)))
    t.weekly_crew = [[Assignee("田中")], [Assignee("鈴木")]]
    # 第 1 週の担当は田中だけ: 10/6 は休みで数えない
    assert delays_with([tanaka, suzuki], t, day(4)) == [(DelayKind.START, 1)]


def test_a_stop_and_an_unstarted_task_also_use_personal_workdays() -> None:
    member = Member("田中", work_days=off(date(2026, 10, 7)))
    stopped = crewed(
        day(0), ["田中"], Actual(day(0), day(0, 12)), Actual(day(3), day(3, 12))
    )
    assert delays_with([member], stopped, day(4)) == [(DelayKind.STOP, 1)]
    waiting = crewed(day(0), ["田中"])
    assert delays_with([member], waiting, day(3)) == [(DelayKind.UNSTARTED, 2)]


@pytest.mark.parametrize(
    ("color", "text"),
    [
        ("#7e57c2", "#fff"),  # 既定の紫
        ("#000000", "#fff"),
        ("#1565c0", "#fff"),  # 濃い青
        ("#ffffff", "#212121"),  # 文字と同じ白
        ("#fdd835", "#212121"),  # 黄
        ("#80deea", "#212121"),  # 水色
        ("#FFFFFF", "#212121"),  # 大文字
    ],
)
def test_the_chip_text_contrasts_with_the_color(color: str, text: str) -> None:
    """チップの文字色は、地の色とのコントラストが高いほう(要望 174)。"""
    from projectapp.start_delay import chip_style, chip_text_color

    assert chip_text_color(color) == text
    assert f"color: {text};" in chip_style(color)


# --- 日数の上限と仕切り直しの提案(要望 166) ---


def capped_project(*tasks: Task, cap: int = 10, **settings: object) -> Project:
    return Project(
        "p",
        start_delay_cap=cap,
        sections=[Section("s", list(tasks))],
        **settings,  # type: ignore[arg-type]
    )


def capped_delays(task: Task, project: Project, now: datetime) -> list[StartDelay]:
    return start_delays(task, project, NO_HOLIDAYS, Schedule(project, NO_HOLIDAYS), now)


def test_missed_workdays_stops_counting_past_the_limit() -> None:
    rule = open_rule(NO_HOLIDAYS)
    first, last = date(2020, 1, 1), date(2026, 1, 1)
    full = missed_workdays(first, last, rule, include_first=True, include_last=False)
    assert full > 1000
    assert (
        missed_workdays(
            first, last, rule, include_first=True, include_last=False, limit=10
        )
        == 11
    )
    # 上限に届かなければ、そのままの数
    assert (
        missed_workdays(
            first, last, rule, include_first=True, include_last=False, limit=5000
        )
        == full
    )


def test_a_delay_over_the_cap_is_marked_and_shown_with_a_plus() -> None:
    late = task(day(-30))  # 未着手のまま 30 日前(稼働日 20 日)
    project = capped_project(late)
    [found] = capped_delays(late, project, day(0))
    assert (found.days, found.capped) == (10, True)
    assert chip_texts([found])[0][1] == "未着手 +10+日"


def test_a_delay_within_the_cap_is_counted_as_before() -> None:
    late = task(day(-3))  # 10/2(金)から 10/5(月): 1 稼働日
    project = capped_project(late)
    [found] = capped_delays(late, project, day(0))
    assert found.capped is False
    assert found.days == delays(late, day(0))[0].days


def test_no_cap_counts_every_day() -> None:
    late = task(day(-30))
    [found] = capped_delays(late, capped_project(late, cap=0), day(0))
    assert found.capped is False
    assert found.days == 20  # 9/5(土)〜10/2(金)の稼働日


def test_a_grace_above_the_cap_still_hides_and_shows_correctly() -> None:
    """猶予(30)が上限(10)より大きくても、猶予との比較は本当の日数で行い、表示は上限で止める。"""
    short = task(day(-14))  # 10 稼働日: 猶予内
    long = task(day(-60))  # 42 稼働日: 猶予を超える
    project = capped_project(short, long, start_delay_grace=30)
    assert capped_delays(short, project, day(0)) == []
    [found] = capped_delays(long, project, day(0))
    assert (found.days, found.capped) == (10, True)


def test_stopped_chips_add_a_plus_when_any_stop_is_capped() -> None:
    paused = task(
        day(-40),
        Actual(day(-40), day(-40, 12)),
        status=Status.PAUSED,
    )
    project = capped_project(paused)
    found = capped_delays(paused, project, day(0))
    assert [d.kind for d in found] == [DelayKind.STOP]
    assert chip_texts(found)[0][1] == "停止 +10+日"


def test_the_reschedule_target_is_the_oldest_capped_unstarted_task() -> None:
    newer = Task("新しい", planned_start=day(-30))
    older = Task("古い", planned_start=day(-60))
    short = Task("短い", planned_start=day(-2))  # 上限内
    began = Task(
        "着工済み",
        planned_start=day(-90),
        status=Status.PAUSED,
        actuals=[Actual(day(-50), day(-50, 12))],
    )
    project = capped_project(newer, older, short, began)
    found = reschedule_target(
        project, NO_HOLIDAYS, Schedule(project, NO_HOLIDAYS), day(0)
    )
    assert found is not None and found[0] is older


def test_a_tie_goes_to_the_upper_row() -> None:
    first = Task("上", planned_start=day(-30))
    second = Task("下", planned_start=day(-30))
    project = capped_project(first, second)
    found = reschedule_target(
        project, NO_HOLIDAYS, Schedule(project, NO_HOLIDAYS), day(0)
    )
    assert found is not None and found[0] is first


@pytest.mark.parametrize(
    "settings",
    [
        {"cap": 0},
        {"start_delay_propose": False},
        {"start_delay_enabled": False},
    ],
)
def test_no_reschedule_is_proposed_when_it_is_off(settings: dict) -> None:
    project = capped_project(Task("古い", planned_start=day(-60)), **settings)
    schedule = Schedule(project, NO_HOLIDAYS)
    assert reschedule_target(project, NO_HOLIDAYS, schedule, day(0)) is None


def test_the_reschedule_day_skips_to_the_next_workday() -> None:
    plain = Task("設計", planned_start=day(-60))
    project = capped_project(plain)
    sat = day(5).date()
    assert (
        reschedule_day(plain, project, NO_HOLIDAYS, day(-60).date(), sat)
        == day(7).date()
    )  # 土 → 月
    assert (
        reschedule_day(plain, project, NO_HOLIDAYS, day(-60).date(), day(1).date())
        == day(1).date()
    )
