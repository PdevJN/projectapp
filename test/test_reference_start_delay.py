"""参照先の着工遅れ(要望 167): compute_reference の算出と same_as。"""

from dataclasses import replace
from datetime import datetime

from projectapp.models import (
    Actual,
    DelayKind,
    Project,
    RefStartDelay,
    ReferenceValue,
    Status,
    Task,
)
from projectapp.reference import compute_reference
from projectapp.start_delay import REFERENCE_TIP_ROWS, reference_delay_tip
from projectapp.start_delay import DelayKind as ReExported

NOW = datetime(2026, 10, 8, 10)  # 木曜


def D(month: int, day: int, hour: int = 9) -> datetime:
    return datetime(2026, month, day, hour)


def unstarted(name: str = "設計") -> Task:
    """10/5(月)開始の予定のまま未着手。今(10/8)までに 月・火・水 の 3 稼働日。"""
    return Task(name, planned_start=D(10, 5), effort_hours=8.0)


def paused(name: str = "移行") -> Task:
    """10/5 17 時で止まった一時停止。間の 火・水 の 2 稼働日。"""
    return Task(
        name,
        planned_start=D(10, 5),
        effort_hours=16.0,
        status=Status.PAUSED,
        actuals=[Actual(D(10, 5), D(10, 5, 17))],
    )


def late_but_started() -> Task:
    """着手は遅れたが、もう進んでいる(続いていないので数えない)。"""
    return Task(
        "過去",
        planned_start=D(10, 5),
        effort_hours=40.0,
        status=Status.RUNNING,
        actuals=[Actual(D(10, 7), None)],
    )


def test_delay_kind_is_shared_with_start_delay() -> None:
    assert ReExported is DelayKind


def test_ongoing_delays_are_listed_longest_first() -> None:
    project = Project("基盤", tasks=[paused(), unstarted(), late_but_started()])
    value = compute_reference(project, {}, NOW)
    assert value.start_delays == (
        RefStartDelay(DelayKind.UNSTARTED, 3, "設計"),
        RefStartDelay(DelayKind.STOP, 2, "移行"),
    )


def test_done_tasks_are_not_counted() -> None:
    done = replace(unstarted(), status=Status.DONE)
    assert compute_reference(Project("基盤", tasks=[done]), {}, NOW).start_delays == ()


def test_the_referenced_projects_own_grace_applies() -> None:
    project = Project("基盤", tasks=[unstarted()], start_delay_grace=3)
    assert compute_reference(project, {}, NOW).start_delays == ()
    project.start_delay_grace = 2
    assert len(compute_reference(project, {}, NOW).start_delays) == 1


def test_nothing_when_the_referenced_project_turns_it_off() -> None:
    project = Project("基盤", tasks=[unstarted()], start_delay_enabled=False)
    assert compute_reference(project, {}, NOW).start_delays == ()


def test_same_days_keep_the_task_order() -> None:
    project = Project("基盤", tasks=[unstarted("b"), unstarted("a")])
    names = [d.task for d in compute_reference(project, {}, NOW).start_delays]
    assert names == ["b", "a"]


def test_same_as_ignores_growing_days() -> None:
    """続いている間は日数が毎日増える。日数だけの違いで「古い」にしない。"""
    yesterday = ReferenceValue(
        start_delays=(
            RefStartDelay(DelayKind.STOP, 18, "移行"),
            RefStartDelay(DelayKind.UNSTARTED, 15, "設計"),
        )
    )
    today = ReferenceValue(
        start_delays=(
            RefStartDelay(DelayKind.STOP, 19, "移行"),
            RefStartDelay(DelayKind.UNSTARTED, 16, "設計"),
        )
    )
    assert yesterday.same_as(today)


def test_same_as_sees_a_changed_kind_or_task() -> None:
    value = ReferenceValue(start_delays=(RefStartDelay(DelayKind.STOP, 2, "移行"),))
    unstarted = ReferenceValue(
        start_delays=(RefStartDelay(DelayKind.UNSTARTED, 2, "移行"),)
    )
    other = ReferenceValue(start_delays=(RefStartDelay(DelayKind.STOP, 2, "設計"),))
    assert not value.same_as(unstarted)
    assert not value.same_as(other)


def test_the_referenced_project_grows_a_day_and_stays_the_same() -> None:
    project = Project("基盤", tasks=[paused(), unstarted()])
    first = compute_reference(project, {}, NOW)
    next_day = compute_reference(project, {}, datetime(2026, 10, 9, 10))
    assert first.start_delays != next_day.start_delays
    assert first.same_as(next_day)


def test_same_as_compares_the_start_delays() -> None:
    value = ReferenceValue(start_delays=(RefStartDelay(DelayKind.STOP, 2, "移行"),))
    assert not value.same_as(ReferenceValue())
    assert value.same_as(replace(value, taken_at=NOW))


def test_the_tip_has_the_breakdown_then_one_line_each() -> None:
    tip = reference_delay_tip(
        [
            RefStartDelay(DelayKind.UNSTARTED, 5, "設計レビュー"),
            RefStartDelay(DelayKind.STOP, 4, "移行"),
            RefStartDelay(DelayKind.UNSTARTED, 2, "API 実装"),
        ]
    )
    assert tip.split("\n") == [
        "未着手 2・停止 1",
        "未着手 +5日 設計レビュー",
        "停止 +4日 移行",
        "未着手 +2日 API 実装",
    ]


def test_a_kind_with_none_is_left_out_of_the_breakdown() -> None:
    tip = reference_delay_tip([RefStartDelay(DelayKind.STOP, 1, "a")])
    assert tip.split("\n")[0] == "停止 1"


def test_more_than_ten_are_folded() -> None:
    delays = [
        RefStartDelay(DelayKind.UNSTARTED, 1, f"t{n}")
        for n in range(REFERENCE_TIP_ROWS + 1)
    ]
    lines = reference_delay_tip(delays).split("\n")
    assert len(lines) == 1 + REFERENCE_TIP_ROWS + 1
    assert lines[-1] == "ほか 1 件"
    ten = reference_delay_tip(delays[:REFERENCE_TIP_ROWS]).split("\n")
    assert "ほか" not in ten[-1]
