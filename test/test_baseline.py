"""ベースライン(要望 164)の純粋関数。"""

from datetime import date, datetime

import pytest

from projectapp import baseline
from projectapp.models import (
    Actual,
    Baseline,
    BaselineSpan,
    Project,
    Section,
    Status,
    Task,
    TaskKind,
)
from projectapp.timeline import Schedule

pytestmark = pytest.mark.smoke

BASE = date(2026, 10, 5)  # 月曜
NOW = datetime(2026, 12, 1, 10, 30, 45)


def project_of(*tasks: Task) -> Project:
    return Project("demo", base_date=BASE, sections=[Section("開発", list(tasks))])


def test_take_records_normal_tasks_with_their_effective_dates() -> None:
    first = Task(
        "設計",
        planned_start=datetime(2026, 10, 5, 9),
        planned_end=datetime(2026, 10, 7, 18),
    )
    second = Task(
        "実装",
        planned_start=datetime(2026, 10, 5, 9),
        planned_end=datetime(2026, 10, 6, 18),
        predecessors=[first.id],
    )
    point = Task("確認", kind=TaskKind.CHECKPOINT, deadline=datetime(2026, 10, 9))
    empty = Task("未定")  # 開始も完了もない
    project = project_of(first, second, point, empty)
    schedule = Schedule(project, {})
    taken = baseline.take(project, schedule, NOW)
    assert taken.taken_at == datetime(2026, 12, 1, 10, 30)  # 分まで
    assert set(taken.spans) == {first.id, second.id}
    assert taken.spans[second.id].start == schedule.start(
        second
    )  # 先行で押し出した開始
    assert taken.spans[second.id].end == schedule.bar_end(second)


def test_take_uses_the_bar_end_of_a_done_task() -> None:
    task = Task(
        "設計",
        planned_start=datetime(2026, 10, 5, 9),
        planned_end=datetime(2026, 10, 9, 18),
        status=Status.DONE,
        actuals=[Actual(datetime(2026, 10, 5, 9), datetime(2026, 10, 6, 12))],
    )
    project = project_of(task)
    schedule = Schedule(project, {})
    span = baseline.take(project, schedule, NOW).spans[task.id]
    assert span.end == datetime(2026, 10, 6, 12)
    assert not baseline.differs(span, schedule.start(task), schedule.bar_end(task))


def test_prune_drops_unknown_ids() -> None:
    span = BaselineSpan(datetime(2026, 10, 5, 9), datetime(2026, 10, 6, 18))
    value = Baseline(NOW, {"a": span, "b": span})
    assert baseline.prune(value, {"a"}) == Baseline(NOW, {"a": span})
    assert baseline.prune(None, {"a"}) is None


def test_differs_compares_start_and_end() -> None:
    span = BaselineSpan(datetime(2026, 10, 5, 9), datetime(2026, 10, 6, 18))
    assert not baseline.differs(span, span.start, span.end)
    assert baseline.differs(span, datetime(2026, 10, 5, 10), span.end)
    assert baseline.differs(span, span.start, datetime(2026, 10, 7, 18))
    assert baseline.differs(span, None, None)


def test_tooltip_shows_the_original_period_and_the_shift() -> None:
    span = BaselineSpan(datetime(2026, 10, 6, 9), datetime(2026, 10, 8, 18))
    assert (
        baseline.tooltip(span, datetime(2026, 10, 10, 18))
        == "元の計画 10/06〜10/08(今は完了が +2日)"
    )
    assert (
        baseline.tooltip(span, datetime(2026, 10, 7, 12))
        == "元の計画 10/06〜10/08(今は完了が -1日)"
    )
    assert (
        baseline.tooltip(span, datetime(2026, 10, 8, 9))
        == "元の計画 10/06〜10/08(完了は同じ)"
    )
    assert baseline.tooltip(span, None) == "元の計画 10/06〜10/08"


def test_midnight_end_counts_as_the_previous_day() -> None:
    assert baseline.last_day(datetime(2026, 10, 9, 0, 0)) == date(2026, 10, 8)
    assert baseline.last_day(datetime(2026, 10, 9, 0, 1)) == date(2026, 10, 9)
    span = BaselineSpan(datetime(2026, 10, 6, 9), datetime(2026, 10, 9, 0, 0))
    assert (
        baseline.tooltip(span, datetime(2026, 10, 8, 18))
        == "元の計画 10/06〜10/08(完了は同じ)"
    )


def test_summary_names_the_time_and_count() -> None:
    span = BaselineSpan(datetime(2026, 10, 5, 9), datetime(2026, 10, 6, 18))
    assert (
        baseline.summary(Baseline(datetime(2026, 12, 1, 10, 30), {"a": span}))
        == "12/01 10:30 に保存・1 件"
    )
    assert baseline.summary(None) == "なし"
