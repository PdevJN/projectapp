"""ベースライン(要望 164)のメニュー操作と描画。"""

from datetime import date, datetime
from pathlib import Path

from nicegui.testing import User

from nicegui import ui
from projectapp.gantt import BAR_HEIGHT_PX, BAR_TOP_PX, GanttChart, ViewOptions
from test_gantt import Recorder
from projectapp.models import Baseline, BaselineSpan, Project, Section, Task
from projectapp.views import MainView
from test_views import open_members_view


def sample() -> Project:
    task = Task(
        "設計",
        planned_start=datetime(2026, 10, 5, 9),
        planned_end=datetime(2026, 10, 7, 18),
    )
    return Project(
        "demo", base_date=date(2026, 10, 5), sections=[Section("開発", [task])]
    )


async def open_with(user: User, tmp_path: Path, project: Project) -> MainView:
    view = await open_members_view(user, tmp_path)
    with view.client:
        view.project = project
        view.reset_history()
        view.gantt.set_project(view.project)
    return view


async def test_save_creates_a_baseline_without_asking_the_first_time(
    user: User, tmp_path: Path
) -> None:
    view = await open_with(user, tmp_path, sample())
    with view.client:
        view.save_baseline()
    assert view.project.baseline is not None
    assert len(view.project.baseline.spans) == 1
    await user.should_see("ベースラインを保存しました(1 件)")


async def test_save_over_an_existing_baseline_asks_first(
    user: User, tmp_path: Path
) -> None:
    project = sample()
    old = Baseline(datetime(2026, 12, 1, 10, 30), {})
    project.baseline = old
    view = await open_with(user, tmp_path, project)
    with view.client:
        view.save_baseline()
    await user.should_see("ベースライン(12/01 10:30 に保存)を今の日程で上書きしますか?")
    assert view.project.baseline == old
    user.find(marker="confirm-ok").click()
    assert view.project.baseline != old


async def test_clear_asks_and_removes(user: User, tmp_path: Path) -> None:
    project = sample()
    project.baseline = Baseline(datetime(2026, 12, 1, 10, 30), {})
    view = await open_with(user, tmp_path, project)
    with view.client:
        view.clear_baseline()
    user.find(marker="confirm-ok").click()
    assert view.project.baseline is None


async def test_clear_without_a_baseline_only_notifies(
    user: User, tmp_path: Path
) -> None:
    view = await open_with(user, tmp_path, sample())
    with view.client:
        view.clear_baseline()
    await user.should_see("ベースラインはありません")


async def test_undo_restores_the_previous_baseline(user: User, tmp_path: Path) -> None:
    view = await open_with(user, tmp_path, sample())
    with view.client:
        view.save_baseline()
        assert view.project.baseline is not None
        view.undo()
    assert view.project.baseline is None


async def test_the_menu_has_both_items(user: User, tmp_path: Path) -> None:
    await open_with(user, tmp_path, sample())
    await user.should_see(marker="menu-save-baseline")
    await user.should_see(marker="menu-clear-baseline")


NOW = datetime(2026, 10, 9, 10)


def moved() -> Project:
    """元の計画 10/05 9:00〜10/07 18:00、今は 10/09 18:00 まで。"""
    project = sample()
    task = project.sections[0].tasks[0]
    project.baseline = Baseline(
        datetime(2026, 12, 1, 10, 30),
        {task.id: BaselineSpan(datetime(2026, 10, 5, 9), datetime(2026, 10, 7, 18))},
    )
    task.planned_end = datetime(2026, 10, 9, 18)
    return project


def mount(project: Project, options: ViewOptions | None = None) -> list[GanttChart]:
    charts: list[GanttChart] = []

    @ui.page("/")
    def index() -> None:
        chart = GanttChart(project, {}, Recorder().actions, now=lambda: NOW)
        if options is not None:
            chart.options = options
        charts.append(chart)
        chart.build()

    return charts


async def test_a_moved_task_gets_a_baseline_bar_below_its_bar(user: User) -> None:
    mount(moved())
    await user.open("/")
    await user.should_see(marker="baseline-0-0")
    bar = user.find(marker="baseline-0-0").elements.pop()
    assert bar._style["top"] == f"{BAR_TOP_PX + BAR_HEIGHT_PX + 1}px"
    assert bar._style["height"] == "4px"


async def test_the_baseline_bar_tooltip(user: User) -> None:
    mount(moved())
    await user.open("/")
    await user.should_see("元の計画 10/05〜10/07(今は完了が +2日)")


async def test_no_bar_when_the_dates_are_unchanged(user: User) -> None:
    project = moved()
    project.sections[0].tasks[0].planned_end = datetime(2026, 10, 7, 18)
    mount(project)
    await user.open("/")
    await user.should_not_see(marker="baseline-0-0")


async def test_no_toggle_without_a_baseline(user: User) -> None:
    mount(sample())
    await user.open("/")
    await user.should_see(marker="chart-toolbar")
    await user.should_not_see(marker="baseline-toggle")


async def test_the_toggle_hides_the_bars(user: User) -> None:
    charts = mount(moved())
    await user.open("/")
    user.find(marker="baseline-toggle").click()
    assert charts[0].show_baseline is False
    await user.should_not_see(marker="baseline-0-0")


async def test_the_preview_option_hides_the_bars(user: User) -> None:
    mount(moved(), ViewOptions(read_only=True, show_baseline=False))
    await user.open("/")
    await user.should_not_see(marker="baseline-0-0")


async def test_the_toggle_survives_leaving_the_preview(user: User) -> None:
    charts = mount(moved())
    await user.open("/")
    user.find(marker="baseline-toggle").click()
    with charts[0].toolbar:  # 描き直しのコンテキスト
        charts[0].set_options(ViewOptions(read_only=True))
        charts[0].set_options(ViewOptions())
    assert charts[0].show_baseline is False
    await user.should_not_see(marker="baseline-0-0")


def preview_box(view: MainView) -> ui.checkbox:
    return view.preview_bar.baseline


async def test_the_preview_checkbox_follows_the_main_toggle(
    user: User, tmp_path: Path
) -> None:
    view = await open_with(user, tmp_path, moved())
    with view.client:
        view.gantt.set_show_baseline(False)
        view.enter_preview()
    assert preview_box(view).visible
    assert preview_box(view).value is False
    assert view.preview is not None and view.preview.show_baseline is False
    with view.client:
        preview_box(view).set_value(True)
    assert view.preview is not None and view.preview.show_baseline is True
    await user.should_see(marker="baseline-0-0")


async def test_the_preview_checkbox_is_hidden_without_a_baseline(
    user: User, tmp_path: Path
) -> None:
    view = await open_with(user, tmp_path, sample())
    with view.client:
        view.enter_preview()
    assert not preview_box(view).visible


async def test_an_embedded_read_only_chart_does_not_draw_baselines(user: User) -> None:
    """アサイン専用画面などの埋め込み(show_baseline を指定しない読み取り専用)には出さない。"""
    mount(moved(), ViewOptions(read_only=True))
    await user.open("/")
    await user.should_see("設計")
    await user.should_not_see(marker="baseline-0-0")


def right_edge(element: ui.element) -> float:
    """`calc(var(--name-w) + 12.0px)`と`34.0px`から、棒の右端(px)。"""
    left = float(element._style["left"].split("+ ")[1].rstrip("px)"))
    return left + float(element._style["width"].rstrip("px"))


def ending_on_saturday() -> Project:
    """日ごとの担当のタスク。完了 10/10(土)12:00 は、元も今も同じ。開始だけ元は 1 日遅い。"""
    from projectapp.models import Assignee, Member

    task = Task(
        "設計",
        planned_start=datetime(2026, 10, 5, 9),
        planned_end=datetime(2026, 10, 10, 12),
        planned_end_manual=True,
        assignees=[Assignee("田中")],
        weekly_crew=[[Assignee("田中")]],
        daily_crew={0: [[Assignee("田中")]] * 7},
    )
    project = Project(
        "demo",
        base_date=date(2026, 10, 5),
        members=[Member("田中")],
        sections=[Section("開発", [task])],
    )
    project.baseline = Baseline(
        datetime(2026, 12, 1, 10, 30),
        {task.id: BaselineSpan(datetime(2026, 10, 6, 9), datetime(2026, 10, 10, 12))},
    )
    return project


async def test_a_daily_crew_baseline_bar_ends_with_the_current_bar(
    user: User,
) -> None:
    """今の棒を休み明けまで伸ばすタスクは、元の棒も同じだけ伸ばす(完了が同じなら右端もそろう)。"""
    mount(ending_on_saturday())
    await user.open("/")
    await user.should_see(marker="baseline-0-0")
    await user.should_see("(完了は同じ)")
    now_bar = user.find(marker="bar-0-0").elements.pop()
    base_bar = user.find(marker="baseline-0-0").elements.pop()
    assert right_edge(base_bar) == right_edge(now_bar)


async def test_an_unscheduled_task_still_shows_its_baseline_bar(user: User) -> None:
    """今の開始が決まらないタスクは、今の棒を描かず、元の棒だけを出す(差の日数は出さない)。"""
    project = moved()
    task = project.sections[0].tasks[0]
    task.planned_start = None
    task.planned_end = None
    mount(project)
    await user.open("/")
    await user.should_see(marker="baseline-0-0")
    await user.should_not_see(marker="bar-0-0")
    await user.should_see("元の計画 10/05〜10/07")
    await user.should_not_see("今は完了が")


async def test_saving_a_baseline_turns_the_toggle_back_on(
    user: User, tmp_path: Path
) -> None:
    view = await open_with(user, tmp_path, moved())
    with view.client:
        view.gantt.set_show_baseline(False)
        view.clear_baseline()
    user.find(marker="confirm-ok").click()
    with view.client:
        view.save_baseline()
    assert view.gantt.show_baseline is True


async def test_opening_another_project_turns_the_toggle_back_on(
    user: User, tmp_path: Path
) -> None:
    view = await open_with(user, tmp_path, moved())
    with view.client:
        view.gantt.set_show_baseline(False)
        view.show_project(moved(), None)
    assert view.gantt.show_baseline is True
