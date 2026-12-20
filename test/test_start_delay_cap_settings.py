"""着工遅れの日数の上限と仕切り直しの提案の設定(要望 166): 保存と読み込み・古いファイル・不正な値・設定ファイル。"""

import json
from dataclasses import replace

import pytest

from projectapp.forms import build_start_delay
from projectapp.merge import SETTING_LABELS
from projectapp.models import (
    MAX_START_DELAY_CAP,
    MIN_START_DELAY_CAP,
    DelayKind,
    Project,
    ReferenceMode,
    RefStartDelay,
    StartDelaySettings,
    StartDelayStyle,
    Task,
    TaskKind,
)
from projectapp.settings_io import apply_import, build_settings, parse_settings
from projectapp.start_delay import reference_delay_tip
from projectapp.storage import dumps_project, parse_project
from test_reference_storage import VALUE  # 参照の値の見本


def test_the_defaults_have_no_cap_and_propose() -> None:
    settings = Project("p").start_delay
    assert (settings.cap, settings.propose) == (0, True)
    assert (MIN_START_DELAY_CAP, MAX_START_DELAY_CAP) == (10, 365)


def test_the_cap_and_propose_round_trip() -> None:
    project = Project("p", start_delay_cap=60, start_delay_propose=False)
    raw = json.loads(dumps_project(project))
    assert (raw["start_delay_cap"], raw["start_delay_propose"]) == (60, False)
    assert parse_project(dumps_project(project), "p").start_delay == project.start_delay


def test_an_old_file_without_the_keys_gets_the_defaults() -> None:
    raw = json.loads(dumps_project(Project("p")))
    raw["version"] = 26
    del raw["start_delay_cap"], raw["start_delay_propose"]
    loaded = parse_project(json.dumps(raw), "p")
    assert (loaded.start_delay_cap, loaded.start_delay_propose) == (0, True)


@pytest.mark.parametrize(
    ("key", "bad"),
    [
        ("start_delay_cap", 9),
        ("start_delay_cap", 366),
        ("start_delay_cap", -1),
        ("start_delay_cap", 10.5),
        ("start_delay_cap", True),
        ("start_delay_cap", None),
        ("start_delay_propose", "yes"),
        ("start_delay_propose", 1),
    ],
)
def test_a_bad_value_is_rejected(key: str, bad: object) -> None:
    raw = json.loads(dumps_project(Project("p")))
    raw[key] = bad
    with pytest.raises(ValueError):
        parse_project(json.dumps(raw), "p")


def test_a_capped_snapshot_delay_round_trips_and_old_ones_are_not_capped() -> None:
    delays = (RefStartDelay(DelayKind.UNSTARTED, 30, "移行", True),)
    snapshot_task = Task(
        "基盤",
        kind=TaskKind.REFERENCE,
        ref_project="基盤",
    )
    project = Project("p", reference_mode=ReferenceMode.SNAPSHOT, tasks=[snapshot_task])
    snapshot_task.ref_snapshot = replace(VALUE, start_delays=delays)
    raw = json.loads(dumps_project(project))
    loaded = parse_project(json.dumps(raw), "p")
    assert loaded.tasks[0].ref_snapshot.start_delays == delays  # type: ignore[union-attr]
    del raw["tasks"][0]["ref_snapshot"]["start_delays"][0]["capped"]
    raw["version"] = 26
    old = parse_project(json.dumps(raw), "p")
    assert old.tasks[0].ref_snapshot.start_delays[0].capped is False  # type: ignore[union-attr]


def test_the_reference_tip_shows_a_plus_for_a_capped_delay() -> None:
    tip = reference_delay_tip([RefStartDelay(DelayKind.UNSTARTED, 30, "移行", True)])
    assert "未着手 +30+日 移行" in tip


def test_build_start_delay_reads_the_cap() -> None:
    assert build_start_delay(True, "both", 0, "#7e57c2", 60, False) == (
        StartDelaySettings(True, StartDelayStyle.BOTH, 0, "#7e57c2", 60, False)
    )
    assert (
        build_start_delay(True, "both", 0, "#7e57c2", None).cap == 0
    )  # 空欄は上限なし


@pytest.mark.parametrize("bad", [5, 366, 10.5, -1, True])
def test_build_start_delay_rejects_a_bad_cap(bad: object) -> None:
    with pytest.raises(ValueError, match="日数の上限"):
        build_start_delay(True, "both", 0, "#7e57c2", bad)


def test_the_settings_file_carries_and_applies_the_cap() -> None:
    source = Project("入", start_delay_cap=90, start_delay_propose=False)
    incoming = parse_settings(json.dumps(build_settings(source)))
    assert incoming.start_delay_cap_given is True
    result = apply_import(Project("現"), incoming, {"project"}, set())
    assert (result.project.start_delay_cap, result.project.start_delay_propose) == (
        90,
        False,
    )


def test_an_old_settings_file_keeps_the_current_cap() -> None:
    data = build_settings(Project("入"))
    del data["start_delay_cap"], data["start_delay_propose"]
    incoming = parse_settings(json.dumps(data))
    assert incoming.start_delay_cap_given is False
    current = Project("現", start_delay_cap=30, start_delay_propose=False)
    result = apply_import(current, incoming, {"project"}, set())
    assert (result.project.start_delay_cap, result.project.start_delay_propose) == (
        30,
        False,
    )


def test_the_merge_labels_name_the_new_items() -> None:
    assert SETTING_LABELS["start_delay_cap"] == "着工遅れの日数の上限"
    assert SETTING_LABELS["start_delay_propose"] == "仕切り直しの提案"
