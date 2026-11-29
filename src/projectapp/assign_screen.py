"""アサイン専用の全画面ダイアログ(要望 168 段階 1・2)。

対象タスク 1 件の試算のコピーを持ち、`GanttChart`の埋め込みモードで読み取り専用に描く。左にチームごとの
メンバー一覧、チャートのタスク行の直下に割り当ての行(週・日のセル)を置き、メンバーをドラッグアンドドロップ
で週(日)に割り当てる。確定で`on_confirm(trial)`を呼び、キャンセルでは何も反映しない。変更があるとき
(`is_dirty`)だけ、捨てる確認を出す。
"""

from collections.abc import Callable, Sequence
from copy import deepcopy
from contextlib import nullcontext
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from math import isfinite

from nicegui import context, ui

from projectapp import clock
from projectapp.assign_drag import (
    ASSIGN_DRAG_CSS,
    ASSIGN_DRAG_JS,
    ASSIGN_DROP_EVENT,
    ASSIGN_SELECT_EVENT,
)
from projectapp.assign_load import (
    MEMBER_CSS,
    load_summary,
    load_svg,
    DATED_BAR_PX,
    OVERLAY_HEIGHT_PX,
    member_color,
    overlay_summary,
    overlay_svg,
)

from projectapp.shortage import (
    compare_changed,
    compare_hint,
    compare_text,
    TrialCompare,
    compare_trial,
    required_rate,
    required_rate_hint,
    required_rate_text,
    burn_hint,
    burn_text,
    shortage_hint,
    shortage_text,
    task_shortage,
    weekly_burn,
)
from projectapp.assign_trial import (
    AssignTrial,
    CellPlan,
    TeamGroup,
    addable_tasks,
    apply_trial,
    cell_plan,
    is_assignable,
    is_dirty,
    start_trial,
    team_groups,
    trials_hidden_ids,
    trials_project,
)
from projectapp.avatar import avatar
from projectapp.config import DEFAULT_NAME_WIDTH_PX
from projectapp.daily_crew import (
    WEEK_DAYS,
    Cell,
    Segment,
    add_member,
    add_member_range,
    cell_in_range,
    current_allocation,
    merge_week,
    ordered_cells,
    remove_member,
    segments,
    set_allocation,
    set_allocation_all,
    split_week,
    to_weekly,
)
from projectapp.dashboard import Period, daily_loads
from projectapp.forms import disposable
from projectapp.gantt import GanttActions, GanttChart, ViewOptions, from_name
from projectapp.models import (
    MAX_ALLOCATION,
    MAX_WEEKS,
    MIN_ALLOCATION,
    Assignee,
    Project,
    Task,
)
from projectapp.task_dialog import RangeSlider
from projectapp.timeline import (
    DEFAULT_FISCAL_START_MONTH,
    Column,
    Scale,
    interval_span,
)

ASSIGN_SCALES = (Scale.DAY, Scale.WEEK, Scale.MONTH)
WIDTH_FACTORS = (1, 2, 3, 4)  # 列の幅の倍率(要望 170)
DEFAULT_WIDTH_FACTOR = {
    Scale.DAY: 1,
    Scale.WEEK: 3,
    Scale.MONTH: 3,
}  # スケールごとの初期値
ROW_HEIGHT_PX = 40
CHIP_STEP_PX = 20  # アイコン 18px + すき間 2px
LINE_STEP_PX = 22  # セルの 1 段の高さ
BURN_ROW_PX = 18  # 消化の行の高さ
BURN_NARROW_PX = 120  # 週の幅がこれ未満なら、短い表記にする
MAX_START_DELAY = 365  # 開始の遅れの仮定の上限[日](要望 160)
ACTIVE: dict[
    str, "AssignScreen"
] = {}  # クライアント id → 今開いている画面(ドロップを受ける)
REGISTERED: set[str] = set()  # ドロップのイベントを登録済みのクライアント id


def read_only_actions() -> GanttActions:
    """読み取り専用の画面なので、チャートからの操作は何もしない(必須のコールバックだけ空で渡す)。"""
    return GanttActions(
        add_section=lambda: None,
        add_task=lambda path: None,
        add_top_task=lambda: None,
        edit_task=lambda path, ti: None,
        move_task=lambda src, dst, copy: None,
        shift_task=lambda path, ti, days: None,
        set_name_width=lambda width: None,
    )


# 人数が多いとき、スクロールする箱の子が縮んで重ならないようにする(要望 172)
SCROLL_BOX_CSS = ".assign-scroll-box > * { flex-shrink: 0 }"


class AssignScreen:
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
        joint = trials_project(
            project, list(self.trials.values())
        )  # 先行も試算を反映する
        self.plans: dict[str, CellPlan | None] = {
            tid: cell_plan(joint, trial.task, holidays)
            for tid, trial in self.trials.items()
        }
        self.title_label: ui.label | None = None
        self.chart: GanttChart | None = None
        self.width_toggle: ui.toggle | None = None
        self.dialog: ui.dialog | None = None
        self.screen_card: ui.card | None = None
        self.chips_box: ui.element | None = None
        self.client_id = ""
        self.members_box: ui.element | None = None
        self.rate_target: tuple[str, int, int | None] | None = None
        self.selection: tuple[Cell, Cell] | None = None
        self.shortage_label: ui.label | None = None
        self.required_label: ui.label | None = None
        self.delay_days = 0  # 開始が遅れたと仮定する日数(試算の仮定。保存しない)
        self.delay_input: ui.number | None = None
        self.compare_label: ui.label | None = None
        self.untouched_project: Project | None = (
            None  # 前の比較用の複製(開いている間は変わらない)
        )
        self.load_box: ui.element | None = None
        self.load_hidden: set[str] = set()
        self.load_open = True
        self.load_overlay = False  # 1 つのヒストグラムに重ねて見る(保存しない)
        self.rate_dialog: ui.dialog | None = None
        self.rate_slider: RangeSlider | None = None
        self.rate_number: ui.number | None = None
        self.rate_title: ui.label | None = None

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

    def reset_trial_set(self) -> None:
        """試算のタスクが増減したときの後始末: 前後の比較の基準・範囲選択・率のポップアップ・先行タスクの非表示を直す。"""
        self.untouched_project = (
            None  # 試算のタスクの組が変わるので、最初の比較で作り直す
        )
        self.selection = None
        self.rate_target = None
        if self.rate_dialog is not None:
            self.rate_dialog.close()
        if self.chart is not None:
            hidden = trials_hidden_ids(self.project, list(self.trials.values()))
            self.chart.options = replace(self.chart.options, excluded=hidden)
            # 行を隠すのは`task_filter.exclude`(`set_options`だけが`options`から作る)。続く`refresh`が描き直す
            self.chart.task_filter = replace(self.chart.task_filter, exclude=hidden)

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

    def open(self, parent: ui.element | None = None) -> None:
        """`parent`は、更新(refreshable)で消されない外側の要素。なければ呼び出しの文脈の下に作る。"""
        with parent if parent is not None else nullcontext():
            ui.add_css(ASSIGN_DRAG_CSS)
            ui.add_css(MEMBER_CSS)
            ui.add_css(SCROLL_BOX_CSS)
            # 画面を開いたあとの`add_head_html`は、`<script>`が実行されない。直接実行する(重複は JS が防ぐ)
            ui.run_javascript(ASSIGN_DRAG_JS)
            self.client_id = context.client.id
            ACTIVE[self.client_id] = self
            if (
                self.client_id not in REGISTERED
            ):  # クライアントごとに 1 回だけ。受けるのは今の画面
                REGISTERED.add(self.client_id)
                client_id = self.client_id
                ui.on(ASSIGN_DROP_EVENT, lambda e: drop_on_active(client_id, e.args))
                ui.on(
                    ASSIGN_SELECT_EVENT,
                    lambda e: select_on_active(client_id, e.args),
                )
            self.build()

    def build(self) -> None:
        with (
            disposable(ui.dialog()).props("persistent maximized") as dialog,
            ui.card()
            .classes("w-full h-full no-wrap")
            .style("overflow-y: auto")
            .mark("assign-screen") as card,
        ):
            self.dialog = dialog
            self.screen_card = card
            dialog.on("escape-key", lambda _e: self.cancel())
            with ui.row().classes("w-full items-center gap-4").style("flex: none"):
                self.title_label = (
                    ui.label(self.title_text())
                    .classes("text-h6 ellipsis")
                    .style("flex: 1 1 12rem; min-width: 8rem")
                    .mark("assign-task-title")
                )
                with (
                    ui.column().classes("gap-0").style("flex: 1 1 14rem; min-width: 0")
                ):
                    self.shortage_label = (
                        ui.label("").classes("text-body2").mark("assign-shortage")
                    )
                    self.required_label = (
                        ui.label("").classes("text-body2").mark("assign-required-rate")
                    )
                    self.required_label.set_visibility(False)
                    self.compare_label = (
                        ui.label("").classes("text-body2").mark("assign-compare")
                    )
                    self.compare_label.set_visibility(False)
                self.delay_input = (
                    ui.number(
                        "開始が遅れたら(日)",
                        value=0,
                        min=0,
                        max=MAX_START_DELAY,
                        step=1,
                        precision=0,
                        on_change=lambda e: self.set_delay(e.value),
                    )
                    .props("dense outlined")
                    .style("width: 6.5rem")
                    .mark("assign-start-delay")
                )
                ui.toggle(
                    {scale: scale.value for scale in ASSIGN_SCALES},
                    value=Scale.DAY,
                    on_change=lambda e: self.set_scale(Scale(e.value)),
                ).mark("assign-scale")
                self.width_toggle = (
                    ui.toggle(
                        {f: f"×{f}" for f in WIDTH_FACTORS},
                        value=DEFAULT_WIDTH_FACTOR[Scale.DAY],
                        on_change=lambda e: self.set_width_factor(e.value),
                    )
                    .props("dense")
                    .tooltip("チャートの列の幅")
                    .mark("assign-width")
                )
                ui.button("キャンセル", on_click=self.cancel).props("flat").mark(
                    "assign-cancel"
                )
                ui.button("確定", on_click=self.confirm).props("color=primary").mark(
                    "assign-confirm"
                )
            self.chips_box = (
                ui.row()
                .classes("w-full items-center gap-2")
                .style("flex: none")
                .mark("assign-task-chips")
            )
            with (
                ui.row()
                .classes("w-full no-wrap gap-2")
                .style("flex: 1 1 0; min-height: 16rem")
            ):
                self.members_panel(team_groups(self.project))
                with (
                    ui.element("div").classes("col").style("min-width: 0; height: 100%")
                ):
                    self.chart = GanttChart(
                        self.trials_project(),
                        self.holidays,
                        read_only_actions(),
                        now=self.now,
                        name_width=self.name_width,
                        fiscal_start_month=self.fiscal_start_month,
                    )
                    self.chart.task_extra = self.assign_row
                    self.chart.build_embedded(
                        ViewOptions(
                            read_only=True,
                            excluded=trials_hidden_ids(
                                self.project, list(self.trials.values())
                            ),
                            hide_excluded=True,
                        )
                    )
            self.build_load_panel()
            self.build_rate_popup()
        self.render_task_chips()
        self.render_shortage()
        self.render_required_rate()
        self.render_compare()
        dialog.open()

    # --- 左のメンバー一覧 ---

    def members_panel(self, groups: list[TeamGroup]) -> None:
        self.members_box = (
            ui.column()
            .classes("gap-2 assign-scroll-box")
            .style(
                "width: 14rem; flex: none; align-self: stretch; min-height: 0; overflow: auto"
            )
            .mark("assign-members")
        )
        with self.members_box:
            self.members_content(groups)

    def members_content(self, groups: list[TeamGroup]) -> None:
        assigned = {a.name for a in self.trial.task.assignees}
        if True:
            ui.label("メンバー").classes("text-subtitle2")
            if not groups:
                ui.label("メンバーがいません").classes("text-grey").mark(
                    "assign-no-members"
                )
            for group in groups:
                ui.label(group.name).classes("text-caption text-grey").mark(
                    f"assign-team-{group.name}"
                )
                with ui.row().classes("gap-1"):
                    for member in group.members:
                        chip = (
                            ui.row()
                            .classes("items-center no-wrap gap-1 q-px-xs")
                            .props("draggable=true")
                            .style(
                                "border: 1px solid rgba(128,128,128,0.5);"
                                " border-radius: 12px"
                            )
                            .mark(f"assign-member-{member.name}")
                        )
                        chip._props["data-assign-member"] = (
                            member.name
                        )  # 名前に引用符があっても壊れない
                        with chip:
                            avatar(member.name, member.icon, 24)
                            ui.label(member.name).classes("text-body2")
                        if member.name in assigned:
                            chip.style("border-color: #1976d2; border-width: 2px")
                            chip.mark(
                                f"assign-member-{member.name}",
                                f"assign-member-assigned-{member.name}",
                            )

    # --- チャートの中の割り当ての行(`GanttChart.task_extra`) ---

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
        # 狭いセル(日ごとの週)は、アイコンを折り返す。行の高さは、いちばん段の多いセルに合わせる
        lines = max((self.lines_needed(seg, columns, width) for seg in segs), default=1)
        row = (
            ui.element("div")
            .style(f"height: {row_height(lines)}px; position: relative; width: 100%")
            .mark("assign-row")
        )
        with row:
            if focused and self.selection is not None:
                ui.button("選択を解除", on_click=self.clear_selection).props(
                    "flat dense size=xs"
                ).style(
                    "position: absolute; left: 4px; top: -2px; z-index: 2;"
                    " min-height: 16px; padding: 0 4px"
                ).mark("assign-selection-clear")
            for seg in segs:
                self.cell(
                    task.id,
                    seg.week,
                    seg.day,
                    seg.first,
                    seg.last,
                    seg.crew,
                    columns,
                    width,
                    lines,
                )
            if task.weekly_crew or task.assignees:  # 担当者がいなければ日ごとにできない
                for week in range(weeks):
                    self.daily_toggle(task.id, week, columns, width)
        if focused:
            self.burn_row(weeks, columns, width)

    def burn_row(self, weeks: int, columns: list[Column], width: int) -> None:
        """割り当ての行の下に、週ごとの消化と残りを並べる(要望 168 段階 4b)。出せないときは何も出さない(理由は不足の行が言う)。"""
        if self.plan is None:
            return
        value = weekly_burn(
            self.trial.task,
            self.chart.project if self.chart is not None else self.trials_project(),
            self.holidays,
            self.now(),
            weeks,
            self.plan.origin,
            delay_days=self.delay_days,
        )
        if isinstance(value, str):
            return
        with (
            ui.element("div")
            .style(f"height: {BURN_ROW_PX}px; position: relative; width: 100%")
            .mark("assign-burn-row")
        ):
            for item in value:
                first = self.plan.origin + timedelta(days=WEEK_DAYS * item.week)
                left, span = self.edges(
                    first, first + timedelta(days=WEEK_DAYS - 1), columns, width
                )
                narrow = span < BURN_NARROW_PX
                more = item is value[-1] and item.left > 0  # セルの先にも残りがある
                ui.label(burn_text(item, narrow) + (" ›" if more else "")).classes(
                    "text-caption"
                ).style(
                    f"position: absolute; left: {from_name(left)};"
                    f" width: {max(span - 2, 0):.0f}px; top: 0; text-align: center;"
                    " overflow: hidden; white-space: nowrap; text-overflow: ellipsis;"
                    f" opacity: {0.5 if item.before <= 0 else 1}"
                ).props(
                    f'title="{burn_hint(item)}{"。この先も残りがあります" if more else ""}"'
                ).mark(f"assign-burn-{item.week}")

    def no_start_row(self) -> None:
        with (
            ui.element("div")
            .style(f"height: {ROW_HEIGHT_PX}px; position: relative; width: 100%")
            .mark("assign-row")
        ):
            ui.label("開始日がないため週に分けられません").classes(
                "text-caption text-grey"
            ).style(f"position: absolute; left: {from_name(8)}; top: 10px").mark(
                "assign-no-start"
            )

    def lines_needed(self, seg: Segment, columns: list[Column], width: int) -> int:
        _, span = self.edges(seg.first, seg.last, columns, width)
        return lines_for(len(seg.crew), span)

    def edges(
        self, first: date, last: date, columns: list[Column], width: int
    ) -> tuple[float, float]:
        """区間(first から last を含む)の、チャート内の左端と幅(px)。"""
        left, span = interval_span(
            datetime.combine(first, time.min),
            datetime.combine(last + timedelta(days=1), time.min),
            columns,
        )
        return left * width, span * width

    def cell(
        self,
        task_id: str,
        week: int,
        day: int | None,
        first: date,
        last: date,
        crew: list[Assignee],
        columns: list[Column],
        width: int,
        lines: int = 1,
    ) -> None:
        left, span = self.edges(first, last, columns, width)
        selected = (
            task_id == self.focus_id
            and self.selection is not None
            and cell_in_range(*self.selection, week, day)
        )
        marker = f"assign-cell-{week}" if day is None else f"assign-cell-{week}-{day}"
        props = f'data-assign-cell data-task="{task_id}" data-week="{week}"'
        if day is not None:
            props += f' data-day="{day}"'
        with (
            ui.row()
            .classes("items-start assign-selected" if selected else "items-start")
            .props(props)
            .style(
                f"position: absolute; left: {from_name(left)};"
                f" width: {max(span - 2, 0):.0f}px; top: 14px;"
                f" height: {lines * LINE_STEP_PX}px; display: flex; flex-wrap: wrap;"
                " align-content: flex-start; gap: 2px;"
                " border: 1px dashed rgba(128,128,128,0.6); border-radius: 4px;"
                " padding: 3px 2px"
            )
            .mark(marker)
        ):
            for assignee in crew:
                self.chip(task_id, assignee, week, day)

    # --- 負荷のヒストグラム(要望 168 段階 5) ---

    def build_load_panel(self) -> None:
        """チャートの下の`負荷`エクスパンダー。再描画される要素の外に置く。"""
        with (
            ui.expansion("負荷", value=True)
            .classes("w-full")
            .mark("assign-load") as panel
        ):
            panel.on_value_change(lambda e: self.on_load_toggle(e.value))
            self.load_box = (
                ui.column()
                .classes("w-full gap-1 assign-scroll-box")
                .style("max-height: min(14rem, 30vh); overflow-y: auto")
            )
            self.render_load()

    def on_load_toggle(self, value: bool) -> None:
        self.load_open = bool(value)
        if self.load_open:
            self.render_load()

    def set_load_overlay(self, value: bool) -> None:
        self.load_overlay = bool(value)
        self.render_load()

    def toggle_load(self, name: str) -> None:
        self.load_hidden ^= {name}
        self.render_load()

    def load_project(self) -> Project:
        """負荷の計算に使う、試算のタスクを差し戻したプロジェクトの複製。元のプロジェクトは変えない。"""
        loaded = deepcopy(self.project)
        for trial in self.trials.values():
            apply_trial(loaded, trial)
        return loaded

    def load_period(self) -> Period | None:
        """割り当ての行のセルが覆う日付(原点から週数ぶん)。開始日がなければ None。"""
        if self.plan is None:
            return None
        weeks = max(self.plan.weeks, len(self.trial.task.weekly_crew))
        return Period(
            self.plan.origin,
            self.plan.origin + timedelta(days=WEEK_DAYS * weeks - 1),
        )

    def render_load(self) -> None:
        """担当メンバーのトグルと、メンバーごとの日ごとの負荷の棒を描き直す。閉じている間は描かない。"""
        if self.load_box is None or not self.load_open:
            return
        self.load_box.clear()
        names = [a.name for a in self.trial.task.assignees]
        self.load_hidden &= set(names)
        period = self.load_period()
        with self.load_box:
            if period is None:
                ui.label("開始日がないため負荷を出せません").classes("text-grey").mark(
                    "assign-load-none"
                )
                return
            if not names:
                ui.label("担当者がいません").classes("text-grey").mark(
                    "assign-load-empty"
                )
                return
            loads = daily_loads(
                self.load_project(), self.holidays, period, frozenset(names)
            )
            with ui.row().classes("items-center gap-1"):
                for name in names:
                    self.load_toggle(name)
                ui.toggle(
                    {False: "個人ごと", True: "重ねる"},
                    value=self.load_overlay,
                    on_change=lambda e: self.set_load_overlay(e.value),
                ).props("dense no-caps").mark("assign-load-mode")
            if self.load_overlay:
                shown = [
                    (n, self.load_color(n), loads.get(n, []))
                    for n in names
                    if n not in self.load_hidden
                ]
                self.load_overlay_row(shown)
                return
            for name in names:
                if name not in self.load_hidden:
                    self.load_row(name, loads.get(name, []))

    def load_overlay_row(
        self, shown: list[tuple[str, str, list[tuple[date, float]]]]
    ) -> None:
        with (
            ui.row()
            .classes("items-center no-wrap gap-2 w-full")
            .mark("assign-load-overlay")
        ):
            with ui.element("div").style("flex: 1 1 0; min-width: 0; overflow-x: auto"):
                ui.html(
                    overlay_svg(shown, DATED_BAR_PX, OVERLAY_HEIGHT_PX, labels=True),
                    sanitize=False,
                )
            ui.label(overlay_summary(shown)).classes("text-caption text-grey").style(
                "flex: none"
            ).mark("assign-load-overlay-summary")

    def load_color(self, name: str) -> str:
        """メンバーの色。プロジェクトのメンバー一覧の並びで決まる(担当の出入りで変わらない)。"""
        names = [m.name for m in self.project.members]
        return member_color(names.index(name) if name in names else 0)

    def load_toggle(self, name: str) -> None:
        icon = next((m.icon for m in self.project.members if m.name == name), "")
        hidden = name in self.load_hidden
        avatar(name, icon, 22).tooltip(name).style(
            f"cursor: pointer; box-shadow: 0 0 0 2px {self.load_color(name)}"
            + ("; opacity: 0.35" if hidden else "")
        ).on("click", lambda n=name: self.toggle_load(n)).mark(
            f"assign-load-toggle-{name}"
        )

    def load_row(self, name: str, days: list[tuple[date, float]]) -> None:
        icon = next((m.icon for m in self.project.members if m.name == name), "")
        with (
            ui.row()
            .classes("items-center no-wrap gap-2 w-full")
            .mark(f"assign-load-row-{name}")
        ):
            avatar(name, icon, 20).style(
                f"box-shadow: 0 0 0 2px {self.load_color(name)}"
            )
            ui.label(name).classes("text-body2").style("width: 6rem; flex: none")
            with ui.element("div").style("flex: 1 1 0; min-width: 0; overflow-x: auto"):
                ui.html(
                    load_svg(days, self.load_color(name), DATED_BAR_PX, labels=True),
                    sanitize=False,
                )
            ui.label(load_summary(days)).classes("text-caption text-grey").style(
                "flex: none"
            ).mark(f"assign-load-summary-{name}")

    # --- 割り当て率のポップアップ(要望 168 段階 3a) ---

    def build_rate_popup(self) -> None:
        """率のポップアップを 1 つだけ作る。チャートの再描画で消えない場所(`refreshable`の外)に置く。"""
        with (
            ui.dialog() as popup,
            ui.card()
            .classes("gap-2")
            .style("min-width: 18rem")
            .mark("assign-rate-popup"),
        ):
            self.rate_title = (
                ui.label("").classes("text-subtitle2").mark("assign-rate-title")
            )
            # 画面の倍率(CSS zoom)の中でも、つまみがずれない標準の入力(要望 144 の学び)
            self.rate_slider = (
                RangeSlider(
                    round(MIN_ALLOCATION * 100), round(MAX_ALLOCATION * 100), 100
                )
                .classes("w-full")
                .mark("assign-rate-slider")
            )
            # min・max は付けない(付けると blur で範囲に丸めてから受け取り、範囲外を通知できない)。整数に整える
            self.rate_number = ui.number(
                "割り当て率(%)", value=100, step=1, precision=0
            ).mark("assign-rate-number")
            with ui.row().classes("w-full justify-between"):
                ui.button(
                    "このメンバーの全週に適用", on_click=self.apply_rate_all
                ).props("flat").mark("assign-rate-all")
                ui.button("閉じる", on_click=popup.close).props("flat").mark(
                    "assign-rate-close"
                )
        self.rate_dialog = popup
        slider, number = self.rate_slider, self.rate_number
        # ドラッグ中は数値欄の表示だけ合わせ、離したときに試算へ反映する
        slider.on_value_change(lambda e: number.set_value(e.value))
        slider.on_release(lambda: self.apply_rate(slider.value))
        number.on("blur", lambda _e: self.apply_rate(number.value))
        number.on("keydown.enter", lambda _e: self.apply_rate(number.value))

    def open_rate(
        self, name: str, week: int, day: int | None, task_id: str | None = None
    ) -> None:
        self.focus_on(task_id)
        self.rate_target = (name, week, day)
        self.show_rate()
        if self.rate_dialog is not None and self.rate_target is not None:
            if self.rate_slider is not None:
                # 動かした値は画面へ送り返していないので、開く前に画面の属性を今の値へ合わせる(100 のまま出るのを防ぐ)
                self.rate_slider.update()
            self.rate_dialog.open()

    def show_rate(self) -> None:
        """試算の今の率を、ポップアップの見出し・スライダー・数値欄に出す。そのセルにいなければ閉じる。"""
        if self.rate_target is None:
            return
        name, week, day = self.rate_target
        current = current_allocation(self.trial.task, name, week, day)
        if (
            current is None
            or self.rate_slider is None
            or self.rate_number is None
            or self.rate_title is None
        ):
            self.rate_target = None
            if self.rate_dialog is not None:
                self.rate_dialog.close()
            return
        percent = round(current * 100, 2)
        title = f"{name} 第 {week + 1} 週"
        self.rate_title.set_text(title if day is None else f"{title} {day + 1} 日目")
        self.rate_slider.set_value(round(percent))
        self.rate_number.set_value(percent)

    def apply_rate(self, percent: object) -> None:
        if self.rate_target is None or self.plan is None:
            return
        whole = whole_percent(percent)
        if whole is None:
            ui.notify("割り当て率は 1〜100% で入れてください", type="warning")
            self.show_rate()  # 表示は直前の値に戻す
            return
        name, week, day = self.rate_target
        result = set_allocation(
            self.trial.task, name, whole / 100, week, day, weeks=self.plan.weeks
        )
        if result is None:  # 今と同じ値・そのセルにいない
            self.show_rate()
            return
        self.trial.task = result
        self.refresh()
        self.show_rate()

    def apply_rate_all(self) -> None:
        if self.rate_target is None or self.rate_number is None:
            return
        whole = whole_percent(self.rate_number.value)
        if whole is None:
            ui.notify("割り当て率は 1〜100% で入れてください", type="warning")
            self.show_rate()
            return
        result = set_allocation_all(self.trial.task, self.rate_target[0], whole / 100)
        if result is None:
            ui.notify("変わる週がありません", type="info")
            return
        self.trial.task = result
        self.refresh()
        self.show_rate()

    def chip(
        self, task_id: str, assignee: Assignee, week: int, day: int | None
    ) -> None:
        """アイコンだけのチップ(名前と率はツールチップ)。アイコンのクリックで率のポップアップ。
        `×`は、マウスを乗せたときにアイコンの角に出す。率が 100% でなければ、角に数字を重ねる。"""
        name = assignee.name
        icon = next((m.icon for m in self.project.members if m.name == name), "")
        suffix = f"{week}-{name}" if day is None else f"{week}-{day}-{name}"
        percent = round(assignee.allocation * 100)
        with ui.element("div").classes("assign-chip").mark(f"assign-chip-{suffix}"):
            avatar(name, icon, 18).tooltip(
                name if percent == 100 else f"{name} {percent}%"
            ).style("cursor: pointer").on(
                "click",
                lambda n=name, w=week, d=day, t=task_id: self.open_rate(n, w, d, t),
            ).mark(f"assign-open-rate-{suffix}")
            if percent != 100:
                ui.label(str(percent)).classes("assign-rate-badge").mark(
                    f"assign-rate-badge-{suffix}"
                )
            ui.button(
                icon="close",
                on_click=lambda n=name, w=week, d=day, t=task_id: self.remove_member_at(
                    n, w, d, t
                ),
            ).props("flat dense round size=6px").classes("assign-remove").mark(
                f"assign-remove-{suffix}"
            )

    def daily_toggle(
        self, task_id: str, week: int, columns: list[Column], width: int
    ) -> None:
        plan = self.plans[task_id]
        assert plan is not None
        first = plan.origin + timedelta(days=WEEK_DAYS * week)
        left, _ = self.edges(first, first, columns, width)
        daily = week in self.trials[task_id].task.daily_crew
        ui.button(
            "週に戻す" if daily else "日ごと",
            on_click=lambda w=week, t=task_id: self.toggle_daily(w, t),
        ).props("flat dense size=xs").style(
            f"position: absolute; left: {from_name(left)}; top: -2px; z-index: 2;"
            " min-height: 16px; padding: 0 4px"
        ).mark(f"assign-daily-{week}")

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

    # --- 操作 ---

    def delay_prefix(self) -> str:
        """遅れを仮定しているときの、行の先頭の断り書き。"""
        return f"開始が {self.delay_days} 日遅れると: " if self.delay_days else ""

    def set_delay(self, value: object) -> None:
        """開始が遅れたと仮定する日数(要望 160)。整数で 0〜`MAX_START_DELAY`に丸める。空・不正な値は 0。
        試算には含めず、保存しない。変わったときだけ、チャートと各行を描き直す。"""
        try:
            number = float(str(value))
        except (TypeError, ValueError):
            number = 0.0
        if number != number:  # nan
            number = 0.0
        days = int(
            min(max(number, 0.0), MAX_START_DELAY)
        )  # inf・巨大な数は上限に丸める
        if (
            self.delay_input is not None
            and value is not None
            and self.delay_input.value != days
        ):
            self.delay_input.set_value(days)  # 範囲外・小数は、丸めた値を欄へ戻す
        if days == self.delay_days:
            return
        self.delay_days = days
        self.refresh()

    def render_shortage(self, project: Project | None = None) -> None:
        """基準日までの不足・余裕を、ヘッダーの 1 行に出す。出せないときは理由を薄く出す。"""
        label = self.shortage_label
        if label is None:
            return
        value = task_shortage(
            self.trial.task,
            project or self.trials_project(),
            self.holidays,
            self.now(),
            delay_days=self.delay_days,
        )
        if isinstance(value, str):
            label.set_text(f"{self.prefix()}不足は出せません: {value}")
            label.classes(replace="text-body2 text-grey")
            label.style(replace="")
            label.props(remove="title")
            return
        label.set_text(self.prefix() + shortage_text(value))
        color = "text-body2" + (" text-bold" if value.kind == "不足" else "")
        label.classes(replace=color)
        label.style(
            "color: var(--warning)" if value.kind == "不足" else "color: inherit"
        )
        label.props(f'title="{shortage_hint(value)}"')

    def render_required_rate(self, project: Project | None = None) -> None:
        """基準日に間に合う率の倍率を、不足の行の下に出す。不足でないとき・出せないときは行ごと隠す。"""
        label = self.required_label
        if label is None:
            return
        value = required_rate(
            self.trial.task,
            project or self.trials_project(),
            self.holidays,
            self.now(),
            delay_days=self.delay_days,
        )
        if isinstance(value, str):
            label.set_visibility(False)
            return
        label.set_text(self.prefix() + required_rate_text(value))
        label.style(
            replace="color: var(--warning)"
            if value.factor is None
            else "color: inherit"
        )
        label.props(f'title="{required_rate_hint(value)}"')
        label.set_visibility(True)

    def compare_values(self, project: Project | None = None) -> dict[str, TrialCompare]:
        """全試算のタスクごとの、前(開いた時点)と後(今の試算)の比較。前も後と同じ作りの複製で数える。
        複製には、先行がまとめのときの子が入らないので、元のプロジェクトのまま数えると、何も変えていなくても差が出る。"""
        if (
            self.untouched_project is None
        ):  # 開いている間は変わらないので、最初の 1 回だけ作る
            untouched = [
                AssignTrial(t.original, t.original) for t in self.trials.values()
            ]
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
            if (
                before is not None
                and after is not None
                and before.date() != after.date()
            ):
                marks[tid] = before
        self.chart.compare_marks = marks

    def render_compare(
        self, project: Project | None = None, value: TrialCompare | None = None
    ) -> None:
        """画面を開いた時点(前)と今の試算(後)の、完了予定と不足の変化を出す。変化がないときは行ごと隠す。"""
        label = self.compare_label
        if label is None:
            return
        value = value or self.compare_value(project)
        if not compare_changed(value):
            label.set_visibility(False)
            return
        label.set_text(self.task_prefix() + compare_text(value))
        label.props(f'title="{compare_hint(value)}"')
        label.set_visibility(True)

    def refresh(self) -> None:
        """試算のタスクから複製を作り直し、チャート(棒・完了予定・警告)と割り当ての行を描き直す。"""
        # 率を下げると完了予定が後ろへ伸びるので、セルの週の数は試算の終了に合わせて取り直す(開始日がなければそのまま)
        trial = self.trials_project()
        for tid, entry in self.trials.items():
            self.plans[tid] = (
                cell_plan(trial, entry.task, self.holidays) or self.plans[tid]
            )
        values = self.compare_values(trial)
        self.set_compare_marks(values)  # 描き直しの前に渡す
        if self.chart is not None:
            self.chart.set_project(trial)
        if self.members_box is not None:
            self.members_box.clear()
            with self.members_box:
                self.members_content(team_groups(self.project))
        self.render_task_chips()
        self.render_load()
        self.render_shortage(trial)
        self.render_required_rate(trial)
        self.render_compare(trial, values[self.focus_id])
        if self.title_label is not None:
            self.title_label.set_text(self.title_text())

    def select_range(self, first: Cell, last: Cell, task_id: str | None = None) -> None:
        """割り当ての行で選んだ範囲(両端を含む)を、日付の順にして持つ。開始日がない・範囲外の週なら無視する。"""
        self.focus_on(task_id)
        if self.plan is None:
            return
        for week, day in (first, last):
            if not 0 <= week < MAX_WEEKS or (
                day is not None and not 0 <= day < WEEK_DAYS
            ):
                return
        self.selection = ordered_cells(first, last)
        self.refresh()

    def clear_selection(self) -> None:
        if self.selection is not None:
            self.selection = None
            self.refresh()

    def drop_member(
        self, name: str, week: int, day: int | None, task_id: str | None = None
    ) -> None:
        self.focus_on(task_id)
        if self.plan is None:
            ui.notify("開始日がないため週に分けられません", type="warning")
            return
        if name not in {m.name for m in self.project.members}:
            ui.notify("このメンバーは名簿にいません", type="warning")
            return
        selection = self.selection
        if selection is not None and cell_in_range(*selection, week, day):
            ranged = add_member_range(
                self.trial.task, name, *selection, weeks=self.plan.weeks
            )
            if ranged is None:
                ui.notify("すでに割り当てています", type="warning")
                return
            self.trial.task = ranged
            self.selection = None
            self.refresh()
            return
        result = add_member(self.trial.task, name, week, day, weeks=self.plan.weeks)
        if result is None:
            reason = (
                "すでに割り当てています"
                if self.already_in(name, week, day)
                else "この週には割り当てられません"
            )
            ui.notify(reason, type="warning")
            return
        self.trial.task = result
        self.refresh()

    def already_in(self, name: str, week: int, day: int | None) -> bool:
        task = self.trial.task
        if not task.weekly_crew:
            return name in {a.name for a in task.assignees}
        if week >= len(task.weekly_crew):
            return False
        if week in task.daily_crew:
            days = range(WEEK_DAYS) if day is None else [day]
            return all(
                name in {a.name for a in task.daily_crew[week][j]}
                for j in days
                if 0 <= j < WEEK_DAYS
            )
        return name in {a.name for a in task.weekly_crew[week]}

    def remove_member_at(
        self, name: str, week: int, day: int | None, task_id: str | None = None
    ) -> None:
        self.focus_on(task_id)
        weeks = self.plan.weeks if self.plan is not None else 1
        result = remove_member(self.trial.task, name, week, day, weeks=weeks)
        if result is None:
            ui.notify("最後の 1 人は外せません", type="warning")
            return
        self.trial.task = result
        self.refresh()

    def toggle_daily(self, week: int, task_id: str | None = None) -> None:
        self.focus_on(task_id)
        task = self.trial.task
        if not task.weekly_crew:  # 週ごとでなければ、先に週ごとにする
            weekly = to_weekly(task, self.plan.weeks if self.plan is not None else 1)
            if weekly is None:
                ui.notify("担当者がいないため、日ごとにできません", type="warning")
                return
            task = weekly
        result = (
            merge_week(task, week)
            if week in task.daily_crew
            else split_week(task, week)
        )
        if result is None:
            ui.notify("この週は日ごとに変えられません", type="warning")
            return
        self.selection = None  # セルの並びが変わるので外す
        self.trial.task = result
        self.refresh()

    def set_scale(self, scale: Scale) -> None:
        """スケールを切り替える。幅の倍率は、そのスケールの初期値に戻る(要望 170)。"""
        factor = DEFAULT_WIDTH_FACTOR[scale]
        if self.chart is not None:
            self.chart.options = replace(self.chart.options, width_factor=factor)
        if self.width_toggle is not None:
            self.width_toggle.set_value(
                factor
            )  # 倍率は上で適用済み(on_change は何もしない)
        if self.chart is not None:
            self.chart.set_scale(scale)

    def set_width_factor(self, factor: int) -> None:
        if self.chart is not None and factor != self.chart.options.width_factor:
            self.chart.set_width_factor(factor)

    def confirm(self) -> None:
        self.close()
        self.on_confirm(list(self.trials.values()))

    def is_dirty(self) -> bool:
        """どれか 1 件でも、開いた時点から変わっているか。"""
        return any(is_dirty(trial) for trial in self.trials.values())

    def cancel(self) -> None:
        if not self.is_dirty():
            self.close()
            return
        with disposable(ui.dialog()) as ask, ui.card().mark("assign-discard"):
            ui.label("変更を捨てますか?")
            with ui.row():
                ui.button("戻る", on_click=ask.close).props("flat").mark(
                    "assign-discard-no"
                )
                ui.button("捨てる", on_click=lambda: (ask.close(), self.close())).props(
                    "color=negative"
                ).mark("assign-discard-yes")
        ask.open()

    def close(self) -> None:
        if ACTIVE.get(self.client_id) is self:
            del ACTIVE[self.client_id]
        if self.rate_dialog is not None:
            self.rate_dialog.close()
        if self.dialog is not None:
            self.dialog.close()


def whole_percent(value: object) -> int | None:
    """入力された割り当て率(%)を整数に丸める。数でない・`nan`・丸めて 1〜100 の外なら None。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not isfinite(value):
        return None
    whole = round(value)
    if not round(MIN_ALLOCATION * 100) <= whole <= round(MAX_ALLOCATION * 100):
        return None
    return whole


def cell_of(item: dict) -> Cell:
    """JS から来た`{week, day}`を`(週, 日 or None)`にする。"""
    day = item["day"]
    return int(item["week"]), None if day is None else int(day)


def select_on_active(client_id: str, args: dict) -> None:
    """範囲の選択のイベントを、そのクライアントで今開いている画面に渡す。"""
    screen = ACTIVE.get(client_id)
    if screen is not None:
        screen.select_range(
            cell_of(args["first"]), cell_of(args["last"]), args.get("task")
        )


def lines_for(count: int, span_px: float) -> int:
    """幅`span_px`のセルに、アイコン`count`個を並べるときの段の数(1 段に最低 1 個は入れる)。"""
    per_line = max(int((span_px - 6) // CHIP_STEP_PX), 1)
    return max(-(-count // per_line), 1)


def row_height(lines: int) -> int:
    """割り当ての行の高さ。段の数に合わせて広げる(ヘッダーのボタンの分を含む)。"""
    return max(ROW_HEIGHT_PX, 18 + lines * LINE_STEP_PX)


def drop_on_active(client_id: str, args: dict) -> None:
    """ドロップのイベントを、そのクライアントで今開いている画面に渡す。"""
    screen = ACTIVE.get(client_id)
    if screen is not None:
        day = args["day"]
        screen.drop_member(
            str(args["name"]),
            int(args["week"]),
            None if day is None else int(day),
            args.get("task"),
        )
