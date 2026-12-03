"""ベースライン(要望 164)のメニュー操作と描画。"""

from datetime import date, datetime
from pathlib import Path

from nicegui.testing import User

from projectapp import clock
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
