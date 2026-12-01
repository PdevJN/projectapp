from pathlib import Path
import subprocess
import shutil
import json
import asyncio
import re
from collections.abc import Callable
from dataclasses import replace
from datetime import date, datetime, time

import pytest
from nicegui import ui
from nicegui.testing import User

from header_cells import header_cells, settles, should_not_see_column, should_see_column
from projectapp.arrange import section_key
from projectapp.calendar import DayKind
from projectapp.config import (
    DEFAULT_NAME_WIDTH_PX,
    MAX_NAME_WIDTH_PX,
    MIN_NAME_WIDTH_PX,
)
from projectapp.filtering import TaskFilter
from projectapp.gantt_drag import CHART_DRAG_CSS
from projectapp.gantt import (
    CHECKPOINT_MARKER_PX,
    COLUMN_WIDTH_PX,
    SHOW_CHART_JS,
    TRACK_SCROLL_JS,
    TODAY_COLOR,
    TODAY_CSS,
    TODAY_DARK_COLOR,
    TODAY_LINE_WIDTH_PX,
    BAR_SHIFT_CLICK_JS,
    PLAIN_CLICK_JS,
    WEEK_PX,
    today_scroll_js,
    week_scroll_js,
    ViewOptions,
    crew_text,
    SHIFT_HINT,
    SHIFT_TOOLTIP_CSS,
    SHIFT_TRACK_JS,
    week_chip_text,
    week_summary,
    ADD_ROW_HEIGHT_PX,
    LINK_CSS,
    ROW_HEIGHT_PX,
    PRIORITY_BACKGROUND_VAR,
    PRIORITY_BACKGROUNDS,
    PRIORITY_CLASSES,
    PRIORITY_CSS,
    PRIORITY_DARK_BACKGROUNDS,
    CHART_MAX_HEIGHT,
    CHART_TOP_OFFSET_PX,
    REFRESH_SCROLLBARS_JS,
    SCROLL_RESET_JS,
    SCROLL_TO_LEFT_JS,
    SCROLL_TO_TOP_JS,
    STICKY_CSS,
    STICKY_Z_HEADER,
    STICKY_Z_NAME,
    STICKY_Z_SPACER,
    ACTUAL_HEIGHT_PX,
    ACTUAL_TOP_PX,
    PLANNED_OPACITY,
    planned_background,
    fill_percent,
    PROGRESS_STATE_COLORS,
    PROGRESS_STATE_MARKS,
    STATUS_CLASSES,
    STATUS_COLOR_VAR,
    STATUS_COLORS,
    STATUS_CSS,
    STATUS_DARK_COLORS,
    PROGRESS_CSS,
    PROGRESS_STATE_CLASSES,
    PROGRESS_STATE_DARK_COLORS,
    DEADLINE_MARKER_HALF_PX,
    GRID_BORDER,
    from_name,
    KIND_COLORS,
    MIN_BAR_PX,
    SCROLLBAR_ROOM_PX,
    SEARCH_ENTER_JS,
    OVERDUE_COLOR,
    GanttActions,
    GanttChart,
    header_cell_html,
)
from projectapp.reference import Reference
from projectapp.timeline import Column, build_columns, today_position
from projectapp.models import (
    Assignee,
    Category,
    Actual,
    Event,
    Member,
    Membership,
    OverloadSpan,
    Priority,
    Project,
    ReferenceMode,
    ReferenceValue,
    Section,
    Status,
    Task,
    TaskKind,
    TaskUrl,
    Team,
    UrlTemplate,
    WorkDay,
)
from projectapp.timeline import ProgressState, Scale

BASE = date(2026, 10, 5)  # 月曜


class Recorder:
    """操作のコールバックを記録する。"""

    def __init__(self) -> None:
        self.events: list[tuple[str, tuple[object, ...]]] = []
        self.actions = GanttActions(
            add_section=lambda: self.events.append(("add_section", ())),
            add_task=lambda si: self.events.append(("add_task", (si,))),
            add_top_task=lambda: self.events.append(("add_top_task", ())),
            edit_task=lambda si, ti: self.events.append(("edit_task", (si, ti))),
            move_task=lambda src, dst, copy: self.events.append(
                ("move_task", (src, dst, copy))
            ),
            shift_task=lambda si, ti, days: self.events.append(
                ("shift_task", (si, ti, days))
            ),
            set_name_width=lambda width: self.events.append(
                ("set_name_width", (width,))
            ),
            set_width_factor=lambda factor: self.events.append(
                ("set_width_factor", (factor,))
            ),
            add_subsection=lambda path: self.events.append(("add_subsection", (path,))),
            decompose_task=lambda path, ti: self.events.append(
                ("decompose_task", (path, ti))
            ),
            open_assign=lambda path, ti: self.events.append(
                ("open_assign", (path, ti))
            ),
            open_assign_selected=lambda ids: self.events.append(
                ("open_assign_selected", (ids,))
            ),
            add_extra_effort=lambda path, ti: self.events.append(
                ("add_extra_effort", (path, ti))
            ),
            bulk_edit=lambda ids: self.events.append(("bulk_edit", (ids,))),
            bulk_delete=lambda ids: self.events.append(("bulk_delete", (ids,))),
            copy_task=lambda path, ti: self.events.append(("copy_task", (path, ti))),
            rename_task=lambda path, ti: self.events.append(
                ("rename_task", (path, ti))
            ),
            delete_task=lambda path, ti: self.events.append(
                ("delete_task", (path, ti))
            ),
            copy_section=lambda path: self.events.append(("copy_section", (path,))),
            rename_section=lambda path: self.events.append(("rename_section", (path,))),
            overview_section=lambda path: self.events.append(
                ("overview_section", (path,))
            ),
            events_section=lambda path: self.events.append(("events_section", (path,))),
            overview_summary=lambda task_id: self.events.append(
                ("overview_summary", (task_id,))
            ),
            delete_section=lambda path: self.events.append(("delete_section", (path,))),
            move_section=lambda src, dst: self.events.append(
                ("move_section", (src, dst))
            ),
            add_named_task=lambda path, index, name: self.events.append(
                ("add_named_task", (path, index, name))
            ),
            add_detailed_task=lambda path, index, name, parent: self.events.append(
                ("add_detailed_task", (path, index, name, parent))
            ),
            add_named_child=lambda path, index, name, parent: self.events.append(
                ("add_named_child", (path, index, name, parent))
            ),
            add_named_summary=lambda path, index, name: self.events.append(
                ("add_named_summary", (path, index, name))
            ),
            add_named_section=lambda parent, name: self.events.append(
                ("add_named_section", (parent, name))
            ),
            toggle_weeks=lambda path, ti: self.events.append(
                ("toggle_weeks", (path, ti))
            ),
            edit_week_crew=lambda path, ti, week: self.events.append(
                ("edit_week_crew", (path, ti, week))
            ),
            edit_progress=lambda path, ti: self.events.append(
                ("edit_progress", (path, ti))
            ),
            open_reference=lambda task_id: self.events.append(
                ("open_reference", (task_id,))
            ),
            refresh_reference=lambda path, ti: self.events.append(
                ("refresh_reference", (path, ti))
            ),
        )

    @property
    def opened_references(self) -> list[object]:
        return [args[0] for name, args in self.events if name == "open_reference"]

    @property
    def refreshed(self) -> list[object]:
        return [args for name, args in self.events if name == "refresh_reference"]


def sample_project() -> Project:
    task = Task(
        "設計",
        planned_start=datetime(2026, 10, 5, 12),
        planned_end=datetime(2026, 10, 7, 12),
        color="#ff0000",
    )
    return Project(
        "demo", base_date=BASE, sections=[Section("開発", [task, Task("未設定")])]
    )


def mount(
    project: Project,
    holidays: dict[date, str] | None = None,
    now: datetime = datetime(2026, 10, 1),
) -> Recorder:
    recorder = Recorder()

    @ui.page("/")
    def index() -> None:
        GanttChart(project, holidays or {}, recorder.actions, now=lambda: now).build()

    return recorder


@pytest.mark.smoke
async def test_renders_sections_tasks_and_bars(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    await user.should_see("開発")
    await user.should_see("設計")
    await user.should_see("未設定")
    await user.should_see(marker="bar-0-0")
    await user.should_not_see(marker="bar-0-1")


@pytest.mark.smoke
async def test_bar_geometry_and_color(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    bar = user.find(marker="bar-0-0").elements.pop()
    assert bar._style["left"] == from_name(20.0)  # 0.5 * 40
    assert bar._style["width"] == "80.0px"  # 2.0 * 40
    assert bar._style["background"] == planned_background(STATUS_COLOR_VAR)


async def test_day_scale_colors_weekends_and_holidays(user: User) -> None:
    mount(sample_project(), {date(2026, 10, 7): "テスト祝日"})
    await user.open("/")
    html = user.find(marker="stripes").elements.pop().content
    assert html.count(KIND_COLORS[DayKind.HOLIDAY]) == 1
    assert html.count(KIND_COLORS[DayKind.SATURDAY]) == 6
    assert html.count(KIND_COLORS[DayKind.SUNDAY]) == 6


async def test_holiday_wins_over_sunday(user: User) -> None:
    mount(sample_project(), {date(2026, 10, 11): "日曜の祝日"})
    await user.open("/")
    html = user.find(marker="stripes").elements.pop().content
    assert html.count(KIND_COLORS[DayKind.HOLIDAY]) == 1
    assert html.count(KIND_COLORS[DayKind.SUNDAY]) == 5


NOON = datetime(2026, 10, 7, 12)  # sample_project の開始(10/5)から 2.5 列目


async def test_day_scale_draws_the_today_line_at_the_current_time(user: User) -> None:
    mount(sample_project(), now=NOON)
    await user.open("/")
    line = user.find(marker="today-line").elements.pop()
    assert line._style["left"] == from_name(
        2.5 * COLUMN_WIDTH_PX[Scale.DAY] - TODAY_LINE_WIDTH_PX / 2
    )
    assert line._style["width"] == f"{TODAY_LINE_WIDTH_PX}px"
    assert line._style["pointer-events"] == "none"


async def test_week_and_month_scales_draw_the_today_line_in_the_middle(
    user: User,
) -> None:
    charts, _ = mount_chart(sample_project(), now=NOON)
    await user.open("/")
    for scale in (Scale.WEEK, Scale.MONTH):
        charts[0].set_scale(scale)
        columns = build_columns(charts[0].project, scale, {})
        expected = from_name(
            today_position(NOON, columns, scale) * COLUMN_WIDTH_PX[scale]
            - TODAY_LINE_WIDTH_PX / 2
        )
        for _ in range(10):  # 描き直しは背景タスクで起きる
            line = user.find(marker="today-line").elements.pop()
            if line._style["left"] == expected:
                break
            await asyncio.sleep(0.1)
        assert line._style["left"] == expected


async def test_no_today_line_when_today_is_outside_the_range(user: User) -> None:
    mount(sample_project(), now=datetime(2026, 10, 1))  # 範囲(10/5〜)の前
    await user.open("/")
    await user.should_not_see(marker="today-line")


async def test_no_today_line_when_show_today_is_off(user: User) -> None:
    charts, _ = mount_chart(sample_project(), now=NOON)
    await user.open("/")
    await user.should_see(marker="today-line")
    charts[0].set_options(ViewOptions(show_today=False))
    await user.should_not_see(marker="today-line")


async def test_today_line_is_drawn_without_tasks(user: User) -> None:
    mount(Project("empty", base_date=BASE), now=NOON)
    await user.open("/")
    await user.should_see(marker="today-line")


def test_today_line_colors_are_red_in_both_themes() -> None:
    assert TODAY_COLOR in TODAY_CSS and TODAY_DARK_COLOR in TODAY_CSS
    assert "body.body--dark" in TODAY_CSS


@pytest.mark.smoke
async def test_week_scale_has_no_stripes_and_scales_bars(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    user.find(marker="scale-toggle").elements.pop().set_value(Scale.WEEK)
    await user.should_not_see(marker="stripes")
    await user.should_see("5~")
    assert header_cells(user)["2026-10-05"][0] == "5~"
    bar = user.find(marker="bar-0-0").elements.pop()
    assert bar._style["left"] == from_name(4.0)  # 0.5 / 7 * 56
    assert bar._style["width"] == "16.0px"  # 2 / 7 * 56


async def test_month_scale_labels(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    user.find(marker="scale-toggle").elements.pop().set_value(Scale.MONTH)
    await should_see_column(user, "2026-10-01")
    assert header_cells(user)["2026-10-01"][0] == "10月"


async def test_clicks_call_the_actions(user: User) -> None:
    recorder = mount(sample_project())
    await user.open("/")
    user.find(marker="add-task-0").click()
    user.find(marker="add-section").click()
    assert recorder.events == [
        ("add_task", ((0,),)),
        ("add_section", ()),
    ]


async def test_left_click_does_not_edit_the_task(user: User) -> None:
    # 編集は右クリックのメニューからだけ。名前の欄・締切・実績・チェックポイントの左クリックでは開かない
    # (バーは Shift クリックだけが進捗度・実績の簡易入力を呼ぶ。ふつうのクリックを送らないことは、下のスクリプトのテストで確かめる)
    project = sample_project()
    project.sections[0].tasks[0].deadline = datetime(2026, 10, 8, 12)
    project.sections[0].tasks[0].actuals = [
        Actual(datetime(2026, 10, 6, 12), datetime(2026, 10, 8, 12))
    ]
    project.sections[0].tasks.append(
        Task("節目", kind=TaskKind.CHECKPOINT, deadline=datetime(2026, 10, 9, 12))
    )
    recorder = mount(project)
    await user.open("/")
    for marker in ("task-0-1", "deadline-0-0", "actual-0-0-0", "checkpoint-0-2"):
        user.find(marker=marker).click()
    assert recorder.events == []


async def test_empty_section_and_html_like_names_are_shown_literally(
    user: User,
) -> None:
    project = Project("p", base_date=BASE, sections=[Section("<b>空</b>")])
    mount(project)
    await user.open("/")
    await user.should_see("<b>空</b>")
    await user.should_see(marker="add-task-0")


async def test_day_header_shows_weekday_in_parentheses_under_the_date(
    user: User,
) -> None:
    mount(sample_project())
    await user.open("/")
    cells = header_cells(user)
    assert cells["2026-10-05"][0] == "5"
    for day, weekday in (
        ("2026-10-05", "（月）"),
        ("2026-10-10", "（土）"),
        ("2026-10-11", "（日）"),
    ):
        assert cells[day][1] == weekday


async def test_the_header_dates_are_one_html_element(user: User) -> None:
    charts, _ = mount_chart(sample_project())
    await user.open("/")
    chart = charts[0]
    htmls = [
        e for e in chart.client.elements.values() if "label-row-cells" in e._markers
    ]
    assert len(htmls) == 1  # 日付と曜日は、列ごとの要素ではなく、1 つの HTML
    assert [
        e
        for e in chart.client.elements.values()
        if any(m.startswith(("col-", "weekday-")) for m in e._markers)
    ] == []
    assert htmls[0]._style["flex"] == "none"  # 行の中で縮めない
    assert len(header_cells(user)) > 7


async def test_header_cells_have_the_column_width_in_every_scale(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    toggle = user.find(marker="scale-toggle").elements.pop()
    for scale in (Scale.DAY, Scale.WEEK, Scale.MONTH):
        toggle.set_value(scale)
        width = COLUMN_WIDTH_PX[scale]
        for _ in range(10):  # 描き直しを待つ
            content = user.find(marker="label-row-cells").elements.pop().content
            if f"width:{width}px" in content:
                break
            await asyncio.sleep(0.1)
        assert content.count(f"width:{width}px") == len(header_cells(user))


def test_header_cell_escapes_the_text_and_has_no_weekday_line_unless_asked() -> None:
    column = Column(date(2026, 10, 5), date(2026, 10, 6), '<b>&"')
    cell = header_cell_html(column, 40, weekday=False)
    assert "<b>" not in cell and "&lt;b&gt;&amp;&quot;" in cell
    assert 'data-col="2026-10-05"' in cell and "width:40px" in cell
    assert cell.count("<div>") == 1
    with_weekday = header_cell_html(column, 40, weekday=True)
    assert with_weekday.count("<div>") == 2 and "（月）" in with_weekday


async def test_week_and_month_headers_have_no_weekday(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    toggle = user.find(marker="scale-toggle").elements.pop()
    toggle.set_value(Scale.WEEK)
    await settles(
        user, lambda cells: "2026-10-05" in cells and cells["2026-10-05"][1] is None
    )
    toggle.set_value(Scale.MONTH)
    await settles(
        user,
        lambda cells: (
            "2026-10-01" in cells and all(c[1] is None for c in cells.values())
        ),
    )
    assert header_cells(user)["2026-10-01"][0] == "10月"


def top_project() -> Project:
    task = Task(
        "単独",
        planned_start=datetime(2026, 10, 5, 12),
        planned_end=datetime(2026, 10, 7, 12),
        color="#00ff00",
    )
    return Project("demo", base_date=BASE, tasks=[task, Task("未設定の単独")])


@pytest.mark.smoke
async def test_top_level_tasks_render_without_any_section(user: User) -> None:
    mount(top_project())
    await user.open("/")
    await user.should_see("単独")
    await user.should_see(marker="bar-top-0")
    await user.should_not_see(marker="bar-top-1")
    await user.should_not_see(marker="add-task-0")
    bar = user.find(marker="bar-top-0").elements.pop()
    assert bar._style["left"] == from_name(20.0)
    assert bar._style["background"] == planned_background(STATUS_COLOR_VAR)


async def test_top_level_task_menu_calls_edit_with_no_section(user: User) -> None:
    charts, recorder = mount_chart(top_project())
    await user.open("/")
    charts[0].open_menu((), 1)
    user.find(marker="context-edit").click()
    assert recorder.events == [("edit_task", ((), 1))]


async def test_top_level_tasks_come_before_sections(user: User) -> None:
    project = top_project()
    project.sections.append(Section("開発"))
    mount(project)
    await user.open("/")
    labels = sorted(user.find(kind=ui.label).elements, key=lambda e: e.id)  # 作成順
    order = [e.text for e in labels if e.text in ("単独", "開発")]
    assert order == ["単独", "開発"]


async def test_vertical_grid_lines_in_every_scale(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    toggle = user.find(marker="scale-toggle").elements.pop()
    for scale, columns in ((Scale.DAY, 42), (Scale.WEEK, 26), (Scale.MONTH, 12)):
        toggle.set_value(scale)
        for _ in range(60):  # 再描画を待つ
            counts = [
                e.content.count("border-left")
                for e in user.find(marker="gridlines").elements
            ]
            if counts == [columns]:
                break
            await asyncio.sleep(0.05)
        assert counts == [columns]


async def test_horizontal_grid_lines_under_every_row(user: User) -> None:
    mount(sample_project())
    await user.open("/")

    def row_of(marker: str | None = None, content: str | None = None):  # noqa: ANN202
        label = user.find(marker=marker, content=content).elements.pop()
        return label.parent_slot.parent

    assert row_of(marker="task-0-0")._style["border-bottom"] == GRID_BORDER
    assert (
        user.find(marker="section-0").elements.pop()._style["border-bottom"]
        == GRID_BORDER
    )
    header = row_of(marker="label-row-cells")
    assert header._style["border-bottom"] == GRID_BORDER


def band_widths(user: User, marker: str) -> dict[str, str]:
    return {
        label.text: band._style["width"]
        for band in user.find(marker=marker).elements
        for label in user.find(marker=f"{marker}-label").elements
        if label.parent_slot.parent is band
    }


async def test_band_labels_stay_visible_when_scrolled_horizontally(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    for marker in ("year-band-label", "month-band-label"):
        labels = user.find(marker=marker).elements
        assert labels, marker
        for label in labels:
            assert label._style["position"] == "sticky", marker
            assert label._style["left"] == "var(--name-w)", marker


async def test_day_scale_has_year_and_month_bands_merging_cells(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    assert band_widths(user, "year-band") == {"2026年": "1680px"}  # 42列 * 40px
    assert band_widths(user, "month-band") == {"10月": "1080px", "11月": "600px"}


async def test_week_scale_has_month_band_and_month_scale_does_not(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    toggle = user.find(marker="scale-toggle").elements.pop()
    toggle.set_value(Scale.WEEK)
    await user.should_see("5~")
    assert user.find(marker="month-band").elements
    toggle.set_value(Scale.MONTH)
    await should_see_column(user, "2026-10-01")
    await user.should_not_see(marker="month-band")
    assert user.find(marker="year-band").elements


async def test_grid_layers_start_below_the_bands(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    assert user.find(marker="gridlines").elements.pop()._style["top"] == "44px"
    assert user.find(marker="stripes").elements.pop()._style["top"] == "44px"
    user.find(marker="scale-toggle").elements.pop().set_value(Scale.MONTH)
    await should_see_column(user, "2026-10-01")
    assert user.find(marker="gridlines").elements.pop()._style["top"] == "22px"


async def test_no_toolbar_add_task_button(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    await user.should_see(marker="add-section")
    button = user.find(marker="add-section").elements.pop()
    assert (
        user.find(marker="chart-toolbar").elements.pop() not in button.ancestors()
    )  # ツールバーではなく、チャートの中
    await user.should_not_see(marker="add-top-task")  # ツールバーにはない
    await user.should_not_see(marker="refresh-holidays")  # 祝日更新はヘッダー側


async def test_add_row_is_right_aligned_in_the_name_column(user: User) -> None:
    recorder = mount(Project("p", base_date=BASE))
    await user.open("/")
    await user.should_see(marker="add-task-top")
    cell = user.find(marker="add-task-top").elements.pop().parent_slot.parent
    assert "justify-end" in cell.classes
    assert cell._style["width"] == "var(--name-w)"
    user.find(marker="add-task-top").click()
    assert recorder.events == [("add_top_task", ())]


async def test_add_row_is_shown_with_only_empty_sections(user: User) -> None:
    mount(Project("p", base_date=BASE, sections=[Section("空")]))
    await user.open("/")
    await user.should_see(marker="add-task-top")
    await user.should_see(marker="add-task-0")


async def test_add_row_stays_when_tasks_exist(user: User) -> None:
    recorder = mount(sample_project())
    await user.open("/")
    await user.should_see(marker="task-0-0")
    user.find(marker="add-task-top").click()
    assert recorder.events == [("add_top_task", ())]


async def test_add_row_comes_after_top_level_tasks_and_before_sections(
    user: User,
) -> None:
    project = top_project()
    project.sections.append(Section("開発"))
    mount(project)
    await user.open("/")

    def element_id(marker: str) -> int:
        return user.find(marker=marker).elements.pop().id

    assert (
        element_id("task-top-1") < element_id("add-task-top") < element_id("add-task-0")
    )


async def test_the_section_add_row_is_right_aligned_in_the_name_column(
    user: User,
) -> None:
    recorder = mount(Project("p", base_date=BASE))
    await user.open("/")
    await user.should_see(marker="add-section")
    cell = user.find(marker="add-section").elements.pop().parent_slot.parent
    assert "justify-end" in cell.classes
    assert cell._style["width"] == "var(--name-w)"
    assert cell._style["position"] == "sticky" and cell._style["left"] == "0px"
    assert "gantt-sticky" in cell.classes and RESIZABLE in cell.classes
    user.find(marker="add-section").click()
    assert recorder.events == [("add_section", ())]


async def test_the_section_add_row_comes_after_the_last_section_and_its_children(
    user: User,
) -> None:
    mount(nested_chart_project())
    await user.open("/")

    def element_id(marker: str) -> int:
        return user.find(marker=marker).elements.pop().id

    assert element_id("task-1-0") < element_id("bottom-end")
    assert element_id("task-0.1-0") < element_id("bottom-end")
    assert element_id("add-task-top") < element_id("bottom-end")


async def test_the_section_add_row_stays_while_filtering(user: User) -> None:
    charts, _ = mount_chart(sample_project())
    await user.open("/")
    charts[0].set_filter(TaskFilter(query="存在しない名前"))
    await user.should_see(marker="no-match")  # 描画し直しを待つ
    await user.should_see(marker="bottom-end")
    await user.should_see(marker="add-section")


async def test_add_buttons_use_a_task_icon_and_a_folder_icon_to_tell_them_apart(
    user: User,
) -> None:
    mount(nested_chart_project())
    await user.open("/")
    await user.should_see(marker="add-section")

    def icon(marker: str) -> str:
        return user.find(marker=marker).elements.pop().props["icon"]

    for marker in (
        "add-task-top",
        "add-task-0",
        "add-task-0.0",
        "add-task-0.0.0",
    ):  # タスクを足す
        assert icon(marker) == "add_task", marker
    for marker in (
        "add-section",
        "add-subsection-0",
        "add-subsection-0.0",
    ):  # セクションを足す
        assert icon(marker) == "create_new_folder", marker


def row_background(user: User, marker: str) -> str | None:
    row = user.find(marker=marker).elements.pop().parent_slot.parent
    return row._style.get("background")


async def test_overdue_task_row_is_red_and_others_are_not(user: User) -> None:
    mount(sample_project(), now=datetime(2026, 10, 8))
    await user.open("/")
    assert row_background(user, "task-0-0") == OVERDUE_COLOR  # 終了10/7 12:00を過ぎた
    assert row_background(user, "task-0-1") is None  # 終了なし


async def test_task_not_yet_overdue_is_not_red(user: User) -> None:
    mount(sample_project(), now=datetime(2026, 10, 6))
    await user.open("/")
    assert row_background(user, "task-0-0") is None


async def test_done_task_is_not_red(user: User) -> None:
    project = sample_project()
    project.sections[0].tasks[0].status = Status.DONE
    mount(project, now=datetime(2026, 10, 8))
    await user.open("/")
    assert row_background(user, "task-0-0") is None


async def test_overdue_keeps_the_bar_color(user: User) -> None:
    mount(sample_project(), now=datetime(2026, 10, 8))
    await user.open("/")
    assert user.find(marker="bar-0-0").elements.pop()._style[
        "background"
    ] == planned_background(STATUS_COLOR_VAR)


async def test_overdue_applies_to_top_level_tasks(user: User) -> None:
    mount(top_project(), now=datetime(2026, 10, 8))
    await user.open("/")
    assert row_background(user, "task-top-0") == OVERDUE_COLOR


async def test_a_task_that_ends_before_it_starts_still_shows_a_thin_bar(
    user: User,
) -> None:
    project = sample_project()
    task = project.sections[0].tasks[0]
    task.planned_start, task.planned_end = task.planned_end, task.planned_start
    mount(project)
    await user.open("/")
    bar = user.find(marker="bar-0-0").elements.pop()
    assert bar._style["width"] == f"{MIN_BAR_PX:.1f}px"


async def test_a_zero_length_task_still_shows_a_thin_bar(user: User) -> None:
    project = sample_project()
    task = project.sections[0].tasks[0]
    task.planned_end = task.planned_start
    mount(project)
    await user.open("/")
    bar = user.find(marker="bar-0-0").elements.pop()
    assert bar._style["width"] == f"{MIN_BAR_PX:.1f}px"


async def test_the_deadline_marker_is_placed_at_the_deadline(user: User) -> None:
    project = sample_project()
    project.sections[0].tasks[0].deadline = datetime(2026, 10, 8, 12)  # BASE は 10/5
    mount(project)
    await user.open("/")
    marker = user.find(marker="deadline-0-0").elements.pop()
    assert marker._style["left"] == from_name(3.5 * 40 - DEADLINE_MARKER_HALF_PX)


async def test_a_task_without_a_start_still_shows_its_deadline_marker(
    user: User,
) -> None:
    project = Project(
        "demo",
        base_date=BASE,
        tasks=[Task("締切のみ", deadline=datetime(2026, 10, 8, 12))],
    )
    mount(project)
    await user.open("/")
    await user.should_see(marker="deadline-top-0")
    await user.should_not_see(marker="bar-top-0")


async def test_a_deadline_outside_the_range_has_no_marker(user: User) -> None:
    project = Project(
        "demo", base_date=BASE, tasks=[Task("遠い", deadline=datetime(2030, 1, 1))]
    )
    mount(project)
    await user.open("/")
    await user.should_see("遠い")
    await user.should_not_see(marker="deadline-top-0")


async def test_a_task_with_a_start_and_a_deadline_draws_the_bar_up_to_the_deadline(
    user: User,
) -> None:
    project = Project(
        "demo",
        base_date=BASE,
        tasks=[
            Task(
                "締切まで",
                planned_start=datetime(2026, 10, 5, 12),
                deadline=datetime(2026, 10, 7, 12),
            )
        ],
    )
    mount(project)
    await user.open("/")
    bar = user.find(marker="bar-top-0").elements.pop()
    assert bar._style["width"] == "80.0px"  # 完了予定は空なので、締切(2日後)まで


def overloaded_project() -> Project:
    a = Task(
        "A",
        planned_start=datetime(2026, 10, 5),
        planned_end=datetime(2026, 10, 9),
        assignees=[Assignee("田中", 0.6)],
    )
    b = Task(
        "B",
        planned_start=datetime(2026, 10, 7),
        planned_end=datetime(2026, 10, 12),
        assignees=[Assignee("田中", 0.6)],
    )
    return Project("demo", base_date=BASE, members=[Member("田中")], tasks=[a, b])


async def test_stripes_cover_only_the_overloaded_part_of_each_bar(user: User) -> None:
    mount(overloaded_project())
    await user.open("/")
    a = user.find(marker="overload-top-0-0").elements.pop()
    b = user.find(marker="overload-top-1-0").elements.pop()
    # 超過は 10/7〜10/9。Aの棒は 10/5 から、Bの棒は 10/7 から始まる
    assert (a._style["left"], a._style["width"]) == ("80.0px", "80.0px")
    assert (b._style["left"], b._style["width"]) == ("0.0px", "80.0px")


async def test_stripes_do_not_block_the_bar_events(user: User) -> None:
    mount(overloaded_project())
    await user.open("/")
    assert (
        user.find(marker="overload-top-0-0").elements.pop()._style["pointer-events"]
        == "none"
    )


async def test_the_bar_tooltip_names_the_member_and_the_peak(user: User) -> None:
    mount(overloaded_project())
    await user.open("/")
    bar = user.find(marker="bar-top-0").elements.pop()
    tooltips = [c for c in bar.default_slot.children if isinstance(c, ui.tooltip)]
    assert len(tooltips) == 1
    assert "田中 最大120%" in tooltips[0].text
    assert "10/7〜10/9" in tooltips[0].text


async def test_the_bar_tooltip_names_each_overloaded_member_with_his_own_peak(
    user: User,
) -> None:
    a = Task(
        "A",
        planned_start=datetime(2026, 10, 5),
        planned_end=datetime(2026, 10, 9),
        assignees=[Assignee("田中", 0.6), Assignee("鈴木", 0.9)],
    )
    b = Task(
        "B",
        planned_start=datetime(2026, 10, 7),
        planned_end=datetime(2026, 10, 12),
        assignees=[Assignee("田中", 0.6), Assignee("鈴木", 0.9)],
    )
    mount(
        Project(
            "demo",
            base_date=BASE,
            members=[Member("田中"), Member("鈴木")],
            tasks=[a, b],
        )
    )
    await user.open("/")
    bar = user.find(marker="bar-top-0").elements.pop()
    tooltips = [c for c in bar.default_slot.children if isinstance(c, ui.tooltip)]
    assert len(tooltips) == 1
    text = tooltips[0].text
    assert "田中 最大120%" in text  # 鈴木の 180% と取り違えない
    assert "鈴木 最大180%" in text
    assert "田中 最大180%" not in text


async def test_the_overload_tooltip_wraps_every_three_members(user: User) -> None:
    names = ["田中", "鈴木", "佐藤", "高橋"]
    crew = [Assignee(name, 0.6) for name in names]
    a = Task(
        "A",
        planned_start=datetime(2026, 10, 5),
        planned_end=datetime(2026, 10, 9),
        assignees=list(crew),
    )
    b = Task(
        "B",
        planned_start=datetime(2026, 10, 7),
        planned_end=datetime(2026, 10, 12),
        assignees=list(crew),
    )
    mount(
        Project(
            "demo", base_date=BASE, members=[Member(n) for n in names], tasks=[a, b]
        )
    )
    await user.open("/")
    bar = user.find(marker="bar-top-0").elements.pop()
    text = next(c for c in bar.default_slot.children if isinstance(c, ui.tooltip)).text
    first, second = text.split("\n　")  # 4 人目は 2 行目に、全角空白で字下げして出る
    assert first.count(" 最大") == 3 and "田中" in first and "佐藤" in first
    assert second.count(" 最大") == 1 and "高橋" in second


async def test_no_stripes_without_an_overload(user: User) -> None:
    project = overloaded_project()
    project.tasks[1].assignees[0].allocation = 0.4  # 合計ちょうど100%
    mount(project)
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    await user.should_not_see(marker="overload-top-0-0")
    await user.should_not_see(marker="overload-top-1-0")


async def test_tasks_that_are_done_get_no_stripes(user: User) -> None:
    project = overloaded_project()
    project.tasks[1].status = Status.DONE
    mount(project)
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    await user.should_not_see(marker="overload-top-0-0")
    await user.should_not_see(marker="overload-top-1-0")


async def test_stripes_stay_inside_a_thin_bar(user: User) -> None:
    def thin(name: str) -> Task:
        return Task(
            name,
            planned_start=datetime(2026, 10, 5),
            planned_end=datetime(2026, 10, 5, 0, 1),
            assignees=[Assignee("田中", 0.6)],
        )

    mount(
        Project(
            "demo",
            base_date=BASE,
            members=[Member("田中")],
            tasks=[thin("A"), thin("B")],
        )
    )
    await user.open("/")
    stripe = user.find(marker="overload-top-0-0").elements.pop()
    bar = user.find(marker="bar-top-0").elements.pop()
    bar_width = float(bar._style["width"].removesuffix("px"))
    left = float(stripe._style["left"].removesuffix("px"))
    width = float(stripe._style["width"].removesuffix("px"))
    assert 0.0 <= left and left + width <= bar_width + 1e-6


def mount_chart(
    project: Project,
    holidays: dict[date, str] | None = None,
    now: datetime = datetime(2026, 10, 1),
) -> tuple[list[GanttChart], Recorder]:
    charts: list[GanttChart] = []
    recorder = Recorder()

    @ui.page("/")
    def index() -> None:
        chart = GanttChart(project, holidays or {}, recorder.actions, now=lambda: now)
        charts.append(chart)
        chart.build()

    return charts, recorder


def filter_project() -> Project:
    def task(name: str, assignee: str) -> Task:
        return Task(
            name,
            planned_start=datetime(2026, 10, 5, 12),
            planned_end=datetime(2026, 10, 7, 12),
            assignees=[Assignee(assignee)],
        )

    return Project(
        "demo",
        base_date=BASE,
        members=[Member("田中"), Member("鈴木")],
        tasks=[task("調査", "田中")],
        sections=[
            Section("開発", [task("設計", "田中"), task("実装", "鈴木")]),
            Section("試験", [task("結合試験", "鈴木")]),
        ],
    )


async def test_the_arrow_collapses_and_expands_a_section(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    user.find(marker="section-toggle-0").click()
    await user.should_not_see(marker="task-0-0")
    await user.should_not_see(marker="task-0-1")
    await user.should_see(marker="task-1-0")  # 別のセクションは変わらない
    user.find(marker="section-toggle-0").click()
    await user.should_see(marker="task-0-0")
    await user.should_see(marker="task-0-1")
    assert charts[0].collapsed == set()


async def test_clicking_the_section_name_toggles_it(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    user.find(marker="section-label-0").click()
    await user.should_not_see(marker="task-0-0")
    assert charts[0].collapsed == {(0,)}


async def test_the_header_shows_the_task_count_open_or_collapsed(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    count = lambda si: user.find(marker=f"section-count-{si}").elements.pop().text  # noqa: E731
    assert count(0) == "(2)"
    assert count(1) == "(1)"
    user.find(marker="section-toggle-0").click()
    assert count(0) == "(2)"


async def test_a_collapsed_header_keeps_the_add_button(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    user.find(marker="section-toggle-0").click()
    await user.should_see(marker="add-task-0")
    user.find(marker="add-task-0").click()
    assert charts[0].collapsed == {(0,)}  # 追加ボタンは開閉しない


async def test_a_collapsed_header_stays_a_drop_target(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    user.find(marker="section-toggle-0").click()
    props = user.find(marker="section-0").elements.pop()._props
    assert props["data-drop"] == "section"


async def test_a_filter_opens_collapsed_sections_and_clearing_it_collapses_again(
    user: User,
) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    user.find(marker="section-toggle-0").click()
    charts[0].set_filter(TaskFilter(query="実"))
    await user.should_see(marker="task-0-1")
    await user.should_not_see(marker="task-0-0")
    assert charts[0].collapsed == {(0,)}  # 絞り込みでは変えない
    charts[0].set_filter(TaskFilter())
    await user.should_not_see(marker="task-0-0")
    await user.should_not_see(marker="task-0-1")


async def test_a_filter_with_no_match_hides_a_collapsed_section_header(
    user: User,
) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    user.find(marker="section-toggle-1").click()
    charts[0].set_filter(TaskFilter(query="設計"))
    await user.should_not_see(marker="section-1")
    charts[0].set_filter(TaskFilter())
    await user.should_see(marker="section-1")
    await user.should_not_see(marker="task-1-0")


async def test_collapsing_does_not_touch_top_level_tasks(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    user.find(marker="section-toggle-0").click()
    user.find(marker="section-toggle-1").click()
    await user.should_see(marker="task-top-0")


async def test_an_empty_section_can_be_collapsed_and_expanded(user: User) -> None:
    project = filter_project()
    project.sections.append(Section("空", []))
    charts, _ = mount_chart(project)
    await user.open("/")
    assert user.find(marker="section-count-2").elements.pop().text == "(0)"
    user.find(marker="section-toggle-2").click()
    user.find(marker="section-toggle-2").click()
    assert charts[0].collapsed == set()
    await user.should_see(marker="add-task-2")


async def test_read_only_shows_every_row_without_arrows_and_keeps_the_state(
    user: User,
) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    user.find(marker="section-toggle-0").click()
    charts[0].set_options(ViewOptions(read_only=True))
    await user.should_see(marker="task-0-0")
    await user.should_see(marker="task-0-1")
    await user.should_not_see(marker="section-toggle-0")
    assert user.find(marker="section-count-0").elements.pop().text == "(2)"
    charts[0].set_options(ViewOptions())
    await user.should_not_see(marker="task-0-0")
    assert charts[0].collapsed == {(0,)}


def elements_marked(chart: GanttChart, marker: str) -> list[ui.element]:
    """表示・非表示にかかわらず、クライアントに残っている要素(`user.find` は非表示を見つけない)。"""
    return [e for e in chart.client.elements.values() if marker in e._markers]


async def test_toggling_does_not_redraw_the_chart(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    header = user.find(marker="chart-header").elements.pop()
    gridlines = user.find(marker="gridlines").elements.pop()
    user.find(marker="section-toggle-0").click()
    user.find(marker="section-toggle-0").click()
    user.find(marker="section-toggle-0").click()
    await asyncio.sleep(0.3)  # 再描画は背景タスクなので、起きるなら、ここまでに終わる
    assert charts[0].collapsed == {(0,)}
    assert user.find(marker="chart-header").elements.pop() is header  # 作り直していない
    assert user.find(marker="gridlines").elements.pop() is gridlines
    assert header.client is charts[0].client and header.id in charts[0].client.elements


async def test_collapsed_rows_stay_in_the_client_hidden(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    user.find(marker="section-toggle-0").click()
    (row,) = elements_marked(charts[0], "row-0-0")
    assert not row.visible
    (other,) = elements_marked(charts[0], "row-1-0")
    assert other.visible  # 別のセクションは変わらない
    user.find(marker="section-toggle-0").click()
    assert row.visible  # 同じ行が、そのまま現れる


async def test_the_arrow_icon_follows_the_state(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    icon = lambda: user.find(marker="section-toggle-0").elements.pop().props["icon"]  # noqa: E731
    assert icon() == "expand_more"
    user.find(marker="section-toggle-0").click()
    assert icon() == "chevron_right"
    user.find(marker="section-toggle-0").click()
    assert icon() == "expand_more"


async def test_a_section_collapsed_before_drawing_is_drawn_hidden(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    charts[0].collapsed.add((0,))
    await charts[0].render.refresh()
    (row,) = elements_marked(charts[0], "row-0-1")
    assert not row.visible
    assert (
        user.find(marker="section-toggle-0").elements.pop().props["icon"]
        == "chevron_right"
    )


async def test_toggling_while_filtering_keeps_the_rows_and_applies_after_clearing(
    user: User,
) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    charts[0].set_filter(TaskFilter(query="実"))
    await user.should_see(marker="task-0-1")
    user.find(marker="section-toggle-0").click()
    assert charts[0].collapsed == {(0,)}
    await user.should_see(marker="task-0-1")  # 絞り込み中は、折りたたみを無視する
    charts[0].set_filter(TaskFilter())
    await user.should_not_see(marker="task-0-0")
    await user.should_not_see(marker="task-0-1")


async def test_expand_and_reset_clear_the_state_without_drawing(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    charts[0].toggle_section((0,))
    charts[0].toggle_section((1,))
    charts[0].expand_section((0,))
    assert charts[0].collapsed == {(1,)}
    charts[0].reset_collapsed()
    assert charts[0].collapsed == set()


async def test_a_query_hides_rows_that_do_not_match(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    charts[0].set_filter(TaskFilter(query="実"))
    await user.should_see(marker="task-0-1")
    await user.should_not_see(marker="task-top-0")
    await user.should_not_see(marker="task-0-0")
    await user.should_not_see(marker="task-1-0")


async def test_an_empty_filter_shows_every_row(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    charts[0].set_filter(TaskFilter(query="実"))
    charts[0].set_filter(TaskFilter())
    for marker in ("task-top-0", "task-0-0", "task-0-1", "task-1-0"):
        await user.should_see(marker=marker)


async def test_original_indexes_are_kept_for_the_menu_and_markers(user: User) -> None:
    charts, recorder = mount_chart(filter_project())
    await user.open("/")
    charts[0].set_filter(TaskFilter(assignee="鈴木"))
    await user.should_see(marker="bar-0-1")
    await user.should_see(marker="bar-1-0")
    await user.should_not_see(marker="bar-0-0")
    charts[0].open_menu((0,), 1)
    user.find(marker="context-edit").click()
    charts[0].open_menu((1,), 0)
    user.find(marker="context-edit").click()
    assert recorder.events == [("edit_task", ((0,), 1)), ("edit_task", ((1,), 0))]


async def test_query_and_assignee_are_combined(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    charts[0].set_filter(TaskFilter(query="計", assignee="田中"))
    await user.should_see(marker="task-0-0")
    await user.should_not_see(marker="task-top-0")
    await user.should_not_see(marker="task-0-1")
    await user.should_not_see(marker="task-1-0")


async def test_a_section_without_a_match_is_hidden_with_its_add_button(
    user: User,
) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    charts[0].set_filter(TaskFilter(query="設計"))
    await user.should_see(marker="add-task-0")
    await user.should_not_see(marker="add-task-1")


async def test_an_empty_section_is_hidden_only_while_filtering(user: User) -> None:
    project = filter_project()
    project.sections.append(Section("空", []))
    charts, _ = mount_chart(project)
    await user.open("/")
    await user.should_see(marker="add-task-2")
    charts[0].set_filter(TaskFilter(query="設計"))
    await user.should_not_see(marker="add-task-2")


async def test_the_top_add_row_stays_while_filtering(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    charts[0].set_filter(TaskFilter(query="zzz"))
    await user.should_see(marker="add-task-top")


async def test_no_match_message_appears_only_when_nothing_matches(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    await user.should_not_see(marker="no-match")
    charts[0].set_filter(TaskFilter(query="設計"))
    await user.should_not_see(marker="no-match")
    charts[0].set_filter(TaskFilter(query="zzz"))
    await user.should_see(marker="no-match")
    await user.should_see("条件に一致するタスクがありません")


async def test_no_match_message_is_not_shown_for_a_project_without_tasks(
    user: User,
) -> None:
    charts, _ = mount_chart(Project("空", base_date=BASE))
    await user.open("/")
    charts[0].set_filter(TaskFilter(query="何か"))
    await user.should_not_see(marker="no-match")


async def test_stripes_do_not_change_while_filtering(user: User) -> None:
    charts, _ = mount_chart(overloaded_project())
    await user.open("/")
    charts[0].set_filter(TaskFilter(query="A"))
    a = user.find(marker="overload-top-0-0").elements.pop()
    assert (a._style["left"], a._style["width"]) == ("80.0px", "80.0px")
    await user.should_not_see(marker="bar-top-1")


async def test_the_filter_survives_a_scale_change(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    charts[0].set_filter(TaskFilter(query="実"))
    user.find(marker="scale-toggle").elements.pop().set_value(Scale.WEEK)
    await user.should_see(marker="task-0-1")
    await user.should_not_see(marker="task-0-0")


async def test_set_project_keeps_the_filter_but_drops_a_vanished_assignee(
    user: User,
) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    chart = charts[0]
    chart.set_filter(TaskFilter(query="設", assignee="田中"))
    chart.set_project(filter_project())
    assert chart.task_filter == TaskFilter(query="設", assignee="田中")
    other = filter_project()
    other.members = [Member("鈴木")]
    chart.set_project(other)
    assert chart.task_filter == TaskFilter(query="設", assignee=None)


async def test_typing_in_the_search_input_does_not_filter_until_enter(
    user: User,
) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    await user.should_see(marker="search-input")
    user.find(marker="search-input").type("実")
    assert charts[0].task_filter == TaskFilter()
    await user.should_see(marker="task-top-0")


async def test_enter_in_the_search_input_filters_the_rows(user: User) -> None:
    mount_chart(filter_project())
    await user.open("/")
    user.find(marker="search-input").type("実").trigger("keydown.enter", args="実")
    await user.should_see(marker="task-0-1")
    await user.should_not_see(marker="task-top-0")


async def test_enter_with_blank_text_means_no_condition(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    user.find(marker="search-input").trigger("keydown.enter", args="\u3000 ")
    assert charts[0].task_filter == TaskFilter()
    await user.should_see(marker="task-top-0")


def test_the_enter_script_ignores_ime_composition() -> None:
    assert "isComposing" in SEARCH_ENTER_JS
    assert "229" in SEARCH_ENTER_JS
    assert "emit(e.target.value)" in SEARCH_ENTER_JS


async def test_clearing_the_search_input_shows_every_row_again(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    user.find(marker="search-input").trigger("keydown.enter", args="実")
    await user.should_not_see(marker="task-top-0")
    box = user.find(marker="search-input").elements.pop()
    box.set_value(None)
    assert charts[0].task_filter == TaskFilter()
    await user.should_see(marker="task-top-0")


async def test_the_assignee_select_lists_the_members_and_filters(user: User) -> None:
    mount_chart(filter_project())
    await user.open("/")
    select = user.find(marker="assignee-filter").elements.pop()
    assert select.options == {"": "すべての担当者", "田中": "田中", "鈴木": "鈴木"}
    assert select.value == ""
    select.set_value("鈴木")
    await user.should_see(marker="task-0-1")
    await user.should_not_see(marker="task-top-0")
    select.set_value("")
    await user.should_see(marker="task-top-0")


async def test_set_project_updates_the_assignee_options_and_resets_a_vanished_choice(
    user: User,
) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    select = user.find(marker="assignee-filter").elements.pop()
    select.set_value("田中")
    other = filter_project()
    other.members = [Member("鈴木"), Member("佐藤")]
    charts[0].set_project(other)
    assert select.options == {"": "すべての担当者", "鈴木": "鈴木", "佐藤": "佐藤"}
    assert select.value == ""
    assert charts[0].task_filter.assignee is None


async def test_set_project_keeps_a_chosen_assignee_that_still_exists(
    user: User,
) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    select = user.find(marker="assignee-filter").elements.pop()
    select.set_value("鈴木")
    charts[0].set_project(filter_project())
    assert select.value == "鈴木"
    assert charts[0].task_filter.assignee == "鈴木"


async def test_reset_filter_clears_the_inputs_and_shows_every_row(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    user.find(marker="search-input").elements.pop().set_value("実")
    charts[0].set_filter(TaskFilter(query="実"))
    user.find(marker="assignee-filter").elements.pop().set_value("鈴木")
    charts[0].reset_filter()
    assert charts[0].task_filter == TaskFilter()
    assert user.find(marker="search-input").elements.pop().value == ""
    assert user.find(marker="assignee-filter").elements.pop().value == ""
    await user.should_see(marker="task-top-0")
    await user.should_see(marker="task-1-0")


async def test_changing_the_filter_scrolls_to_the_top_but_set_project_does_not(
    user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    calls: list[str] = []
    monkeypatch.setattr(charts[0], "scroll_to_top", lambda: calls.append("scroll"))
    charts[0].set_filter(TaskFilter(query="実"))
    charts[0].set_filter(TaskFilter(query="実"))  # 同じ条件では動かない
    assert calls == ["scroll"]
    charts[0].set_project(filter_project())
    assert calls == ["scroll"]
    charts[0].reset_filter()
    assert calls == ["scroll", "scroll"]


async def test_the_toolbar_never_wraps_and_the_filters_shrink(user: User) -> None:
    mount_chart(filter_project())
    await user.open("/")
    toolbar = user.find(marker="chart-toolbar").elements.pop()
    assert "no-wrap" in toolbar.classes
    for marker in ("search-input", "assignee-filter"):
        style = user.find(marker=marker).elements.pop()._style
        assert style["flex"].startswith("1 1")
        assert style["min-width"]


async def test_the_chart_scroll_box_has_room_for_the_horizontal_scrollbar(
    user: User,
) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    style = user.find(marker="chart-scroll").elements.pop()._style
    assert (
        style["overflow"] == "auto"
    )  # 縦横とも枠の中でスクロールする(見出しの固定の基準になる)
    assert style["height"] == "100%"  # 高さは縦の分割の上の領域に従う
    assert charts[0].split_box._style["height"] == CHART_MAX_HEIGHT
    assert (
        style["padding-bottom"] == f"{SCROLLBAR_ROOM_PX}px"
    )  # 横のスクロールバーが最下行に重ならない


def actual_project(*actuals: Actual) -> Project:
    task = Task(
        "設計",
        planned_start=datetime(2026, 10, 5, 12),
        planned_end=datetime(2026, 10, 7, 12),
        color="#ff0000",
        actuals=list(actuals),
    )
    return Project("demo", base_date=BASE, sections=[Section("開発", [task])])


async def test_planned_bar_is_semi_transparent_without_fading_its_children(
    user: User,
) -> None:
    mount(sample_project())
    await user.open("/")
    bar = user.find(marker="bar-0-0").elements.pop()
    # 棒全体の opacity は使わない(中の割り当て超過の縞まで薄くなるため)。背景の色だけを半透明にする
    assert "opacity" not in bar._style
    assert bar._style["background"] == planned_background(STATUS_COLOR_VAR)
    assert bar._style["background"].startswith("color-mix(")
    assert f"{PLANNED_OPACITY * 100:g}%" in bar._style["background"]


async def test_actual_bar_is_drawn_in_the_lower_half_with_the_task_color(
    user: User,
) -> None:
    mount(actual_project(Actual(datetime(2026, 10, 6, 12), datetime(2026, 10, 8, 12))))
    await user.open("/")
    bar = user.find(marker="actual-0-0-0").elements.pop()
    assert bar._style["left"] == from_name(60.0)  # 1.5 * 40
    assert bar._style["width"] == "80.0px"  # 2.0 * 40
    assert bar._style["background"] == STATUS_COLOR_VAR
    assert bar._style["top"] == f"{ACTUAL_TOP_PX}px"
    assert bar._style["height"] == f"{ACTUAL_HEIGHT_PX}px"
    assert "opacity" not in bar._style


async def test_no_actual_bar_without_actuals(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    await user.should_not_see(marker="actual-0-0-0")


async def test_in_progress_actual_bar_extends_to_now(user: User) -> None:
    mount(
        actual_project(Actual(datetime(2026, 10, 6, 12), None)),
        now=datetime(2026, 10, 8, 12),
    )
    await user.open("/")
    bar = user.find(marker="actual-0-0-0").elements.pop()
    assert bar._style["width"] == "80.0px"


async def test_in_progress_actual_starting_in_the_future_is_a_minimum_width_bar(
    user: User,
) -> None:
    mount(
        actual_project(Actual(datetime(2026, 10, 9, 12), None)),
        now=datetime(2026, 10, 6),
    )
    await user.open("/")
    bar = user.find(marker="actual-0-0-0").elements.pop()
    assert bar._style["width"] == f"{MIN_BAR_PX:.1f}px"


async def test_actual_bar_is_drawn_without_a_planned_bar(user: User) -> None:
    task = Task(
        "設計", actuals=[Actual(datetime(2026, 10, 6, 12), datetime(2026, 10, 7, 12))]
    )
    mount(Project("demo", base_date=BASE, sections=[Section("開発", [task])]))
    await user.open("/")
    await user.should_see(marker="actual-0-0-0")
    await user.should_not_see(marker="bar-0-0")


async def test_actual_bar_without_progress_shows_no_text(user: User) -> None:
    mount(actual_project(Actual(datetime(2026, 10, 6, 12), datetime(2026, 10, 8, 12))))
    await user.open("/")
    await user.should_see(marker="actual-0-0-0")
    await user.should_not_see(marker="actual-progress-0-0-0")


async def test_actual_bar_clips_its_progress_text(user: User) -> None:
    mount(actual_project(Actual(datetime(2026, 10, 6, 12), datetime(2026, 10, 6, 13))))
    await user.open("/")
    bar = user.find(marker="actual-0-0-0").elements.pop()
    assert bar._style["overflow"] == "hidden"


def progress_project(progress: int | None, **overrides: object) -> Project:
    actuals = [Actual(datetime(2026, 10, 5, 12), None)] if progress is not None else []
    values: dict[str, object] = {
        "progress": progress,
        "planned_start": datetime(2026, 10, 5, 12),
        "planned_end": datetime(2026, 10, 7, 12),
        "color": "#ff0000",
        "status": Status.RUNNING,
        "actuals": actuals,
    }
    values.update(overrides)
    task = Task("設計", **values)  # type: ignore[arg-type]
    return Project("demo", base_date=BASE, sections=[Section("開発", [task])])


def test_fill_percent() -> None:
    assert fill_percent(Task("t", progress=40)) == 40
    assert fill_percent(Task("t", progress=0)) == 0
    assert fill_percent(Task("t")) is None
    assert fill_percent(Task("t", status=Status.DONE)) == 100
    assert fill_percent(Task("t", status=Status.DONE, progress=80)) == 80


def test_fill_percent_uses_the_task_progress() -> None:
    assert fill_percent(Task("t", progress=40)) == 40


async def test_planned_bar_is_filled_by_the_progress(user: User) -> None:
    mount(progress_project(40))
    await user.open("/")
    fill = user.find(marker="progress-fill-0-0").elements.pop()
    assert fill._style["width"] == "40%"
    assert fill._style["left"] == "0"
    assert fill._style["background"] == STATUS_COLOR_VAR
    assert fill._style["pointer-events"] == "none"


async def test_progress_zero_makes_a_zero_width_fill(user: User) -> None:
    mount(progress_project(0))
    await user.open("/")
    assert user.find(marker="progress-fill-0-0").elements.pop()._style["width"] == "0%"


async def test_no_fill_without_progress(user: User) -> None:
    mount(progress_project(None))
    await user.open("/")
    await user.should_see(marker="bar-0-0")
    await user.should_not_see(marker="progress-fill-0-0")


async def test_done_without_progress_is_filled_completely(user: User) -> None:
    mount(progress_project(None, status=Status.DONE))
    await user.open("/")
    assert (
        user.find(marker="progress-fill-0-0").elements.pop()._style["width"] == "100%"
    )


async def test_no_fill_without_a_planned_bar(user: User) -> None:
    task = Task("設計", actuals=[Actual(datetime(2026, 10, 6, 12), None)], progress=40)
    mount(Project("demo", base_date=BASE, sections=[Section("開発", [task])]))
    await user.open("/")
    await user.should_see(marker="actual-0-0-0")
    await user.should_not_see(marker="progress-fill-0-0")


async def test_fill_is_inside_the_bar_and_below_the_overload_stripes(
    user: User,
) -> None:
    mount(progress_project(40))
    await user.open("/")
    bar = user.find(marker="bar-0-0").elements.pop()
    markers = [m for child in bar.default_slot.children for m in child._markers]
    assert markers[0].startswith(
        "progress-fill-"
    )  # 縞(overload-)より先に置く = 縞が手前


MID = datetime(2026, 10, 6, 12)  # 予定の中間(進んでいるはずの割合は50%)


def test_state_colors_and_marks_cover_the_visible_states() -> None:
    assert PROGRESS_STATE_COLORS == {
        ProgressState.DELAYED: "#b26a00",
        ProgressState.AHEAD: "#00897b",
        ProgressState.DONE: "#757575",
        ProgressState.LATE_DONE: "#8e24aa",
    }
    assert PROGRESS_STATE_MARKS == {
        ProgressState.DELAYED: "▼",
        ProgressState.AHEAD: "▲",
        ProgressState.DONE: "✓",
        ProgressState.LATE_DONE: "✓!",
    }


@pytest.mark.parametrize(
    ("progress", "state"),
    [(10, ProgressState.DELAYED), (90, ProgressState.AHEAD)],
)
async def test_bar_outline_and_mark_follow_the_state(
    user: User, progress: int, state: ProgressState
) -> None:
    mount(progress_project(progress), now=MID)
    await user.open("/")
    bar = user.find(marker="bar-0-0").elements.pop()
    assert bar._style["outline"] == "2px solid var(--pstate)"
    assert bar._style["outline-offset"] == "-2px"
    assert PROGRESS_STATE_CLASSES[state] in bar.classes
    mark = user.find(marker="progress-state-0-0").elements.pop()
    assert mark.text == PROGRESS_STATE_MARKS[state]
    assert mark._style["color"] == "var(--pstate)"
    assert PROGRESS_STATE_CLASSES[state] in mark.classes
    assert mark._style["left"] == from_name(104.0)  # 0.5 * 40 + 2.0 * 40 + 4


async def test_normal_state_has_no_outline_and_no_mark(user: User) -> None:
    mount(progress_project(50), now=MID)
    await user.open("/")
    bar = user.find(marker="bar-0-0").elements.pop()
    assert "outline" not in bar._style
    await user.should_not_see(marker="progress-state-0-0")


async def test_no_state_without_progress_has_no_outline_and_no_mark(user: User) -> None:
    mount(progress_project(None), now=MID)
    await user.open("/")
    assert "outline" not in user.find(marker="bar-0-0").elements.pop()._style
    await user.should_not_see(marker="progress-state-0-0")


async def test_done_state_is_marked(user: User) -> None:
    in_time = Actual(datetime(2026, 10, 5, 12), datetime(2026, 10, 7, 10))
    mount(
        progress_project(100, status=Status.DONE, actuals=[in_time]),
        now=datetime(2026, 10, 20),
    )
    await user.open("/")
    assert user.find(marker="progress-state-0-0").elements.pop().text == "✓"


async def test_late_done_state_is_marked(user: User) -> None:
    late = Actual(datetime(2026, 10, 5, 12), datetime(2026, 10, 8, 12))
    mount(
        progress_project(100, status=Status.DONE, actuals=[late]),
        now=datetime(2026, 10, 20),
    )
    await user.open("/")
    assert user.find(marker="progress-state-0-0").elements.pop().text == "✓!"
    bar = user.find(marker="bar-0-0").elements.pop()
    assert bar._style["outline"] == "2px solid var(--pstate)"
    assert PROGRESS_STATE_CLASSES[ProgressState.LATE_DONE] in bar.classes
    mark = user.find(marker="progress-state-0-0").elements.pop()
    assert PROGRESS_STATE_CLASSES[ProgressState.LATE_DONE] in mark.classes


def tooltip_texts(user: User, target: ui.element) -> list[str]:
    """要素に付いたツールチップの文字。tooltip() は作成時の親の子として作り、target で対象を指す。"""
    return [
        t.text
        for t in user.find(kind=ui.tooltip).elements
        if t.props.get("target") == f"#{target.html_id}"
    ]


async def test_state_mark_tooltips(user: User) -> None:
    mount(progress_project(10), now=MID)
    await user.open("/")
    mark = user.find(marker="progress-state-0-0").elements.pop()
    assert tooltip_texts(user, mark) == ["進捗不足(進捗 10% / 予定 50%)"]


async def test_done_mark_tooltip_has_no_progress_part(user: User) -> None:
    mount(progress_project(None, status=Status.DONE), now=datetime(2026, 10, 20))
    await user.open("/")
    mark = user.find(marker="progress-state-0-0").elements.pop()
    assert tooltip_texts(user, mark) == ["完了"]


async def test_no_outline_or_mark_without_a_planned_bar(user: User) -> None:
    task = Task(
        "設計",
        status=Status.DONE,
        actuals=[Actual(datetime(2026, 10, 6, 12), None)],
        progress=40,
    )
    mount(Project("demo", base_date=BASE, sections=[Section("開発", [task])]))
    await user.open("/")
    await user.should_see(marker="actual-0-0-0")
    await user.should_not_see(marker="progress-state-0-0")


async def test_overdue_background_and_state_outline_coexist(user: User) -> None:
    late = Actual(datetime(2026, 10, 5, 12), datetime(2026, 10, 8, 12))
    mount(
        progress_project(100, status=Status.DONE, actuals=[late]),
        now=datetime(2026, 10, 20),
    )
    await user.open("/")
    row = user.find(marker="row-0-0").elements.pop()
    assert OVERDUE_COLOR in row._style["background"]


def finished_project(end: datetime) -> Project:
    return progress_project(
        100, status=Status.DONE, actuals=[Actual(datetime(2026, 10, 5, 12), end)]
    )


@pytest.mark.parametrize(
    "end",
    [datetime(2026, 10, 7, 10), datetime(2026, 10, 8, 12)],
    ids=["done", "late-done"],
)
async def test_finished_task_has_a_gray_actual_bar_and_a_struck_through_name(
    user: User, end: datetime
) -> None:
    mount(finished_project(end), now=datetime(2026, 10, 20))
    await user.open("/")
    bar = user.find(marker="actual-0-0-0").elements.pop()
    assert bar._style["background"] == STATUS_COLOR_VAR
    assert "status-done" in bar.classes
    name = user.find(marker="task-name-0-0").elements.pop()
    assert name._style["text-decoration"] == "line-through"


async def test_running_task_keeps_its_color_and_name(user: User) -> None:
    mount(progress_project(50), now=MID)
    await user.open("/")
    assert (
        user.find(marker="actual-0-0-0").elements.pop()._style["background"]
        == STATUS_COLOR_VAR
    )
    assert (
        "text-decoration" not in user.find(marker="task-name-0-0").elements.pop()._style
    )


async def test_finished_task_without_a_planned_bar_is_also_grayed(user: User) -> None:
    task = Task(
        "設計",
        status=Status.DONE,
        color="#ff0000",
        actuals=[Actual(datetime(2026, 10, 6, 12), datetime(2026, 10, 7, 12))],
    )
    mount(Project("demo", base_date=BASE, sections=[Section("開発", [task])]))
    await user.open("/")
    bar = user.find(marker="actual-0-0-0").elements.pop()
    assert bar._style["background"] == STATUS_COLOR_VAR
    assert "status-done" in bar.classes
    assert (
        user.find(marker="task-name-0-0").elements.pop()._style["text-decoration"]
        == "line-through"
    )


async def test_finished_task_keeps_the_planned_fill_and_the_overdue_background(
    user: User,
) -> None:
    mount(finished_project(datetime(2026, 10, 8, 12)), now=datetime(2026, 10, 20))
    await user.open("/")
    fill = user.find(marker="progress-fill-0-0").elements.pop()
    assert fill._style["background"] == STATUS_COLOR_VAR  # 予定の棒の塗りも状態の色
    assert (
        OVERDUE_COLOR in user.find(marker="row-0-0").elements.pop()._style["background"]
    )


async def test_late_done_mark_does_not_overlap_the_longer_actual_bar(
    user: User,
) -> None:
    mount(finished_project(datetime(2026, 10, 8, 12)), now=datetime(2026, 10, 20))
    await user.open("/")
    actual = user.find(marker="actual-0-0-0").elements.pop()
    actual_right = offset(actual._style["left"]) + float(actual._style["width"][:-2])
    mark = user.find(marker="progress-state-0-0").elements.pop()
    assert actual_right == 140.0  # 3.5 * 40
    assert mark._style["left"] == from_name(144.0)  # 実績の棒の右端 + 4


async def test_mark_follows_the_bar_that_ends_at_the_actual_end_when_done_early(
    user: User,
) -> None:
    mount(finished_project(datetime(2026, 10, 7, 10)), now=datetime(2026, 10, 20))
    await user.open("/")
    assert user.find(marker="progress-state-0-0").elements.pop()._style[
        "left"
    ] == from_name(100.7)  # 棒の右端は実績の終了


async def test_delayed_mark_clears_an_in_progress_actual_bar_that_runs_past_the_plan(
    user: User,
) -> None:
    mount(
        progress_project(10), now=datetime(2026, 10, 9, 12)
    )  # 進行中の実績が、予定の終了より先まで伸びる
    await user.open("/")
    actual = user.find(marker="actual-0-0-0").elements.pop()
    actual_right = offset(actual._style["left"]) + float(actual._style["width"][:-2])
    mark = user.find(marker="progress-state-0-0").elements.pop()
    assert offset(mark._style["left"]) >= actual_right + 4


async def test_mark_does_not_overlap_the_deadline_diamond(user: User) -> None:
    deadline = datetime(2026, 10, 7, 12)  # 完了予定と同じ。◆は x=300 を中心に 294〜306
    mount(progress_project(10, deadline=deadline), now=MID)
    await user.open("/")
    mark = user.find(marker="progress-state-0-0").elements.pop()
    assert mark._style["left"] == from_name(110.0)  # ◆の右端 106 + 4
    assert user.find(marker="deadline-0-0").elements.pop()  # ◆は今のまま出る


async def test_mark_ignores_a_far_away_deadline(user: User) -> None:
    mount(progress_project(10, deadline=datetime(2026, 10, 20, 12)), now=MID)
    await user.open("/")
    assert user.find(marker="progress-state-0-0").elements.pop()._style[
        "left"
    ] == from_name(104.0)


def luminance(color: str) -> float:
    r, g, b = (int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))
    lin = [
        c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)
    ]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(foreground: str, background: str) -> float:
    high, low = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def over(overlay: tuple[int, int, int, float], base: str) -> str:
    """半透明の色を、不透明な背景に重ねた色(#rrggbb)。"""
    red, green, blue, alpha = overlay
    mixed = [
        round(alpha * c + (1 - alpha) * int(base[i : i + 2], 16))
        for c, i in zip((red, green, blue), (1, 3, 5))
    ]
    return "#" + "".join(f"{c:02x}" for c in mixed)


DARK_PAGE = "#121212"  # ダークテーマのページの背景(gantt.py の --q-dark-page の既定値)
OVERDUE_ON_DARK = over((239, 83, 80, 0.18), DARK_PAGE)  # 予定超過の行の背景(赤みが乗る)


@pytest.mark.parametrize("state", list(PROGRESS_STATE_COLORS))
def test_dark_state_colors_are_readable_on_the_dark_page(state: ProgressState) -> None:
    color = PROGRESS_STATE_DARK_COLORS[state]
    assert contrast(color, DARK_PAGE) >= 4.5
    assert contrast(color, OVERDUE_ON_DARK) >= 4.5  # 遅れて完了の行は赤みの背景になる


@pytest.mark.parametrize("state", list(PROGRESS_STATE_COLORS))
def test_light_state_colors_are_readable_on_white(state: ProgressState) -> None:
    assert contrast(PROGRESS_STATE_COLORS[state], "#ffffff") >= 4.0


def test_dark_state_colors_cover_the_same_states_and_differ_from_light() -> None:
    assert PROGRESS_STATE_DARK_COLORS.keys() == PROGRESS_STATE_COLORS.keys()
    assert all(
        PROGRESS_STATE_DARK_COLORS[s] != PROGRESS_STATE_COLORS[s]
        for s in PROGRESS_STATE_COLORS
    )


@pytest.mark.parametrize("state", list(PROGRESS_STATE_COLORS))
def test_progress_css_defines_the_variable_for_both_themes(
    state: ProgressState,
) -> None:
    cls = PROGRESS_STATE_CLASSES[state]
    assert f".{cls} {{ --pstate: {PROGRESS_STATE_COLORS[state]}; }}" in PROGRESS_CSS
    dark = (
        f"body.body--dark .{cls} {{ --pstate: {PROGRESS_STATE_DARK_COLORS[state]}; }}"
    )
    assert dark in PROGRESS_CSS


async def test_progress_css_is_added_to_the_page(user: User) -> None:
    mount(progress_project(10), now=MID)
    response = await user.http_client.get("/")
    rules = PROGRESS_CSS.splitlines()
    assert len(rules) == 2 * len(PROGRESS_STATE_CLASSES)
    for rule in (
        rules
    ):  # ページでは add_css が改行を \\n に変えて埋め込むので、ルールごとに確かめる
        assert rule in response.text


async def test_actual_bar_follows_the_week_scale(user: User) -> None:
    mount(actual_project(Actual(datetime(2026, 10, 5, 0), datetime(2026, 10, 12, 0))))
    await user.open("/")
    user.find(marker="scale-toggle").elements.pop().set_value(Scale.WEEK)
    await user.should_not_see(
        marker="stripes"
    )  # 週次に切り替わった(再描画の完了を待つ)
    bar = user.find(marker="actual-0-0-0").elements.pop()
    assert bar._style["width"] == "56.0px"  # 1週 = 1列


def pinned(user: User, marker: str) -> object:
    return user.find(marker=marker).elements.pop()


async def test_task_name_is_pinned_to_the_left(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    label = pinned(user, "task-0-0")
    assert label._style["position"] == "sticky"
    assert label._style["left"] == "0px"
    assert label._style["z-index"] == str(STICKY_Z_NAME)
    assert (
        label._style["align-self"] == "stretch"
    )  # 行の高さいっぱいを不透明な背景で覆う
    assert "gantt-sticky" in label.classes


async def test_pinned_name_keeps_the_overdue_tint(user: User) -> None:
    mount(sample_project(), now=datetime(2026, 10, 8))
    await user.open("/")
    assert OVERDUE_COLOR in pinned(user, "task-0-0")._style["background-image"]
    assert "background-image" not in pinned(user, "task-0-1")._style


async def test_header_is_pinned_to_the_top(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    header = pinned(user, "chart-header")
    assert header._style["position"] == "sticky"
    assert header._style["top"] == "0px"
    assert header._style["z-index"] == str(STICKY_Z_HEADER)
    assert "gantt-sticky" in header.classes
    assert (
        STICKY_Z_HEADER > STICKY_Z_NAME
    )  # 見出しは、スクロールしてくるタスク名の列より手前


async def test_header_left_spacers_are_pinned_to_the_left(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    for marker in ("year-band-spacer", "month-band-spacer", "label-row-spacer"):
        spacer = pinned(user, marker)
        assert spacer._style["position"] == "sticky", marker
        assert spacer._style["left"] == "0px", marker
        assert spacer._style["z-index"] == str(STICKY_Z_SPACER), marker
        assert "gantt-sticky" in spacer.classes, marker


async def test_section_name_is_pinned_to_the_left(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    name = pinned(user, "section-name-0")
    assert name._style["position"] == "sticky"
    assert name._style["left"] == "0px"
    assert name._style["z-index"] == str(STICKY_Z_NAME)
    assert "gantt-sticky" in name.classes
    # 名前の列(200px)の全体を覆い、それを越えない。狭いと縞や格子線が見え、広いと棒を隠す
    assert name._style["width"] == "var(--name-w)"
    assert name._style["overflow"] == "hidden"
    assert (
        pinned(user, "add-task-0").parent_slot.parent is name
    )  # 追加ボタンも一緒に固定される


async def test_add_row_cell_is_pinned_to_the_left(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    cell = pinned(user, "add-task-top").parent_slot.parent
    assert cell._style["position"] == "sticky"
    assert cell._style["left"] == "0px"
    assert cell._style["z-index"] == str(STICKY_Z_NAME)
    assert "gantt-sticky" in cell.classes


async def test_chart_scroll_box_is_marked_for_scrolling_to_the_top(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    assert pinned(user, "chart-scroll").props.get("data-chart-scroll") is True


def test_scroll_to_top_resets_the_chart_box_and_the_page() -> None:
    assert "[data-chart-scroll]" in SCROLL_TO_TOP_JS
    assert "window.scrollTo" in SCROLL_TO_TOP_JS


def test_pinned_cells_have_an_opaque_background_for_both_themes() -> None:
    assert ".gantt-sticky" in STICKY_CSS
    assert "background-color: var(--app-bg, #fff)" in STICKY_CSS
    assert "body.body--dark .gantt-sticky" in STICKY_CSS
    assert "--q-dark-page" in STICKY_CSS


def test_the_chart_scrollbars_follow_the_dark_theme() -> None:
    # 標準のスクロールバーがライト用の白いまま残らないように
    assert "body.body--dark [data-chart-scroll]" in STICKY_CSS
    assert "color-scheme: dark" in STICKY_CSS
    # 枠の余白(横スクロールバーの下)やトラックが、白いまま残らないように、暗い色を明示する
    assert (
        "body.body--dark [data-chart-scroll] { color-scheme: dark; background-color:"
        in STICKY_CSS
    )
    for part in (
        "::-webkit-scrollbar {",
        "::-webkit-scrollbar-track",
        "::-webkit-scrollbar-thumb",
        "::-webkit-scrollbar-corner",
    ):
        assert f"body.body--dark [data-chart-scroll]{part}" in STICKY_CSS, part


def test_drop_marks_are_repeated_on_pinned_cells() -> None:
    # 不透明な背景が、行の「ここに入る」の線を左の列で隠さないように
    assert ".drop-before > .gantt-sticky" in CHART_DRAG_CSS
    assert ".drop-after > .gantt-sticky" in CHART_DRAG_CSS
    assert ".drop-into > .gantt-sticky" in CHART_DRAG_CSS


async def test_a_long_section_name_is_shortened_inside_the_name_column(
    user: User,
) -> None:
    project = sample_project()
    project.sections[0].name = "とても長いセクション名" * 10
    mount(project)
    await user.open("/")
    label = pinned(user, "section-label-0")
    assert "ellipsis" in label.classes
    assert (
        label._style["min-width"] == "0"
    )  # 縮められる(縮まないと追加ボタンが列の外へ出る)
    assert "shrink-0" in pinned(user, "add-task-0").classes  # 追加ボタンは常に見える
    assert pinned(user, "section-name-0")._style["width"] == "var(--name-w)"


def test_the_chart_box_height_leaves_room_for_the_header() -> None:
    assert CHART_MAX_HEIGHT == f"calc(var(--app-vh, 100vh) - {CHART_TOP_OFFSET_PX}px)"


def test_the_zoom_script_also_sets_the_viewport_variables_the_chart_height_uses() -> (
    None
):
    from projectapp.views import zoom_js

    script = zoom_js(125)
    assert "document.body.style.zoom = 1.25" in script
    assert "setProperty('--app-zoom', '1.25')" in script
    assert "'1.0'" in zoom_js(100)
    # 画面の高さ・幅 ÷ 倍率。vh は WebKit では倍率で割られ済みなので使わない。リサイズでも入れ直す
    assert "setProperty('--app-vh', (innerHeight / z) + 'px')" in script
    assert "setProperty('--app-vw', (innerWidth / z) + 'px')" in script
    assert "addEventListener('resize'" in script


def test_refreshing_the_scrollbars_keeps_the_scroll_position() -> None:
    # WebKit は、親のクラス(body--dark)が実行中に変わっても、標準のスクロールバーを描き直さない。
    # overflow を一度切り替えて描き直させ、スクロール位置は戻す
    assert "[data-chart-scroll]" in REFRESH_SCROLLBARS_JS
    assert "style.overflow" in REFRESH_SCROLLBARS_JS
    assert (
        "scrollTop" in REFRESH_SCROLLBARS_JS and "scrollLeft" in REFRESH_SCROLLBARS_JS
    )
    assert "scrollTo" in REFRESH_SCROLLBARS_JS


def record_javascript(chart: GanttChart) -> list[str]:
    """チャートが画面へ送る JavaScript を記録する(実際には送らない)。"""
    sent: list[str] = []
    assert chart.client is not None
    chart.client.run_javascript = lambda code, **_: sent.append(code)  # type: ignore[method-assign]
    return sent


async def test_the_scroll_box_survives_a_redraw_so_the_scroll_position_is_kept(
    user: User,
) -> None:
    # 行の移動などで描き直しても、スクロールする枠は作り直さない(作り直すと位置が先頭に戻る)
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    before = user.find(marker="chart-scroll").elements.pop()
    charts[0].render.refresh()
    after = user.find(marker="chart-scroll").elements.pop()
    assert after is before
    assert not before.is_deleted
    await user.should_see(marker="bar-top-0")  # 中身は描き直されている


async def test_changing_the_scale_resets_only_the_horizontal_scroll(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    sent = record_javascript(charts[0])
    charts[0].set_scale(Scale.WEEK)
    assert sent == [SCROLL_TO_LEFT_JS]


def test_today_scroll_js_puts_the_line_a_quarter_in_from_the_name_column() -> None:
    js = today_scroll_js(400.0, 200)
    assert "[data-chart-scroll]" in js
    assert "400.0 - (el.clientWidth - 200) / 4" in js
    assert "Math.max(0," in js


async def settled(condition: Callable[[], bool]) -> None:
    """描き直し(背景タスク)が済んで条件を満たすまで待つ。"""
    for _ in range(10):
        if condition():
            return
        await asyncio.sleep(0.1)
    raise AssertionError("条件を満たさなかった")


async def test_scroll_to_today_scrolls_to_the_line(user: User) -> None:
    charts, _ = mount_chart(sample_project(), now=NOON)
    await user.open("/")
    sent = record_javascript(charts[0])
    charts[0].scroll_to_today()
    assert sent == [
        today_scroll_js(2.5 * COLUMN_WIDTH_PX[Scale.DAY], charts[0].name_width)
    ]


async def test_scroll_to_today_uses_the_time_of_the_call(user: User) -> None:
    clock = [datetime(2026, 10, 1)]  # 範囲の前から始める
    charts: list[GanttChart] = []

    @ui.page("/")
    def index() -> None:
        chart = GanttChart(
            sample_project(), {}, Recorder().actions, now=lambda: clock[0]
        )
        charts.append(chart)
        chart.build()

    await user.open("/")
    sent = record_javascript(charts[0])
    charts[0].scroll_to_today()
    assert sent == []  # 範囲の外では何も送らない
    clock[0] = NOON  # 日付をまたいで開きっぱなし
    charts[0].scroll_to_today()
    assert len(sent) == 1


async def test_scroll_on_open_resets_then_goes_to_today(user: User) -> None:
    charts, _ = mount_chart(sample_project(), now=NOON)
    await user.open("/")
    sent = record_javascript(charts[0])
    charts[0].scroll_on_open()
    assert sent == [
        SCROLL_RESET_JS,
        today_scroll_js(2.5 * COLUMN_WIDTH_PX[Scale.DAY], charts[0].name_width),
    ]


async def test_scroll_on_open_stays_at_the_left_when_today_is_outside(
    user: User,
) -> None:
    charts, _ = mount_chart(sample_project(), now=datetime(2026, 10, 1))
    await user.open("/")
    sent = record_javascript(charts[0])
    charts[0].scroll_on_open()
    assert sent == [SCROLL_RESET_JS]


async def test_changing_the_scale_still_resets_to_the_left_not_today(
    user: User,
) -> None:
    charts, _ = mount_chart(sample_project(), now=NOON)
    await user.open("/")
    sent = record_javascript(charts[0])
    charts[0].set_scale(Scale.WEEK)
    assert sent == [SCROLL_TO_LEFT_JS]


async def test_set_project_does_not_touch_the_scroll_position(user: User) -> None:
    # 行の移動・タスクの編集・削除など、すべての編集のあとの再描画に使われる
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    sent = record_javascript(charts[0])
    charts[0].set_project(filter_project())
    assert sent == []


async def test_a_plain_redraw_does_not_touch_the_scroll_position(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    sent = record_javascript(charts[0])
    charts[0].set_holidays({})
    assert sent == []


def test_scroll_scripts_target_the_chart_box() -> None:
    for code in (SCROLL_TO_LEFT_JS, SCROLL_RESET_JS):
        assert "[data-chart-scroll]" in code
    assert "left: 0" in SCROLL_TO_LEFT_JS and "top" not in SCROLL_TO_LEFT_JS
    assert "left: 0" in SCROLL_RESET_JS and "top: 0" in SCROLL_RESET_JS


def test_status_colors_cover_every_status_in_both_themes() -> None:
    assert (
        set(STATUS_COLORS)
        == set(Status)
        == set(STATUS_DARK_COLORS)
        == set(STATUS_CLASSES)
    )
    assert len(set(STATUS_COLORS.values())) == len(Status)
    for status, cls in STATUS_CLASSES.items():
        assert f".{cls} {{ --scolor: {STATUS_COLORS[status]}; }}" in STATUS_CSS
        assert (
            f"body.body--dark .{cls} {{ --scolor: {STATUS_DARK_COLORS[status]}; }}"
            in STATUS_CSS
        )


@pytest.mark.parametrize("status", list(Status))
async def test_bars_use_the_status_color_instead_of_the_task_color(
    user: User, status: Status
) -> None:
    task = Task(
        "設計",
        status=status,
        color="red; background: url(x)",
        planned_start=datetime(2026, 10, 5, 12),
        planned_end=datetime(2026, 10, 7, 12),
        actuals=[Actual(datetime(2026, 10, 6, 12), datetime(2026, 10, 7, 12))],
        progress=50,
    )
    mount(Project("demo", base_date=BASE, sections=[Section("開発", [task])]))
    await user.open("/")
    for marker in ("bar-0-0", "actual-0-0-0"):
        assert STATUS_CLASSES[status] in user.find(marker=marker).elements.pop().classes
    assert (
        user.find(marker="actual-0-0-0").elements.pop()._style["background"]
        == STATUS_COLOR_VAR
    )
    assert (
        "url(x)" not in user.find(marker="bar-0-0").elements.pop()._style["background"]
    )


async def test_a_dashed_line_joins_two_intervals(user: User) -> None:
    mount(
        actual_project(
            Actual(datetime(2026, 10, 5, 9), datetime(2026, 10, 5, 12)),
            Actual(datetime(2026, 10, 7, 9), datetime(2026, 10, 7, 12)),
        )
    )
    await user.open("/")
    gap = user.find(marker="actual-gap-0-0-0").elements.pop()
    assert gap._style["left"] == from_name(20.0)  # 前の区間の終了 10/5 12:00 = 0.5日
    assert (
        gap._style["width"] == "75.0px"
    )  # 次の開始 10/7 9:00 = 2.375日。(2.375 - 0.5) * 40
    assert gap._style["top"] == f"{ACTUAL_TOP_PX}px"
    assert gap._style["height"] == f"{ACTUAL_HEIGHT_PX}px"
    assert "repeating-linear-gradient" in gap._style["background"]
    assert "var(--scolor)" in gap._style["background"]
    assert STATUS_CLASSES[Status.NOT_STARTED] in gap.classes


async def test_there_is_one_line_per_gap(user: User) -> None:
    mount(
        actual_project(
            Actual(datetime(2026, 10, 5, 9), datetime(2026, 10, 5, 12)),
            Actual(datetime(2026, 10, 6, 9), datetime(2026, 10, 6, 12)),
            Actual(datetime(2026, 10, 7, 9), None),
        ),
        now=datetime(2026, 10, 7, 12),
    )
    await user.open("/")
    await user.should_see(marker="actual-gap-0-0-0")
    await user.should_see(marker="actual-gap-0-0-1")
    await user.should_not_see(marker="actual-gap-0-0-2")


async def test_no_line_without_a_gap(user: User) -> None:
    mount(
        actual_project(
            Actual(datetime(2026, 10, 5, 9), datetime(2026, 10, 5, 12)),
            Actual(datetime(2026, 10, 5, 12), datetime(2026, 10, 5, 15)),  # 隙間なし
        )
    )
    await user.open("/")
    await user.should_not_see(marker="actual-gap-0-0-0")


async def test_no_line_and_no_crash_for_a_hand_edited_overlap_or_open_interval(
    user: User,
) -> None:
    mount(
        actual_project(
            Actual(datetime(2026, 10, 5, 9), datetime(2026, 10, 5, 15)),
            Actual(datetime(2026, 10, 5, 12), datetime(2026, 10, 5, 18)),  # 重なり
            Actual(datetime(2026, 10, 4, 9), None),  # 逆順で進行中
            Actual(datetime(2026, 10, 6, 9), datetime(2026, 10, 6, 12)),  # 進行中の後ろ
        ),
        now=datetime(2026, 10, 6, 15),
    )
    await user.open("/")
    await user.should_see(marker="actual-0-0-3")
    await user.should_not_see(marker="actual-gap-0-0-0")
    await user.should_not_see(marker="actual-gap-0-0-1")
    await user.should_not_see(marker="actual-gap-0-0-2")


async def test_the_line_is_in_the_status_color(user: User) -> None:
    project = actual_project(
        Actual(datetime(2026, 10, 5, 9), datetime(2026, 10, 5, 12)),
        Actual(datetime(2026, 10, 7, 9), datetime(2026, 10, 7, 12)),
    )
    project.sections[0].tasks[0].status = Status.PAUSED
    mount(project)
    await user.open("/")
    gap = user.find(marker="actual-gap-0-0-0").elements.pop()
    assert STATUS_CLASSES[Status.PAUSED] in gap.classes


def test_priority_backgrounds_cover_every_priority_in_both_themes() -> None:
    assert (
        set(PRIORITY_BACKGROUNDS)
        == set(Priority)
        == set(PRIORITY_DARK_BACKGROUNDS)
        == set(PRIORITY_CLASSES)
    )
    assert len(set(PRIORITY_BACKGROUNDS.values())) == len(Priority)
    for priority, cls in PRIORITY_CLASSES.items():
        assert f".{cls} {{ --pbg: {PRIORITY_BACKGROUNDS[priority]}; }}" in PRIORITY_CSS
        assert (
            f"body.body--dark .{cls} {{ --pbg: {PRIORITY_DARK_BACKGROUNDS[priority]}; }}"
            in PRIORITY_CSS
        )


@pytest.mark.parametrize("priority", list(Priority))
async def test_the_name_cell_has_the_priority_background(
    user: User, priority: Priority
) -> None:
    project = sample_project()
    project.sections[0].tasks[0].priority = priority
    mount(project)
    await user.open("/")
    cell = user.find(marker="task-0-0").elements.pop()
    assert PRIORITY_CLASSES[priority] in cell.classes
    assert cell._style["background-color"] == PRIORITY_BACKGROUND_VAR
    assert (
        "background-color" not in user.find(marker="row-0-0").elements.pop()._style
    )  # 行は変えない
    assert (
        "background-color" not in user.find(marker="bar-0-0").elements.pop()._style
    )  # 棒は変えない


async def test_the_name_cell_is_one_row_with_the_name_inside(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    cell = user.find(marker="task-0-0").elements.pop()
    name = user.find(marker="task-name-0-0").elements.pop()
    assert isinstance(cell, ui.row)
    assert name.parent_slot.parent is cell
    assert name.text == "設計"
    assert (
        cell.parent_slot.parent is user.find(marker="row-0-0").elements.pop()
    )  # 行の直接の子
    assert cell._style["width"] == "var(--name-w)"
    assert "padding-left" in cell._style
    assert (
        "flex" in name._style and "min-width" in name._style
    )  # チップの分だけ名前が縮む
    assert "ellipsis" in name.classes


async def test_the_overdue_tint_is_laid_over_the_priority_background(
    user: User,
) -> None:
    mount(sample_project(), now=datetime(2026, 10, 8))
    await user.open("/")
    cell = user.find(marker="task-0-0").elements.pop()
    assert cell._style["background-color"] == PRIORITY_BACKGROUND_VAR
    assert OVERDUE_COLOR in cell._style["background-image"]


async def test_the_name_cell_is_a_drag_handle_without_a_filter(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    assert user.find(marker="task-0-0").elements.pop().props.get("draggable") == "true"


def project_with(task: Task) -> Project:
    return Project("demo", base_date=BASE, sections=[Section("開発", [task])])


def categorized(task: Task, prj_code: str = "PRJ-001", name: str = "開発A") -> Project:
    """タスクにカテゴリを 1 つ付けたプロジェクト。"""
    category = Category(name, prj_code=prj_code)
    task.category_id = category.id
    return Project(
        "demo",
        base_date=BASE,
        sections=[Section("開発", [task])],
        categories=[category],
    )


def chip(user: User, marker: str):  # noqa: ANN202
    return user.find(marker=marker).elements.pop()


def tooltips_targeting(element: ui.element) -> list[str]:
    """element を対象にしたツールチップ。ツールチップは、対象の兄弟として作られ、target で対象を指す。"""
    return [
        c.text
        for c in element.parent_slot.children
        if isinstance(c, ui.tooltip) and c.props.get("target") == f"#{element.html_id}"
    ]


def click_listeners(element: ui.element) -> list[object]:
    return [
        listener
        for listener in element._event_listeners.values()
        if listener.type == "click"
    ]


async def test_no_chips_for_a_plain_task(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    for marker in ("task-code-0-0", "task-assignee-0-0", "task-progress-0-0"):
        await user.should_not_see(marker=marker)


async def test_category_chip(user: User) -> None:
    mount(categorized(Task("設計"), "PRJ-001", "開発A"))
    await user.open("/")
    code = chip(user, "task-code-0-0")
    assert code.text == "PRJ-001"
    assert code._style["max-width"] == "56px"
    assert "ellipsis" in code.classes
    assert (
        "code-chip" in code.classes
    )  # 書き出しの間だけ、省略を切るための印(export.EXPORT_CSS)
    assert tooltips_targeting(code) == ["開発A"]  # ツールチップはカテゴリ名
    assert code.parent_slot.parent is chip(user, "task-0-0")  # 名前の欄の枠の中


async def test_category_chip_falls_back_to_the_name_when_there_is_no_prj_code(
    user: User,
) -> None:
    mount(categorized(Task("設計"), "", "開発A"))
    await user.open("/")
    assert chip(user, "task-code-0-0").text == "開発A"


async def test_no_category_chip_for_an_undecided_task(user: User) -> None:
    category = Category("開発A", prj_code="PRJ-001")
    task = Task("設計")  # category_id は None(未定)
    mount(
        Project(
            "demo",
            base_date=BASE,
            sections=[Section("開発", [task])],
            categories=[category],
        )
    )
    await user.open("/")
    await user.should_not_see(marker="task-code-0-0")


async def test_no_category_chip_when_the_category_no_longer_exists(user: User) -> None:
    mount(project_with(Task("設計", category_id="zzzzzzzz")))
    await user.open("/")
    await user.should_not_see(marker="task-code-0-0")


async def test_chip_follows_a_category_rename_after_the_project_is_set_again(
    user: User,
) -> None:
    project = categorized(Task("設計"), "", "開発A")
    charts: list[GanttChart] = []

    @ui.page("/")
    def index() -> None:
        chart = GanttChart(
            project, {}, Recorder().actions, now=lambda: datetime(2026, 10, 1)
        )
        chart.build()
        charts.append(chart)

    await user.open("/")
    project.categories[0].name = "開発B"
    charts[0].set_project(project)
    await user.should_see("開発B")


async def test_assignee_chip_shows_the_first_character_and_the_name_on_hover(
    user: User,
) -> None:
    mount(project_with(Task("設計", assignees=[Assignee("山田太郎")])))
    await user.open("/")
    who = chip(user, "task-assignee-0-0")
    assert who.text == "山"
    assert tooltips_targeting(who) == ["山田太郎 100%"]
    assert who._style["width"] == who._style["height"] == "16px"
    assert who.parent_slot.parent is chip(user, "task-0-0")


async def test_assignee_chip_shows_the_member_icon_and_keeps_the_hover(
    user: User, icon: str
) -> None:
    project = project_with(Task("設計", assignees=[Assignee("山田太郎", 0.5)]))
    project.members = [Member("山田太郎", 1.0, icon=icon)]
    mount(project)
    await user.open("/")
    who = chip(user, "task-assignee-0-0")
    assert who.tag == "img" and who._props["src"] == icon
    assert tooltips_targeting(who) == ["山田太郎 50%"]


async def test_assignee_chip_without_an_icon_keeps_the_first_character_for_other_members(
    user: User, icon: str
) -> None:
    project = project_with(Task("設計", assignees=[Assignee("山田"), Assignee("佐藤")]))
    project.members = [Member("山田", 1.0, icon=icon), Member("佐藤", 1.0)]
    mount(project)
    await user.open("/")
    assert chip(user, "task-assignee-0-0").tag == "img"
    assert chip(user, "task-assignee-0-0-1").text == "佐"


async def test_the_icon_follows_a_changed_project(user: User, icon: str) -> None:
    project = project_with(Task("設計", assignees=[Assignee("山田")]))
    project.members = [Member("山田", 1.0)]
    charts, _ = mount_chart(project)
    await user.open("/")
    assert chip(user, "task-assignee-0-0").text == "山"
    project.members[0].icon = icon
    charts[0].set_project(project)
    for _ in range(40):  # 描き直しを待つ
        if chip(user, "task-assignee-0-0").tag == "img":
            break
        await asyncio.sleep(0.05)
    assert chip(user, "task-assignee-0-0").tag == "img"


async def test_the_read_only_chart_shows_the_member_icon(user: User, icon: str) -> None:
    project = project_with(Task("設計", assignees=[Assignee("山田")]))
    project.members = [Member("山田", 1.0, icon=icon)]
    mount_with(project, ViewOptions(read_only=True))
    await user.open("/")
    assert chip(user, "task-assignee-0-0").tag == "img"


async def test_several_assignees_get_one_chip_each(user: User) -> None:
    mount(
        project_with(
            Task("設計", assignees=[Assignee("山田", 1.0), Assignee("鈴木", 0.5)])
        )
    )
    await user.open("/")
    first, second = chip(user, "task-assignee-0-0"), chip(user, "task-assignee-0-0-1")
    assert (first.text, second.text) == ("山", "鈴")
    assert tooltips_targeting(first) == ["山田 100%"]
    assert tooltips_targeting(second) == ["鈴木 50%"]


async def test_more_than_three_assignees_are_summarized_in_a_plus_chip(
    user: User,
) -> None:
    names = ["山田", "鈴木", "佐藤", "高橋", "伊藤"]
    mount(project_with(Task("設計", assignees=[Assignee(n, 0.5) for n in names])))
    await user.open("/")
    assert chip(user, "task-assignee-0-0-2").text == "佐"  # 3 人目まで
    await user.should_not_see(marker="task-assignee-0-0-3")
    more = chip(user, "task-assignee-more-0-0")
    assert more.text == "+2"
    assert tooltips_targeting(more) == ["高橋 50%\n伊藤 50%"]


async def test_exactly_three_assignees_have_no_plus_chip(user: User) -> None:
    mount(
        project_with(
            Task("設計", assignees=[Assignee(n) for n in ("山田", "鈴木", "佐藤")])
        )
    )
    await user.open("/")
    await user.should_see(marker="task-assignee-0-0-2")
    await user.should_not_see(marker="task-assignee-more-0-0")


async def test_a_task_without_assignees_has_no_chip(user: User) -> None:
    mount(project_with(Task("設計")))
    await user.open("/")
    await user.should_not_see(marker="task-assignee-0-0")


async def test_an_assignee_who_is_not_a_member_and_an_emoji_name_do_not_break_the_chart(
    user: User,
) -> None:
    mount(
        project_with(Task("設計", assignees=[Assignee("👨‍👩‍👧 家族")]))
    )  # メンバーにいない・複数のコードポイント
    await user.open("/")
    assert chip(user, "task-assignee-0-0").text == "👨"


async def test_progress_text(user: User) -> None:
    task = Task(
        "設計",
        planned_start=datetime(2026, 10, 5, 12),
        planned_end=datetime(2026, 10, 7, 12),
        actuals=[Actual(datetime(2026, 10, 5, 12), None)],
        progress=40,
    )
    mount(project_with(task), now=datetime(2026, 10, 6, 12))
    await user.open("/")
    assert chip(user, "task-progress-0-0").text == "40%"


async def test_no_progress_text_without_progress(user: User) -> None:
    task = Task("設計", actuals=[Actual(datetime(2026, 10, 5, 12), None)])  # 進捗度なし
    mount(project_with(task))
    await user.open("/")
    await user.should_not_see(marker="task-progress-0-0")


async def test_a_finished_task_without_progress_shows_100_percent(user: User) -> None:
    mount(project_with(Task("設計", status=Status.DONE)))
    await user.open("/")
    assert chip(user, "task-progress-0-0").text == "100%"


async def test_a_zero_progress_is_shown(user: User) -> None:
    task = Task("設計", actuals=[Actual(datetime(2026, 10, 5, 12), None)], progress=0)
    mount(project_with(task))
    await user.open("/")
    assert chip(user, "task-progress-0-0").text == "0%"


async def test_the_strike_through_covers_the_name_only(user: User) -> None:
    mount(
        categorized(Task("設計", status=Status.DONE, assignees=[Assignee("山")]), "P")
    )
    await user.open("/")
    assert chip(user, "task-name-0-0")._style["text-decoration"] == "line-through"
    for marker in (
        "task-0-0",
        "task-code-0-0",
        "task-assignee-0-0",
        "task-progress-0-0",
    ):
        assert "text-decoration" not in chip(user, marker)._style


async def test_the_chips_do_not_shrink_and_the_name_does(user: User) -> None:
    mount(
        categorized(
            Task("とても長いタスクの名前" * 3, assignees=[Assignee("山")]),
            "PRJ-LONG-CODE-0001",
        )
    )
    await user.open("/")
    for marker in ("task-code-0-0", "task-assignee-0-0"):
        assert chip(user, marker)._style["flex"] == "none"
    name = chip(user, "task-name-0-0")
    assert "flex" in name._style and name._style["min-width"] == "0"


async def test_the_name_cell_and_its_chips_have_no_click_handler(user: User) -> None:
    # 左クリックでは何もしない(編集は右クリックのメニュー)。
    recorder = mount(
        categorized(
            Task("設計", assignees=[Assignee("山")], status=Status.DONE), "PRJ-1"
        )
    )
    await user.open("/")
    for marker in (
        "task-name-0-0",
        "task-code-0-0",
        "task-assignee-0-0",
        "task-progress-0-0",
    ):
        assert click_listeners(chip(user, marker)) == []
    # 名前の欄のクリックは、Cmd/Ctrl・Shift つきのときだけ一括操作の選択になる(修飾なしは何も起きない)
    assert len(click_listeners(chip(user, "task-0-0"))) == 1
    user.find(marker="task-0-0").click()
    assert recorder.events == []


def mount_with(
    project: Project, options: ViewOptions, now: datetime = datetime(2026, 10, 1)
) -> None:
    @ui.page("/")
    def index() -> None:
        chart = GanttChart(project, {}, Recorder().actions, now=lambda: now)
        chart.options = options
        chart.build()


def test_view_options_defaults_mean_today_s_chart() -> None:
    options = ViewOptions()
    assert (
        options.period,
        options.scale,
        options.show_chips,
        options.show_alerts,
        options.read_only,
    ) == (
        None,
        None,
        True,
        True,
        False,
    )


async def test_period_sets_the_first_column_and_clips_bars_at_the_edge(
    user: User,
) -> None:
    mount_with(
        sample_project(), ViewOptions(period=(date(2026, 10, 6), date(2026, 10, 8)))
    )
    await user.open("/")
    await should_see_column(user, "2026-10-06")
    await should_not_see_column(user, "2026-10-05")
    bar = user.find(
        marker="bar-0-0"
    ).elements.pop()  # 10/5 12:00 → 10/7 12:00。左は端で切る
    assert bar._style["left"] == from_name(0.0)
    assert bar._style["width"] == "60.0px"  # 10/6 0:00 から 10/7 12:00 = 1.5 日 * 40


async def test_bars_outside_the_period_are_not_drawn_but_the_rows_stay(
    user: User,
) -> None:
    outside = Task(
        "範囲外",
        planned_start=datetime(2026, 9, 20),
        planned_end=datetime(2026, 9, 22),
        deadline=datetime(2026, 9, 25),
        actuals=[
            Actual(datetime(2026, 9, 20, 9), datetime(2026, 9, 20, 12)),
            Actual(datetime(2026, 9, 21, 9), datetime(2026, 9, 21, 12)),
        ],
    )
    project = Project("demo", base_date=BASE, sections=[Section("開発", [outside])])
    mount_with(project, ViewOptions(period=(date(2026, 10, 6), date(2026, 10, 8))))
    await user.open("/")
    await user.should_see(marker="task-0-0")  # 行は残る
    for marker in (
        "bar-0-0",
        "actual-0-0-0",
        "actual-0-0-1",
        "actual-gap-0-0-0",
        "deadline-0-0",
        "progress-state-0-0",
    ):
        await user.should_not_see(marker=marker)


async def test_actual_bars_and_gap_lines_inside_the_period_are_kept(user: User) -> None:
    task = Task(
        "設計",
        planned_start=datetime(2026, 10, 6),
        planned_end=datetime(2026, 10, 9),
        actuals=[
            Actual(datetime(2026, 10, 6, 9), datetime(2026, 10, 6, 12)),
            Actual(datetime(2026, 10, 8, 9), datetime(2026, 10, 8, 12)),
        ],
    )
    project = Project("demo", base_date=BASE, sections=[Section("開発", [task])])
    mount_with(project, ViewOptions(period=(date(2026, 10, 6), date(2026, 10, 10))))
    await user.open("/")
    for marker in ("bar-0-0", "actual-0-0-0", "actual-0-0-1", "actual-gap-0-0-0"):
        await user.should_see(marker=marker)


async def test_preview_scale_is_separate_from_the_toolbar_scale(user: User) -> None:
    mount_with(sample_project(), ViewOptions(scale=Scale.WEEK))
    await user.open("/")
    assert (
        user.find(marker="scale-toggle").elements.pop().value == Scale.DAY
    )  # ツールバーは変わらない
    bar = user.find(marker="bar-0-0").elements.pop()
    assert (
        bar._style["width"] != "80.0px"
    )  # 週次の幅で描かれる(日次なら 2.0 日 * 40 = 80px)
    await user.should_not_see(marker="stripes")  # 土日の背景は日次だけ


async def test_show_chips_false_hides_the_chips_and_progress(user: User) -> None:
    project = categorized(
        Task("設計", assignees=[Assignee("山")], status=Status.DONE), "PRJ-1"
    )
    mount_with(project, ViewOptions(show_chips=False))
    await user.open("/")
    await user.should_see(marker="task-name-0-0")
    for marker in ("task-code-0-0", "task-assignee-0-0", "task-progress-0-0"):
        await user.should_not_see(marker=marker)


async def test_show_alerts_false_hides_the_overdue_tint(user: User) -> None:
    mount_with(
        sample_project(), ViewOptions(show_alerts=False), now=datetime(2026, 10, 8)
    )
    await user.open("/")
    cell = user.find(marker="task-0-0").elements.pop()
    assert "background-image" not in cell._style
    assert user.find(marker="row-0-0").elements.pop()._style.get("background") is None


async def test_show_alerts_false_hides_the_overload_stripes(user: User) -> None:
    mount_with(overloaded_project(), ViewOptions(show_alerts=False))
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    await user.should_not_see(marker="overload-top-0-0")


async def test_alerts_are_shown_by_default(user: User) -> None:
    mount_with(overloaded_project(), ViewOptions())
    await user.open("/")
    await user.should_see(marker="overload-top-0-0")


async def test_set_options_rerenders_and_the_view_scale_follows(user: User) -> None:
    charts: list[GanttChart] = []

    @ui.page("/")
    def index() -> None:
        chart = GanttChart(
            sample_project(), {}, Recorder().actions, now=lambda: datetime(2026, 10, 1)
        )
        charts.append(chart)
        chart.build()

    await user.open("/")
    chart = charts[0]
    chart.set_options(ViewOptions(period=(date(2026, 10, 6), date(2026, 10, 8))))
    await should_not_see_column(user, "2026-10-05")
    assert chart.view_scale is Scale.DAY
    chart.set_options(ViewOptions(scale=Scale.MONTH))
    assert chart.view_scale is Scale.MONTH
    assert chart.scale is Scale.DAY
    chart.set_options(ViewOptions())
    await should_see_column(user, "2026-10-05")


async def test_read_only_removes_the_edit_parts(user: User) -> None:
    mount_with(sample_project(), ViewOptions(read_only=True))
    await user.open("/")
    for marker in (
        "add-task-top",
        "add-task-0",
        "top-end",
        "add-section",
        "bottom-end",
    ):
        await user.should_not_see(marker=marker)
    await user.should_see(marker="section-name-0")  # セクションの見出しは残る
    await user.should_see(marker="task-0-0")


async def test_read_only_hides_the_toolbar_and_set_options_restores_it(
    user: User,
) -> None:
    charts: list[GanttChart] = []

    @ui.page("/")
    def index() -> None:
        chart = GanttChart(
            sample_project(), {}, Recorder().actions, now=lambda: datetime(2026, 10, 1)
        )
        charts.append(chart)
        chart.build()

    await user.open("/")
    chart = charts[0]
    assert chart.toolbar is not None and chart.toolbar.visible
    chart.set_options(ViewOptions(read_only=True))
    assert not chart.toolbar.visible
    chart.set_options(ViewOptions())
    assert chart.toolbar.visible


async def test_read_only_has_no_click_handlers_and_no_drag_attributes(
    user: User,
) -> None:
    task = Task(
        "設計",
        planned_start=datetime(2026, 10, 5, 12),
        planned_end=datetime(2026, 10, 7, 12),
        deadline=datetime(2026, 10, 9),
        actuals=[
            Actual(datetime(2026, 10, 5, 12), datetime(2026, 10, 6, 12)),
            Actual(datetime(2026, 10, 7, 9), datetime(2026, 10, 7, 12)),
        ],
    )
    project = Project("demo", base_date=BASE, sections=[Section("開発", [task])])
    mount_with(project, ViewOptions(read_only=True))
    await user.open("/")
    for marker in (
        "task-0-0",
        "bar-0-0",
        "actual-0-0-0",
        "actual-gap-0-0-0",
        "deadline-0-0",
    ):
        assert click_listeners(user.find(marker=marker).elements.pop()) == [], marker
    cell = user.find(marker="task-0-0").elements.pop()
    assert "draggable" not in cell.props and "data-drag-handle" not in cell.props
    bar = user.find(marker="bar-0-0").elements.pop()
    assert "data-bar" not in bar.props
    assert "data-drop" not in user.find(marker="row-0-0").elements.pop().props
    assert "data-drop" not in user.find(marker="section-0").elements.pop().props


async def test_content_width_and_the_content_attribute(user: User) -> None:
    charts: list[GanttChart] = []

    @ui.page("/")
    def index() -> None:
        chart = GanttChart(
            sample_project(), {}, Recorder().actions, now=lambda: datetime(2026, 10, 1)
        )
        charts.append(chart)
        chart.build()

    await user.open("/")
    chart = charts[0]
    columns = build_columns(chart.project, Scale.DAY, {})
    assert chart.content_width() == DEFAULT_NAME_WIDTH_PX + COLUMN_WIDTH_PX[
        Scale.DAY
    ] * len(columns)
    content = user.find(marker="chart-content").elements.pop()
    assert "data-chart-content" in content.props
    assert content._style["width"] == from_name(
        COLUMN_WIDTH_PX[Scale.DAY] * len(columns)
    )
    chart.set_options(ViewOptions(scale=Scale.WEEK))
    weeks = build_columns(chart.project, Scale.WEEK, {})
    assert chart.content_width() == DEFAULT_NAME_WIDTH_PX + COLUMN_WIDTH_PX[
        Scale.WEEK
    ] * len(weeks)


def long_running_task(progress: int) -> Task:
    """10/5 から翌年 1/31 まで。期間を 10/1〜10/10 にすると、右端(11/11)で切られる。"""
    return Task(
        "長い",
        planned_start=datetime(2026, 10, 5),
        planned_end=datetime(2027, 1, 31),
        planned_end_manual=True,
        status=Status.RUNNING,
        actuals=[Actual(datetime(2026, 10, 5, 9), None)],
        progress=progress,
    )


async def test_a_state_mark_beyond_the_right_edge_of_the_period_is_not_drawn(
    user: User,
) -> None:
    mount_with(
        project_with(long_running_task(0)),
        ViewOptions(period=(date(2026, 10, 1), date(2026, 10, 10))),
        now=datetime(2026, 10, 20),
    )
    await user.open("/")
    await user.should_see(marker="bar-0-0")
    await user.should_not_see(marker="progress-state-0-0")


async def test_the_state_mark_is_still_drawn_without_a_period(user: User) -> None:
    mount_with(
        project_with(long_running_task(0)), ViewOptions(), now=datetime(2026, 10, 20)
    )
    await user.open("/")
    await user.should_see(marker="progress-state-0-0")


async def test_a_state_mark_does_not_follow_an_actual_bar_outside_the_period(
    user: User,
) -> None:
    task = Task(
        "設計",
        planned_start=datetime(2026, 10, 5),
        planned_end=datetime(2026, 10, 7),
        planned_end_manual=True,
        status=Status.RUNNING,
        actuals=[
            Actual(datetime(2026, 10, 5, 9), datetime(2026, 10, 5, 12)),
            Actual(
                datetime(2027, 6, 1, 9), datetime(2027, 6, 1, 12)
            ),  # 期間よりずっと後ろ
        ],
        progress=0,
    )
    mount_with(
        project_with(task),
        ViewOptions(period=(date(2026, 10, 1), date(2026, 10, 20))),
        now=datetime(2026, 10, 12),
    )
    await user.open("/")
    mark = user.find(marker="progress-state-0-0").elements.pop()
    assert offset(mark._style["left"]) < 42 * 40  # 描画の幅(42 日)の内側


def clipped_task(progress: int, start: datetime, end: datetime) -> Task:
    return Task(
        "設計",
        planned_start=start,
        planned_end=end,
        planned_end_manual=True,
        status=Status.RUNNING,
        actuals=[Actual(start.replace(hour=9), None)],
        progress=progress,
    )


async def test_the_progress_fill_of_a_bar_clipped_at_the_left_edge_reflects_the_hidden_part(
    user: User,
) -> None:
    # 10/1〜10/11 の 10 日で進捗 50% = 10/6 まで塗る。期間は 10/6 から = 見えている部分(5日)に、塗りはない
    mount_with(
        project_with(clipped_task(50, datetime(2026, 10, 1), datetime(2026, 10, 11))),
        ViewOptions(period=(date(2026, 10, 6), date(2026, 10, 20))),
    )
    await user.open("/")
    fill = user.find(marker="progress-fill-0-0").elements.pop()
    assert fill._style["width"] == "0%"


async def test_the_progress_fill_of_a_bar_clipped_at_the_left_edge_covers_the_visible_part_proportionally(
    user: User,
) -> None:
    # 80% = 10/9 まで塗る。見えている 10/6〜10/11 の 5 日のうち、3 日 = 60%
    mount_with(
        project_with(clipped_task(80, datetime(2026, 10, 1), datetime(2026, 10, 11))),
        ViewOptions(period=(date(2026, 10, 6), date(2026, 10, 20))),
    )
    await user.open("/")
    assert user.find(marker="progress-fill-0-0").elements.pop()._style["width"] == "60%"


async def test_the_progress_fill_of_a_bar_clipped_at_the_right_edge_covers_all_when_the_fill_passes_the_edge(
    user: User,
) -> None:
    mount_with(
        project_with(
            long_running_task(50)
        ),  # 10/5〜1/31 の 50% = 12/7 まで。右端は 11/11
        ViewOptions(period=(date(2026, 10, 1), date(2026, 10, 10))),
        now=datetime(2026, 10, 20),
    )
    await user.open("/")
    assert (
        user.find(marker="progress-fill-0-0").elements.pop()._style["width"] == "100%"
    )


async def test_the_progress_fill_without_a_period_is_the_plain_percentage(
    user: User,
) -> None:
    mount_with(
        project_with(clipped_task(40, datetime(2026, 10, 5), datetime(2026, 10, 15))),
        ViewOptions(),
        now=datetime(2026, 10, 8),
    )
    await user.open("/")
    assert user.find(marker="progress-fill-0-0").elements.pop()._style["width"] == "40%"


async def test_the_progress_fill_of_an_unclipped_bar_in_a_period_is_the_plain_percentage(
    user: User,
) -> None:
    mount_with(
        project_with(clipped_task(40, datetime(2026, 10, 5), datetime(2026, 10, 15))),
        ViewOptions(period=(date(2026, 10, 1), date(2026, 10, 31))),
        now=datetime(2026, 10, 8),
    )
    await user.open("/")
    assert user.find(marker="progress-fill-0-0").elements.pop()._style["width"] == "40%"


def offset(left: str) -> float:
    """`from_name` の式から、境界(名前の欄の右端)からの距離(px)を取り出す。"""
    match = re.fullmatch(r"calc\(var\(--name-w\) \+ (-?[\d.]+)px\)", left)
    assert match, left
    return float(match.group(1))


def test_from_name_builds_a_calc_expression() -> None:
    assert from_name(20) == "calc(var(--name-w) + 20.0px)"
    assert from_name(-6) == "calc(var(--name-w) + -6.0px)"
    assert offset(from_name(104.5)) == 104.5


def test_the_chart_defaults_to_the_default_name_width() -> None:
    chart = GanttChart(sample_project(), {}, Recorder().actions)
    assert chart.name_width == DEFAULT_NAME_WIDTH_PX == 200


async def test_the_content_carries_the_name_width_variable_and_its_range(
    user: User,
) -> None:
    mount(sample_project())
    await user.open("/")
    content = user.find(marker="chart-content").elements.pop()
    assert content._style["--name-w"] == "200px"
    props = content.props
    assert props["data-name-min"] == str(MIN_NAME_WIDTH_PX)
    assert props["data-name-max"] == str(MAX_NAME_WIDTH_PX)
    assert props["data-name-default"] == str(DEFAULT_NAME_WIDTH_PX)
    assert props["data-name-edge"] == "6"


async def wait_until(condition: Callable[[], bool], retries: int = 20) -> None:
    """条件を満たすまで待つ(描き直しは、背景タスクで起きる)。"""
    for _ in range(retries):
        if condition():
            return
        await asyncio.sleep(0.1)
    raise AssertionError("条件を満たさなかった")


def name_variable(user: User) -> str:
    """描かれている chart-content の --name-w。"""
    return user.find(marker="chart-content").elements.pop()._style["--name-w"]


async def test_the_variable_follows_the_chart_name_width(user: User) -> None:
    charts, _ = mount_chart(sample_project())
    await user.open("/")
    charts[0].name_width = 300
    charts[0].render.refresh()
    await wait_until(lambda: name_variable(user) == "300px")


def mount_with_width(
    project: Project, name_width: int, now: datetime = datetime(2026, 10, 1)
) -> None:
    @ui.page("/")
    def index() -> None:
        GanttChart(
            project, {}, Recorder().actions, now=lambda: now, name_width=name_width
        ).build()


async def test_positions_do_not_depend_on_the_name_width(user: User) -> None:
    # 位置は「境界からの距離」。幅が変わっても、棒・◆・印の式は同じで、変数だけが変わる
    project = sample_project()
    project.sections[0].tasks[0].deadline = datetime(2026, 10, 8, 12)
    mount_with_width(project, 300)
    await user.open("/")
    assert (
        user.find(marker="chart-content").elements.pop()._style["--name-w"] == "300px"
    )
    bar = user.find(marker="bar-0-0").elements.pop()
    assert bar._style["left"] == from_name(20.0)
    marker = user.find(marker="deadline-0-0").elements.pop()
    assert marker._style["left"] == from_name(3.5 * 40 - DEADLINE_MARKER_HALF_PX)


async def test_the_name_columns_and_the_chart_edges_use_the_variable(
    user: User,
) -> None:
    mount(sample_project())
    await user.open("/")
    assert (
        user.find(marker="task-0-0").elements.pop()._style["width"] == "var(--name-w)"
    )
    assert (
        user.find(marker="section-name-0").elements.pop()._style["width"]
        == "var(--name-w)"
    )
    for marker in ("label-row-spacer", "month-band-spacer", "year-band-spacer"):
        assert (
            user.find(marker=marker).elements.pop()._style["width"] == "var(--name-w)"
        ), marker
    for marker in ("gridlines", "stripes"):
        assert (
            user.find(marker=marker).elements.pop()._style["left"] == "var(--name-w)"
        ), marker


async def test_the_content_width_is_the_name_width_plus_the_columns(user: User) -> None:
    charts, _ = mount_chart(sample_project())
    await user.open("/")
    columns = build_columns(charts[0].project, Scale.DAY, {})
    content = user.find(marker="chart-content").elements.pop()
    assert content._style["width"] == from_name(
        COLUMN_WIDTH_PX[Scale.DAY] * len(columns)
    )
    charts[0].name_width = 300
    assert charts[0].content_width() == 300 + COLUMN_WIDTH_PX[Scale.DAY] * len(columns)


@pytest.mark.parametrize("name_width", [120, 480])
async def test_the_late_done_mark_position_does_not_depend_on_the_name_width(
    user: User, name_width: int
) -> None:
    # 印の位置は、境界からの距離。幅によらない
    mount_with_width(
        finished_project(datetime(2026, 10, 8, 12)),
        name_width,
        now=datetime(2026, 10, 20),
    )
    await user.open("/")
    mark = user.find(marker="progress-state-0-0").elements.pop()
    assert mark._style["left"] == from_name(144.0)  # 実績の棒の右端 140 + 4


@pytest.mark.parametrize("name_width", [120, 480])
async def test_the_period_edge_check_for_the_state_mark_does_not_depend_on_the_name_width(
    user: User, name_width: int
) -> None:
    # 期間の右端の外へ、印を出さない判定は、境界からの距離で比べるので、幅によらない
    @ui.page("/")
    def index() -> None:
        chart = GanttChart(
            project_with(long_running_task(0)),
            {},
            Recorder().actions,
            now=lambda: datetime(2026, 10, 20),
            name_width=name_width,
        )
        chart.options = ViewOptions(period=(date(2026, 10, 1), date(2026, 10, 10)))
        chart.build()

    await user.open("/")
    await user.should_see(marker="bar-0-0")
    await user.should_not_see(
        marker="progress-state-0-0"
    )  # 既存の、幅 200px での結果と同じ


async def test_handle_name_width_updates_the_width_and_reports_it(user: User) -> None:
    charts, recorder = mount_chart(sample_project())
    await user.open("/")
    charts[0].handle_name_width({"width": 300})
    assert charts[0].name_width == 300
    assert recorder.events == [("set_name_width", (300,))]


async def test_handle_name_width_clamps_out_of_range_values(user: User) -> None:
    charts, recorder = mount_chart(sample_project())
    await user.open("/")
    charts[0].handle_name_width({"width": 9999})
    charts[0].handle_name_width({"width": 1})
    assert [event[1] for event in recorder.events] == [(480,), (120,)]
    assert charts[0].name_width == 120


@pytest.mark.parametrize(
    "args",
    [
        None,
        300,
        "300",
        [300],
        {},
        {"width": None},
        {"width": "300"},
        {"width": True},
        {"width": float("nan")},
    ],
)
async def test_handle_name_width_ignores_bad_events(user: User, args: object) -> None:
    charts, recorder = mount_chart(sample_project())
    await user.open("/")
    charts[0].handle_name_width(args)
    assert recorder.events == []
    assert charts[0].name_width == DEFAULT_NAME_WIDTH_PX


async def test_handle_name_width_does_not_redraw(user: User) -> None:
    charts, _ = mount_chart(sample_project())
    await user.open("/")
    before = user.find(marker="chart-content").elements.pop()
    charts[0].handle_name_width({"width": 300})
    await asyncio.sleep(0.05)
    assert (
        user.find(marker="chart-content").elements.pop() is before
    )  # 描き直されていない


async def test_the_saved_width_survives_a_redraw(user: User) -> None:
    # 幅を変えたあと、スケールの切り替え・絞り込み・折りたたみで描き直しても、幅が戻らない
    charts, _ = mount_chart(sample_project())
    await user.open("/")
    charts[0].handle_name_width({"width": 300})
    charts[0].set_scale(Scale.WEEK)
    await wait_until(lambda: name_variable(user) == "300px")
    charts[0].set_filter(TaskFilter(query="設計"))
    await wait_until(lambda: name_variable(user) == "300px")
    charts[0].toggle_section((0,))
    await wait_until(lambda: name_variable(user) == "300px")


RESIZABLE = "gantt-name-resizable"


async def test_the_name_columns_are_resizable_at_the_right_edge(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    for marker in (
        "task-0-0",
        "section-name-0",
        "year-band-spacer",
        "month-band-spacer",
        "label-row-spacer",
        "add-task-top",  # ボタンの親(名前の欄)を、下で確かめる
    ):
        element = user.find(marker=marker).elements.pop()
        if marker == "add-task-top":
            element = element.parent_slot.parent
        assert RESIZABLE in element.classes, marker


async def test_the_read_only_chart_has_no_resize_handle(user: User) -> None:
    mount_with(sample_project(), ViewOptions(read_only=True))
    await user.open("/")
    for marker in ("task-0-0", "section-name-0", "label-row-spacer"):
        assert RESIZABLE not in user.find(marker=marker).elements.pop().classes, marker


async def test_set_visible_hides_and_shows_the_toolbar_and_the_chart_box(
    user: User,
) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    chart = charts[0]
    assert chart.toolbar is not None and chart.scroll_box is not None
    sent = record_javascript(chart)
    chart.set_visible(False)
    assert not chart.toolbar.visible and not chart.scroll_box.visible
    assert (
        sent == []
    )  # 位置は、スクロールのたびに覚えているので、隠すときは何も送らない
    chart.set_visible(True)
    assert chart.toolbar.visible and chart.scroll_box.visible
    assert sent == [SHOW_CHART_JS]  # 出したあとに、位置を戻す


async def test_the_scroll_box_remembers_its_position_on_every_scroll(
    user: User,
) -> None:
    # 要素の更新(隠す)は、run_javascript より先にブラウザへ届くので、隠す直前には読めない
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    assert charts[0].scroll_box is not None
    listeners = charts[0].scroll_box._event_listeners.values()
    assert any(
        ev.type == "scroll" and ev.js_handler == TRACK_SCROLL_JS for ev in listeners
    )


async def test_set_visible_does_not_redraw_the_chart(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    before = user.find(marker="chart-scroll").elements.pop()
    charts[0].set_visible(False)
    charts[0].set_visible(True)
    after = user.find(marker="chart-scroll").elements.pop()
    assert after is before and not before.is_deleted


async def test_set_visible_keeps_the_toolbar_hidden_when_read_only(user: User) -> None:
    charts, _ = mount_chart(filter_project())
    await user.open("/")
    chart = charts[0]
    chart.set_options(ViewOptions(read_only=True))
    chart.set_visible(False)
    chart.set_visible(True)
    assert chart.toolbar is not None and not chart.toolbar.visible


def test_the_scroll_position_is_remembered_while_visible_and_restored() -> None:
    assert "scrollTop" in TRACK_SCROLL_JS and "scrollLeft" in TRACK_SCROLL_JS
    assert (
        "offsetHeight > 0" in TRACK_SCROLL_JS
    )  # 隠れていて 0 を返すときは、上書きしない
    assert "[data-chart-scroll]" in SHOW_CHART_JS
    assert "scrollTo" in SHOW_CHART_JS and "requestAnimationFrame" in SHOW_CHART_JS


async def test_a_pushed_task_is_drawn_from_its_effective_start(user: User) -> None:
    a = Task(
        "先行", id="aaaaaaaa", planned_start=datetime(2026, 10, 5, 9), effort_hours=13
    )
    b = Task(
        "後続",
        id="bbbbbbbb",
        planned_start=datetime(2026, 10, 5, 9),
        effort_hours=6.5,
        predecessors=["aaaaaaaa"],
    )
    project = Project("demo", base_date=BASE, sections=[Section("開発", [a, b])])
    mount(project)
    await user.open("/")
    bar = user.find(marker="bar-0-1").elements.pop()
    day = COLUMN_WIDTH_PX[Scale.DAY]
    assert bar._style["left"] == from_name((1 + 15.5 / 24) * day)  # 火曜 15:30


def linked_project() -> Project:
    a = Task(
        "先行", id="aaaaaaaa", planned_start=datetime(2026, 10, 5, 9), effort_hours=6.5
    )
    b = Task(
        "後続",
        id="bbbbbbbb",
        planned_start=datetime(2026, 10, 7, 9),
        effort_hours=6.5,
        predecessors=["aaaaaaaa"],
    )
    return Project("demo", base_date=BASE, sections=[Section("開発", [a, b])])


def link_paths(user: User) -> list[str]:
    elements = user.find(marker="links").elements
    if not elements:
        return []
    return re.findall(r'data-link="([^"]+)"', elements.pop().content)


async def links_become(user: User, expected: list[str]) -> None:
    """描き直しは背景タスクで起きるので、矢印が期待どおりになるまで待つ。"""
    for _ in range(10):
        if link_paths(user) == expected:
            return
        await asyncio.sleep(0.1)
    raise AssertionError(f"矢印が期待と違う: {link_paths(user)} != {expected}")


async def test_an_arrow_is_drawn_for_each_link(user: User) -> None:
    mount(linked_project())
    await user.open("/")
    assert link_paths(user) == ["aaaaaaaa-bbbbbbbb"]


async def test_the_arrows_are_one_html_element(user: User) -> None:
    mount(linked_project())
    await user.open("/")
    assert len(user.find(marker="links").elements) == 1


async def test_no_links_means_no_arrow_paths(user: User) -> None:
    mount(sample_project())
    await user.open("/")
    assert link_paths(user) == []


async def test_the_arrow_connects_the_bars(user: User) -> None:
    mount(linked_project())
    await user.open("/")
    content = user.find(marker="links").elements.pop().content
    day = COLUMN_WIDTH_PX[Scale.DAY]
    pred_right = 15.5 / 24 * day  # 月 15:30(基準日の月曜が 0 列目)
    succ_left = (2 + 9 / 24) * day  # 水 9:00
    first = (
        ADD_ROW_HEIGHT_PX + ROW_HEIGHT_PX + ROW_HEIGHT_PX / 2
    )  # 行の上端から: 追加行・見出しの次
    second = first + ROW_HEIGHT_PX
    found = re.search(r'<path data-link="aaaaaaaa-bbbbbbbb" d="([^"]+)"', content)
    assert found is not None
    assert found.group(1) == (
        f"M{pred_right:g},{first:g} L{pred_right + 6:g},{first:g}"
        f" L{pred_right + 6:g},{second:g} L{succ_left:g},{second:g}"
    )


async def test_an_arrow_disappears_when_a_filter_hides_a_row(user: User) -> None:
    charts, _ = mount_chart(linked_project())
    await user.open("/")
    charts[0].set_filter(TaskFilter(query="先行"))
    await links_become(user, [])


async def test_collapsing_the_section_updates_only_the_arrows(user: User) -> None:
    charts, _ = mount_chart(linked_project())
    await user.open("/")
    before = user.find(marker="links").elements.pop()
    charts[0].toggle_section((0,))
    assert link_paths(user) == []
    assert (
        user.find(marker="links").elements.pop() is before
    )  # 同じ要素の内容だけ変わる
    charts[0].toggle_section((0,))
    assert link_paths(user) == ["aaaaaaaa-bbbbbbbb"]


async def test_an_arrow_is_hidden_when_a_bar_is_outside_the_period(user: User) -> None:
    project = linked_project()
    project.sections[0].tasks[1].planned_start = datetime(
        2026, 12, 1, 9
    )  # 最小列数(42 日)の外
    charts, _ = mount_chart(project)
    await user.open("/")
    charts[0].set_options(
        ViewOptions(period=(date(2026, 10, 5), date(2026, 10, 5)), read_only=True)
    )
    await links_become(user, [])  # 後続の棒が期間外


async def test_the_arrows_are_drawn_in_every_scale_and_in_the_preview(
    user: User,
) -> None:
    charts, _ = mount_chart(linked_project())
    await user.open("/")
    for scale in (Scale.WEEK, Scale.MONTH, Scale.DAY):
        charts[0].set_scale(scale)
        await asyncio.sleep(0.2)
        await links_become(user, ["aaaaaaaa-bbbbbbbb"])
    charts[0].set_options(ViewOptions(read_only=True))
    await asyncio.sleep(0.2)
    await links_become(user, ["aaaaaaaa-bbbbbbbb"])


async def test_the_arrows_are_anchored_where_the_rows_start(user: User) -> None:
    """ヘッダーの高さは環境で変わるので、矢印は、最初の行の直前の高さ 0 の要素を基準にする。"""
    mount(linked_project())
    await user.open("/")
    links = user.find(marker="links").elements.pop()
    anchor = links.parent_slot.parent
    assert anchor._style["position"] == "relative"
    assert anchor._style["height"] == "0"
    assert links._style["top"] == "0"


async def test_the_arrow_svg_uses_theme_variables_and_ignores_the_pointer(
    user: User,
) -> None:
    mount(linked_project())
    await user.open("/")
    element = user.find(marker="links").elements.pop()
    assert element._style["pointer-events"] == "none"
    assert "var(--link-color)" in element.content
    assert "body.body--dark .gantt-links" in LINK_CSS


async def test_the_slots_match_the_rendered_rows(user: User) -> None:
    charts, _ = mount_chart(linked_project())
    await user.open("/")
    chart = charts[0]
    chart.toggle_section((0,))
    for slot in chart.slots():
        marker = (
            f"row-{section_key(slot.path)}-{slot.ti}"
            if slot.kind == "task"
            else {"top-add": "top-end", "section": f"section-{section_key(slot.path)}"}[
                slot.kind
            ]
        )
        if slot.shown:
            await user.should_see(marker=marker)
        else:
            await user.should_not_see(marker=marker)


def checkpoint_project(**fields: object) -> Project:
    cp = Task(
        "中間レビュー",
        id="cccccccc",
        kind=TaskKind.CHECKPOINT,
        deadline=datetime(2026, 10, 7, 12, 0),
        **fields,  # type: ignore[arg-type]
    )
    normal = Task(
        "通常", id="nnnnnnnn", planned_start=datetime(2026, 10, 5, 9), effort_hours=6.5
    )
    return Project("demo", base_date=BASE, sections=[Section("開発", [cp, normal])])


async def test_a_checkpoint_is_a_diamond_without_a_bar(user: User) -> None:
    mount(checkpoint_project())
    await user.open("/")
    marker = user.find(marker="checkpoint-0-0").elements.pop()
    day = COLUMN_WIDTH_PX[Scale.DAY]
    assert marker._style["left"] == from_name(
        2.5 * day - CHECKPOINT_MARKER_PX / 2
    )  # 10/7 12:00
    assert marker._style["color"] == STATUS_COLOR_VAR
    assert marker._style["font-size"] == f"{CHECKPOINT_MARKER_PX}px"
    assert "status-not-started" in marker.classes
    assert "◆" in marker.text
    await user.should_not_see(marker="bar-0-0")
    await user.should_not_see(marker="deadline-0-0")  # 締切の小さな ◆ は出さない
    user.find(marker="bar-0-1")  # 通常タスクは、これまでどおり


async def test_a_finished_checkpoint_is_grey_and_struck_through_without_chips(
    user: User,
) -> None:
    mount(checkpoint_project(status=Status.DONE))
    await user.open("/")
    assert "status-done" in user.find(marker="checkpoint-0-0").elements.pop().classes
    assert (
        user.find(marker="task-name-0-0").elements.pop()._style["text-decoration"]
        == "line-through"
    )
    await user.should_not_see(
        marker="task-progress-0-0"
    )  # 進捗度はないので、100% のチップも出さない


async def test_a_checkpoint_row_is_red_after_its_deadline(user: User) -> None:
    mount(checkpoint_project(), now=datetime(2026, 10, 8))
    await user.open("/")
    assert (
        user.find(marker="row-0-0").elements.pop()._style["background"] == OVERDUE_COLOR
    )


async def test_a_checkpoint_row_is_red_when_its_predecessors_will_miss_it(
    user: User,
) -> None:
    project = checkpoint_project(predecessors=["nnnnnnnn"])
    project.sections[0].tasks[
        1
    ].effort_hours = 26  # 木曜 15:30 まで。締切(水曜 12:00)に間に合わない
    mount(project)  # 現在時刻は 10/1(締切の前)
    await user.open("/")
    assert (
        user.find(marker="row-0-0").elements.pop()._style["background"] == OVERDUE_COLOR
    )


async def test_a_checkpoint_row_is_not_red_before_its_deadline(user: User) -> None:
    mount(checkpoint_project())
    await user.open("/")
    assert "background" not in user.find(marker="row-0-0").elements.pop()._style


async def test_an_arrow_ends_at_the_diamonds_left_edge(user: User) -> None:
    project = checkpoint_project(predecessors=["nnnnnnnn"])
    mount(project)
    await user.open("/")
    day = COLUMN_WIDTH_PX[Scale.DAY]
    pred_right = 15.5 / 24 * day  # 通常タスク: 月 15:30 まで
    cp_left = 2.5 * day - CHECKPOINT_MARKER_PX / 2  # ◆ の左端
    first_row = ADD_ROW_HEIGHT_PX + ROW_HEIGHT_PX  # 追加行と見出しの下が、行の上端
    cp_y = first_row + ROW_HEIGHT_PX / 2  # 1 行目: チェックポイント
    normal_y = first_row + ROW_HEIGHT_PX + ROW_HEIGHT_PX / 2  # 2 行目: 通常タスク
    content = user.find(marker="links").elements.pop().content
    found = re.search(r'<path data-link="nnnnnnnn-cccccccc" d="([^"]+)"', content)
    assert found is not None
    assert found.group(1) == (
        f"M{pred_right:g},{normal_y:g} L{pred_right + 6:g},{normal_y:g}"
        f" L{pred_right + 6:g},{cp_y:g} L{cp_left:g},{cp_y:g}"
    )


async def test_a_checkpoint_is_hidden_by_the_assignee_filter(user: User) -> None:
    project = checkpoint_project()
    project.members.append(Member("佐藤"))
    charts, _ = mount_chart(project)
    await user.open("/")
    charts[0].set_filter(TaskFilter(assignee="佐藤"))
    await user.should_not_see(marker="checkpoint-0-0")


async def test_a_checkpoint_outside_the_period_has_no_diamond(user: User) -> None:
    project = checkpoint_project()
    project.sections[0].tasks[0].deadline = datetime(
        2026, 12, 1, 12, 0
    )  # 最小列数(42 日)の外
    charts, _ = mount_chart(project)
    await user.open("/")
    charts[0].set_options(
        ViewOptions(period=(date(2026, 10, 5), date(2026, 10, 5)), read_only=True)
    )
    await user.should_not_see(marker="checkpoint-0-0")


def nested_chart_project() -> Project:
    def task(name: str) -> Task:
        return Task(name, planned_start=datetime(2026, 10, 5, 9), effort_hours=6.5)

    grandchild = Section("孫", [task("孫タスク")])
    child = Section("子", [task("子タスク")], [grandchild])
    parent = Section(
        "親", [task("親タスク")], [child, Section("子2", [task("子2タスク")])]
    )
    return Project(
        "demo",
        base_date=BASE,
        tasks=[task("根タスク")],
        sections=[parent, Section("別", [task("別タスク")])],
    )


NESTED_MARKERS = [
    "task-top-0",
    "section-0",
    "task-0-0",
    "section-0.0",
    "task-0.0-0",
    "section-0.0.0",
    "task-0.0.0-0",
    "section-0.1",
    "task-0.1-0",
    "section-1",
    "task-1-0",
]


async def test_nested_sections_render_depth_first_with_their_keys(user: User) -> None:
    mount(nested_chart_project())
    await user.open("/")
    for marker in NESTED_MARKERS:
        await user.should_see(marker=marker)


async def test_a_section_header_counts_every_task_below_it(user: User) -> None:
    mount(nested_chart_project())
    await user.open("/")
    counts = {
        key: chip(user, f"section-count-{key}").text
        for key in ("0", "0.0", "0.0.0", "0.1", "1")
    }
    assert counts == {
        "0": "(4)",
        "0.0": "(2)",
        "0.0.0": "(1)",
        "0.1": "(1)",
        "1": "(1)",
    }


async def test_each_level_is_indented_by_12px(user: User) -> None:
    mount(nested_chart_project())
    await user.open("/")
    assert chip(user, "task-top-0")._style["padding-left"] == "16px"  # root は今のまま
    assert chip(user, "task-0-0")._style["padding-left"] == "16px"  # 1 階層目も今のまま
    assert chip(user, "task-0.0-0")._style["padding-left"] == "28px"
    assert chip(user, "task-0.0.0-0")._style["padding-left"] == "40px"
    assert chip(user, "section-name-0")._style["padding-left"] == "0px"
    assert chip(user, "section-name-0.0")._style["padding-left"] == "12px"
    assert chip(user, "section-name-0.0.0")._style["padding-left"] == "24px"


async def test_collapsing_a_parent_hides_every_descendant(user: User) -> None:
    charts, _ = mount_chart(nested_chart_project())
    await user.open("/")
    charts[0].toggle_section((0,))
    await user.should_see(marker="section-0")
    for marker in (
        "task-0-0",
        "section-0.0",
        "task-0.0-0",
        "section-0.0.0",
        "task-0.0.0-0",
        "section-0.1",
        "task-0.1-0",
    ):
        await user.should_not_see(marker=marker)
    await user.should_see(marker="section-1")
    await user.should_see(marker="task-1-0")


async def test_reopening_a_parent_keeps_the_childs_own_collapsed_state(
    user: User,
) -> None:
    charts, _ = mount_chart(nested_chart_project())
    await user.open("/")
    charts[0].toggle_section((0, 0))  # 子を閉じる
    charts[0].toggle_section((0,))  # 親を閉じる
    charts[0].toggle_section((0,))  # 親を開く
    await user.should_see(marker="section-0.0")  # 子の見出しは見える
    await user.should_not_see(marker="task-0.0-0")  # 子は閉じたまま
    await user.should_not_see(marker="section-0.0.0")
    await user.should_see(marker="task-0.1-0")  # 兄弟は開いている


async def test_expand_section_opens_every_ancestor(user: User) -> None:
    charts, _ = mount_chart(nested_chart_project())
    await user.open("/")
    chart = charts[0]
    chart.collapsed.update({(0,), (0, 0), (0, 0, 0), (1,)})
    chart.expand_section((0, 0, 0))
    assert chart.collapsed == {
        (1,)
    }  # 親すべてと自分を開き、無関係なセクションは閉じたまま


async def test_a_filter_shows_the_parents_of_a_match_and_ignores_collapse(
    user: User,
) -> None:
    charts, _ = mount_chart(nested_chart_project())
    await user.open("/")
    charts[0].collapsed.update({(0,), (0, 0)})
    charts[0].set_filter(TaskFilter(query="孫"))
    for marker in ("section-0", "section-0.0", "section-0.0.0", "task-0.0.0-0"):
        await user.should_see(marker=marker)
    for marker in ("task-top-0", "task-0-0", "task-0.0-0", "section-0.1", "section-1"):
        await user.should_not_see(marker=marker)


async def test_the_menu_of_a_nested_task_reports_its_path(user: User) -> None:
    charts, recorder = mount_chart(nested_chart_project())
    await user.open("/")
    charts[0].open_menu((0, 0), 0)
    user.find(marker="context-edit").click()
    assert recorder.events == [("edit_task", ((0, 0), 0))]


async def test_the_add_task_button_of_a_nested_section_reports_its_path(
    user: User,
) -> None:
    recorder = mount(nested_chart_project())
    await user.open("/")
    user.find(marker="add-task-0.0.0").click()
    assert recorder.events == [("add_task", ((0, 0, 0),))]


async def test_read_only_shows_every_nested_row_ignoring_collapse(user: User) -> None:
    charts, _ = mount_chart(nested_chart_project())
    await user.open("/")
    charts[0].collapsed.add((0,))
    charts[0].set_options(ViewOptions(read_only=True))
    for marker in ("section-0.0.0", "task-0.0.0-0"):
        await user.should_see(marker=marker)


async def test_subsection_buttons_appear_on_levels_one_and_two_only(user: User) -> None:
    mount(nested_chart_project())
    await user.open("/")
    await user.should_see(marker="add-subsection-0")
    await user.should_see(marker="add-subsection-0.0")
    await user.should_see(marker="add-subsection-1")
    await user.should_not_see(marker="add-subsection-0.0.0")  # 3 階層目には出さない


async def test_the_subsection_button_reports_its_path(user: User) -> None:
    recorder = mount(nested_chart_project())
    await user.open("/")
    user.find(marker="add-subsection-0.0").click()
    assert recorder.events == [("add_subsection", ((0, 0),))]


async def test_read_only_has_no_subsection_buttons(user: User) -> None:
    charts, _ = mount_chart(nested_chart_project())
    await user.open("/")
    charts[0].set_options(ViewOptions(read_only=True))
    await user.should_see(marker="section-0")
    await user.should_not_see(marker="add-subsection-0")


def event_project(*events: Event) -> Project:
    return Project("demo", base_date=BASE, events=list(events))


def make_event(start: str, end: str, text: str, color: str, id: str) -> Event:
    return Event(date.fromisoformat(start), date.fromisoformat(end), text, color, id=id)


EVENT_PERIOD = (date(2026, 10, 6), date(2026, 10, 12))  # 7 日。日次の列幅は 40px


async def test_event_bar_is_placed_under_the_dates_with_its_text(user: User) -> None:
    release = make_event("2026-10-08", "2026-10-09", "リリース", "red", "e1")
    mount_with(event_project(release), ViewOptions(period=EVENT_PERIOD))
    await user.open("/")
    bar = user.find(marker="event-bar-e1").elements.pop()
    assert (
        bar._style["left"] == "80px" and bar._style["width"] == "80px"
    )  # 10/8 は 3 列目から 2 日
    await user.should_see("リリース")
    assert bar._props.get("title") == "リリース"


async def test_overlapping_events_stack_in_separate_rows(user: User) -> None:
    a = make_event("2026-10-06", "2026-10-09", "A", "red", "e1")
    b = make_event("2026-10-08", "2026-10-10", "B", "blue", "e2")
    c = make_event("2026-10-11", "2026-10-12", "C", "green", "e3")
    mount_with(event_project(a, b, c), ViewOptions(period=EVENT_PERIOD))
    await user.open("/")
    await user.should_see(marker="event-row-0")
    await user.should_see(marker="event-row-1")
    await user.should_not_see(marker="event-row-2")
    row0 = {e.id for e in user.find(marker="event-row-0").elements.pop().descendants()}
    assert user.find(marker="event-bar-e1").elements.pop().id in row0
    assert (
        user.find(marker="event-bar-e3").elements.pop().id in row0
    )  # 重ならないイベントは同じ段
    assert user.find(marker="event-bar-e2").elements.pop().id not in row0


async def test_event_cells_are_tinted_and_later_event_wins(user: User) -> None:
    a = make_event("2026-10-06", "2026-10-08", "A", "red", "e1")
    b = make_event("2026-10-08", "2026-10-09", "B", "blue", "e2")
    mount_with(event_project(a, b), ViewOptions(period=EVENT_PERIOD))
    await user.open("/")
    html = user.find(marker="event-tints").elements.pop().content
    assert (
        html.count("--ev:#ff0000") == 2 and html.count("--ev:#0000ff") == 2
    )  # 10/6・10/7 が赤、10/8・10/9 が青
    assert html.index("--ev:#ff0000") < html.index("--ev:#0000ff")
    assert (
        html.count('class="event-tint"') == 4
    )  # 色のある列だけ。日次の列は最低 42 列あるので、色のない列の数は見ない


async def test_no_events_means_no_event_rows_or_tints(user: User) -> None:
    mount_with(event_project(), ViewOptions(period=EVENT_PERIOD))
    await user.open("/")
    await user.should_not_see(marker="event-row-0")
    await user.should_not_see(marker="event-tints")


async def test_event_outside_the_period_is_not_drawn(user: User) -> None:
    far = make_event("2026-12-01", "2026-12-05", "遠い", "red", "e1")
    before = make_event("2026-09-01", "2026-10-05", "前", "red", "e2")
    mount_with(event_project(far, before), ViewOptions(period=EVENT_PERIOD))
    await user.open("/")
    await user.should_not_see(marker="event-bar-e1")
    await user.should_not_see(marker="event-bar-e2")
    await user.should_not_see(marker="event-tints")


async def test_event_is_clipped_to_the_period_edge(user: User) -> None:
    long = make_event("2026-10-01", "2026-10-07", "長い", "red", "e1")
    mount_with(event_project(long), ViewOptions(period=EVENT_PERIOD))
    await user.open("/")
    bar = user.find(marker="event-bar-e1").elements.pop()
    assert (
        bar._style["left"] == "0px" and bar._style["width"] == "80px"
    )  # 10/6・10/7 の 2 列


async def test_event_is_drawn_on_week_and_month_scales(user: User) -> None:
    one_day = make_event("2026-10-14", "2026-10-14", "水曜", "orange", "e1")
    mount_with(
        event_project(one_day),
        ViewOptions(period=(date(2026, 10, 5), date(2026, 11, 29)), scale=Scale.WEEK),
    )
    await user.open("/")
    bar = user.find(marker="event-bar-e1").elements.pop()
    week_width = COLUMN_WIDTH_PX[Scale.WEEK]
    assert (
        bar._style["left"] == f"{week_width}px"
        and bar._style["width"] == f"{week_width}px"
    )


async def test_show_events_false_hides_them(user: User) -> None:
    release = make_event("2026-10-08", "2026-10-09", "リリース", "red", "e1")
    mount_with(
        event_project(release), ViewOptions(period=EVENT_PERIOD, show_events=False)
    )
    await user.open("/")
    await user.should_not_see(marker="event-bar-e1")
    await user.should_not_see(marker="event-tints")


def test_view_options_show_events_defaults_to_true() -> None:
    assert ViewOptions().show_events is True


async def test_user_text_is_not_injected_as_html(user: User) -> None:
    evil = make_event("2026-10-08", "2026-10-09", "<b>x</b>", "red", "e1")
    mount_with(event_project(evil), ViewOptions(period=EVENT_PERIOD))
    await user.open("/")
    assert "<b>" not in user.find(marker="event-tints").elements.pop().content
    await user.should_see("<b>x</b>")  # 文字としてそのまま出る


async def test_week_scale_stacks_events_that_fall_in_the_same_week(user: User) -> None:
    a = make_event("2026-10-05", "2026-10-05", "月曜", "red", "e1")
    b = make_event("2026-10-07", "2026-10-07", "水曜", "blue", "e2")
    mount_with(
        event_project(a, b),
        ViewOptions(period=(date(2026, 10, 5), date(2026, 11, 29)), scale=Scale.WEEK),
    )
    await user.open("/")
    await user.should_see(marker="event-row-1")  # 同じ列に入るので、2 段になる
    row0 = {e.id for e in user.find(marker="event-row-0").elements.pop().descendants()}
    assert user.find(marker="event-bar-e1").elements.pop().id in row0
    assert user.find(marker="event-bar-e2").elements.pop().id not in row0


def test_sticky_css_reads_the_app_variables_and_keeps_the_current_defaults() -> None:
    assert ".gantt-sticky { background-color: var(--app-bg, #fff); }" in STICKY_CSS
    assert (
        "body.body--dark .gantt-sticky { background-color: var(--app-bg, var(--q-dark-page, #121212)); }"
        in STICKY_CSS
    )
    assert "var(--q-dark-page, #121212)" not in STICKY_CSS.replace(
        "var(--app-bg, var(--q-dark-page, #121212))", ""
    )


# --- リンクのアイコン ---


def mount_links(
    project: Project, opened: list[str], options: ViewOptions | None = None
) -> None:
    @ui.page("/")
    def index() -> None:
        chart = GanttChart(project, {}, Recorder().actions, open_url=opened.append)
        if options is not None:
            chart.options = options
        chart.build()


def linked(*urls: TaskUrl) -> Project:
    return Project(
        "demo",
        base_date=BASE,
        sections=[Section("開発", [Task("設計", urls=list(urls))])],
        url_templates=[UrlTemplate("チケット", "https://example.com/{ID}")],
    )


async def test_no_link_icon_without_links(user: User) -> None:
    mount_links(linked(), [])
    await user.open("/")
    await user.should_not_see(marker="task-link-0-0")


async def test_a_single_link_opens_on_click(user: User) -> None:
    opened: list[str] = []
    mount_links(linked(TaskUrl("仕様", "チケット", {"ID": "231"})), opened)
    await user.open("/")
    icon = chip(user, "task-link-0-0")
    assert icon.parent_slot.parent is chip(user, "task-0-0")  # 名前の欄の枠の中
    assert tooltips_targeting(icon) == ["仕様"]
    user.find(marker="task-link-0-0").click()
    assert opened == ["https://example.com/231"]


async def test_the_tooltip_falls_back_to_the_url(user: User) -> None:
    mount_links(linked(TaskUrl("", None, {"URL": "https://example.com/a"})), [])
    await user.open("/")
    assert tooltips_targeting(chip(user, "task-link-0-0")) == ["https://example.com/a"]


async def test_several_links_make_one_icon_with_a_menu(user: User) -> None:
    opened: list[str] = []
    mount_links(
        linked(
            TaskUrl("仕様", None, {"URL": "https://example.com/a"}),
            TaskUrl("", "チケット", {"ID": "7"}),
        ),
        opened,
    )
    await user.open("/")
    assert len(user.find(marker="task-link-0-0").elements) == 1
    await user.should_see(marker="task-link-item-0-0-0")
    user.find(marker="task-link-item-0-0-1").click()
    assert opened == ["https://example.com/7"]


async def test_a_failed_open_notifies(user: User) -> None:
    def fail(url: str) -> None:
        raise OSError("ブラウザを開けませんでした")

    @ui.page("/")
    def index() -> None:
        GanttChart(
            linked(TaskUrl("", None, {"URL": "https://example.com/a"})),
            {},
            Recorder().actions,
            open_url=fail,
        ).build()

    await user.open("/")
    user.find(marker="task-link-0-0").click()
    await user.should_see("ブラウザを開けませんでした")


async def test_no_link_icon_when_read_only_or_chips_are_off(user: User) -> None:
    link = TaskUrl("", None, {"URL": "https://example.com/a"})
    mount_links(linked(link), [], ViewOptions(read_only=True))
    await user.open("/")
    await user.should_not_see(marker="task-link-0-0")


async def test_no_link_icon_when_chips_are_off(user: User) -> None:
    link = TaskUrl("", None, {"URL": "https://example.com/a"})
    mount_links(linked(link), [], ViewOptions(show_chips=False))
    await user.open("/")
    await user.should_not_see(marker="task-link-0-0")


async def test_the_link_menu_uses_the_compact_menu_class(user: User) -> None:
    link = TaskUrl("", None, {"URL": "https://example.com/a"})
    mount_links(linked(link, link), [])
    await user.open("/")
    item = chip(user, "task-link-item-0-0-0")
    menu = item.parent_slot.parent
    assert isinstance(menu, ui.menu)
    assert "app-context-menu" in menu.classes


def test_header_cell_html_has_no_title_or_override_mark() -> None:
    column = Column(date(2026, 10, 17), date(2026, 10, 18), "10/17")
    plain = header_cell_html(column, 40, weekday=True)
    assert "title=" not in plain and "inset 0 -3px" not in plain


def member_project() -> Project:
    task = Task(
        "設計",
        planned_start=datetime(2026, 10, 5, 12),
        planned_end=datetime(2026, 10, 7, 12),
        assignees=[Assignee("甲", 1.0)],
    )
    members = [
        Member(
            "甲",
            work_days=[
                WorkDay(date(2026, 10, 10), time(13), time(16)),
                WorkDay(date(2026, 10, 7)),
            ],
        )
    ]
    return Project(
        "demo",
        base_date=BASE,
        members=members,
        sections=[Section("開発", [task, Task("未設定")])],
    )


async def test_assignees_overrides_get_a_mark_on_the_task_row(user: User) -> None:
    mount(member_project())
    await user.open("/")
    content = user.find(marker="workmark-0-0").elements.pop().content
    assert 'title="甲: 稼働 13:00〜16:00"' in content and 'title="甲: 休み"' in content
    assert content.count("title=") == 2
    await user.should_not_see(marker="workmark-0-1")  # 担当者のいないタスクには出ない


async def test_the_work_day_mark_title_includes_the_memo(user: User) -> None:
    project = member_project()
    project.members[0].work_days = [WorkDay(date(2026, 10, 7), note="夏季休暇")]
    mount(project)
    await user.open("/")
    content = user.find(marker="workmark-0-0").elements.pop().content
    assert 'title="甲: 休み(夏季休暇)"' in content


async def test_day_header_and_background_ignore_member_overrides(user: User) -> None:
    mount(member_project())
    await user.open("/")
    assert "title=" not in user.find(marker="label-row-cells").elements.pop().content
    html = user.find(marker="stripes").elements.pop().content
    assert (
        html.count(KIND_COLORS[DayKind.SATURDAY]) == 6
        and html.count(KIND_COLORS[DayKind.SUNDAY]) == 6
    )


async def test_no_work_day_mark_in_the_week_scale(user: User) -> None:
    mount(member_project())
    await user.open("/")
    user.find(marker="scale-toggle").elements.pop().set_value(Scale.WEEK)
    for _ in range(10):  # 描き直しを待つ
        content = user.find(marker="label-row-cells").elements.pop().content
        if f"width:{COLUMN_WIDTH_PX[Scale.WEEK]}px" in content:
            break
        await asyncio.sleep(0.1)
    await user.should_not_see(marker="workmark-0-0")


def mount_selectable(
    excluded_names: tuple[str, ...] = (), picks: list | None = None
) -> tuple[list[GanttChart], list[Task]]:
    tasks = [
        Task(
            "甲",
            planned_start=datetime(2026, 10, 5, 12),
            planned_end=datetime(2026, 10, 7, 12),
        ),
        Task(
            "乙",
            planned_start=datetime(2026, 10, 5, 12),
            planned_end=datetime(2026, 10, 7, 12),
        ),
    ]
    project = Project(
        "demo",
        base_date=BASE,
        sections=[Section("開発", tasks), Section("試験", [Task("丙")])],
    )
    charts: list[GanttChart] = []

    @ui.page("/")
    def index() -> None:
        chart = GanttChart(
            project, {}, Recorder().actions, now=lambda: datetime(2026, 10, 1)
        )
        chart.options = ViewOptions(
            read_only=True,
            selectable=True,
            excluded=frozenset(
                t.id for t in project.all_tasks() if t.name in excluded_names
            ),
            on_select=(lambda ids, checked: picks.append((ids, checked)))
            if picks is not None
            else None,
        )
        charts.append(chart)
        chart.build()

    return charts, tasks


def checkbox(user: User, marker: str) -> ui.checkbox:
    return user.find(marker=marker).elements.pop()


async def test_no_checkboxes_unless_selectable(user: User) -> None:
    mount_with(sample_project(), ViewOptions(read_only=True))
    await user.open("/")
    await user.should_not_see(marker="select-task-0-0")
    await user.should_not_see(marker="select-section-0")


async def test_selectable_chart_has_a_checked_checkbox_on_each_task_and_section(
    user: User,
) -> None:
    mount_selectable()
    await user.open("/")
    for marker in (
        "select-task-0-0",
        "select-task-0-1",
        "select-task-1-0",
        "select-section-0",
        "select-section-1",
    ):
        assert checkbox(user, marker).value is True


async def test_an_excluded_task_is_unchecked_and_its_section_is_mixed(
    user: User,
) -> None:
    mount_selectable(("乙",))
    await user.open("/")
    assert checkbox(user, "select-task-0-0").value is True
    assert checkbox(user, "select-task-0-1").value is False
    assert checkbox(user, "select-section-0").value is None  # 中間
    assert checkbox(user, "select-section-1").value is True


async def test_an_excluded_task_row_is_dimmed(user: User) -> None:
    mount_selectable(("乙",))
    await user.open("/")
    assert "opacity" not in user.find(marker="row-0-0").elements.pop()._style
    assert user.find(marker="row-0-1").elements.pop()._style["opacity"] == "0.4"


async def test_a_section_with_every_task_excluded_is_unchecked(user: User) -> None:
    mount_selectable(("甲", "乙"))
    await user.open("/")
    assert checkbox(user, "select-section-0").value is False


async def test_clicking_a_task_checkbox_reports_its_id_and_the_new_state(
    user: User,
) -> None:
    picks: list = []
    _, tasks = mount_selectable(picks=picks)
    await user.open("/")
    checkbox(user, "select-task-0-0").set_value(False)
    assert picks == [([tasks[0].id], False)]


async def test_clicking_a_section_checkbox_reports_all_its_tasks(user: User) -> None:
    picks: list = []
    _, tasks = mount_selectable(picks=picks)
    await user.open("/")
    checkbox(user, "select-section-0").set_value(False)
    assert picks == [([tasks[0].id, tasks[1].id], False)]


async def test_clicking_a_mixed_section_checks_everything(user: User) -> None:
    picks: list = []
    _, tasks = mount_selectable(("乙",), picks=picks)
    await user.open("/")
    checkbox(user, "select-section-0").set_value(
        False
    )  # 中間から押すと、値に関わらず全部を出力にする
    assert picks == [([tasks[0].id, tasks[1].id], True)]


async def test_hide_excluded_removes_the_rows_checkboxes_and_empty_sections(
    user: User,
) -> None:
    charts, _ = mount_selectable(("乙", "丙"))
    await user.open("/")
    charts[0].set_options(replace(charts[0].options, hide_excluded=True))
    await user.should_see(marker="task-0-0")
    await user.should_not_see(marker="task-0-1")
    await user.should_not_see(marker="section-name-1")
    await user.should_not_see(marker="select-task-0-0")
    await user.should_not_see(marker="select-section-0")


def weekly_chart_project() -> Project:
    weeks = [[Assignee("田中")], [Assignee("鈴木", 0.5)]]
    task = Task(
        "週",
        planned_start=datetime(2026, 10, 5),
        planned_end=datetime(2026, 10, 19),
        assignees=[Assignee("田中"), Assignee("鈴木", 0.5)],
        weekly_crew=weeks,
    )
    return Project(
        "demo", base_date=BASE, members=[Member("田中"), Member("鈴木")], tasks=[task]
    )


def test_week_chip_text_shows_initials_only_on_the_day_scale_with_room() -> None:
    assert week_chip_text(["田中", "鈴木"], 200.0, Scale.DAY) == "田鈴"
    assert (
        week_chip_text(["田中", "鈴木", "佐藤", "高橋", "伊藤"], 200.0, Scale.DAY)
        == "田鈴佐+2"
    )
    assert week_chip_text(["田中"], 10.0, Scale.DAY) == ""  # 幅が足りない
    assert (
        week_chip_text(["田中", "鈴木"], 200.0, Scale.WEEK) == "田鈴"
    )  # 週次も、幅があれば頭文字を出す
    assert week_chip_text(["田中"], 10.0, Scale.WEEK) == ""
    assert week_chip_text(["田中"], 200.0, Scale.MONTH) == ""  # 月次は区切りだけ
    assert week_chip_text([], 200.0, Scale.DAY) == ""


def test_week_summary_lists_each_week_for_the_hover() -> None:
    task = Task(
        "w", weekly_crew=[[Assignee("田中")], [Assignee("田中", 0.5), Assignee("鈴木")]]
    )
    assert week_summary(task) == "第1週: 田中 100%\n第2週: 田中 50%、鈴木 100%"
    assert week_summary(Task("p", assignees=[Assignee("田中")])) == ""


async def test_the_bar_carries_one_chip_per_week(user: User) -> None:
    mount(weekly_chart_project())
    await user.open("/")
    first = user.find(marker="week-chip-top-0-0").elements.pop()
    second = user.find(marker="week-chip-top-0-1").elements.pop()
    # 10/5〜10/19 の棒。1 日 40px なので、第1週(10/5〜11)は左 0・幅 280、第2週は左 280・幅 280
    assert (first._style["left"], first._style["width"]) == ("0.0px", "280.0px")
    assert (second._style["left"], second._style["width"]) == ("280.0px", "280.0px")
    assert (first.text, second.text) == ("田", "鈴")
    assert (
        "border-left" not in first._style and "border-left" in second._style
    )  # 区切り線は 2 つ目から


async def test_the_chips_follow_the_chip_option(user: User) -> None:
    mount_with(weekly_chart_project(), ViewOptions(show_chips=False))
    await user.open("/")
    await user.should_not_see(marker="week-chip-top-0-0")


async def test_a_plain_task_has_no_week_chips(user: User) -> None:
    mount(overloaded_project())
    await user.open("/")
    await user.should_not_see(marker="week-chip-top-0-0")


async def test_a_bar_that_ends_in_the_first_week_has_one_chip(user: User) -> None:
    project = weekly_chart_project()
    project.tasks[0].planned_end = datetime(2026, 10, 8)
    mount(project)
    await user.open("/")
    await user.should_see(marker="week-chip-top-0-0")
    await user.should_not_see(marker="week-chip-top-0-1")
    assert (
        user.find(marker="week-chip-top-0-0").elements.pop()._style["width"]
        == "120.0px"
    )  # 3 日


async def test_clicking_a_week_chip_asks_to_edit_that_week(user: User) -> None:
    recorder = mount(weekly_chart_project())
    await user.open("/")
    user.find(marker="week-chip-top-0-1").click()
    assert recorder.events == [("edit_week_crew", ((), 0, 1))]


async def test_week_chips_show_initials_on_the_week_scale(user: User) -> None:
    mount_with(weekly_chart_project(), ViewOptions(scale=Scale.WEEK))
    await user.open("/")
    chips = [user.find(marker=f"week-chip-top-0-{n}").elements.pop() for n in (0, 1)]
    assert [c.text for c in chips] == ["田", "鈴"]


async def test_week_chips_do_not_edit_in_the_read_only_preview(user: User) -> None:
    project = weekly_chart_project()
    recorder = Recorder()

    @ui.page("/")
    def index() -> None:
        chart = GanttChart(
            project, {}, recorder.actions, now=lambda: datetime(2026, 10, 1)
        )
        chart.options = ViewOptions(read_only=True)
        chart.build()

    await user.open("/")
    user.find(marker="week-chip-top-0-0").click()
    assert recorder.events == []


def overloaded_weekly_project() -> Project:
    project = weekly_chart_project()  # 田中が第1週(10/5〜11)に 100%
    project.tasks.append(
        Task(
            "別",
            planned_start=datetime(2026, 10, 6),
            planned_end=datetime(2026, 10, 9),
            assignees=[Assignee("田中", 0.5)],
        )
    )
    return project


async def test_week_chips_and_the_overload_tooltip_do_not_overlap(user: User) -> None:
    mount(overloaded_weekly_project())
    await user.open("/")
    bar = user.find(marker="bar-top-0").elements.pop()
    tips = [c for c in bar.default_slot.children if isinstance(c, ui.tooltip)]
    own = [t for t in tips if "target" not in t.props]
    assert not own  # 棒そのものには負荷のヒントを付けない(チップの上で重なるため)
    chip = user.find(marker="week-chip-top-0-0").elements.pop()
    chip_tip = next(t for t in tips if t.props.get("target") == f"#{chip.html_id}")
    assert (
        "第1週" in chip_tip.text and "田中 最大150%" in chip_tip.text
    )  # チップの上でも負荷が分かる
    area = user.find(
        marker="overload-tip-top-0"
    ).elements.pop()  # チップの行より下だけで、負荷の説明を出す
    assert area._style["top"] == "12px"
    assert (
        "田中 最大150%"
        in [c for c in area.default_slot.children if isinstance(c, ui.tooltip)][0].text
    )


async def test_context_menu_toggles_weekly_crew_and_names_the_action(
    user: User,
) -> None:
    charts, recorder = mount_chart(weekly_chart_project())
    await user.open("/")
    charts[0].open_menu((), 0)
    assert (
        user.find(marker="context-weeks-label").elements.pop().text == "週ごとをやめる"
    )  # 週ごとのタスク
    user.find(marker="context-weeks").click()
    assert recorder.events == [("toggle_weeks", ((), 0))]


async def test_context_menu_weeks_item_is_disabled_without_assignees(
    user: User,
) -> None:
    charts, _ = mount_chart(top_project())
    await user.open("/")
    charts[0].open_menu((), 1)  # 担当者のいない通常タスク
    item = user.find(marker="context-weeks").elements.pop()
    assert (
        user.find(marker="context-weeks-label").elements.pop().text == "週ごとに分ける"
    )
    assert item.props.get("disable") is True


def test_crew_text_breaks_the_line_every_three_members() -> None:
    crew = [Assignee(n) for n in "ABCDEFG"]
    assert (
        crew_text(crew) == "A 100%、B 100%、C 100%\n　D 100%、E 100%、F 100%\n　G 100%"
    )
    assert crew_text(crew[:3]) == "A 100%、B 100%、C 100%"  # 3 人までは 1 行
    assert crew_text([]) == ""


def test_week_summary_breaks_each_week_every_three_members() -> None:
    task = Task("w", weekly_crew=[[Assignee(n) for n in "ABCD"], [Assignee("E")]])
    assert (
        week_summary(task) == "第1週: A 100%、B 100%、C 100%\n　D 100%\n第2週: E 100%"
    )


async def test_the_week_chip_hover_breaks_every_three_members(user: User) -> None:
    project = weekly_chart_project()
    project.tasks[0].weekly_crew[0] = [Assignee(n) for n in "ABCD"]
    mount(project)
    await user.open("/")
    bar = user.find(marker="bar-top-0").elements.pop()
    chip = user.find(marker="week-chip-top-0-0").elements.pop()
    tip = next(
        t
        for t in bar.default_slot.children
        if isinstance(t, ui.tooltip) and t.props.get("target") == f"#{chip.html_id}"
    )
    assert tip.text.startswith("第1週 10/5〜10/11\nA 100%、B 100%、C 100%\n　D 100%")


async def test_week_chip_shows_the_icon_image_for_members_who_have_one(
    user: User, icon: str
) -> None:
    project = weekly_chart_project()
    project.tasks[0].weekly_crew[0] = [Assignee("田中"), Assignee("鈴木")]
    project.members = [Member("田中", 1.0, icon=icon), Member("鈴木", 1.0)]
    mount(project)
    await user.open("/")
    chip = user.find(marker="week-chip-top-0-0").elements.pop()
    children = list(chip.default_slot.children)
    assert (
        children[0].tag == "img" and children[0]._props["src"] == icon
    )  # アイコンのある人は画像
    assert children[1].text == "鈴"  # ない人は頭文字のまま


async def test_assignee_hover_shows_the_week_summary_only_while_shift_is_held(
    user: User,
) -> None:
    project = weekly_chart_project()
    mount(project)
    await user.open("/")
    who = chip(user, "task-assignee-top-0")
    tip = next(
        c
        for c in who.parent_slot.children
        if isinstance(c, ui.tooltip) and c.props.get("target") == f"#{who.html_id}"
    )
    plain, detail = (child for child in tip.default_slot.children)
    assert "第1週" not in plain.text and plain.text.endswith(
        SHIFT_HINT
    )  # 普通は、その人の率と案内だけ
    assert "第1週 10/5〜10/11: 田中 100%" in detail.text  # Shift で、週ごとの担当
    assert "shift-held" in SHIFT_TOOLTIP_CSS and "shiftKey" in SHIFT_TRACK_JS


async def test_assignee_hover_of_a_task_without_weeks_stays_plain(user: User) -> None:
    project = project_with(Task("設計", assignees=[Assignee("山田太郎", 0.5)]))
    mount(project)
    await user.open("/")
    assert tooltips_targeting(chip(user, "task-assignee-0-0")) == ["山田太郎 50%"]


def reference_chart(
    value: ReferenceValue | None,
    problem: str = "",
    *,
    mode: ReferenceMode = ReferenceMode.LIVE,
    stale: bool = False,
) -> tuple[list[GanttChart], Recorder]:
    ref = Task("基盤開発", id="ref", kind=TaskKind.REFERENCE, ref_project="基盤")
    project = Project(
        "p", base_date=date(2026, 10, 1), reference_mode=mode, tasks=[ref]
    )
    refs = {"ref": Reference(value, problem, mode, stale)}
    recorder = Recorder()
    charts: list[GanttChart] = []

    @ui.page("/")
    def index() -> None:
        charts.append(
            GanttChart(
                project,
                {},
                recorder.actions,
                now=lambda: datetime(2026, 10, 8),
                references=lambda: refs,
            )
        )
        charts[0].build()

    return charts, recorder


SPAN = ReferenceValue(
    planned_start=datetime(2026, 10, 5, 9),
    planned_end=datetime(2026, 10, 16, 17),
    progress=45,
    delayed=3,
    warned=2,
    peak_load=1.3,
    peak_member="田中",
    overloads=(
        OverloadSpan("田中", datetime(2026, 10, 8, 9), datetime(2026, 10, 9, 17), 1.3),
    ),
)


async def test_a_reference_row_draws_one_band_with_delay_and_load_chips(
    user: User,
) -> None:
    reference_chart(SPAN)
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    assert "遅れ 3件" in user.find(marker="ref-delay-top-0").elements.pop().text
    assert "負荷 130%" in user.find(marker="ref-load-top-0").elements.pop().text
    await user.should_see(marker="overload-top-0-0")  # 超過の期間に縞


async def test_a_reference_row_shows_the_warning_chip(user: User) -> None:
    reference_chart(SPAN)
    await user.open("/")
    assert "警告 2件" in user.find(marker="ref-warning-top-0").elements.pop().text


async def test_no_warning_chip_without_warned_tasks(user: User) -> None:
    from dataclasses import replace

    reference_chart(replace(SPAN, warned=0))
    await user.open("/")
    await user.should_see(marker="ref-delay-top-0")
    await user.should_not_see(marker="ref-warning-top-0")


async def test_the_reference_hover_lists_the_warning_count(user: User) -> None:
    reference_chart(SPAN)
    await user.open("/")
    bar = user.find(marker="bar-top-0").elements.pop()
    assert "警告 2 件" in tooltips_targeting(bar)[0]


async def test_the_reference_hover_says_it_opens_on_click_and_the_band_underlines(
    user: User,
) -> None:
    reference_chart(SPAN)
    await user.open("/")
    bar = user.find(marker="bar-top-0").elements.pop()
    text = tooltips_targeting(bar)[0]
    assert (
        "基盤開発 10/5〜10/16" in text
        and "遅れ 3 件" in text
        and "ピーク負荷 130%(田中)" in text
    )
    assert text.endswith("クリックすると「基盤」プロジェクトを開く")
    assert "ref-link" in bar.classes


async def test_clicking_the_band_or_the_name_opens_the_reference(user: User) -> None:
    _, recorder = reference_chart(SPAN)
    await user.open("/")
    user.find(marker="bar-top-0").click()
    user.find(marker="task-name-top-0").click()
    assert recorder.opened_references == ["ref", "ref"]


async def test_a_missing_reference_keeps_the_row_without_a_band(user: User) -> None:
    reference_chart(None, "「基盤.json」が格納先にありません")
    await user.open("/")
    await user.should_not_see(marker="bar-top-0")
    await user.should_see(marker="ref-missing-top-0")
    assert (
        "参照先が見つかりません"
        in user.find(marker="ref-missing-top-0").elements.pop().text
    )


async def test_a_snapshot_row_shows_the_saved_value_with_its_date(user: User) -> None:
    saved = replace(SPAN, taken_at=datetime(2026, 10, 7, 10))
    reference_chart(saved, mode=ReferenceMode.SNAPSHOT)
    await user.open("/")
    text = tooltips_targeting(user.find(marker="bar-top-0").elements.pop())[0]
    assert "スナップショット 10/7" in text


async def test_the_refresh_menu_item_is_only_enabled_for_snapshot_references(
    user: User,
) -> None:
    charts, recorder = reference_chart(SPAN, mode=ReferenceMode.SNAPSHOT)
    await user.open("/")
    charts[0].open_menu((), 0)
    item = user.find(marker="context-refresh").elements.pop()
    assert not item.props.get("disable")
    user.find(marker="context-refresh").click()
    assert recorder.refreshed == [((), 0)]


async def test_the_refresh_menu_item_is_disabled_for_live_references(
    user: User,
) -> None:
    charts, _ = reference_chart(SPAN)
    await user.open("/")
    charts[0].open_menu((), 0)
    assert (
        user.find(marker="context-refresh").elements.pop().props.get("disable") is True
    )


async def test_decompose_and_weeks_are_disabled_on_a_reference_row(user: User) -> None:
    charts, _ = reference_chart(SPAN)
    await user.open("/")
    charts[0].open_menu((), 0)
    assert (
        user.find(marker="context-decompose").elements.pop().props.get("disable")
        is True
    )
    assert user.find(marker="context-weeks").elements.pop().props.get("disable") is True


async def test_reference_chips_are_text_pills_not_the_16px_assignee_circle(
    user: User,
) -> None:
    reference_chart(SPAN)
    await user.open("/")
    for marker in ("ref-delay-top-0", "ref-load-top-0"):
        style = user.find(marker=marker).elements.pop().style
        assert style.get("white-space") == "nowrap"
        assert "width" not in style  # 丸い担当者チップの固定幅だと、文字が見切れる


async def test_a_reference_row_name_starts_with_the_calendar_mark_without_changing_the_name(
    user: User,
) -> None:
    charts, _ = reference_chart(SPAN)
    await user.open("/")
    assert user.find(marker="task-name-top-0").elements.pop().text == "📅 基盤開発"
    assert charts[0].project.tasks[0].name == "基盤開発"


async def test_the_reference_name_hover_says_which_project_opens(user: User) -> None:
    reference_chart(SPAN)
    await user.open("/")
    name = user.find(marker="task-name-top-0").elements.pop()
    assert tooltips_targeting(name) == ["クリックすると「基盤」プロジェクトを開く"]


async def test_the_period_field_limits_the_chart_to_the_typed_range_and_empty_means_auto(
    user: User,
) -> None:
    charts, _ = mount_chart(sample_project())
    await user.open("/")
    chart = charts[0]
    assert chart.period is None
    user.find(marker="chart-period").clear().type("2026-10-06 〜 2026-10-08")
    assert chart.period == (date(2026, 10, 6), date(2026, 10, 8))
    await should_see_column(user, "2026-10-06")
    await should_not_see_column(user, "2026-10-05")
    user.find(marker="chart-period").clear()
    assert chart.period is None
    await should_see_column(user, "2026-10-05")
    assert user.find(marker="chart-period-error").elements.pop().text == ""


async def test_the_period_field_reports_bad_input_and_keeps_the_previous_period(
    user: User,
) -> None:
    charts, _ = mount_chart(sample_project())
    await user.open("/")
    chart = charts[0]
    field = user.find(marker="chart-period").elements.pop()
    field.set_value("2026-10-06 〜 2026-10-08")
    field.set_value(
        "2026-10-09 〜 2026-10-01"
    )  # 開始が終了より後(空にせず、直接置き換える)
    assert chart.period == (date(2026, 10, 6), date(2026, 10, 8))
    assert (
        "開始日が終了日以前"
        in user.find(marker="chart-period-error").elements.pop().text
    )
    field.set_value("abc")
    assert chart.period == (date(2026, 10, 6), date(2026, 10, 8))
    assert (
        "日付の形式が正しくありません"
        in user.find(marker="chart-period-error").elements.pop().text
    )
    field.set_value("2026-10-07 〜 2026-10-09")  # 直すとエラーが消える
    assert chart.period == (date(2026, 10, 7), date(2026, 10, 9))
    assert user.find(marker="chart-period-error").elements.pop().text == ""


async def test_the_period_field_rejects_a_period_with_too_many_columns(
    user: User,
) -> None:
    charts, _ = mount_chart(sample_project())
    await user.open("/")
    chart = charts[0]
    user.find(marker="chart-period").clear().type(
        "2026-01-01 〜 2029-12-31"
    )  # 日次で約 1,460 列(上限 800)
    assert chart.period is None
    assert (
        "期間が長すぎます" in user.find(marker="chart-period-error").elements.pop().text
    )


async def test_changing_the_scale_resets_a_period_that_becomes_too_long(
    user: User,
) -> None:
    charts, _ = mount_chart(sample_project())
    await user.open("/")
    chart = charts[0]
    chart.set_scale(Scale.MONTH)
    user.find(marker="chart-period").clear().type(
        "2026-01-01 〜 2029-12-31"
    )  # 月次なら 48 列
    assert chart.period == (date(2026, 1, 1), date(2029, 12, 31))
    chart.set_scale(Scale.DAY)  # 日次では長すぎる
    assert chart.period is None
    assert user.find(marker="chart-period").elements.pop().value in (None, "")
    user.notify.contains("期間が長すぎる")


async def test_a_period_survives_the_preview_options_and_a_redraw_of_the_same_project(
    user: User,
) -> None:
    charts, _ = mount_chart(sample_project())
    await user.open("/")
    chart = charts[0]
    chart.set_period((date(2026, 10, 6), date(2026, 10, 8)))
    assert (
        user.find(marker="chart-period").elements.pop().value
        == "2026-10-06 〜 2026-10-08"
    )
    chart.set_options(
        ViewOptions(period=(date(2026, 10, 1), date(2026, 10, 3)))
    )  # プレビュー
    assert chart.view_period == (date(2026, 10, 1), date(2026, 10, 3))
    chart.set_options(ViewOptions())  # 戻る
    assert chart.view_period == (date(2026, 10, 6), date(2026, 10, 8))
    chart.set_project(
        sample_project()
    )  # 編集のたびに呼ばれる。期間は保つ(別のプロジェクトへの切り替えは MainView が自動に戻す)
    assert chart.period == (date(2026, 10, 6), date(2026, 10, 8))
    assert (
        user.find(marker="chart-period").elements.pop().value
        == "2026-10-06 〜 2026-10-08"
    )


async def test_the_chart_range_picker_sets_the_period(user: User) -> None:
    charts, _ = mount_chart(sample_project())
    await user.open("/")
    user.find(marker="open-chart-range-picker").click()
    user.find(marker="chart-range-picker").elements.pop().set_value(
        {"from": "2026-10-06", "to": "2026-10-08"}
    )
    user.find(marker="chart-range-picker-ok").click()
    assert charts[0].period == (date(2026, 10, 6), date(2026, 10, 8))
    assert (
        user.find(marker="chart-period").elements.pop().value
        == "2026-10-06 〜 2026-10-08"
    )


async def test_a_too_long_period_typed_at_a_fine_scale_is_applied_when_the_scale_gets_coarser(
    user: User,
) -> None:
    charts, _ = mount_chart(sample_project())
    await user.open("/")
    chart = charts[0]
    field = user.find(marker="chart-period").elements.pop()
    field.set_value("2026-01-01 〜 2029-12-31")  # 日次では長すぎる
    assert chart.period is None
    assert (
        "期間が長すぎます" in user.find(marker="chart-period-error").elements.pop().text
    )
    chart.set_scale(Scale.MONTH)  # エラー文が勧めるとおり、スケールを粗くする
    assert chart.period == (date(2026, 1, 1), date(2029, 12, 31))
    assert user.find(marker="chart-period-error").elements.pop().text == ""


async def test_closed_event_days_are_not_painted_as_holidays(user: User) -> None:
    project = Project(
        "p",
        base_date=BASE,
        events=[Event(date(2026, 10, 7), date(2026, 10, 7), "休業", closed=True)],
    )
    mount(project, {date(2026, 10, 8): "祝"})
    await user.open("/")
    html = user.find(marker="stripes").elements.pop().content
    assert (
        html.count(KIND_COLORS[DayKind.HOLIDAY]) == 1
    )  # 10/8 の祝日だけ。休業の 10/7 は緑にしない


async def test_the_chart_computes_with_closed_event_days_but_keeps_the_base(
    user: User,
) -> None:
    project = Project(
        "p",
        base_date=BASE,
        events=[Event(date(2026, 10, 7), date(2026, 10, 7), "休業", closed=True)],
    )
    charts, _ = mount_chart(project)
    await user.open("/")
    assert charts[0].holidays == {date(2026, 10, 7): "休業"}
    assert charts[0].base_holidays == {}
    project.events[0].closed = False
    assert charts[0].holidays == {}  # 休みを外すと戻る


async def test_closed_event_bar_has_a_mark_and_a_tooltip(user: User) -> None:
    event = Event(
        date(2026, 10, 8), date(2026, 10, 9), "夏季休業", "gray", id="e1", closed=True
    )
    mount_with(event_project(event), ViewOptions(period=EVENT_PERIOD))
    await user.open("/")
    bar = user.find(marker="event-bar-e1").elements.pop()
    assert bar._props.get("title") == "夏季休業(休み: 全員の稼働日)"
    await user.should_see("休 夏季休業")


async def test_work_day_mark_does_not_call_a_closed_event_a_holiday(user: User) -> None:
    project = member_project()
    project.events = [
        Event(date(2026, 10, 7), date(2026, 10, 7), "夏季休業", closed=True)
    ]
    mount(project)
    await user.open("/")
    content = user.find(marker="workmark-0-0").elements.pop().content
    assert "祝日" not in content and "夏季休業" not in content


def teamed_project() -> Project:
    project = filter_project()
    project.teams = [Team("開発", id="a"), Team("空", id="z")]
    project.members = [Member("田中", teams=[Membership("a", 100)]), Member("鈴木")]
    return project


async def test_the_assignee_select_lists_teams_that_have_members_and_filters_by_team(
    user: User,
) -> None:
    from projectapp.scope import team_key

    mount_chart(teamed_project())
    await user.open("/")
    select = user.find(marker="assignee-filter").elements.pop()
    assert select.options == {
        "": "すべての担当者",
        "田中": "田中",
        "鈴木": "鈴木",
        team_key("開発"): "チーム: 開発",
    }  # メンバーのいない「空」は出ない
    select.set_value(team_key("開発"))
    await user.should_see(marker="task-top-0")
    await user.should_see(marker="task-0-0")
    await user.should_not_see(marker="task-0-1")
    select.set_value("")
    await user.should_see(marker="task-0-1")


async def test_choosing_a_member_after_a_team_replaces_the_team_filter(
    user: User,
) -> None:
    from projectapp.scope import team_key

    charts, _ = mount_chart(teamed_project())
    await user.open("/")
    select = user.find(marker="assignee-filter").elements.pop()
    select.set_value(team_key("開発"))
    select.set_value("鈴木")
    assert (
        charts[0].task_filter.assignee == "鈴木" and charts[0].task_filter.team is None
    )
    await user.should_see(marker="task-0-1")
    await user.should_not_see(marker="task-top-0")


async def test_set_project_drops_a_team_that_lost_its_members(user: User) -> None:
    from projectapp.scope import team_key

    charts, _ = mount_chart(teamed_project())
    await user.open("/")
    select = user.find(marker="assignee-filter").elements.pop()
    select.set_value(team_key("開発"))
    other = teamed_project()
    other.members = [Member("田中"), Member("鈴木")]
    charts[0].set_project(other)
    assert (
        charts[0].task_filter.team is None
        and charts[0].task_filter.team_members == frozenset()
    )
    assert select.value == ""
    assert team_key("開発") not in select.options


async def test_set_project_follows_a_roster_change_of_the_chosen_team(
    user: User,
) -> None:
    from projectapp.scope import team_key

    charts, _ = mount_chart(teamed_project())
    await user.open("/")
    select = user.find(marker="assignee-filter").elements.pop()
    select.set_value(team_key("開発"))
    other = teamed_project()
    other.members = [Member("田中"), Member("鈴木", teams=[Membership("a", 100)])]
    charts[0].set_project(other)
    assert charts[0].task_filter.team == "開発"
    assert charts[0].task_filter.team_members == frozenset({"鈴木"})
    assert select.value == team_key("開発")
    await user.should_see(marker="task-0-1")
    await user.should_not_see(marker="task-top-0")


def test_the_warning_css_defines_the_default_color_and_a_tint_that_follows_it() -> None:
    from projectapp.gantt import WARNING_BACKGROUND, WARNING_COLOR, WARNING_CSS

    assert WARNING_COLOR == "#fdd835"
    assert f"--warning: {WARNING_COLOR}" in WARNING_CSS
    assert "var(--warning)" in WARNING_BACKGROUND


WARN_NOW = datetime(2026, 10, 7, 12)  # 水曜の昼


def warning_project() -> Project:
    behind = Task(
        "遅れ気味",
        planned_start=datetime(2026, 10, 5, 9),
        effort_hours=19.5,
        progress=50,
    )
    on_plan = Task(
        "予定どおり",
        planned_start=datetime(2026, 10, 5, 9),
        effort_hours=19.5,
        progress=82,
    )
    return Project(
        "demo",
        base_date=date(2026, 10, 5),
        sections=[Section("開発", [behind, on_plan])],
    )


def name_cell_image(user: User, marker: str) -> str | None:
    return user.find(marker=marker).elements.pop()._style.get("background-image")


async def test_a_warning_task_row_and_name_cell_get_the_warning_tint(
    user: User,
) -> None:
    from projectapp.gantt import WARNING_BACKGROUND

    mount(warning_project(), now=WARN_NOW)
    await user.open("/")
    assert row_background(user, "task-0-0") == WARNING_BACKGROUND
    assert (
        name_cell_image(user, "task-0-0")
        == f"linear-gradient({WARNING_BACKGROUND}, {WARNING_BACKGROUND})"
    )
    assert row_background(user, "task-0-1") is None
    assert name_cell_image(user, "task-0-1") is None


def name_tooltips(user: User, marker: str) -> list[str]:
    name = user.find(marker=marker).elements.pop()
    return [
        c.text
        for c in name.parent_slot.children
        if isinstance(c, ui.tooltip) and c.props.get("target") == f"#{name.html_id}"
    ]


async def test_the_warning_name_has_a_tooltip_with_the_numbers(user: User) -> None:
    mount(warning_project(), now=WARN_NOW)
    await user.open("/")
    assert name_tooltips(user, "task-name-0-0") == [
        "警告: 残り 9.8h / 稼働 3.5h(279%) 完了見込み 10/08"
    ]
    assert name_tooltips(user, "task-name-0-1") == []


async def test_an_overdue_task_stays_red_and_gets_no_warning(user: User) -> None:
    mount(warning_project(), now=datetime(2026, 10, 8))
    await user.open("/")
    assert row_background(user, "task-0-0") == OVERDUE_COLOR
    tips = name_tooltips(user, "task-name-0-0")
    assert len(tips) == 1 and tips[0].startswith("予定超過(完了予定 ")


async def test_a_done_task_gets_no_warning(user: User) -> None:
    project = warning_project()
    project.sections[0].tasks[0].status = Status.DONE
    mount(project, now=WARN_NOW)
    await user.open("/")
    assert row_background(user, "task-0-0") is None


async def test_show_alerts_false_hides_the_warning_tint(user: User) -> None:
    mount_with(warning_project(), ViewOptions(show_alerts=False), now=WARN_NOW)
    await user.open("/")
    assert row_background(user, "task-0-0") is None
    assert name_cell_image(user, "task-0-0") is None


async def test_moves_go_to_the_base_date_and_the_first_task(
    user: User,
) -> None:
    charts, _ = mount_chart(sample_project(), now=NOON)
    await user.open("/")
    chart = charts[0]
    sent = record_javascript(chart)
    chart.go_to_base()
    assert sent == [today_scroll_js(chart.date_x(BASE), chart.name_width)]
    sent.clear()
    chart.go_to_first_task()
    assert chart.first_task_day() == date(2026, 10, 5)
    assert sent == [today_scroll_js(chart.date_x(date(2026, 10, 5)), chart.name_width)]


async def test_moves_shift_by_a_week_on_every_scale(user: User) -> None:
    charts, _ = mount_chart(sample_project(), now=NOON)
    await user.open("/")
    chart = charts[0]
    sent = record_javascript(chart)
    chart.shift_weeks(1)
    chart.shift_weeks(-1)
    assert sent == [
        week_scroll_js(WEEK_PX[Scale.DAY]),
        week_scroll_js(-WEEK_PX[Scale.DAY]),
    ]
    chart.set_scale(Scale.MONTH)
    sent.clear()
    chart.shift_weeks(1)
    assert sent == [week_scroll_js(WEEK_PX[Scale.MONTH])]
    assert WEEK_PX[Scale.DAY] == 7 * COLUMN_WIDTH_PX[Scale.DAY]
    assert WEEK_PX[Scale.WEEK] == COLUMN_WIDTH_PX[Scale.WEEK]


async def test_go_to_date_reads_short_forms_and_explains_what_it_cannot_do(
    user: User,
) -> None:
    charts, _ = mount_chart(sample_project(), now=NOON)
    await user.open("/")
    chart = charts[0]
    sent = record_javascript(chart)
    assert chart.go_to_date("10/6") is None
    assert chart.go_to_date("20261008") is None
    assert len(sent) == 2
    sent.clear()
    assert "読めません" in (chart.go_to_date("あした") or "")
    assert "表示期間の外" in (chart.go_to_date("2030-01-01") or "")
    assert sent == []  # 移れないときは動かさない


async def test_the_goto_dialog_moves_on_apply_and_shows_the_error_otherwise(
    user: User,
) -> None:
    charts, _ = mount_chart(sample_project(), now=NOON)
    await user.open("/")
    chart = charts[0]
    sent = record_javascript(chart)
    chart.open_goto_dialog()
    user.find(marker="goto-input").type("2030-01-01")
    user.find(marker="goto-apply").click()
    assert "表示期間の外" in user.find(marker="goto-error").elements.pop().text
    assert not [code for code in sent if "scrollTo" in code]
    user.find(marker="goto-input").clear().type("10/8")
    user.find(marker="goto-apply").click()
    assert len([code for code in sent if "scrollTo" in code]) == 1


async def test_a_normal_bar_asks_for_the_quick_progress_edit(user: User) -> None:
    recorder = mount(sample_project())
    await user.open("/")
    user.find(
        marker="bar-0-0"
    ).click()  # 修飾キーの判定はブラウザ側(下のスクリプトのテスト)
    assert recorder.events == [("edit_progress", ((0,), 0))]


async def test_the_quick_edit_is_not_offered_in_the_read_only_preview(
    user: User,
) -> None:
    charts, recorder = mount_chart(sample_project(), now=NOON)
    await user.open("/")
    charts[0].set_options(ViewOptions(read_only=True))
    await asyncio.sleep(0.3)
    user.find(marker="bar-0-0").click()
    assert recorder.events == []


def test_the_bar_click_script_sends_only_for_shift_and_not_over_buttons(
    tmp_path: Path,
) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node がないので動きを確かめない")
    sim = tmp_path / "sim.js"
    sim.write_text(
        "const fn = eval(process.argv[2]);\n"
        "const run = (shift, excluded) => { const out = []; let stopped = false;\n"
        "  const e = { shiftKey: shift, target: { closest: () => (excluded ? {} : null) }, stopPropagation: () => { stopped = true; } };\n"
        "  global.emit = () => out.push(1); fn(e); return { sent: out.length, stopped }; };\n"
        "console.log(JSON.stringify({ plain: run(false, false), shift: run(true, false), button: run(true, true) }));\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [node, str(sim), BAR_SHIFT_CLICK_JS], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    out = json.loads(result.stdout)
    assert out["plain"] == {"sent": 0, "stopped": False}  # ふつうのクリックは何もしない
    assert out["shift"] == {"sent": 1, "stopped": True}
    assert out["button"]["sent"] == 0


def click_scripts(user: User, marker: str) -> list[str | None]:
    element = user.find(marker=marker).elements.pop()
    return [
        listener.js_handler
        for listener in element._event_listeners.values()
        if listener.type == "click"
    ]


async def test_a_week_chip_leaves_modified_clicks_to_the_bar(user: User) -> None:
    # チップの上の Shift クリックは、チップの編集ではなく、棒の簡易入力だけを開く(両方開かない)
    mount(weekly_chart_project())
    await user.open("/")
    assert click_scripts(user, "week-chip-top-0-1") == [
        PLAIN_CLICK_JS
    ]  # 修飾キーつきは送らず、棒へ伝える
    assert click_scripts(user, "bar-top-0") == [BAR_SHIFT_CLICK_JS]


def test_the_plain_click_script_ignores_modified_clicks_and_lets_them_bubble(
    tmp_path: Path,
) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node がないので動きを確かめない")
    sim = tmp_path / "sim.js"
    sim.write_text(
        "const fn = eval(process.argv[2]);\n"
        "const run = (mods) => { let sent = 0, stopped = false;\n"
        "  const e = { shiftKey: !!mods.shift, ctrlKey: !!mods.ctrl, metaKey: !!mods.meta, stopPropagation: () => { stopped = true; } };\n"
        "  global.emit = () => { sent += 1; }; fn(e); return { sent, stopped }; };\n"
        "console.log(JSON.stringify({ plain: run({}), shift: run({ shift: true }), ctrl: run({ ctrl: true }), meta: run({ meta: true }) }));\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [node, str(sim), PLAIN_CLICK_JS], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    out = json.loads(result.stdout)
    assert out["plain"] == {
        "sent": 1,
        "stopped": True,
    }  # ふつうのクリックは送り、棒へ伝えない
    for key in ("shift", "ctrl", "meta"):
        assert out[key] == {"sent": 0, "stopped": False}  # 修飾キーつきは送らず、伝える


async def test_task_extra_is_called_after_each_root_task_row_with_columns_and_width(
    user: User,
) -> None:
    calls: list[tuple[str, int, int]] = []
    project = Project(
        "demo",
        base_date=date(2026, 10, 5),
        tasks=[Task("甲", id="a"), Task("乙", id="b")],
    )

    @ui.page("/")
    def index() -> None:
        chart = GanttChart(project, {}, Recorder().actions)

        def extra(task: Task, columns: list[Column], width: int) -> None:
            calls.append((task.id, len(columns), width))
            ui.label("extra").mark(f"extra-{task.id}")

        chart.task_extra = extra
        chart.build()

    await user.open("/")
    assert [c[0] for c in calls] == ["a", "b"]
    assert all(c[1] > 0 and c[2] > 0 for c in calls)
    await user.should_see(marker="extra-a")


async def test_the_chart_draws_nothing_extra_by_default(user: User) -> None:
    mount_chart(sample_project())
    await user.open("/")
    await user.should_not_see(marker="extra-a")


async def test_main_width_factor_scales_columns_and_reports_it(user: User) -> None:
    """メインの幅の倍率は列の幅に掛かり、スケールを変えても保たれ、保存を頼む(要望 170)。"""
    charts, recorder = mount_chart(sample_project())
    await user.open("/")
    chart = charts[0]
    base = COLUMN_WIDTH_PX[chart.view_scale]
    assert chart.column_px == base
    chart.set_main_width_factor(3)
    assert chart.column_px == base * 3
    assert chart.width_factor == 3
    assert recorder.events == [("set_width_factor", (3,))]
    chart.set_scale(Scale.WEEK)
    assert chart.column_px == COLUMN_WIDTH_PX[Scale.WEEK] * 3  # 倍率は保たれる
    chart.options = ViewOptions(read_only=True)  # プレビュー・画像は ×1
    assert chart.column_px == COLUMN_WIDTH_PX[chart.view_scale]
