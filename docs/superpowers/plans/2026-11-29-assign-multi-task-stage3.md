# アサイン画面 複数タスク 段階 3(負荷の合算・ガントチャートの複数選択)Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 負荷のパネルを全タスクの担当者・期間の和集合で出し、ガントチャートの複数選択の右クリックから、選択中のタスクをまとめてアサイン画面で開けるようにする。

**Architecture:** 負荷の「メンバーの並び」と「期間」を純粋関数(`assign_trial.py`)に切り出し、`render_load`・`load_period`がそれを使う(`load_project`は段階 1 で全試算を反映済み、`daily_loads`は全タスクを数えるので、100% 超の判定は合算になっている)。入口は、`GanttActions`に`open_assign_selected(ids)`を足し、右クリックしたタスクが選択に入っていれば選択をまとめて渡す(一括編集の項目と同じ判定)。`MainView.open_assign_screen`は段階 1 から id の配列を受けるので変えない。

**Tech Stack:** Python 3.13・NiceGUI(`nicegui.testing.User`)・pytest

**Spec:** `docs/superpowers/specs/2026-11-29-assign-multi-task-design.md`(「負荷」「入口」)

## Global Constraints

- 言語は日本語。ファイル形式は変えない(`version`は 24 のまま)。試算は保存しない
- 期間は、全タスクのセルが覆う日付の和集合。メンバーのトグルは、全タスクの担当者の和集合(最初に出てきた順)。外れた人の選択は消える
- 右クリックしたタスクが選択に入っていれば、選択中をまとめて渡す。入っていなければ、そのタスク 1 件(今までと同じ)。アサインできないタスクは`open_assign_screen`が除く
- コミットの末尾: `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`
- 実装ごとに smoke(`uv run pytest -m smoke`)→ `uvx ruff check`・`uvx ruff format src test`→ `uvx ty check src`(既存の 9 件から増やさない)
- 再描画は非同期。テストで行の数を見るときは`row_count_settles`(`test_assign_screen.py`)で待つ

## Review Focus

- 開始日のないタスクが混ざるとき: 期間は、開始日のあるタスクだけの和集合。全部ないときだけ`開始日がないため負荷を出せません`
- 担当者が重なる 2 タスク: トグル・行は 1 人 1 つ(重複しない)
- タスクを外す・フォーカスを移すとき: 負荷の期間・メンバーは、フォーカスでなく全タスクで決まる(フォーカスを移しても変わらない)
- 選択に入っていない行の右クリックは、これまでどおり 1 件(選択は変えない)
- 選択に入っているが、アサインできないタスクだけのとき: 画面は開かず`このタスクはアサインできません`と通知

---

### Task 1: 負荷のメンバーと期間を全タスクの和集合にする

**Files:**
- Modify: `src/projectapp/assign_trial.py`(`cell_plan`の下に追加)
- Modify: `src/projectapp/assign_screen.py`(`load_period`・`render_load`)
- Test: `test/test_assign_trial.py`・`test/test_assign_load.py`

**Interfaces:**
- Produces:
  - `trials_assignee_names(trials: Iterable[AssignTrial]) -> list[str]`(全タスクの担当者。最初に出た順・重複なし)
  - `trials_load_period(trials: Mapping[str, AssignTrial], plans: Mapping[str, CellPlan | None]) -> Period | None`(`plan`のあるタスクのセルが覆う日付の和集合。1 件もなければ None)
  - `AssignScreen.load_period()`は、この関数の結果を返す(引数なしのまま)

- [ ] **Step 1: 純粋関数の失敗するテストを書く**

`test/test_assign_trial.py`の import に`CellPlan`・`trials_assignee_names`・`trials_load_period`を足し、`Period`を`from projectapp.dashboard import Period`で import して、末尾に追加:

```python
def test_trials_assignee_names_are_first_seen_and_unique() -> None:
    a = Task("a", id="a", assignees=[Assignee("田中"), Assignee("鈴木")])
    b = Task("b", id="b", assignees=[Assignee("鈴木"), Assignee("佐藤")])
    trials = [start_trial(a), start_trial(b)]
    assert trials_assignee_names(trials) == ["田中", "鈴木", "佐藤"]


def test_trials_load_period_is_the_union_of_the_planned_cells() -> None:
    a = Task("a", id="a", weekly_crew=[[Assignee("田中")]])
    b = Task("b", id="b", weekly_crew=[[Assignee("田中")]] * 3)
    c = Task("c", id="c")  # 開始日がなく、セルを持たない
    trials = {t.id: start_trial(t) for t in (a, b, c)}
    plans = {
        "a": CellPlan(date(2026, 10, 5), 1),
        "b": CellPlan(date(2026, 10, 12), 2),
        "c": None,
    }
    assert trials_load_period(trials, plans) == Period(
        date(2026, 10, 5), date(2026, 10, 12) + timedelta(days=3 * 7 - 1)
    )  # b は weekly_crew が 3 週なので 3 週ぶん


def test_trials_load_period_is_none_without_any_plan() -> None:
    task = Task("c", id="c")
    assert trials_load_period({"c": start_trial(task)}, {"c": None}) is None
```

(`weekly_crew`の型が`list[list[Assignee]]`でなければ、既存の`test_assign_screen.py`のテストの作り方に合わせる。`timedelta`は`from datetime import ... timedelta`に足す。)

- [ ] **Step 2: 失敗を確認**

Run: `uv run pytest test/test_assign_trial.py -k "assignee_names or load_period" -v`
Expected: FAIL(import できない)

- [ ] **Step 3: 実装**

`assign_trial.py`の import を直す: `from collections.abc import Iterable, Mapping, Sequence`・`from datetime import date, timedelta`・`from projectapp.dashboard import Period`・`from projectapp.daily_crew import WEEK_DAYS`(循環 import になるときは、`Period`と`WEEK_DAYS`の import 元を`assign_screen.py`と同じにして確認する)。`cell_plan`の直後に追加:

```python
def trials_assignee_names(trials: Iterable[AssignTrial]) -> list[str]:
    """負荷のトグルに出す、全試算の担当者(最初に出た順・重複なし)。"""
    names: dict[str, None] = {}
    for trial in trials:
        for assignee in trial.task.assignees:
            names.setdefault(assignee.name, None)
    return list(names)


def trials_load_period(
    trials: Mapping[str, AssignTrial], plans: Mapping[str, CellPlan | None]
) -> Period | None:
    """負荷を数える期間: 全タスクの割り当ての行のセルが覆う日付の和集合。開始日のないタスクは数えない。"""
    first: date | None = None
    last: date | None = None
    for tid, trial in trials.items():
        plan = plans.get(tid)
        if plan is None:
            continue
        weeks = max(plan.weeks, len(trial.task.weekly_crew))
        end = plan.origin + timedelta(days=WEEK_DAYS * weeks - 1)
        first = plan.origin if first is None else min(first, plan.origin)
        last = end if last is None else max(last, end)
    if first is None or last is None:
        return None
    return Period(first, last)
```

- [ ] **Step 4: 通過を確認**

Run: `uv run pytest test/test_assign_trial.py -v`
Expected: PASS

- [ ] **Step 5: 画面の失敗するテストを書く**

`test/test_assign_load.py`の既存の作りを読み(2 件で開く画面は`test_assign_screen.py`の`open_two_task_screen`・`two_task_project`が使える。import 元は既存のテストに合わせる)、追加:

```python
async def test_the_load_panel_lists_every_trial_assignee_once(user: User) -> None:
    screen, _ = await open_two_task_screen(user)  # a・b の担当はどちらも田中
    screen.trials["b"].task.assignees = [Assignee("田中"), Assignee("鈴木")]
    screen.refresh()
    assert trials_assignee_names(screen.trials.values()) == ["田中", "鈴木"]
    await user.should_see(marker="assign-load-toggle-鈴木")  # 実際のマーカー名は`load_toggle`に合わせる
    assert len(list(user.find(marker="assign-load-toggle-田中").elements)) == 1


async def test_the_load_period_spans_every_task_and_ignores_the_focus(
    user: User,
) -> None:
    screen, _ = await open_two_task_screen(user)
    period = screen.load_period()
    assert period is not None
    assert period.start == date(2026, 10, 6)  # a の原点
    assert period.end >= date(2026, 10, 12) + timedelta(days=6)  # b のセルまで
    screen.focus_on("b")
    assert screen.load_period() == period  # フォーカスで変わらない
```

(`Period`のフィールド名が`start`・`end`でなければ合わせる。`load_toggle`のマーカー名は`src/projectapp/assign_screen.py`の`load_toggle`を読んで正しい名前にする。)

- [ ] **Step 6: 失敗を確認**

Run: `uv run pytest test/test_assign_load.py -k "every_trial or spans_every" -v`
Expected: FAIL(`load_period`が`a`だけの期間を返す)

- [ ] **Step 7: 画面を直す**

`assign_screen.py`の`load_period`を置き換える:

```python
    def load_period(self) -> Period | None:
        """全タスクの割り当ての行のセルが覆う日付の和集合。どれにも開始日がなければ None。"""
        return trials_load_period(self.trials, self.plans)
```

`render_load`の`names = [a.name for a in self.trial.task.assignees]`を`names = trials_assignee_names(self.trials.values())`に直す。import に`trials_assignee_names`・`trials_load_period`を足す(`timedelta`・`WEEK_DAYS`・`Period`が他で使われなくなったら、ruff の指摘に従って整理する)。

- [ ] **Step 8: 通過を確認・静的検査**

Run: `uv run pytest test/test_assign_load.py test/test_assign_screen.py test/test_assign_trial.py -q && uvx ruff format src test && uvx ruff check && uvx ty check src | tail -1`
Expected: PASS・ruff 指摘なし・ty は 9 件のまま

- [ ] **Step 9: コミット**

```bash
git add src test
git commit -m "feat: アサイン画面の負荷を、全タスクの担当者と期間の和集合で出す(要望 169 段階 3)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 2: ガントチャートの複数選択からの入口

**Files:**
- Modify: `src/projectapp/gantt.py`(`GanttActions`・`build_menu`・`open_menu`)
- Modify: `src/projectapp/views.py`(`GanttActions(...)`の組み立て。`open_assign=self.open_assign_at,`の隣)
- Test: `test/test_bulk_gantt.py`・`test/test_gantt.py`(記録用の`GanttActions`)・`test/test_views.py`

**Interfaces:**
- Produces: `GanttActions.open_assign_selected: Callable[[list[str]], object]`(既定は何もしない)。`GanttChart.assign_from_menu() -> None`

- [ ] **Step 1: 失敗するテストを書く**

`test/test_gantt.py`の記録用`GanttActions`(`open_assign=lambda path, ti: self.events.append(...)`の隣)に追加:

```python
            open_assign_selected=lambda ids: self.events.append(
                ("open_assign_selected", (ids,))
            ),
```

`test/test_bulk_gantt.py`の末尾に追加(`bulk_project()`のタスクは`top`・`low`など。`context-assign`のラベルの文言を確かめる):

```python
async def test_assign_on_a_selected_row_sends_the_whole_selection(user: User) -> None:
    charts, recorder = mount_chart(bulk_project())
    await user.open("/")
    chart = charts[0]
    chart.clicked_task("top", {"ctrl": True})
    chart.clicked_task("low", {"ctrl": True})
    chart.open_menu((), 0)  # top は選択に入っている
    assert chart.assign_item is not None
    assert "選択中 2 件" in chart.assign_item.text
    user.find(marker="context-assign").click()
    (event,) = recorder.events
    assert event[0] == "open_assign_selected"
    assert set(event[1][0]) == {"top", "low"}


async def test_assign_on_an_unselected_row_acts_on_that_row_only(user: User) -> None:
    charts, recorder = mount_chart(bulk_project())
    await user.open("/")
    chart = charts[0]
    chart.clicked_task("top", {"ctrl": True})
    chart.open_menu((0,), 3)  # 選択に入っていない行
    assert chart.assign_item is not None and chart.assign_item.text == "アサイン..."
    user.find(marker="context-assign").click()
    assert [e[0] for e in recorder.events] == ["open_assign"]
    assert chart.bulk.ids == {"top"}  # 選択はそのまま
```

`test/test_views.py`の末尾に追加(`open_assign_screen`の既存テスト`test_open_assign_screen_takes_a_list_and_skips_unassignable_tasks`の作り方をまねて、実機の配線を確かめる):

```python
async def test_the_gantt_assign_action_opens_the_screen_with_every_selected_task(
    user: User, tmp_path: Path
) -> None:
    view = await open_dashboard_view(user, tmp_path)
    first, second = view.project.tasks[0], view.project.tasks[1]
    view.gantt.actions.open_assign_selected([first.id, second.id])
    await user.should_see(marker="assign-screen")
    assert view.assign_screen is not None
    assert list(view.assign_screen.trials) == [first.id, second.id]
```

(`view.gantt`・`actions`の属性名・タスクが 2 件あるプロジェクトの用意は、既存の`test_open_assign_screen_takes_a_list...`に合わせる。)

- [ ] **Step 2: 失敗を確認**

Run: `uv run pytest test/test_bulk_gantt.py test/test_views.py -k "assign" -v`
Expected: FAIL(`open_assign_selected`が未定義)

- [ ] **Step 3: 実装**

`gantt.py`の`GanttActions`の`open_assign`の直後に追加:

```python
    open_assign_selected: Callable[[list[str]], object] = lambda ids: (
        None
    )  # 選択中のタスクをまとめてアサイン専用画面で開く(要望 169)
```

`build_menu`の`self.assign_item = ui.menu_item("アサイン...", on_click=act(lambda p, t: self.actions.open_assign(p, t)))`の`on_click`を`self.assign_from_menu`に変える。`build_menu`の下(`open_menu`の前)にメソッドを追加:

```python
    def assign_from_menu(self) -> None:
        """右クリックしたタスクが選択に入っていれば、選択中をまとめて。入っていなければ、そのタスク 1 件(要望 169)。"""
        if self.menu_target is None:
            return
        path, ti = self.menu_target
        tasks = (
            arrange.tasks_at(self.project, path)
            if arrange.has_list(self.project, (path, 0))
            else []
        )
        chosen = self.selected_ids()
        clicked = tasks[ti] if ti < len(tasks) else None
        if clicked is not None and clicked.id in chosen:
            self.actions.open_assign_selected(chosen)
        else:
            self.actions.open_assign(path, ti)
```

`open_menu`の中、`for item, enabled in ((self.assign_item, target is not None and is_assignable(target)), ...)`の直前(`target = ...`の直後)に、ラベルと有効の判定を足す。`assign_item`を`for`のタプルから外し、次に置き換える:

```python
        selected_hit = target is not None and target.id in chosen
        if self.assign_item is not None:
            by_id = self.tasks_by_id
            if selected_hit:
                count = sum(
                    1
                    for i in chosen
                    if (t := by_id.get(i)) is not None and is_assignable(t)
                )
                self.assign_item.set_text(f"選択中 {len(chosen)} 件をアサイン...")
                can_assign = count > 0
            else:
                self.assign_item.set_text("アサイン...")
                can_assign = target is not None and is_assignable(target)
            self.assign_item.props(
                add="" if can_assign else "disable",
                remove="disable" if can_assign else "",
            )
```

(`chosen`は`open_menu`の上で既に定義済み。`set_text`が`MenuItem`で効かなければ、`.text`の代入にする。`self.tasks_by_id`の型が id→Task でなければ`project.task_map()`を使う。)

`views.py`の`open_assign=self.open_assign_at,`の直後に`open_assign_selected=self.open_assign_screen,`を足す。

- [ ] **Step 4: 通過を確認**

Run: `uv run pytest test/test_bulk_gantt.py test/test_context_menu.py test/test_gantt.py test/test_views.py -q`
Expected: PASS(既存の`context-assign`→`open_assign`のテストも通る)

- [ ] **Step 5: 静的検査と smoke**

Run: `uvx ruff format src test && uvx ruff check && uvx ty check src | tail -1 && uv run pytest -m smoke -q | tail -1`
Expected: ruff 指摘なし・ty 9 件のまま・smoke PASS

- [ ] **Step 6: コミット**

```bash
git add src test
git commit -m "feat: ガントチャートの複数選択から、まとめてアサイン画面を開く(要望 169 段階 3)

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

### Task 3: 仕様・要望の状態

**Files:**
- Modify: `.claude/spec/dashboard.md`(段階 2 の文の末尾)・`.claude/spec/gantt.md`(右クリックの`アサイン...`)
- Modify: `docs/requests.md`(要望 169 の状態)・`docs/development.md`(`assign_trial.py`の一覧)

- [ ] **Step 1: 仕様を更新**

`dashboard.md`の`ガントチャートの複数選択・ダッシュボードの一覧・メンバーからの入口は段階 3 以降。`を次に置き換える:

```
複数のタスク(要望 169 段階 3): 負荷のパネルは、全タスクの担当者の和集合(最初に出た順・重複なし)をトグルと行に出し、期間は全タスクの割り当ての行のセルが覆う日付の和集合にする(開始日のないタスクは数えない。全部ないときだけ`開始日がないため負荷を出せません`)。フォーカスを移しても変わらない。100% 超の判定は、全タスクを数えた合算(試算を反映)。ダッシュボードの一覧・メンバーからの入口は段階 4。
```

`gantt.md`の右クリックの`アサイン...`の記述を読み、次を足す: `右クリックしたタスクが選択に入っているときは、項目が`選択中 N 件をアサイン...`になり、選択中のタスクをまとめてアサイン専用画面で開く(アサインできないタスクは除く。1 件も残らなければ通知して開かない)。選択に入っていない行では、これまでどおりそのタスク 1 件。`

`docs/requests.md`の要望 169 の状態を、段階 3 実装済み(`feature/request-169-stage3`。実機確認待ち。計画: `docs/superpowers/plans/2026-11-29-assign-multi-task-stage3.md`)・段階 4 が未着手、に直す。`docs/development.md`の`assign_trial.py`の行に`trials_assignee_names`・`trials_load_period`を足す。

- [ ] **Step 2: コミット**

```bash
git add .claude docs
git commit -m "docs: 要望 169 段階 3 の仕様と状態を更新する

Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>"
```

---

## Self-Review

- 仕様の「負荷」(全タスクの試算・期間の和集合・トグルの和集合・合算で 100% 超)は Task 1(試算の反映と`daily_loads`は段階 1 までに済み)。「入口 ガントチャート」は Task 2。ダッシュボード・メンバーは段階 4
- 型・名前: `trials_assignee_names`・`trials_load_period`・`open_assign_selected`・`assign_from_menu`は全タスクで同じ綴り
- 実機確認: `docs/samples/複数アサイン確認.json`で、ガントチャートの 2 行を Cmd/Ctrl クリックで選び、右クリックの`選択中 2 件をアサイン...`で開き、負荷のトグルが両方の担当者・期間になることを見る
