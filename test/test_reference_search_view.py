"""詳細検索のダイアログと、ガントチャートからの入口(要望 120)。"""

from datetime import datetime
from pathlib import Path

from nicegui import ui
from nicegui.testing import User

from projectapp.models import Project, ReferenceMode, Status, Task, TaskKind
from projectapp.storage import save_project
from projectapp.views import MainView
from test_views import mount_capturing


def setup(tmp_path: Path, mode: ReferenceMode = ReferenceMode.LIVE) -> None:
    save_project(
        Project(
            "基盤",
            tasks=[
                Task("API 設計", status=Status.RUNNING),
                Task("画面", planned_start=datetime(2026, 10, 5, 9)),
            ],
        ),
        tmp_path,
    )
    ref = Task("基盤開発", id="ref", kind=TaskKind.REFERENCE, ref_project="基盤")
    save_project(Project("本体", reference_mode=mode, tasks=[ref]), tmp_path)


async def open_view(user: User, tmp_path: Path) -> MainView:
    views: list[MainView] = []
    mount_capturing(tmp_path, views)
    await user.open("/")
    view = views[0]
    with view.client:
        view.request_open("本体")
    return view


async def test_the_detail_search_finds_a_task_inside_the_target_and_opens_it(
    user: User, tmp_path: Path
) -> None:
    setup(tmp_path)
    view = await open_view(user, tmp_path)
    user.find(marker="search-detail").click()
    user.find(marker="ref-search-query").type("api")
    user.find(marker="ref-search-run").click()
    await user.should_see("基盤開発 › API 設計")
    await user.should_not_see(marker="ref-search-empty")
    user.find(marker="ref-search-hit-0").click()
    assert view.current_name() == "基盤"
    assert view.origin == "本体"  # 元のプロジェクトへ戻るリンクも出る


async def test_the_detail_search_says_nothing_was_found(
    user: User, tmp_path: Path
) -> None:
    setup(tmp_path)
    await open_view(user, tmp_path)
    user.find(marker="search-detail").click()
    user.find(marker="ref-search-query").type("ない語")
    user.find(marker="ref-search-run").click()
    await user.should_see(marker="ref-search-empty")


async def test_the_search_box_word_is_searched_right_away(
    user: User, tmp_path: Path
) -> None:
    setup(tmp_path, ReferenceMode.SNAPSHOT)
    view = await open_view(user, tmp_path)
    with view.client:
        view.gantt.search_input.set_value("画面")  # type: ignore[union-attr]
    user.find(marker="search-detail").click()
    await user.should_see("基盤開発 › 画面")
    note = user.find(marker="ref-search-note").elements.pop()
    assert isinstance(note, ui.label) and "最新の内容を検索しました" in note.text


async def test_a_project_without_references_is_told_so(
    user: User, tmp_path: Path
) -> None:
    save_project(Project("本体", tasks=[Task("作業")]), tmp_path)
    await open_view(user, tmp_path)
    user.find(marker="search-detail").click()
    await user.should_see("プロジェクト参照の行がありません")
    await user.should_not_see(marker="ref-search-query")
