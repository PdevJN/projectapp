import json
from dataclasses import replace
from datetime import datetime

import pytest

from projectapp.models import (
    FORMAT_VERSION,
    DelayKind,
    OverloadSpan,
    RefStartDelay,
    Project,
    ReferenceMode,
    ReferenceValue,
    Section,
    Status,
    Task,
    TaskKind,
)
from projectapp.storage import dumps_project, parse_project

VALUE = ReferenceValue(
    planned_start=datetime(2026, 9, 7, 9),
    planned_end=datetime(2026, 11, 20, 17),
    actual_start=datetime(2026, 9, 7, 10),
    actual_end=None,
    progress=45,
    finished=False,
    delayed=3,
    warned=2,
    peak_load=1.3,
    peak_member="田中",
    overloads=(
        OverloadSpan("田中", datetime(2026, 10, 1, 9), datetime(2026, 10, 3, 9), 1.3),
    ),
    taken_at=datetime(2026, 10, 25, 10),
)


def reference_task(**kwargs: object) -> Task:
    return Task(
        "基盤開発", id="ref", kind=TaskKind.REFERENCE, ref_project="基盤", **kwargs
    )  # type: ignore[arg-type]


def test_format_version_is_12() -> None:
    assert FORMAT_VERSION == 27


def test_a_reference_task_round_trips_with_its_snapshot() -> None:
    project = Project(
        "p",
        reference_mode=ReferenceMode.SNAPSHOT,
        sections=[Section("s", [reference_task(ref_snapshot=VALUE)])],
    )
    loaded = parse_project(dumps_project(project), "p")
    task = loaded.sections[0].tasks[0]
    assert loaded.reference_mode is ReferenceMode.SNAPSHOT
    assert (task.kind, task.ref_project, task.ref_snapshot) == (
        TaskKind.REFERENCE,
        "基盤",
        VALUE,
    )


def test_a_live_project_drops_the_snapshots_on_load() -> None:
    project = Project(
        "p",
        reference_mode=ReferenceMode.LIVE,
        tasks=[reference_task(ref_snapshot=VALUE)],
    )
    assert parse_project(dumps_project(project), "p").tasks[0].ref_snapshot is None


def test_an_old_file_reads_with_the_defaults() -> None:
    raw = json.loads(dumps_project(Project("p", tasks=[Task("a")])))
    raw["version"] = 10
    del raw["reference_mode"]
    for task in raw["tasks"]:
        del task["ref_project"], task["ref_snapshot"]
    loaded = parse_project(json.dumps(raw), "p")
    assert (
        loaded.reference_mode is ReferenceMode.LIVE
        and loaded.tasks[0].ref_project == ""
    )


def test_unused_fields_of_a_reference_task_are_emptied_on_load() -> None:
    task = reference_task(
        effort_hours=8.0, status=Status.RUNNING, progress=30, urls=[], category_id=None
    )
    loaded = parse_project(dumps_project(Project("p", tasks=[task])), "p").tasks[0]
    assert (
        loaded.effort_hours,
        loaded.status,
        loaded.progress,
        loaded.assignees,
        loaded.actuals,
    ) == (
        0.0,
        Status.NOT_STARTED,
        None,
        [],
        [],
    )


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda raw: raw["tasks"][0].update(ref_project=""), "参照先"),
        (lambda raw: raw["tasks"][0].update(ref_project=3), "参照先"),
        (lambda raw: raw["tasks"][0].update(ref_project="p"), "自分自身"),
        (lambda raw: raw.update(reference_mode="auto"), "参照の方式"),
        (
            lambda raw: raw["tasks"][0].update(ref_snapshot={"progress": "x"}),
            "スナップショット",
        ),
    ],
)
def test_invalid_references_are_rejected(change, message: str) -> None:
    project = Project(
        "p",
        reference_mode=ReferenceMode.SNAPSHOT,
        tasks=[reference_task(ref_snapshot=VALUE)],
    )
    raw = json.loads(dumps_project(project))
    change(raw)
    with pytest.raises(ValueError, match=message):
        parse_project(json.dumps(raw), "p")


def test_a_snapshot_without_warned_is_read_as_zero_and_a_bad_one_is_rejected() -> None:
    project = Project(
        "p",
        reference_mode=ReferenceMode.SNAPSHOT,
        sections=[Section("s", [reference_task(ref_snapshot=VALUE)])],
    )
    data = json.loads(dumps_project(project))
    snapshot = data["sections"][0]["tasks"][0]["ref_snapshot"]
    assert snapshot["warned"] == 2
    del snapshot["warned"]
    loaded = parse_project(json.dumps(data), "p")
    assert loaded.sections[0].tasks[0].ref_snapshot.warned == 0  # type: ignore[union-attr]
    for bad in (True, -1, 1.5, "2"):
        snapshot["warned"] = bad
        with pytest.raises(ValueError, match="警告の件数"):
            parse_project(json.dumps(data), "p")


DELAYS = (
    RefStartDelay(DelayKind.UNSTARTED, 5, "設計レビュー"),
    RefStartDelay(DelayKind.STOP, 2, "移行"),
)


def snapshot_raw() -> dict:
    project = Project(
        "p",
        reference_mode=ReferenceMode.SNAPSHOT,
        tasks=[reference_task(ref_snapshot=replace(VALUE, start_delays=DELAYS))],
    )
    return json.loads(dumps_project(project))


def test_the_start_delays_round_trip() -> None:
    raw = snapshot_raw()
    assert raw["version"] == 27
    assert raw["tasks"][0]["ref_snapshot"]["start_delays"] == [
        {"kind": "unstarted", "days": 5, "task": "設計レビュー", "capped": False},
        {"kind": "stop", "days": 2, "task": "移行", "capped": False},
    ]
    loaded = parse_project(json.dumps(raw), "p")
    assert loaded.tasks[0].ref_snapshot.start_delays == DELAYS  # type: ignore[union-attr]


def test_an_old_snapshot_reads_without_start_delays() -> None:
    for missing in ("delete", None):
        raw = snapshot_raw()
        raw["version"] = 25
        snapshot = raw["tasks"][0]["ref_snapshot"]
        if missing == "delete":
            del snapshot["start_delays"]
        else:
            snapshot["start_delays"] = None
        loaded = parse_project(json.dumps(raw), "p")
        assert loaded.tasks[0].ref_snapshot.start_delays == ()  # type: ignore[union-attr]


@pytest.mark.parametrize(
    "bad",
    [
        "x",
        [{"kind": "start", "days": 1, "task": "a"}],
        [{"kind": "late", "days": 1, "task": "a"}],
        [{"kind": "stop", "days": 0, "task": "a"}],
        [{"kind": "stop", "days": True, "task": "a"}],
        [{"kind": "stop", "days": 1.5, "task": "a"}],
        [{"kind": "stop", "days": 1, "task": 3}],
        [{"kind": "stop", "days": 1}],
        ["stop"],
    ],
)
def test_a_broken_start_delay_is_rejected(bad: object) -> None:
    raw = snapshot_raw()
    raw["tasks"][0]["ref_snapshot"]["start_delays"] = bad
    with pytest.raises(ValueError, match="着工遅れ"):
        parse_project(json.dumps(raw), "p")
