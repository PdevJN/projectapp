# 要望 169 段階 1: アサイン画面の試算の複数化 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** アサイン専用画面が、複数のタスクの試算を持ち、全タスクの割り当ての行をチャートに出し、確定で全タスクを 1 回の「元に戻す」にまとめて書き戻せるようにする(開く入口は ID の配列に統一するが、複数で開く画面上の入口は段階 3・4)。

**Architecture:** `AssignScreen`は`trials: dict[str, AssignTrial]`と`focus_id`を持つ。既存の`self.trial`・`self.plan`はフォーカス中のタスクを返すプロパティにして、約 40 か所の既存処理をそのまま使う。行のイベント(ドロップ・チップ・日ごと・範囲選択)は、受けたタスク id を`focus_on`でフォーカスにしてから既存の処理を呼ぶ。チャート用の複製(`trial_project`)は全タスク分を持つ。

**Tech Stack:** Python 3.13・NiceGUI(`nicegui.testing.User`)・pytest

**Spec:** `docs/superpowers/specs/2026-11-29-assign-multi-task-design.md`(この計画は「段階」の 1 を実装する。段階 2〜4 は別の計画)

## Global Constraints

- 言語は日本語(UI の文言・コメント・コミットメッセージ)。Python 3.13 以上
- ファイル形式は変えない(`version`は 24 のまま)。試算は保存しない
- 日時から位置への変換や日程計算は NiceGUI から切り離した純粋関数(`assign_trial.py`)に置く
- 実装の完了時: `uv run pytest -m smoke` → `uvx ruff check`・`uvx ruff format src test` → `uvx ty check src`(ty の既存の指摘は 9 件のまま増やさない)。smoke が失敗したときに限り全テスト`uv run pytest -n auto`
- コミットメッセージの末尾: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`
- マージは利用者の指示を待つ(PR を作って止まる)。ブランチは`feature/request-169-assign-multi`(`develop`向け)

## Review Focus

- 1 件で開いたときの動き・見た目が、これまでと変わらない(既存のアサイン画面のテストが、`on_confirm`の引数の変更以外は通る)
- 2 件で開いて、片方の行へドロップしたとき、もう片方の担当は変わらない
- 範囲選択(なぞり)が、別のタスクの行へまたがらない
- 確定で、変更のないタスクは書き戻さない/全部変更なしなら履歴に積まない/消えていたタスクがあっても、ほかは反映する
- 同じタスク id を 2 回渡しても、1 件として扱う(`trials`が id をキーにするため)

---

### Task 1: 複数タスクの試算の複製(`assign_trial.py`)

**Files:**
- Modify: `src/projectapp/assign_trial.py`(`hidden_ids`・`trial_project`の近く)
- Test: `test/test_assign_trial.py`

**Interfaces:**
- Consumes: 既存の`AssignTrial`・`start_trial`・`hidden_ids`・`trial_project`
- Produces:
  - `trials_hidden_ids(project: Project, trials: Sequence[AssignTrial]) -> frozenset[str]` 全試算の先行タスク id の和集合。試算のタスク自身は含めない
  - `trials_project(project: Project, trials: Sequence[AssignTrial]) -> Project` 全試算のタスクと、その先行だけを持つ複製。`trial_project(project, trial)`は`trials_project(project, [trial])`と同じ結果を返す(既存の呼び出しは変えない)

- [ ] **Step 1: 失敗するテストを書く**(`test/test_assign_trial.py`の末尾に足す。先頭の import に`trials_hidden_ids`・`trials_project`を足す)

```python
def chain_project() -> Project:
    return Project(
        "demo",
        base_date=date(2026, 10, 5),
        members=[Member("田中", 1.0)],
        sections=[],
        tasks=[
            Task("前", id="p", effort_hours=8.0),
            Task("一", id="a", predecessors=["p"]),
            Task("二", id="b", predecessors=["a"]),
            Task("別", id="c"),
        ],
    )


def test_trials_project_holds_every_trial_task_and_their_predecessors_once() -> None:
    base = chain_project()
    tasks = base.task_map()
    trials = [start_trial(tasks["a"]), start_trial(tasks["b"])]
    copy = trials_project(base, trials)
    ids = sorted(t.id for t in copy.all_tasks())
    assert ids == ["a", "b", "p"]  # a は試算でもあり b の先行でもあるが、1 件だけ
    assert trials_hidden_ids(base, trials) == frozenset({"p"})  # 試算のタスク自身は含めない
    assert sorted(t.id for t in base.all_tasks()) == ["a", "b", "c", "p"]  # 元は変えない


def test_trials_project_uses_each_trials_copy_not_the_originals() -> None:
    base = chain_project()
    trial = start_trial(base.task_map()["a"])
    trial.task.assignees = [Assignee("田中")]
    copy = trials_project(base, [trial])
    assert [x.name for x in copy.task_map()["a"].assignees] == ["田中"]
    assert base.task_map()["a"].assignees == []


def test_trial_project_is_the_single_trial_case_of_trials_project() -> None:
    base = chain_project()
    trial = start_trial(base.task_map()["b"])
    assert trial_project(base, trial) == trials_project(base, [trial])
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/test_assign_trial.py -q`
Expected: FAIL(`ImportError: cannot import name 'trials_hidden_ids'`)

- [ ] **Step 3: 実装する**(`assign_trial.py`の`hidden_ids`・`trial_project`を置き換える。先頭の import に`from collections.abc import Sequence`を足す)

```python
def trials_hidden_ids(project: Project, trials: Sequence[AssignTrial]) -> frozenset[str]:
    """日程の計算のために複製へ入れる先行タスクの id(たどれる限り。全試算の和集合)。描かない。
    試算のタスク自身は含めない。"""
    tasks = project.task_map()
    own = {trial.task.id for trial in trials}
    found: set[str] = set()
    stack = [pid for trial in trials for pid in trial.task.predecessors]
    while stack:
        pid = stack.pop()
        pred = tasks.get(pid)
        if pid in found or pid in own or pred is None:
            continue
        found.add(pid)
        stack.extend(pred.predecessors)
    return frozenset(found)


def hidden_ids(project: Project, trial: AssignTrial) -> frozenset[str]:
    return trials_hidden_ids(project, [trial])


def trials_project(project: Project, trials: Sequence[AssignTrial]) -> Project:
    """全試算のタスクと、その日程を決める先行タスクだけを持つプロジェクトの複製(ガントチャートの描画用)。

    先行タスクがないと、後続の開始・完了が求まらず、メインと違う描画になる。先行は`trials_hidden_ids`で描かない。
    元は変えない。"""
    copy = deepcopy(project)
    keep = trials_hidden_ids(project, trials)
    others = [task for task in copy.all_tasks() if task.id in keep]
    return replace(
        copy, tasks=[*(deepcopy(t.task) for t in trials), *others], sections=[]
    )


def trial_project(project: Project, trial: AssignTrial) -> Project:
    return trials_project(project, [trial])
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/test_assign_trial.py -q`
Expected: PASS(既存のテストも通る)

- [ ] **Step 5: コミット**

```bash
git add src/projectapp/assign_trial.py test/test_assign_trial.py
git commit -m "feat: アサイン試算の複製を、複数のタスクで作れるようにする(要望 169 段階 1)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 2: `AssignScreen`の状態を複数化する(フォーカス・タイトル)

**Files:**
- Modify: `src/projectapp/assign_screen.py`(`__init__`・`build`のタイトル・`refresh`)
- Test: `test/test_assign_screen.py`

**Interfaces:**
- Consumes: Task 1 の`trials_project`・`trials_hidden_ids`
- Produces(Task 3〜5 が使う):
  - `AssignScreen(project, tasks: Task | Sequence[Task], holidays, on_confirm: Callable[[list[AssignTrial]], object], *, now, name_width, fiscal_start_month)`
  - `screen.trials: dict[str, AssignTrial]`・`screen.plans: dict[str, CellPlan | None]`・`screen.focus_id: str`
  - `screen.trial`・`screen.plan`(フォーカス中を返す。`plan`は代入もできる)
  - `screen.focus_on(task_id: str | None) -> None` フォーカスを移す(`None`・同じ・未知の id は何もしない)
  - `screen.trials_project() -> Project` 全試算の複製
  - `screen.title_text() -> str` タイトルの文字

- [ ] **Step 1: 失敗するテストを書く**(`test/test_assign_screen.py`の末尾に足す。先頭の import に`Member`・`Membership`が既にあるか確認し、なければ足す)

```python
def two_task_project() -> Project:
    return Project(
        "demo",
        base_date=date(2026, 10, 5),
        members=[Member("田中", 1.0), Member("鈴木", 1.0)],
        tasks=[
            Task(
                "設計",
                id="a",
                planned_start=datetime(2026, 10, 6, 9),
                planned_end=datetime(2026, 10, 9, 12),
                assignees=[Assignee("田中")],
            ),
            Task(
                "実装",
                id="b",
                planned_start=datetime(2026, 10, 12, 9),
                planned_end=datetime(2026, 10, 16, 12),
                assignees=[Assignee("田中")],
            ),
        ],
    )


def mount_two_task_screen(
    confirmed: list[AssignTrial], screens: list[AssignScreen]
) -> None:
    @ui.page("/")
    def index() -> None:
        project = two_task_project()
        screen = AssignScreen(
            project, project.tasks, {}, on_confirm=confirmed.extend
        )
        screens.append(screen)
        ui.button("open", on_click=screen.open).mark("open-screen")


async def open_two_task_screen(
    user: User,
) -> tuple[AssignScreen, list[AssignTrial]]:
    confirmed: list[AssignTrial] = []
    screens: list[AssignScreen] = []
    mount_two_task_screen(confirmed, screens)
    await user.open("/")
    user.find(marker="open-screen").click()
    await user.should_see(marker="assign-screen")
    return screens[0], confirmed


async def test_two_tasks_open_with_the_first_as_the_focus(user: User) -> None:
    screen, _ = await open_two_task_screen(user)
    assert list(screen.trials) == ["a", "b"] and screen.focus_id == "a"
    assert screen.trial.task.id == "a" and screen.plan is screen.plans["a"]
    assert screen.title_text() == "設計(ほか 1 件)"


async def test_focus_on_switches_the_focus_and_resets_the_start_delay(
    user: User,
) -> None:
    screen, _ = await open_two_task_screen(user)
    screen.set_delay(3)
    screen.selection = ((0, None), (0, None))
    screen.focus_on(None)  # 何もしない
    screen.focus_on("zzz")  # 未知の id は何もしない
    assert screen.focus_id == "a" and screen.delay_days == 3
    screen.focus_on("b")
    assert screen.focus_id == "b" and screen.trial.task.id == "b"
    assert screen.delay_days == 0 and screen.selection is None
    assert screen.title_text() == "実装(ほか 1 件)"


async def test_one_task_title_has_no_suffix_and_duplicate_ids_collapse(
    user: User,
) -> None:
    project = two_task_project()
    screen = AssignScreen(
        project, [project.tasks[0], project.tasks[0]], {}, on_confirm=lambda _t: None
    )
    assert list(screen.trials) == ["a"] and screen.title_text() == "設計"
```

(`Assignee`・`Member`は`projectapp.models`から import する。)

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/test_assign_screen.py -q -k "two_tasks_open or focus_on or one_task_title"`
Expected: FAIL(`AssignScreen.__init__`が`task`を 1 件しか受けない・`focus_id`がない)

- [ ] **Step 3: 実装する**(`assign_screen.py`)

(a) import: `from collections.abc import Callable, Sequence`。`from projectapp.assign_trial import (...)`に`trials_hidden_ids`・`trials_project`を足す(`hidden_ids`・`trial_project`は、まだほかで使うので残す)。

(b) `__init__`の引数と状態を置き換える:

```python
    def __init__(
        self,
        project: Project,
        tasks: Task | Sequence[Task],
        holidays: dict[date, str],
        on_confirm: Callable[[list[AssignTrial]], object],
        *,
        now: Callable[[], datetime] = clock.now,
        name_width: int = DEFAULT_NAME_WIDTH_PX,
        fiscal_start_month: int = DEFAULT_FISCAL_START_MONTH,
    ) -> None:
        self.project = project
        self.holidays = holidays
        self.on_confirm = on_confirm
        self.now = now
        self.name_width = name_width
        self.fiscal_start_month = fiscal_start_month
        items = [tasks] if isinstance(tasks, Task) else list(tasks)
        assert items, "アサインするタスクがありません"
        self.trials: dict[str, AssignTrial] = {}
        for item in items:  # 同じ id は 1 件にする
            self.trials.setdefault(item.id, start_trial(item))
        self.focus_id = items[0].id
        self.plans: dict[str, CellPlan | None] = {
            tid: cell_plan(project, trial.task, holidays)
            for tid, trial in self.trials.items()
        }
        self.title_label: ui.label | None = None
```

元の`self.trial = start_trial(task)`と`self.plan: CellPlan | None = cell_plan(...)`の 2 行は削除する。

(c) クラスに追加(`open`の前):

```python
    @property
    def trial(self) -> AssignTrial:
        """フォーカス中のタスクの試算。"""
        return self.trials[self.focus_id]

    @property
    def plan(self) -> CellPlan | None:
        return self.plans[self.focus_id]

    @plan.setter
    def plan(self, value: CellPlan | None) -> None:
        self.plans[self.focus_id] = value

    def trials_project(self) -> Project:
        """全タスクの試算を持つ、描画用のプロジェクトの複製。"""
        return trials_project(self.project, list(self.trials.values()))

    def title_text(self) -> str:
        extra = len(self.trials) - 1
        name = self.trial.task.name
        return f"{name}(ほか {extra} 件)" if extra else name

    def focus_on(self, task_id: str | None) -> None:
        """行のイベントを受けたタスクをフォーカスにする。開始が遅れたときの仮定と範囲選択は、フォーカスごとなので捨てる。"""
        if task_id is None or task_id == self.focus_id or task_id not in self.trials:
            return
        self.focus_id = task_id
        self.selection = None
        self.rate_target = None
        self.delay_days = 0
        if self.delay_input is not None:
            self.delay_input.set_value(0)  # 変更の通知は`set_delay`が同じ値として何もしない
        self.refresh()
```

(d) `build`のタイトル: `ui.label(self.trial.task.name)...mark("assign-task-title")`を`self.title_label = ui.label(self.title_text())...`に変える(`.classes`・`.style`・`.mark`の連鎖はそのまま)。`refresh`の末尾に`if self.title_label is not None: self.title_label.set_text(self.title_text())`を足す。

(e) `build`のチャート: `trial_project(self.project, self.trial)`→`self.trials_project()`、`excluded=hidden_ids(self.project, self.trial)`→`excluded=trials_hidden_ids(self.project, list(self.trials.values()))`。`refresh`の`trial = trial_project(self.project, self.trial)`→`trial = self.trials_project()`。`burn_row`・`render_shortage`・`render_required_rate`・`compare_value`の`trial_project(self.project, self.trial)`も`self.trials_project()`に置き換える(`compare_value`は Task 4 で作り直す)。

(f) `refresh`の最初の 2 行(`self.plan = cell_plan(...) or self.plan`)を、全タスク分に置き換える:

```python
        for tid, trial in self.trials.items():
            self.plans[tid] = (
                cell_plan(self.project, trial.task, self.holidays) or self.plans[tid]
            )
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/test_assign_screen.py -q -n auto`
Expected: 新しい 3 件が PASS。既存のうち`on_confirm=confirmed.append`を渡している箇所だけが、確定のテストで FAIL する(Task 5 で`confirmed.extend`へ直す。ここでは`mount_screen`・`mount_team_screen`など`AssignScreen(`を作る 5 か所の`on_confirm=confirmed.append`を`on_confirm=confirmed.extend`に置き換え、`confirmed`の型を`list[AssignTrial]`のまま使う)。置き換え後は全件 PASS。

- [ ] **Step 5: コミット**

```bash
git add src/projectapp/assign_screen.py test/test_assign_screen.py
git commit -m "feat: アサイン画面が複数タスクの試算とフォーカスを持つ(要望 169 段階 1)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 3: 全タスクの割り当ての行と、行のイベントのフォーカス

**Files:**
- Modify: `src/projectapp/assign_screen.py`(`assign_row`・`cell`・`chip`・`daily_toggle`・`drop_member`・`remove_member_at`・`toggle_daily`・`open_rate`・`select_range`・`drop_on_active`・`select_on_active`)
- Modify: `src/projectapp/assign_drag.py`(JS)
- Test: `test/test_assign_screen.py`・`test/test_assign_drag.py`

**Interfaces:**
- Consumes: Task 2 の`trials`・`plans`・`focus_id`・`focus_on`
- Produces:
  - セルの DOM に`data-task="<id>"`。JS のドロップ・範囲選択のイベントに`task`(id または null)
  - `drop_member(name, week, day, task_id=None)`・`remove_member_at(name, week, day, task_id=None)`・`toggle_daily(week, task_id=None)`・`open_rate(name, week, day, task_id=None)`・`select_range(first, last, task_id=None)`(先頭で`focus_on(task_id)`)

- [ ] **Step 1: 失敗するテストを書く**

`test/test_assign_screen.py`の末尾:

```python
async def test_every_trial_task_gets_its_own_assignment_row(user: User) -> None:
    screen, _ = await open_two_task_screen(user)
    assert screen.chart is not None
    rows = [m for m in user.find(marker="assign-row").elements]
    assert len(rows) == 2


async def test_dropping_on_the_second_row_changes_only_that_task(user: User) -> None:
    screen, _ = await open_two_task_screen(user)
    screen.drop_member("鈴木", 0, None, "b")
    assert screen.focus_id == "b"
    assert [a.name for a in screen.trials["b"].task.weekly_crew[0]] == ["田中", "鈴木"]
    assert screen.trials["a"].task.weekly_crew == []  # 設計は変えない
    assert is_dirty(screen.trials["b"]) and not is_dirty(screen.trials["a"])


async def test_each_task_keeps_its_own_cell_origin(user: User) -> None:
    screen, _ = await open_two_task_screen(user)
    a, b = screen.plans["a"], screen.plans["b"]
    assert a is not None and b is not None
    assert a.origin == date(2026, 10, 6) and b.origin == date(2026, 10, 12)


async def test_a_range_selection_belongs_to_the_focused_task_only(user: User) -> None:
    screen, _ = await open_two_task_screen(user)
    screen.select_range((0, None), (0, None), "b")
    assert screen.focus_id == "b" and screen.selection == ((0, None), (0, None))
    screen.focus_on("a")
    assert screen.selection is None
```

`test/test_assign_drag.py`の末尾:

```python
def test_cells_carry_their_task_and_the_events_report_it() -> None:
    assert "dataset.task" in ASSIGN_DRAG_JS
    assert "task:" in ASSIGN_DRAG_JS


def test_a_swipe_does_not_cross_into_another_tasks_row() -> None:
    assert "swipeFrom.dataset.task" in ASSIGN_DRAG_JS
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/test_assign_screen.py test/test_assign_drag.py -q -k "assignment_row or second_row or cell_origin or range_selection_belongs or carry_their_task or does_not_cross"`
Expected: FAIL

- [ ] **Step 3: 実装する**

(a) `assign_drag.py`の JS を直す:
- `drop`: `const message = {name: source, week: ..., day: ..., task: el.dataset.task || null};`
- `place(el)`はそのまま。`mouseover`の`cells`を、同じタスクのセルだけにする: `const cells = Array.from(document.querySelectorAll("[data-assign-cell]")).filter((el) => el.dataset.task === swipeFrom.dataset.task);` と、その前に`if (cell.dataset.task !== swipeFrom.dataset.task) return;`
- `mouseup`の`emitEvent`: 直前に`if (cell.dataset.task !== start.dataset.task) return;`を足し、`emitEvent("assign_select_range", { task: start.dataset.task || null, first: place(start), last: place(cell) });`にする。

(b) `assign_screen.py`:

`assign_row`:

```python
    def assign_row(self, task: Task, columns: list[Column], width: int) -> None:
        if task.id not in self.trials:
            return
        plan = self.plans[task.id]
        if plan is None:
            self.no_start_row()
            return
        focused = task.id == self.focus_id
        weeks = max(plan.weeks, len(task.weekly_crew))
        last_day = plan.origin + timedelta(days=WEEK_DAYS * weeks - 1)
        crews: list[list[Assignee]] = task.weekly_crew or [
            list(task.assignees) for _ in range(weeks)
        ]
        segs = segments(crews, task.daily_crew, plan.origin, last_day)
        lines = max((self.lines_needed(seg, columns, width) for seg in segs), default=1)
        row = (
            ui.element("div")
            .style(f"height: {row_height(lines)}px; position: relative; width: 100%")
            .mark("assign-row")
        )
        with row:
            if focused and self.selection is not None:
                ... (「選択を解除」ボタンは、今のまま)
            for seg in segs:
                self.cell(task.id, seg.week, seg.day, seg.first, seg.last, seg.crew, columns, width, lines)
            if task.weekly_crew or task.assignees:
                for week in range(weeks):
                    self.daily_toggle(task.id, week, columns, width)
        if focused:
            self.burn_row(weeks, columns, width)
```

`cell`の先頭の引数に`task_id: str`を足し、`selected = task_id == self.focus_id and self.selection is not None and cell_in_range(...)`、`props = f'data-assign-cell data-task="{task_id}" data-week="{week}"'`にする。`marker`は、2 件目以降で重ならないよう、フォーカス中以外には`f"assign-cell-{task_id}-..."`を使わず、**既存のマーカーのまま**にする(テストの`user.find`は複数ヒットを許す)。`for assignee in crew: self.chip(task_id, assignee, week, day)`。

`chip(self, task_id, assignee, week, day)`: クリックを`lambda n=name, w=week, d=day, t=task_id: self.open_rate(n, w, d, t)`、`×`を`lambda n=name, w=week, d=day, t=task_id: self.remove_member_at(n, w, d, t)`にする。

`daily_toggle(self, task_id, week, columns, width)`: 先頭を次にし、`on_click=lambda w=week, t=task_id: self.toggle_daily(w, t)`:

```python
        plan = self.plans[task_id]
        assert plan is not None
        first = plan.origin + timedelta(days=WEEK_DAYS * week)
        left, _ = self.edges(first, first, columns, width)
        daily = week in self.trials[task_id].task.daily_crew
```

`open_rate`・`drop_member`・`remove_member_at`・`toggle_daily`・`select_range`: 末尾に`task_id: str | None = None`を足し、本体の先頭に`self.focus_on(task_id)`を置く。

モジュール関数:

```python
def select_on_active(client_id: str, args: dict) -> None:
    screen = ACTIVE.get(client_id)
    if screen is not None:
        screen.select_range(
            cell_of(args["first"]), cell_of(args["last"]), args.get("task")
        )


def drop_on_active(client_id: str, args: dict) -> None:
    screen = ACTIVE.get(client_id)
    if screen is not None:
        day = args["day"]
        screen.drop_member(
            str(args["name"]),
            int(args["week"]),
            None if day is None else int(day),
            args.get("task"),
        )
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/test_assign_screen.py test/test_assign_drag.py -q -n auto`
Expected: 新しいテストと既存のテストがすべて PASS(1 件で開く既存テストが通ること=Review Focus 1 件目)

- [ ] **Step 5: コミット**

```bash
git add src/projectapp/assign_screen.py src/projectapp/assign_drag.py test/test_assign_screen.py test/test_assign_drag.py
git commit -m "feat: アサイン画面に全タスクの割り当ての行を出し、行のイベントでフォーカスを移す(要望 169 段階 1)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 4: 試算前の完了予定の印と負荷を、全タスクで数える

**Files:**
- Modify: `src/projectapp/assign_screen.py`(`compare_value`・`set_compare_mark`・`refresh`・`load_project`)
- Test: `test/test_assign_screen.py`

**Interfaces:**
- Consumes: Task 2・3
- Produces: `screen.compare_values(project=None) -> dict[str, TrialCompare]`(全試算のタスク id → 前後の比較)・`screen.compare_value(project=None)`(フォーカス中の値。既存のまま)・`screen.set_compare_marks(values)`(`set_compare_mark`を置き換える)

- [ ] **Step 1: 失敗するテストを書く**

```python
async def test_compare_marks_cover_every_changed_task(user: User) -> None:
    screen, _ = await open_two_task_screen(user)
    assert screen.chart is not None and screen.chart.compare_marks == {}
    screen.trials["a"].task.effort_hours = 80.0  # 設計の完了予定が伸びる
    screen.trials["b"].task.effort_hours = 80.0
    screen.refresh()
    assert set(screen.chart.compare_marks) <= {"a", "b"}
    values = screen.compare_values()
    assert set(values) == {"a", "b"}
    assert screen.compare_value() == values["a"]


async def test_the_load_counts_every_trial_task(user: User) -> None:
    screen, _ = await open_two_task_screen(user)
    screen.trials["b"].task.assignees = [Assignee("鈴木")]
    loaded = screen.load_project()
    assert [a.name for a in loaded.task_map()["b"].assignees] == ["鈴木"]
    assert [a.name for a in screen.project.task_map()["b"].assignees] == ["田中"]
```

(`effort_hours`で完了予定が変わらない場合に備え、1 件目の assertion は`compare_marks`の集合が`{"a","b"}`の部分集合であることだけを確かめる。完了予定が変わる形で確認したいときは、`planned_end`を持たない・工数だけのタスクにして試す。)

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/test_assign_screen.py -q -k "compare_marks_cover or load_counts_every"`
Expected: FAIL(`compare_values`がない/`load_project`が`b`を反映しない)

- [ ] **Step 3: 実装する**(`assign_screen.py`)

`compare_value`・`set_compare_mark`を置き換える:

```python
    def compare_values(self, project: Project | None = None) -> dict[str, TrialCompare]:
        """全試算のタスクごとの、前(開いた時点)と後(今の試算)の比較。前も後と同じ作りの複製で数える。
        複製には、先行がまとめのときの子が入らないので、元のプロジェクトのまま数えると、何も変えていなくても差が出る。"""
        if self.untouched_project is None:  # 開いている間は変わらないので、最初の 1 回だけ作る
            untouched = [AssignTrial(t.original, t.original) for t in self.trials.values()]
            self.untouched_project = trials_project(self.project, untouched)
        after = project or self.trials_project()
        now = self.now()
        return {
            tid: compare_trial(
                trial.original,
                self.untouched_project,
                trial.task,
                after,
                self.holidays,
                now,
            )
            for tid, trial in self.trials.items()
        }

    def compare_value(self, project: Project | None = None) -> TrialCompare:
        """フォーカス中のタスクの比較(ヘッダー用)。"""
        return self.compare_values(project)[self.focus_id]

    def set_compare_marks(self, values: dict[str, TrialCompare]) -> None:
        """棒に重ねる、試算前の完了予定。日付が変わったタスクだけ(同じ日の中の時刻の違いは出さない)。"""
        if self.chart is None:
            return
        marks: dict[str, datetime] = {}
        for tid, value in values.items():
            before, after = value.before_end, value.after_end
            if before is not None and after is not None and before.date() != after.date():
                marks[tid] = before
        self.chart.compare_marks = marks
```

`refresh`の中を次にする(`compare = self.compare_value(trial)`と`self.set_compare_mark(compare)`の 2 行を置き換え、`render_compare`の引数を合わせる):

```python
        values = self.compare_values(trial)
        self.set_compare_marks(values)  # 描き直しの前に渡す
        ...
        self.render_compare(trial, values[self.focus_id])
```

`load_project`:

```python
        loaded = deepcopy(self.project)
        for trial in self.trials.values():
            apply_trial(loaded, trial)
        return loaded
```

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/test_assign_screen.py -q -n auto`
Expected: PASS(要望 171 の印のテストも通る)

- [ ] **Step 5: コミット**

```bash
git add src/projectapp/assign_screen.py test/test_assign_screen.py
git commit -m "feat: 試算前の完了予定の印と負荷の計算を、全タスクの試算で数える(要望 169 段階 1)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 5: 確定・キャンセルと、画面を開く入口を ID の配列にする

**Files:**
- Modify: `src/projectapp/assign_screen.py`(`confirm`・`cancel`)
- Modify: `src/projectapp/views.py`(`open_assign_at`・`open_assign_screen`・`on_assign_screen`の渡し方)
- Test: `test/test_assign_screen.py`・`test/test_views.py`

**Interfaces:**
- Consumes: Task 2〜4
- Produces: `MainView.open_assign_screen(task_ids: list[str]) -> None`。アサインできないタスクを除き、1 件も残らなければ`このタスクはアサインできません`を通知して開かない。確定は、変更のあるタスクだけ書き戻し、1 回でも書き戻せたら`after_edit()`を 1 回呼ぶ

- [ ] **Step 1: 失敗するテストを書く**

`test/test_assign_screen.py`:

```python
async def test_confirm_passes_every_trial_and_closes(user: User) -> None:
    screen, confirmed = await open_two_task_screen(user)
    screen.trials["b"].task.name = "実装2"
    user.find(marker="assign-confirm").click()
    assert [t.task.id for t in confirmed] == ["a", "b"]
    assert screen.dialog is not None and screen.dialog.value is False


async def test_cancel_asks_when_any_one_task_changed(user: User) -> None:
    screen, confirmed = await open_two_task_screen(user)
    screen.trials["b"].task.name = "実装2"
    user.find(marker="assign-cancel").click()
    await user.should_see(marker="assign-discard")
    assert confirmed == []
```

`test/test_views.py`(既存の`test_open_assign_screen_ignores_done_tasks`・ガントの右クリック・ダッシュボードの確定のテストの近くに足す。`open_dashboard_view`・`open_dashboard`のヘルパーを使う):

```python
async def test_open_assign_screen_takes_a_list_and_skips_unassignable_tasks(
    user: User, tmp_path: Path
) -> None:
    view = await open_dashboard_view(user, tmp_path)
    done = Task("終了済み", status=Status.DONE)
    view.project.tasks.append(done)
    first = view.project.tasks[0].id
    view.open_assign_screen([first, done.id, "no-such-id"])
    assert view.assign_screen is not None
    assert list(view.assign_screen.trials) == [first]


async def test_open_assign_screen_with_nothing_assignable_does_not_open(
    user: User, tmp_path: Path
) -> None:
    view = await open_dashboard_view(user, tmp_path)
    view.project.tasks[0].status = Status.DONE
    view.open_assign_screen([view.project.tasks[0].id])
    assert view.assign_screen is None


async def test_confirming_two_tasks_is_one_undo_step(
    user: User, tmp_path: Path
) -> None:
    view = await open_dashboard_view(user, tmp_path)
    view.project.members = [Member("田中", 1.0), Member("鈴木", 1.0)]
    second = Task("二つ目", id="second-task")
    view.project.tasks.append(second)
    view.mark_clean()
    first = view.project.tasks[0]
    steps = len(view.history.undo_stack)
    view.open_assign_screen([first.id, second.id])
    await user.should_see(marker="assign-screen")
    screen = view.assign_screen
    assert screen is not None
    screen.trials[first.id].task.name = "一つ目の変更"
    screen.trials[second.id].task.name = "二つ目の変更"
    user.find(marker="assign-confirm").click()
    assert view.project.task_map()[first.id].name == "一つ目の変更"
    assert view.project.task_map()[second.id].name == "二つ目の変更"
    assert len(view.history.undo_stack) == steps + 1
    view.undo()
    assert view.project.task_map()[first.id].name != "一つ目の変更"
    assert view.project.task_map()[second.id].name == "二つ目"


async def test_confirming_skips_unchanged_tasks_and_a_vanished_one(
    user: User, tmp_path: Path
) -> None:
    view = await open_dashboard_view(user, tmp_path)
    second = Task("二つ目", id="second-task")
    view.project.tasks.append(second)
    view.mark_clean()
    first = view.project.tasks[0]
    steps = len(view.history.undo_stack)
    view.open_assign_screen([first.id, second.id])
    await user.should_see(marker="assign-screen")
    screen = view.assign_screen
    assert screen is not None
    screen.trials[first.id].task.name = "変更"
    view.project.tasks.remove(first)  # 開いている間に消えた
    user.find(marker="assign-confirm").click()
    await user.should_see("変わったため")
    assert len(view.history.undo_stack) == steps  # 反映できたものがないので積まない
```

- [ ] **Step 2: 失敗を確認する**

Run: `uv run pytest test/test_assign_screen.py test/test_views.py -q -n auto -k "confirm_passes_every or cancel_asks_when_any or takes_a_list or nothing_assignable or confirming_two or confirming_skips"`
Expected: FAIL(`confirm`が 1 件分を渡している・`open_assign_screen`が文字列を取る)

- [ ] **Step 3: 実装する**

(a) `assign_screen.py`:

```python
    def is_dirty(self) -> bool:
        """どれか 1 件でも、開いた時点から変わっているか。"""
        return any(is_dirty(trial) for trial in self.trials.values())

    def confirm(self) -> None:
        self.close()
        self.on_confirm(list(self.trials.values()))

    def cancel(self) -> None:
        if not self.is_dirty():
            self.close()
            return
        ...(以降は今のまま)
```

(`cancel`の中の`is_dirty(self.trial)`を`self.is_dirty()`にするだけ。モジュールの`is_dirty`関数と名前が重なるので、メソッドの中では`is_dirty(trial)`(関数)と`self.is_dirty()`(メソッド)を区別して使う。)

(b) `views.py`:

```python
    def open_assign_at(self, path: SectionPath, task_index: int) -> None:
        """ガントチャートの右クリック`アサイン...`(要望 168)。"""
        tasks = self.tasks_in(path)
        if task_index < len(tasks):
            self.open_assign_screen([tasks[task_index].id])

    def open_assign_screen(self, task_ids: list[str]) -> None:
        """アサイン専用画面を開く(要望 168・169)。アサインできないタスクは除く。確定するまでメインは変えない。"""
        task_map = self.project.task_map()
        tasks = [
            task
            for tid in dict.fromkeys(task_ids)  # 重複は 1 件に
            if (task := task_map.get(tid)) is not None and is_assignable(task)
        ]
        if not tasks:
            ui.notify("このタスクはアサインできません", type="warning")
            return

        def confirm(trials: list[AssignTrial]) -> None:
            dirty = [trial for trial in trials if is_dirty(trial)]
            if not dirty:
                return  # 変更がなければ書き戻さない
            # 画面を開いている間に、削除・Undo などで差し替わることがあるので、書き戻せないものは通知する
            applied = [trial for trial in dirty if apply_trial(self.project, trial)]
            failed = len(dirty) - len(applied)
            if failed:
                ui.notify(
                    "タスクが変わったため、反映しませんでした"
                    if len(dirty) == 1
                    else f"{failed} 件のタスクが変わったため、反映しませんでした",
                    type="warning",
                )
            if applied:
                self.after_edit()  # 1 回の確定は、履歴の 1 ステップ
            self.refresh_dashboard(sync_field=False)

        self.assign_screen = AssignScreen(
            self.project,
            tasks,
            self.holidays,
            confirm,
            now=self.now,
            name_width=self.gantt.name_width,
            fiscal_start_month=self.fiscal_start_month,
        )
        self.assign_screen.open(self.assign_host)
```

ダッシュボードへの渡し方(`views.py`の`on_assign_screen=self.open_assign_screen`): `on_assign_screen=lambda task_id: self.open_assign_screen([task_id])`にする(`dashboard_view.py`は変えない)。

(c) 既存のテストを直す: `test/test_views.py`の`view.open_assign_screen(view.project.tasks[0].id)`(`test_open_assign_screen_ignores_done_tasks`)を`view.open_assign_screen([view.project.tasks[0].id])`にする。

- [ ] **Step 4: 通ることを確認する**

Run: `uv run pytest test/test_assign_screen.py test/test_views.py test/test_dashboard_view.py -q -n auto -k "assign"`
Expected: PASS

- [ ] **Step 5: コミット**

```bash
git add src/projectapp/assign_screen.py src/projectapp/views.py test/test_assign_screen.py test/test_views.py
git commit -m "feat: アサイン画面の確定を全タスクで 1 ステップにし、開く入口を ID の配列にする(要望 169 段階 1)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 6: 仕様文書と最終確認

**Files:**
- Modify: `.claude/spec/dashboard.md`(アサイン専用画面の段落の先頭の説明)
- Modify: `docs/requests.md`(要望 169 の状態)

- [ ] **Step 1: 仕様を更新する**

`.claude/spec/dashboard.md`の`アサイン専用画面(要望 168 段階 1): ...`の段落の最後に、次の文を足す(段落は 1 行に続けて書かれているので、末尾に追記する):

` 複数のタスク(要望 169 段階 1): 画面は複数のタスクの試算を持てる(`MainView.open_assign_screen(task_ids)`。アサインできないタスクは除き、重複は 1 件にする)。チャートには全タスクの割り当ての行を並べ、行へのドロップ・チップのクリック・`日ごと`・範囲選択は、その行のタスクを「フォーカス中」にして処理する(範囲選択は別のタスクの行へまたがらない)。ヘッダーの不足・必要な率・前後の比較・開始が遅れたら・週ごとの消化の行は、フォーカス中のタスクの値(フォーカスが変わると、開始の遅れの仮定は 0 に戻る)。試算前の完了予定の青い破線は、日付が変わった全タスクに出す。負荷は全タスクの試算を反映して数える。`確定`は、変更のあるタスクだけを書き戻し、元に戻すの 1 ステップにまとめる(書き戻せなかったタスクは件数を通知する)。画面上で複数にする入口(ガントチャートの複数選択・ダッシュボードの一覧・メンバーから・`タスクを足す`)は段階 2 以降。`

- [ ] **Step 2: 要望の状態を更新する**

`docs/requests.md`の`## 要望 169`の`### 状態`を、`段階 1 実装済み(feature/request-169-assign-multi。実機確認待ち)。設計: docs/superpowers/specs/2026-11-29-assign-multi-task-design.md。計画: docs/superpowers/plans/2026-11-29-assign-multi-task-stage1.md。段階 2(タスクのチップ・足す・外す)・3(負荷の合算・ガントチャートの複数選択)・4(メンバー・ダッシュボードの入口)は未着手。`に直す。

- [ ] **Step 3: 全体を確認する**

Run: `uv run pytest -m smoke -q`
Expected: PASS(失敗したときに限り`uv run pytest -n auto`)

Run: `uvx ruff check && uvx ruff format src test && uvx ty check src`
Expected: ruff は問題なし。ty は既存の 9 件のまま

- [ ] **Step 4: 実機で確かめる準備**

複数で開く画面上の入口は段階 3 以降なので、実機の確認は、Python から次のように開いて行う(確認用の手順として`docs/requests.md`の要望 169 に書く):

```
uv run python - <<'EOF'
# 確認用データを開いた MainView で view.open_assign_screen([id1, id2]) を呼ぶ
EOF
```

実機の手順が組めないときは、`User`シミュレーションのテスト(Task 3・5)で代える旨を、PR の説明に書く。

- [ ] **Step 5: コミットと PR**

```bash
git add .claude/spec/dashboard.md docs/requests.md
git commit -m "docs: 要望 169 段階 1 の仕様と状態を更新する

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
git push -u origin feature/request-169-assign-multi
gh pr create -B develop -t "feat: アサイン画面を複数タスクの試算に対応する(要望 169 段階 1)" -b "設計: docs/superpowers/specs/2026-11-29-assign-multi-task-design.md / 計画: docs/superpowers/plans/2026-11-29-assign-multi-task-stage1.md

🤖 Generated with [Claude Code](https://claude.com/claude-code)"
```

PR を作ったら止まる(マージは利用者の指示を待つ)。

---

## Self-Review(計画の自己点検)

- **Spec coverage(段階 1):** 試算の複数化(Task 1・2)・チャートの複数行(Task 3)・確定とキャンセル(Task 5)・入口を ID の配列に(Task 5)・青い破線と負荷の全タスク化(Task 4)。タスクのチップ・足す・外す・ヘッダーのタスク名の前置きは段階 2、負荷の期間・メンバーのトグルの和集合とガントチャートの複数選択は段階 3、メンバー・ダッシュボードの入口は段階 4(この計画の範囲外)。
- **Placeholder scan:** なし。Task 3(b)の`assign_row`の「選択を解除ボタン」は、既存コードをそのまま残す指示(置き換えない範囲を明示)。
- **Type consistency:** `trials_project`・`trials_hidden_ids`・`focus_on`・`compare_values`・`set_compare_marks`・`open_assign_screen(task_ids)`・`on_confirm: Callable[[list[AssignTrial]], object]`は、Task 1〜5 で同じ名前・型。
