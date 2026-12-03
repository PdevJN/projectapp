"""元の計画(ベースライン。要望 164)の作成と、表示に使う判定・文言。NiceGUI に依存しない。"""

from collections.abc import Collection
from datetime import date, datetime, time, timedelta

from projectapp.models import Baseline, BaselineSpan, Project, TaskKind
from projectapp.timeline import Schedule


def take(project: Project, schedule: Schedule, now: datetime) -> Baseline:
    """今の日程からベースラインを作る。通常タスクで、開始と棒の右端が決まるものだけ。"""
    spans: dict[str, BaselineSpan] = {}
    for task in project.all_tasks():
        if task.kind is not TaskKind.NORMAL:
            continue
        start, end = schedule.start(task), schedule.bar_end(task)
        if start is not None and end is not None:
            spans[task.id] = BaselineSpan(start, end)
    return Baseline(now.replace(second=0, microsecond=0), spans)


def prune(value: Baseline | None, ids: Collection[str]) -> Baseline | None:
    """ids にないタスクの分を捨てる。"""
    if value is None:
        return None
    keep = set(ids)
    return Baseline(value.taken_at, {k: v for k, v in value.spans.items() if k in keep})


def last_day(end: datetime) -> date:
    """完了の日。0 時ちょうどは前日まで。"""
    return (
        (end - timedelta(microseconds=1)).date()
        if end.time() == time(0)
        else end.date()
    )


def differs(span: BaselineSpan, start: datetime | None, end: datetime | None) -> bool:
    """今の日程が元と違うか(開始か右端のどちらかが違えば真)。"""
    return span.start != start or span.end != end


def _md(day: date) -> str:
    return f"{day.month:02d}/{day.day:02d}"


def tooltip(span: BaselineSpan, end: datetime | None) -> str:
    """元の棒のホバー。差は完了の日の暦日の差。"""
    text = f"元の計画 {_md(span.start.date())}〜{_md(last_day(span.end))}"
    if end is None:
        return text
    days = (last_day(end) - last_day(span.end)).days
    if days == 0:
        return f"{text}(完了は同じ)"
    return f"{text}(今は完了が {days:+d}日)"


def summary(value: Baseline | None) -> str:
    """マージの競合・確認に出す要約。"""
    if value is None:
        return "なし"
    at = value.taken_at
    return f"{at.month:02d}/{at.day:02d} {at:%H:%M} に保存・{len(value.spans)} 件"
