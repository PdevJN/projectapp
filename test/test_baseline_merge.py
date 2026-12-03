"""ベースライン(要望 164)の 3 者マージと切り出し。"""

from copy import deepcopy
from datetime import date, datetime

import pytest

from projectapp.extract import extract
from projectapp.merge import THEIRS, merge_projects
from projectapp.models import Baseline, BaselineSpan, Project, Section, Task

pytestmark = pytest.mark.smoke

SPAN = BaselineSpan(datetime(2026, 10, 5, 9), datetime(2026, 10, 7, 18))


def base_project() -> Project:
    a = Task("設計", planned_start=datetime(2026, 10, 5, 9), id="a")
    b = Task("実装", planned_start=datetime(2026, 10, 8, 9), id="b")
    return Project(
        "demo", base_date=date(2026, 10, 5), sections=[Section("開発", [a, b], id="s")]
    )


def with_baseline(project: Project, minute: int) -> Project:
    copy = deepcopy(project)
    copy.baseline = Baseline(datetime(2026, 12, 1, 10, minute), {"a": SPAN, "b": SPAN})
    return copy


def test_one_side_change_is_taken() -> None:
    base = base_project()
    theirs = with_baseline(base, 30)
    result = merge_projects(base, deepcopy(base), theirs)
    assert result.project.baseline == theirs.baseline
    assert result.conflicts == []


def test_both_sides_changed_is_a_conflict() -> None:
    base = base_project()
    ours, theirs = with_baseline(base, 30), with_baseline(base, 45)
    result = merge_projects(base, ours, theirs)
    conflict = next(c for c in result.conflicts if c.field == "ベースライン")
    assert conflict.ours == "12/01 10:30 に保存・2 件"
    assert conflict.theirs == "12/01 10:45 に保存・2 件"
    assert result.project.baseline == ours.baseline
    chosen = merge_projects(base, ours, theirs, {conflict.id: THEIRS})
    assert chosen.project.baseline == theirs.baseline


def test_merged_baseline_drops_deleted_tasks() -> None:
    base = with_baseline(base_project(), 30)
    theirs = deepcopy(base)
    theirs.sections[0].tasks = [t for t in theirs.sections[0].tasks if t.id != "b"]
    result = merge_projects(base, deepcopy(base), theirs)
    assert result.project.baseline is not None
    assert set(result.project.baseline.spans) == {"a"}


def test_extract_moves_the_spans_of_moved_tasks() -> None:
    project = with_baseline(base_project(), 30)
    done = extract(project, ["b"], "子")
    assert done.child.baseline == Baseline(datetime(2026, 12, 1, 10, 30), {"b": SPAN})
    assert done.parent.baseline == Baseline(datetime(2026, 12, 1, 10, 30), {"a": SPAN})


def test_extract_without_a_moved_span_gives_the_child_none() -> None:
    project = base_project()
    project.baseline = Baseline(datetime(2026, 12, 1, 10, 30), {"a": SPAN})
    done = extract(project, ["b"], "子")
    assert done.child.baseline is None
    assert done.parent.baseline == project.baseline
