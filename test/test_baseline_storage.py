"""ベースライン(要望 164)の保存と読み込み。"""

import json
from datetime import date, datetime
from pathlib import Path

import pytest

from projectapp.models import (
    FORMAT_VERSION,
    Baseline,
    BaselineSpan,
    Project,
    Section,
    Task,
)
from projectapp.storage import dumps_project, load_project, parse_project, save_project

pytestmark = pytest.mark.smoke

SPAN = BaselineSpan(datetime(2026, 10, 5, 9), datetime(2026, 10, 7, 18))


def sample() -> Project:
    task = Task("設計", planned_start=datetime(2026, 10, 5, 9))
    project = Project(
        "demo", base_date=date(2026, 10, 5), sections=[Section("開発", [task])]
    )
    project.baseline = Baseline(datetime(2026, 12, 1, 10, 30), {task.id: SPAN})
    return project


def test_the_format_version_is_25() -> None:
    assert FORMAT_VERSION == 25


def test_roundtrip(tmp_path: Path) -> None:
    project = sample()
    save_project(project, tmp_path)
    loaded = load_project(tmp_path / "demo.json")
    assert loaded.baseline == project.baseline
    raw = json.loads((tmp_path / "demo.json").read_text(encoding="utf-8"))
    task_id = project.sections[0].tasks[0].id
    assert raw["baseline"] == {
        "taken_at": "2026-12-01T10:30:00",
        "spans": {
            task_id: {"start": "2026-10-05T09:00:00", "end": "2026-10-07T18:00:00"}
        },
    }


def test_no_baseline_is_saved_as_null() -> None:
    raw = json.loads(dumps_project(Project("demo")))
    assert raw["baseline"] is None
    assert parse_project(dumps_project(Project("demo")), "demo").baseline is None


def test_an_old_file_reads_as_no_baseline() -> None:
    raw = json.loads(dumps_project(sample()))
    raw["version"] = 24
    assert parse_project(json.dumps(raw), "demo").baseline is None


def test_unknown_ids_are_dropped_on_load() -> None:
    raw = json.loads(dumps_project(sample()))
    raw["baseline"]["spans"]["gone"] = {
        "start": "2026-10-05T09:00:00",
        "end": "2026-10-06T18:00:00",
    }
    loaded = parse_project(json.dumps(raw), "demo")
    assert loaded.baseline is not None
    assert "gone" not in loaded.baseline.spans
    assert len(loaded.baseline.spans) == 1


@pytest.mark.parametrize(
    "bad",
    [
        "x",
        {"taken_at": "x", "spans": {}},
        {"taken_at": "2026-12-01T10:30:00", "spans": []},
        {"taken_at": "2026-12-01T10:30:00+09:00", "spans": {}},
        {
            "taken_at": "2026-12-01T10:30:00",
            "spans": {
                "a": {"start": "2026-10-07T09:00:00", "end": "2026-10-05T09:00:00"}
            },
        },
        {
            "taken_at": "2026-12-01T10:30:00",
            "spans": {"a": {"start": "2026-10-05T09:00:00"}},
        },
    ],
)
def test_invalid_values_are_rejected(bad: object) -> None:
    raw = json.loads(dumps_project(sample()))
    raw["baseline"] = bad
    with pytest.raises((ValueError, KeyError, TypeError)):
        parse_project(json.dumps(raw), "demo")
