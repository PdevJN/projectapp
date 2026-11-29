# アサイン画面 複数タスク 段階 2(チップ・足す・外す)Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** アサイン画面のヘッダーにタスクのチップの列を出し、フォーカスの切り替え・タスクを足す・外すと、ヘッダーの値の先頭に`〈タスク名〉: `を付ける。

**Architecture:** 段階 1 の`trials`(id→`AssignTrial`)・`focus_id`・`plans`をそのまま使う。増減は`add_task`/`remove_task`に集め、後始末(比較の基準の作り直し・範囲選択とレートのポップアップの解除・チャートの`excluded`の更新)を`reset_trial_set`にまとめる。チップの列は、`members_box`と同じ「箱を`clear`して作り直す」方式で`refresh`から描く(refreshable は使わない)。

**Tech Stack:** Python 3.13・NiceGUI(`nicegui.testing.User`)・pytest

**Spec:** `docs/superpowers/specs/2026-11-29-assign-multi-task-design.md`(「ヘッダーとタスクのチップ」)

## Global Constraints

- 言語は日本語(画面の文言・コメント・コミットメッセージ)。Python 3.13 以上
- ファイル形式は変えない(`version`は 24 のまま)。試算は保存しない
- 最後の 1 件は外せない。変更のあるタスクを外すときは、変更を捨てる確認を出す
- 足せるのは`is_assignable`で、まだ入っていないタスクだけ
- 遅れの仮定・範囲選択は、フォーカスが変わると捨てる(`focus_on`と同じ)
- コミットの末尾: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`
- 実装ごとに smoke(`uv run pytest -m smoke`)→ `uvx ruff check`・`uvx ruff format src test`→ `uvx ty check src`

## Review Focus

- 1 件のとき: チップに`×`は出さず、ヘッダーの文言の先頭に`〈…〉: `は付かない(段階 1 までの表示が変わらない)
- フォーカス中のタスクを外すと、残りの先頭がフォーカスになり、遅れの仮定は 0 に戻る
- 足す・外すのあとも、変更のないタスクの`compare`(前後の比較)が差を出さない(`untouched_project`の作り直し)
- 外したタスクが先行タスクとして他のタスクの日程に要るとき、チャートは先行として描かずに持ち続ける(`excluded`の更新)
- 候補がないとき`タスクを足す`は通知だけで、ダイアログを開かない

---

### Task 1: 足せるタスクの一覧(純粋関数)

**Files:**
- Modify: `src/projectapp/assign_trial.py`(`is_assignable`の下に追加)
- Test: `test/test_assign_trial.py`

**Interfaces:**
- Produces: `addable_tasks(project: Project, trials: Mapping[str, AssignTrial]) -> list[Task]`(`project.all_tasks()`の順)

- [ ] **Step 1: 失敗するテストを書く**

`test/test_assign_trial.py`の末尾に追加(import は既存のものに足す: `Status`・`addable_tasks`・`start_trial`)。

```python
def test_addable_tasks_skips_trial_done_and_non_normal_tasks() -> None:
    project = Project(
        "demo",
        tasks=[
            Task("設計", id="a"),
            Task("実装", id="b"),
            Task("終了済み", id="c", status=Status.DONE),
            Task("節目", id="d", kind=TaskKind.MILESTONE),
        ],
    )
    trials = {"a": start_trial(project.tasks[0])}
    assert [t.id for t in addable_tasks(project, trials)] == ["b"]
```

(`TaskKind`・`Status`が未 import なら`projectapp.models`から足す。節目の種別名が違うときは、`TaskKind`の通常以外の値に合わせる。)

- [ ] **Step 2: 失敗を確認**

Run: `uv run pytest test/test_assign_trial.py -k addable -v`
Expected: FAIL(`addable_tasks`が未定義)

- [ ] **Step 3: 実装**

`assign_trial.py`の`from collections.abc import Sequence`を`Mapping, Sequence`に直し、`is_assignable`の直後に追加:

```python
def addable_tasks(project: Project, trials: Mapping[str, AssignTrial]) -> list[Task]:
    """`タスクを足す`の候補: アサインできて、まだ試算に入っていないタスク。"""
    return [
        task
        for task in project.all_tasks()
        if is_assignable(task) and task.id not in trials
    ]
```

- [ ] **Step 4: 通過を確認**

Run: `uv run pytest test/test_assign_trial.py -v`
Expected: PASS

- [ ] **Step 5: コミット**

```bash
git add src/projectapp/assign_trial.py test/test_assign_trial.py
git commit -m "feat: アサイン画面に足せるタスクの一覧を求める関数を足す(要望 169 段階 2)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 2: タスクを足す・外す(画面のメソッド)

**Files:**
- Modify: `src/projectapp/assign_screen.py`(`focus_on`の周辺・`build`・`refresh`)
- Test: `test/test_assign_screen.py`(末尾に追加)

**Interfaces:**
- Consumes: `addable_tasks`(Task 1)・`start_trial`・`is_dirty`・`trials_hidden_ids`(`assign_trial`。import 済みか確認して足す)
- Produces(Task 3 が使う):
  - `AssignScreen.set_focus(task_id: str) -> None`(再描画しない)
  - `AssignScreen.add_task(task_id: str) -> bool`
  - `AssignScreen.remove_task(task_id: str) -> None`(変更があれば確認を出す)
  - `AssignScreen.drop_task(task_id: str) -> None`(確認なしで外す)
  - `AssignScreen.reset_trial_set() -> None`

- [ ] **Step 1: 失敗するテストを書く**

`test/test_assign_screen.py`の末尾に追加(`Status`が未 import なら`projectapp.models`から足す)。

```python
def three_task_project() -> Project:
    project = two_task_project()
    project.tasks.append(
        Task(
            "検証",
            id="c",
            planned_start=datetime(2026, 10, 19, 9),
            planned_end=datetime(2026, 10, 21, 12),
            assignees=[Assignee("鈴木")],
        )
    )
    project.tasks.append(Task("終了済み", id="d", status=Status.DONE))
    return project


async def open_spare_task_screen(user: User) -> AssignScreen:
    """a・b を開いた画面。c は足せる・d は終了済みで足せない。"""
    screens: list[AssignScreen] = []

    @ui.page("/")
    def index() -> None:
        project = three_task_project()
        screen = AssignScreen(
            project, project.tasks[:2], {}, on_confirm=lambda _t: None
        )
        screens.append(screen)
        ui.button("open", on_click=screen.open).mark("open-screen")

    await user.open("/")
    user.find(marker="open-screen").click()
    await user.should_see(marker="assign-screen")
    return screens[0]


async def test_add_task_appends_a_trial_and_focuses_it(user: User) -> None:
    screen = await open_spare_task_screen(user)
    screen.set_delay(3)
    assert screen.add_task("c") is True
    assert list(screen.trials) == ["a", "b", "c"] and screen.focus_id == "c"
    assert screen.delay_days == 0 and screen.plans["c"] is not None
    assert len(list(user.find(marker="assign-row").elements)) == 3
    assert not is_dirty(screen.trials["c"])
    assert not compare_changed(screen.compare_values()["a"])  # 比較の基準も作り直す


async def test_add_task_refuses_unknown_duplicate_and_unassignable(
    user: User,
) -> None:
    screen = await open_spare_task_screen(user)
    assert screen.add_task("zzz") is False  # ない
    assert screen.add_task("a") is False  # すでに入っている
    assert screen.add_task("d") is False  # 終了済み
    assert list(screen.trials) == ["a", "b"]


async def test_remove_the_focused_task_moves_the_focus_to_the_first_left(
    user: User,
) -> None:
    screen = await open_spare_task_screen(user)
    screen.focus_on("b")
    screen.set_delay(3)
    screen.remove_task("b")  # 変更がないので確認なし
    assert list(screen.trials) == ["a"] and screen.focus_id == "a"
    assert "b" not in screen.plans and screen.delay_days == 0
    assert len(list(user.find(marker="assign-row").elements)) == 1


async def test_the_last_task_cannot_be_removed(user: User) -> None:
    screen = await open_spare_task_screen(user)
    screen.remove_task("b")
    screen.remove_task("a")
    assert list(screen.trials) == ["a"]


async def test_removing_a_changed_task_asks_before_discarding_it(user: User) -> None:
    screen = await open_spare_task_screen(user)
    screen.trials["b"].task.name = "実装2"
    screen.remove_task("b")
    await user.should_see(marker="assign-drop-task")
    assert "b" in screen.trials  # 答えるまでは外さない
    user.find(marker="assign-drop-task-no").click()
    assert "b" in screen.trials
    screen.remove_task("b")
    await user.should_see(marker="assign-drop-task")
    user.find(marker="assign-drop-task-yes").click()
    assert list(screen.trials) == ["a"]


async def test_removing_a_task_keeps_a_needed_predecessor_hidden(user: User) -> None:
    screens: list[AssignScreen] = []

    @ui.page("/")
    def index() -> None:
        project = two_task_project()
        project.tasks[1].predecessors = ["a"]  # b は a のあとに始まる
        screen = AssignScreen(project, project.tasks, {}, on_confirm=lambda _t: None)
        screens.append(screen)
        ui.button("open", on_click=screen.open).mark("open-screen")

    await user.open("/")
    user.find(marker="open-screen").click()
    await user.should_see(marker="assign-screen")
    screen = screens[0]
    screen.remove_task("a")
    assert screen.chart is not None and "a" in screen.chart.options.excluded
    assert len(list(user.find(marker="assign-row").elements)) == 1
```

(`compare_changed`は`projectapp.shortage`から import する。`Task.predecessors`の型が違えば既存の使い方に合わせる。)

- [ ] **Step 2: 失敗を確認**

Run: `uv run pytest test/test_assign_screen.py -k "add_task or remove or last_task" -v`
Expected: FAIL(`add_task`などが未定義)

- [ ] **Step 3: 実装**

`assign_screen.py`の`focus_on`を、フォーカスの付け替え(`set_focus`)と再描画に分ける:

```python
    def set_focus(self, task_id: str) -> None:
        """フォーカスを移す(再描画はしない)。開始が遅れたときの仮定と範囲選択は、フォーカスごとなので捨てる。"""
        self.focus_id = task_id
        self.selection = None
        self.rate_target = None
        self.delay_days = 0
        if self.delay_input is not None:
            self.delay_input.set_value(0)  # `set_delay`が同じ値として何もしない

    def focus_on(self, task_id: str | None) -> None:
        """行のイベントを受けたタスクをフォーカスにする。"""
        if task_id is None or task_id == self.focus_id or task_id not in self.trials:
            return
        self.set_focus(task_id)
        self.refresh()
```

その直後に追加(`self.screen_card`は`build`で入れる。下の手順):

```python
    def reset_trial_set(self) -> None:
        """試算のタスクが増減したときの後始末: 前後の比較の基準・範囲選択・率のポップアップ・先行タスクの非表示を直す。"""
        self.untouched_project = None  # 試算のタスクの組が変わるので、最初の比較で作り直す
        self.selection = None
        self.rate_target = None
        if self.rate_dialog is not None:
            self.rate_dialog.close()
        if self.chart is not None:
            self.chart.options = replace(
                self.chart.options,
                excluded=trials_hidden_ids(self.project, list(self.trials.values())),
            )

    def add_task(self, task_id: str) -> bool:
        """`タスクを足す`: アサインできて、まだ入っていないタスクを試算に加え、フォーカスにする。"""
        task = self.project.task_map().get(task_id)
        if task is None or task_id in self.trials or not is_assignable(task):
            return False
        self.trials[task_id] = start_trial(task)
        self.plans[task_id] = None  # `refresh`が求める
        self.set_focus(task_id)
        self.reset_trial_set()
        self.refresh()
        return True

    def remove_task(self, task_id: str) -> None:
        """タスクを画面から外す。最後の 1 件は外せない。変更があるときは、捨てる確認を出す。"""
        if task_id not in self.trials or len(self.trials) == 1:
            return
        trial = self.trials[task_id]
        if not is_dirty(trial):
            self.drop_task(task_id)
            return
        with (
            self.screen_card or nullcontext(),
            disposable(ui.dialog()) as ask,
            ui.card().mark("assign-drop-task"),
        ):
            ui.label(f"「{trial.task.name}」の変更を捨てて、外しますか?")
            with ui.row():
                ui.button("戻る", on_click=ask.close).props("flat").mark(
                    "assign-drop-task-no"
                )
                ui.button(
                    "捨てて外す",
                    on_click=lambda t=task_id: (ask.close(), self.drop_task(t)),
                ).props("color=negative").mark("assign-drop-task-yes")
        ask.open()

    def drop_task(self, task_id: str) -> None:
        """確認なしで外す。フォーカス中を外したら、残りの先頭をフォーカスにする。"""
        if task_id not in self.trials or len(self.trials) == 1:
            return
        del self.trials[task_id]
        self.plans.pop(task_id, None)
        if self.focus_id == task_id:
            self.set_focus(next(iter(self.trials)))
        self.reset_trial_set()
        self.refresh()
```

`__init__`に`self.screen_card: ui.card | None = None`を足し、`build`で`with ... as dialog, ui.card()...mark("assign-screen"):`を`ui.card()...mark("assign-screen") as card`に直して`self.screen_card = card`を代入する(`self.dialog = dialog`の隣)。import に`addable_tasks`(Task 3 で使う)・`is_assignable`・`start_trial`・`trials_hidden_ids`・`is_dirty`が足りなければ`projectapp.assign_trial`から足す。

- [ ] **Step 4: 通過を確認**

Run: `uv run pytest test/test_assign_screen.py -v`
Expected: PASS(既存の`focus_on`のテストも通る)

- [ ] **Step 5: コミット**

```bash
git add src/projectapp/assign_screen.py test/test_assign_screen.py
git commit -m "feat: アサイン画面でタスクを足す・外すメソッド(要望 169 段階 2)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 3: ヘッダーのチップの列・`タスクを足す`・値の前置き

**Files:**
- Modify: `src/projectapp/assign_screen.py`(`__init__`・`build`・`refresh`・`render_shortage`・`render_required_rate`・`render_compare`)
- Test: `test/test_assign_screen.py`

**Interfaces:**
- Consumes: Task 2 のメソッド・`addable_tasks`
- Produces: マーカー`assign-task-chips`(列)・`assign-task-chip-<id>`・`assign-task-remove-<id>`・`assign-add-task`・`assign-add-task-select`。`AssignScreen.task_prefix() -> str`・`prefix() -> str`

- [ ] **Step 1: 失敗するテストを書く**

```python
async def test_chips_follow_the_focus_and_the_remove_button_needs_two_tasks(
    user: User,
) -> None:
    screen = await open_spare_task_screen(user)
    await user.should_see(marker="assign-task-chip-a")
    await user.should_see(marker="assign-task-chip-b")
    user.find(marker="assign-task-chip-b").click()
    assert screen.focus_id == "b"
    user.find(marker="assign-task-remove-b").click()
    assert list(screen.trials) == ["a"]
    await user.should_not_see(marker="assign-task-remove-a")  # 最後の 1 件には出さない


async def test_a_changed_task_chip_is_marked(user: User) -> None:
    screen = await open_spare_task_screen(user)
    chip = next(iter(user.find(marker="assign-task-chip-b").elements))
    assert "●" not in str(chip.props.get("label", ""))
    screen.trials["b"].task.name = "実装2"
    screen.refresh()
    chip = next(iter(user.find(marker="assign-task-chip-b").elements))
    assert "●" in str(chip.props.get("label", ""))


async def test_the_add_button_picks_from_the_addable_tasks(user: User) -> None:
    screen = await open_spare_task_screen(user)
    user.find(marker="assign-add-task").click()
    await user.should_see(marker="assign-add-task-select")
    select = next(iter(user.find(marker="assign-add-task-select").elements))
    assert set(select.options) == {"c"}  # d は終了済みで出ない
    select.set_value("c")
    assert list(screen.trials) == ["a", "b", "c"] and screen.focus_id == "c"


async def test_the_add_button_only_notifies_when_nothing_is_addable(
    user: User,
) -> None:
    screen = await open_spare_task_screen(user)
    screen.add_task("c")
    user.find(marker="assign-add-task").click()
    await user.should_see("足せるタスクがありません")
    await user.should_not_see(marker="assign-add-task-select")


async def test_header_values_name_the_focused_task_only_with_several_tasks(
    user: User,
) -> None:
    screen = await open_spare_task_screen(user)
    assert screen.task_prefix() == "〈設計〉: "
    assert screen.shortage_label is not None
    assert screen.shortage_label.text.startswith("〈設計〉: ")
    screen.focus_on("b")
    assert screen.shortage_label.text.startswith("〈実装〉: ")
    screen.set_delay(2)
    assert screen.shortage_label.text.startswith("〈実装〉: 開始が 2 日遅れると: ")
    screen.remove_task("a")
    assert screen.task_prefix() == ""
    assert not screen.shortage_label.text.startswith("〈")
```

(`select.options`は NiceGUI のバージョンで dict/list になる。`select.options`が dict でなければ`list(...)`で id を取り出す形に直す。)

- [ ] **Step 2: 失敗を確認**

Run: `uv run pytest test/test_assign_screen.py -k "chips or changed_task_chip or add_button or header_values" -v`
Expected: FAIL

- [ ] **Step 3: 実装**

`__init__`に`self.chips_box: ui.element | None = None`を足す。

`build`で、ヘッダーの行(`キャンセル`・`確定`を含む`ui.row()`)の次、メンバー一覧とチャートの行の前に追加:

```python
            self.chips_box = (
                ui.row()
                .classes("w-full items-center gap-2")
                .style("flex: none")
                .mark("assign-task-chips")
            )
```

`build`の末尾の`self.render_shortage()`の前に`self.render_task_chips()`を呼ぶ。`refresh`の`self.render_load()`の前にも`self.render_task_chips()`を足す。

メソッド(`daily_toggle`の下に追加):

```python
    def render_task_chips(self) -> None:
        """ヘッダーのタスクのチップの列。フォーカス中は塗り、変更のあるタスクには`●`。`×`は 2 件以上のときだけ。"""
        box = self.chips_box
        if box is None:
            return
        box.clear()
        many = len(self.trials) > 1
        with box:
            for tid, trial in self.trials.items():
                dirty = is_dirty(trial)
                label = f"● {trial.task.name}" if dirty else trial.task.name
                focused = tid == self.focus_id
                with ui.element("div").classes("row items-center no-wrap gap-0"):
                    chip = (
                        ui.button(label, on_click=lambda t=tid: self.focus_on(t))
                        .props(
                            "dense no-caps size=sm color=primary"
                            + (" unelevated" if focused else " outline")
                        )
                        .mark(f"assign-task-chip-{tid}")
                    )
                    if dirty:
                        chip.tooltip("変更あり")
                    if many:
                        ui.button(
                            icon="close", on_click=lambda t=tid: self.remove_task(t)
                        ).props("flat dense round size=xs").mark(
                            f"assign-task-remove-{tid}"
                        )
            ui.button("タスクを足す", icon="add", on_click=self.open_add_task).props(
                "flat dense no-caps size=sm"
            ).mark("assign-add-task")

    def open_add_task(self) -> None:
        """`タスクを足す`: アサインできて、まだ入っていないタスクを選ぶ一覧を開く。"""
        candidates = addable_tasks(self.project, self.trials)
        if not candidates:
            ui.notify("足せるタスクがありません", type="info")
            return

        def pick(value: object) -> None:
            if isinstance(value, str):
                ask.close()
                self.add_task(value)

        with (
            self.screen_card or nullcontext(),
            disposable(ui.dialog()) as ask,
            ui.card().mark("assign-add-task-dialog"),
        ):
            ui.select(
                {task.id: task.name for task in candidates},
                label="足すタスク",
                with_input=True,
                on_change=lambda e: pick(e.value),
            ).classes("w-64").mark("assign-add-task-select")
            ui.button("閉じる", on_click=ask.close).props("flat")
        ask.open()

    def task_prefix(self) -> str:
        """2 件以上のとき、ヘッダーの値がどのタスクのものかを示す先頭の断り書き。"""
        return f"〈{self.trial.task.name}〉: " if len(self.trials) > 1 else ""

    def prefix(self) -> str:
        return self.task_prefix() + self.delay_prefix()
```

`render_shortage`の 2 か所(`f"{self.delay_prefix()}不足は出せません: {value}"`と`self.delay_prefix() + shortage_text(value)`)・`render_required_rate`の`self.delay_prefix() + required_rate_text(value)`を`self.prefix()`に置き換える。`render_compare`の`label.set_text(compare_text(value))`を`label.set_text(self.task_prefix() + compare_text(value))`にする。`addable_tasks`を import に足す。

- [ ] **Step 4: 通過を確認**

Run: `uv run pytest test/test_assign_screen.py test/test_assign_trial.py -v`
Expected: PASS(1 件のときの既存の文言のテストも変わらない)

- [ ] **Step 5: smoke と静的検査**

Run: `uv run pytest -m smoke && uvx ruff check && uvx ruff format src test && uvx ty check src`
Expected: smoke PASS・ruff に指摘なし・ty は既存の 9 件のまま(増やさない)

- [ ] **Step 6: コミット**

```bash
git add src/projectapp/assign_screen.py test/test_assign_screen.py
git commit -m "feat: アサイン画面のヘッダーにタスクのチップと、タスクを足す操作を置く(要望 169 段階 2)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 4: 仕様・要望の状態・確認用データ

**Files:**
- Modify: `.claude/spec/dashboard.md`(「複数のタスク(要望 169 段階 1)」の末尾の一文)
- Modify: `docs/requests.md`(要望 169 の状態)
- Modify: `docs/development.md`(`assign_trial.py`の関数の一覧があれば`addable_tasks`)

- [ ] **Step 1: 仕様を更新**

`dashboard.md`の`画面上で複数にする入口(...)は段階 2 以降。`を次に置き換える:

```
複数のタスク(要望 169 段階 2): ヘッダーの下にタスクのチップの列を出す。フォーカス中は塗り、変更のあるタスクには`●`を付ける。押すとフォーカスが移る(開始の遅れの仮定と範囲選択は捨てる)。`×`で画面から外す(2 件以上のときだけ出す。変更のあるタスクは`「…」の変更を捨てて、外しますか?`と確認する。フォーカス中を外すと、残りの先頭がフォーカスになる)。`タスクを足す`は、アサインできて、まだ入っていないタスクを選ぶ一覧を開き、選ぶと足してフォーカスにする(候補がなければ`足せるタスクがありません`と通知)。2 件以上のとき、不足・必要な率・前後の比較の行の先頭に`〈タスク名〉: `を付ける。ガントチャートの複数選択・ダッシュボードの一覧・メンバーからの入口は段階 3 以降。
```

- [ ] **Step 2: 要望の状態**

`docs/requests.md`の要望 169 の記述を読み、段階 2 を完了にして次を段階 3 にする(既存の書き方に合わせる)。`docs/development.md`に`assign_trial.py`の関数の列挙があれば`addable_tasks`を足す。

- [ ] **Step 3: コミット**

```bash
git add .claude/spec/dashboard.md docs/requests.md docs/development.md
git commit -m "docs: 要望 169 段階 2 の仕様と状態を更新する

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

## Self-Review

- 仕様の「ヘッダーとタスクのチップ」: チップの列・フォーカスの塗り・変更の印(Task 3)/`×`・変更を捨てる確認・最後の 1 件は外せない(Task 2・3)/`タスクを足す`(Task 3)/値の前置き・遅れのリセット(Task 3・2 の`set_focus`)。すべてに対応するタスクがある
- 型・名前: `set_focus`・`add_task`・`remove_task`・`drop_task`・`reset_trial_set`・`screen_card`・`chips_box`・`task_prefix`・`prefix`・`addable_tasks`は、全タスクで同じ綴り
- 実機確認(段階ごとの約束): PR 作成前に、`docs/samples/複数アサイン確認.json`+`複数アサイン確認_起動.py`で、チップの切り替え・足す・外す・変更ありの外しの確認を見る。確認用データに足せる 3 件目のタスクがなければ足す
