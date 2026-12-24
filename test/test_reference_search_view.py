"""詳細検索のダイアログと、ガントチャートからの入口(要望 120)。"""

from datetime import datetime
from pathlib import Path

import pytest
from nicegui import ui
from nicegui.testing import User

from projectapp.models import (
    Project,
    ReferenceMode,
    Section,
    Status,
    Task,
    TaskKind,
)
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


def search_and_open(user: User, word: str, hit: int) -> None:
    user.find(marker="search-detail").click()
    user.find(marker="ref-search-query").type(word)
    user.find(marker="ref-search-run").click()
    user.find(marker=f"ref-search-hit-{hit}").click()


def setup_same_names(tmp_path: Path) -> None:
    save_project(
        Project(
            "基盤",
            tasks=[Task("設計", id="a"), Task("画面", id="p")],
            sections=[Section("後半", tasks=[Task("設計", id="b")])],
        ),
        tmp_path,
    )
    ref = Task("基盤開発", id="ref", kind=TaskKind.REFERENCE, ref_project="基盤")
    save_project(Project("本体", tasks=[ref]), tmp_path)


async def test_opening_a_hit_selects_and_reveals_that_task_without_filtering(
    user: User, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup_same_names(tmp_path)
    view = await open_view(user, tmp_path)
    revealed: list[str] = []
    monkeypatch.setattr(view.gantt, "reveal_task", revealed.append)
    search_and_open(user, "設計", 1)
    assert view.current_name() == "基盤"
    assert revealed == ["b"]
    assert view.gantt.selected_ids() == ["b"]  # 同じ名前のもう 1 件は選ばない
    assert not view.gantt.task_filter.active


async def test_a_plain_click_on_the_reference_does_not_select_a_task(
    user: User, tmp_path: Path
) -> None:
    setup_same_names(tmp_path)
    view = await open_view(user, tmp_path)
    search_and_open(user, "設計", 0)
    with view.client:
        view.return_to_origin()
        assert view.gantt.selected_ids() == []
        view.open_reference("ref")
    assert view.current_name() == "基盤"
    assert view.gantt.selected_ids() == []


async def test_the_found_task_is_selected_after_the_unsaved_dialog(
    user: User, tmp_path: Path
) -> None:
    setup_same_names(tmp_path)
    view = await open_view(user, tmp_path)
    with view.client:
        view.save_task((), None, Task("作業"))
    search_and_open(user, "設計", 1)
    assert view.current_name() == "本体"
    user.find(marker="unsaved-save").click()
    assert view.current_name() == "基盤"
    assert view.gantt.selected_ids() == ["b"]


async def test_a_task_gone_since_the_search_is_told(user: User, tmp_path: Path) -> None:
    setup_same_names(tmp_path)
    view = await open_view(user, tmp_path)
    user.find(marker="search-detail").click()
    user.find(marker="ref-search-query").type("設計")
    user.find(marker="ref-search-run").click()
    save_project(Project("基盤", tasks=[Task("別の作業")]), tmp_path)
    user.find(marker="ref-search-hit-1").click()
    assert view.current_name() == "基盤"
    await user.should_see("「設計」が見つかりません")
    assert view.gantt.selected_ids() == []
