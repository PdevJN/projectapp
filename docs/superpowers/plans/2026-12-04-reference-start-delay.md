# 参照行の着工遅れのチップ(要望 167) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ガントチャートの参照行に、参照先で今も続いている着工遅れ(未着手・停止)の件数を`着工遅れ n件`のチップで出し、スナップショットにも保存する。

**Architecture:** 参照値`ReferenceValue`に`start_delays`(種類・日数・タスク名)を足し、`compute_reference`が参照先自身の設定で`start_delay.start_delays`を当てて埋める。スナップショットは`asdict`でそのまま書き出され、`storage._reference_value`が検査して読む(`version` 26)。描画は`gantt.py`の`reference_chips`・`reference_text`で、文言とホバーは`start_delay.py`の純粋関数で作る。

**Tech Stack:** Python 3.13・NiceGUI(`nicegui.testing.User`)・pytest

**Spec:** `docs/superpowers/specs/2026-12-04-reference-start-delay-design.md`

## Global Constraints

- ファイル形式は`version` 26(`FORMAT_VERSION = 26`)。キーのない古いスナップショットは`start_delays`を空で読む
- 数えるのは今も続いている(`ongoing`)着工遅れだけ。参照先自身の設定(表示・猶予日数・稼働日)で判定し、参照先の表示がオフなら空
- 日数の多い順(同じ日数はタスクの並び順。安定ソート)
- チップの文言は`着工遅れ n件`、ホバーの 1 行目は`未着手 a・停止 b`(0 の種類は書かない)、続けて`未着手 +5日 設計レビュー`の 1 件 1 行、10 件を超えた分は`ほか n 件`
- 出さない: 参照元の表示がオフ・表し方が`帯だけ`・プレビュー(`options.read_only`)・0 件・参照値がない
- 用語: `遅延`は赤の意味では使わない。チップの色は参照元の`project.start_delay_color`
- 実装の完了時: `uv run pytest -m smoke`(失敗したときに限り`uv run pytest -n auto`)→ `uvx ruff check`・`uvx ruff format src test`→ `uvx ty check src`(既存の ty の指摘 9 件は対象外)

## Review Focus

- 参照先のタスク名に改行・`・`などが入っている → ホバーの 1 行が崩れても画面は落ちない(名前はそのまま出す)。Task 3 のテストで改行を含む名前を確かめる
- スナップショットの`start_delays`が`null` → 空として読む(古いファイル・手で消したファイル)。Task 2 のテストで確かめる
- 参照先の着工遅れが 10 件ちょうど → `ほか`の行を出さない。11 件で`ほか 1 件`。Task 3 のテストで確かめる
- 参照元が`チップだけ`の設定 → 出す(`帯だけ`だけが出さない)。Task 3 のテストで確かめる
- 参照先が見つからない(`ref.value is None`) → 着工遅れのチップは出さず、落ちない。Task 3 のテストで確かめる
- 名前欄の警告(`show_alerts`)がオフ → 着工遅れのチップは出る(`show_alerts`に連動させない)。Task 3 のテストで確かめる
- スナップショットの方式で、保存した値に着工遅れがあり今の参照先にない → 保存した値のチップを出し、`古い`の印が付く(`same_as`)。Task 1 のテストで`same_as`を確かめる

---

### Task 1: 参照値に着工遅れを持たせ、`compute_reference`で算出する

**Files:**
- Modify: `src/projectapp/models.py`(`DelayKind`を移す・`RefStartDelay`を足す・`ReferenceValue.start_delays`)
- Modify: `src/projectapp/start_delay.py`(`DelayKind`の定義を消し、models から import する)
- Modify: `src/projectapp/reference.py:33-79`(`compute_reference`)
- Test: `test/test_reference_start_delay.py`(新規)

**Interfaces:**
- Consumes: なし(`start_delay.start_delays(task, project, holidays, schedule, now) -> list[StartDelay]`は既存)
- Produces:
  - `projectapp.models.DelayKind`(`StrEnum`。`START = "start"`・`UNSTARTED = "unstarted"`・`STOP = "stop"`)。`projectapp.start_delay.DelayKind`としても import できる(同じ物)
  - `projectapp.models.RefStartDelay`(`@dataclass(frozen=True)`。`kind: DelayKind`・`days: int`・`task: str`)
  - `ReferenceValue.start_delays: tuple[RefStartDelay, ...] = ()`(最後のフィールド)

- [ ] **Step 1: 失敗するテストを書く**

`test/test_reference_start_delay.py`:

```python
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


def test_same_as_compares_the_start_delays() -> None:
    value = ReferenceValue(start_delays=(RefStartDelay(DelayKind.STOP, 2, "移行"),))
    assert not value.same_as(ReferenceValue())
    assert value.same_as(replace(value, taken_at=NOW))
```

- [ ] **Step 2: 失敗を確かめる**

Run: `uv run pytest test/test_reference_start_delay.py -q`
Expected: FAIL(`ImportError: cannot import name 'DelayKind' from 'projectapp.models'`)

- [ ] **Step 3: `models.py`に`DelayKind`・`RefStartDelay`を足す**

`class ReferenceValue`の直前に置く:

```python
class DelayKind(StrEnum):
    """着工遅れ・停止の種類(要望 161)。判定は`start_delay.py`。"""

    START = "start"  # 着手済みで、開始が予定より遅れた
    UNSTARTED = "unstarted"  # 開始予定を過ぎても着手していない
    STOP = "stop"  # 実績の区間の間に、作業のなかった稼働日がある・一時停止のまま


@dataclass(frozen=True)
class RefStartDelay:
    """参照先で今も続いている着工遅れ 1 件(要望 167)。スナップショットにも保存する。"""

    kind: DelayKind  # UNSTARTED か STOP(続いている着工遅れは、この 2 つだけ)
    days: int  # 稼働日数
    task: str  # 参照先のタスク名
```

`ReferenceValue`の`warned`の後ろに足す:

```python
    start_delays: tuple[RefStartDelay, ...] = (
        ()
    )  # 参照先で今も続いている着工遅れ。日数の多い順。参照先自身の設定で判定する(要望 167)
```

- [ ] **Step 4: `start_delay.py`の`DelayKind`を models から読む**

`class DelayKind(StrEnum): ...`(3 行の値を含む)を消し、import を次にする(`StrEnum`の import は、ほかで使っていなければ消す):

```python
from projectapp.models import DelayKind, Project, Status, Task, TaskKind
```

- [ ] **Step 5: `compute_reference`で算出する**

`reference.py`の import に`from projectapp.models import RefStartDelay`(既存の models の import にまとめる)と`from projectapp.start_delay import start_delays`を足す。`compute_reference`の`overloads = ...`の前に:

```python
    delays = (
        sorted(
            (
                RefStartDelay(delay.kind, delay.days, task.name)
                for task in tasks
                if task.kind is TaskKind.NORMAL and task.status is not Status.DONE
                for delay in start_delays(task, project, holidays, schedule, now)
                if delay.ongoing
            ),
            key=lambda d: -d.days,
        )
        if project.start_delay_enabled
        else []
    )  # ダッシュボードの`_start_delay_rows`と同じ数え方(要望 167)
```

`return ReferenceValue(...)`に`start_delays=tuple(delays),`を足す。

- [ ] **Step 6: 通ることを確かめる**

Run: `uv run pytest test/test_reference_start_delay.py test/test_reference.py test/test_start_delay.py test/test_dashboard_start_delay.py -q`
Expected: PASS

- [ ] **Step 7: コミット**

```bash
git add src/projectapp/models.py src/projectapp/start_delay.py src/projectapp/reference.py test/test_reference_start_delay.py
git commit -m "feat: 参照値に参照先の今も続く着工遅れを持たせる(要望 167)"
```

---

### Task 2: スナップショットに保存する(`version` 26)

**Files:**
- Modify: `src/projectapp/models.py:13`(`FORMAT_VERSION = 26`と、コメントの末尾に`、26: スナップショットの着工遅れ ref_snapshot.start_delays`)
- Modify: `src/projectapp/storage.py:1047-1100`(`_reference_value`)
- Modify: `.claude/spec/project-files.md`・`.claude/spec/implementation.md:11`・`CLAUDE.md`(版数 26 とスナップショットの`start_delays`。Step 6)
- Modify: 版数のテスト 9 か所(`test/test_reference_storage.py:44`・`test/test_summary.py:113`・`test/test_actual_time.py:130`・`test/test_storage.py:1582,1667,2373,2431`・`test/test_baseline_storage.py:34`・`test/test_start_delay_settings.py:39`)
- Test: `test/test_reference_storage.py`(追記)

**Interfaces:**
- Consumes: `RefStartDelay`・`DelayKind`・`ReferenceValue.start_delays`(Task 1)
- Produces: なし(読み書きだけ)

- [ ] **Step 1: 失敗するテストを書く**

`test/test_reference_storage.py`の import に`DelayKind`・`RefStartDelay`を足し、末尾に追記:

```python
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
    assert raw["version"] == 26
    assert raw["tasks"][0]["ref_snapshot"]["start_delays"] == [
        {"kind": "unstarted", "days": 5, "task": "設計レビュー"},
        {"kind": "stop", "days": 2, "task": "移行"},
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
```

(`replace`は`from dataclasses import replace`を import に足す。)

- [ ] **Step 2: 失敗を確かめる**

Run: `uv run pytest test/test_reference_storage.py -q`
Expected: FAIL(版数が 25・読み込みで`start_delays`が空のまま・拒否されない)

- [ ] **Step 3: 版数を上げ、読み込みを足す**

`models.py`: `FORMAT_VERSION = 26`、コメントの末尾`25: ベースライン baseline`の後ろに`、26: スナップショットの着工遅れ ref_snapshot.start_delays`。

`storage.py`の`_reference_value`の前に:

```python
REF_DELAY_KINDS = {DelayKind.UNSTARTED.value, DelayKind.STOP.value}


def _ref_start_delays(raw: Any) -> tuple[RefStartDelay, ...]:
    """スナップショットの着工遅れ(要望 167)。null・キーなし(version 25 以前)は空。形が崩れていれば ValueError。"""
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ValueError("スナップショットの着工遅れが正しくありません")
    found: list[RefStartDelay] = []
    for item in raw:
        if not isinstance(item, dict):
            raise ValueError("スナップショットの着工遅れが正しくありません")
        kind, days, task = item.get("kind"), item.get("days"), item.get("task")
        if (
            kind not in REF_DELAY_KINDS
            or isinstance(days, bool)
            or not isinstance(days, int)
            or days < 1
            or not isinstance(task, str)
        ):
            raise ValueError(f"スナップショットの着工遅れが正しくありません: {item!r}")
        found.append(RefStartDelay(DelayKind(kind), days, task))
    return tuple(found)
```

`_reference_value`の`return ReferenceValue(...)`に`start_delays=_ref_start_delays(raw.get("start_delays")),`を足す。`storage.py`の models の import に`DelayKind`・`RefStartDelay`を足す。

- [ ] **Step 4: 版数のテスト 9 か所を 26 にする**

Run: `sed -i '' 's/FORMAT_VERSION == 25/FORMAT_VERSION == 26/' test/test_reference_storage.py test/test_summary.py test/test_actual_time.py test/test_storage.py test/test_baseline_storage.py test/test_start_delay_settings.py && grep -rn "FORMAT_VERSION == 2" test`
Expected: すべて`26`

- [ ] **Step 5: 通ることを確かめる**

Run: `uv run pytest test/test_reference_storage.py test/test_storage.py test/test_summary.py test/test_actual_time.py test/test_baseline_storage.py test/test_start_delay_settings.py test/test_merge.py test/test_settings_io.py -q`
Expected: PASS

- [ ] **Step 6: 仕様と文書に版数 26 を反映する**

`grep -n "ref_snapshot\|スナップショット" .claude/spec/project-files.md`で項を探し、その末尾に`version 26 で着工遅れ(start_delays。kind は unstarted/stop・days は 1 以上・task は名前。キーなし・null は空。不正なら拒否)を足した`を足す。`.claude/spec/implementation.md:11`と`CLAUDE.md`の`現在 25`を`現在 26`にし、`implementation.md`には`26 でスナップショットの start_delays〔参照先の着工遅れ。要望 167〕を、`を足す。

- [ ] **Step 7: コミット**

```bash
git add src/projectapp/models.py src/projectapp/storage.py test .claude/spec CLAUDE.md
git commit -m "feat: スナップショットに参照先の着工遅れを保存する(version 26。要望 167)"
```

---

### Task 3: 参照行のチップとホバー

**Files:**
- Modify: `src/projectapp/start_delay.py`(`reference_delay_tip`を足す)
- Modify: `src/projectapp/gantt.py:4087-4160`(`reference_chips`・`reference_text`、`reference_start_delays`を足す)
- Modify: `.claude/spec/gantt.md`(着工遅れの段落の末尾に、参照行のチップの一文。Step 9)
- Test: `test/test_reference_start_delay.py`(純粋関数を追記)・`test/test_reference_start_delay_view.py`(新規)

**Interfaces:**
- Consumes: `RefStartDelay`・`DelayKind`・`ReferenceValue.start_delays`(Task 1)
- Produces:
  - `start_delay.reference_delay_tip(delays: Sequence[RefStartDelay]) -> str`
  - `start_delay.REFERENCE_TIP_ROWS = 10`
  - `GanttChart.reference_start_delays(value: ReferenceValue) -> tuple[RefStartDelay, ...]`(出さない条件なら空)
  - マーカー`ref-start-delay-{key}-{ti}`

- [ ] **Step 1: 純粋関数の失敗するテストを書く**

`test/test_reference_start_delay.py`の import に`from projectapp.start_delay import REFERENCE_TIP_ROWS, reference_delay_tip`を足し、追記:

```python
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
```

- [ ] **Step 2: 失敗を確かめる**

Run: `uv run pytest test/test_reference_start_delay.py -q`
Expected: FAIL(`ImportError: cannot import name 'reference_delay_tip'`)

- [ ] **Step 3: `reference_delay_tip`を書く**

`start_delay.py`(`chip_texts`の後ろ。import に`from collections.abc import Sequence`と models の`RefStartDelay`を足す):

```python
REFERENCE_TIP_ROWS = 10  # 参照行のホバーに 1 件ずつ出す数。超えた分は「ほか n 件」
DELAY_LABELS = {DelayKind.UNSTARTED: "未着手", DelayKind.STOP: "停止"}


def reference_delay_tip(delays: Sequence[RefStartDelay]) -> str:
    """参照行の`着工遅れ n件`のホバー(要望 167)。内訳(0 の種類は書かない)、続けて 1 件 1 行。"""
    breakdown = "・".join(
        f"{label} {count}"
        for kind, label in DELAY_LABELS.items()
        if (count := sum(1 for d in delays if d.kind is kind))
    )
    lines = [breakdown] + [
        f"{DELAY_LABELS.get(d.kind, d.kind.value)} +{d.days}日 {d.task}"
        for d in delays[:REFERENCE_TIP_ROWS]
    ]
    if len(delays) > REFERENCE_TIP_ROWS:
        lines.append(f"ほか {len(delays) - REFERENCE_TIP_ROWS} 件")
    return "\n".join(lines)
```

- [ ] **Step 4: 純粋関数のテストが通ることを確かめる**

Run: `uv run pytest test/test_reference_start_delay.py -q`
Expected: PASS

- [ ] **Step 5: 描画の失敗するテストを書く**

`test/test_reference_start_delay_view.py`(新規):

```python
"""参照行の着工遅れのチップ(要望 167)。"""

from dataclasses import replace
from datetime import date, datetime

from nicegui import ui
from nicegui.testing import User

from projectapp.gantt import GanttChart, ViewOptions
from projectapp.models import (
    DelayKind,
    Project,
    RefStartDelay,
    ReferenceMode,
    ReferenceValue,
    StartDelayStyle,
    Task,
    TaskKind,
)
from projectapp.reference import Reference
from test_gantt import Recorder, tooltips_targeting

VALUE = ReferenceValue(
    planned_start=datetime(2026, 10, 5, 9),
    planned_end=datetime(2026, 10, 16, 17),
    progress=45,
    warned=1,
    start_delays=(
        RefStartDelay(DelayKind.UNSTARTED, 5, "設計レビュー"),
        RefStartDelay(DelayKind.STOP, 4, "移行\n第 2 期"),
    ),
)
MARK = "ref-start-delay-top-0"


def mount(
    value: ReferenceValue,
    *,
    mode: ReferenceMode = ReferenceMode.LIVE,
    options: ViewOptions | None = None,
    **settings: object,
) -> None:
    ref = Task("基盤開発", id="ref", kind=TaskKind.REFERENCE, ref_project="基盤")
    project = Project(
        "p",
        base_date=date(2026, 10, 1),
        reference_mode=mode,
        tasks=[ref],
        **settings,  # type: ignore[arg-type]
    )
    refs = {"ref": Reference(value, "", mode)}

    @ui.page("/")
    def index() -> None:
        chart = GanttChart(
            project,
            {},
            Recorder().actions,
            now=lambda: datetime(2026, 10, 8),
            references=lambda: refs,
        )
        if options is not None:
            chart.options = options
        chart.build()


async def test_the_chip_counts_the_delays_with_a_tip(user: User) -> None:
    mount(VALUE)
    await user.open("/")
    await user.should_see("着工遅れ 2件")
    chip = user.find(marker=MARK).elements.pop()
    assert "#7e57c2" in chip._style["background"]  # 参照元の設定の色(既定は紫)
    tip = tooltips_targeting(chip)[0]
    assert tip.split("\n")[:2] == ["未着手 1・停止 1", "未着手 +5日 設計レビュー"]
    assert "移行\n第 2 期" in tip  # 改行を含む名前でも落ちない


async def test_a_snapshot_shows_the_saved_delays(user: User) -> None:
    mount(replace(VALUE, taken_at=datetime(2026, 10, 7)), mode=ReferenceMode.SNAPSHOT)
    await user.open("/")
    await user.should_see("着工遅れ 2件")


async def test_the_chip_uses_the_referring_projects_color(user: User) -> None:
    mount(VALUE, start_delay_color="#00897b")
    await user.open("/")
    await user.should_see(marker=MARK)
    assert "#00897b" in user.find(marker=MARK).elements.pop()._style["background"]


async def test_chip_only_style_still_shows_it(user: User) -> None:
    mount(VALUE, start_delay_style=StartDelayStyle.CHIP)
    await user.open("/")
    await user.should_see(marker=MARK)


async def test_hidden_when_turned_off(user: User) -> None:
    mount(VALUE, start_delay_enabled=False)
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    await user.should_not_see(marker=MARK)


async def test_hidden_for_band_only(user: User) -> None:
    mount(VALUE, start_delay_style=StartDelayStyle.BAND)
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    await user.should_not_see(marker=MARK)


async def test_hidden_without_delays(user: User) -> None:
    mount(replace(VALUE, start_delays=()))
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    await user.should_not_see(marker=MARK)
    tip = tooltips_targeting(user.find(marker="bar-top-0").elements.pop())[0]
    assert "着工遅れ" not in tip


async def test_hidden_in_the_preview(user: User) -> None:
    mount(VALUE, options=ViewOptions(read_only=True))
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    await user.should_not_see(marker=MARK)


async def test_missing_reference_has_no_chip(user: User) -> None:
    ref = Task("基盤開発", id="ref", kind=TaskKind.REFERENCE, ref_project="基盤")
    project = Project("p", base_date=date(2026, 10, 1), tasks=[ref])
    refs = {"ref": Reference(None, "見つかりません")}

    @ui.page("/")
    def index() -> None:
        GanttChart(
            project,
            {},
            Recorder().actions,
            now=lambda: datetime(2026, 10, 8),
            references=lambda: refs,
        ).build()

    await user.open("/")
    await user.should_see("(参照先が見つかりません)")
    await user.should_not_see(marker=MARK)


async def test_shown_even_when_alerts_are_off(user: User) -> None:
    mount(VALUE, options=ViewOptions(show_alerts=False))
    await user.open("/")
    await user.should_see(marker=MARK)
    await user.should_not_see(marker="ref-warning-top-0")


async def test_the_band_tip_has_a_count_line(user: User) -> None:
    mount(VALUE)
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    lines = tooltips_targeting(user.find(marker="bar-top-0").elements.pop())[0].split(
        "\n"
    )
    assert lines[lines.index("警告 1 件") + 1] == "着工遅れ 2 件"
```

- [ ] **Step 6: 失敗を確かめる**

Run: `uv run pytest test/test_reference_start_delay_view.py -q`
Expected: FAIL(`着工遅れ 2件`が見つからない)。出さない条件のテストは通ってよい

- [ ] **Step 7: `gantt.py`に描画を足す**

import: models から`RefStartDelay`、`projectapp.start_delay`の import に`reference_delay_tip`を足す。`reference_chips`の前に:

```python
    def reference_start_delays(self, value: ReferenceValue) -> tuple[RefStartDelay, ...]:
        """参照行に出す、参照先の着工遅れ(要望 167)。参照元の表示がオフ・帯だけ・プレビューなら空。"""
        if (
            not self.project.start_delay_enabled
            or self.project.start_delay_style is StartDelayStyle.BAND
            or self.options.read_only
        ):
            return ()
        return value.start_delays
```

`reference_chips`の`負荷`のチップの後ろ・進捗 % の前に:

```python
        delays = self.reference_start_delays(value)
        if delays:
            ui.label(f"着工遅れ {len(delays)}件").style(
                f"{START_DELAY_CHIP_STYLE}; background: {self.project.start_delay_color}"
            ).tooltip(reference_delay_tip(delays)).mark(f"ref-start-delay-{key}-{ti}")
```

`reference_text`の`lines.append(f"警告 {value.warned} 件")`の後ろに:

```python
        if delays := self.reference_start_delays(value):
            lines.append(f"着工遅れ {len(delays)} 件")
```

- [ ] **Step 8: 通ることを確かめる**

Run: `uv run pytest test/test_reference_start_delay_view.py test/test_reference_start_delay.py test/test_start_delay_view.py -q && uv run pytest test/test_gantt.py -q -k reference`
Expected: PASS

- [ ] **Step 9: `gantt.md`に追記**

着工遅れの段落(`- 着工遅れ・停止(要望 161): ...`)の末尾に:

```
参照行(要望 167): 名前欄に`着工遅れ n件`のチップ(参照先で今も続いている未着手・停止の件数。参照先自身の設定で判定し、参照先の表示がオフなら 0。色は参照元の設定の色)を出し、ホバーに内訳`未着手 2・停止 1`と 1 件 1 行の`未着手 +5日 設計レビュー`(10 件まで。超えた分は`ほか n 件`)を出す。帯は出さない。参照元の表示がオフ・`帯だけ`・プレビュー・0 件では出さない。参照行の帯のホバーにも`着工遅れ n 件`の行を足す。スナップショットの方式では、撮った時点の値を出す
```

- [ ] **Step 10: コミット**

```bash
git add src/projectapp/start_delay.py src/projectapp/gantt.py .claude/spec/gantt.md test/test_reference_start_delay.py test/test_reference_start_delay_view.py
git commit -m "feat: 参照行に参照先の着工遅れのチップを出す(要望 167)"
```

---

### Task 4: 要望の状態を直し、全体を確かめる

**Files:**
- Modify: `docs/requests.md`(要望 167 の`### 状態`を`実装済み(PR #未定)。設計は docs/superpowers/specs/2026-12-04-reference-start-delay-design.md`)
- Modify: `docs/request-history.md`(要望 167 の行を、既存の行の形に合わせて足す)

**Interfaces:**
- Consumes: なし
- Produces: なし

- [ ] **Step 1: 要望の状態と実績を直す**

`docs/requests.md`の要望 167 の`未着手。`を`実装済み。設計は docs/superpowers/specs/2026-12-04-reference-start-delay-design.md`に、`docs/request-history.md`に既存の行の形で要望 167 を足す(`grep -n "164" docs/request-history.md`で形を見る)。

- [ ] **Step 2: 確かめる**

Run: `uv run pytest -m smoke -q`(失敗したときだけ`uv run pytest -n auto -q`)→ `uvx ruff check` → `uvx ruff format src test` → `uvx ty check src`
Expected: smoke PASS・ruff の指摘なし・ty は既存の 9 件だけ

- [ ] **Step 3: コミット**

```bash
git add docs/requests.md docs/request-history.md src test
git commit -m "docs: 要望 167 の状態を実装済みにする"
```
