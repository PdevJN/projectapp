"""詳細検索: プロジェクト参照の参照先の中のタスク名(要望 120)。"""

from datetime import datetime
from pathlib import Path

from projectapp.models import Project, Section, Status, Task, TaskKind
from projectapp.reference import ReferenceResolver
from projectapp.reference_search import find_hit, search_references
from projectapp.storage import save_project


def resolver(folder: Path) -> ReferenceResolver:
    return ReferenceResolver(lambda: folder, lambda: {})


def ref(name: str, target: str, id: str) -> Task:
    return Task(name, id=id, kind=TaskKind.REFERENCE, ref_project=target)


def save_targets(folder: Path) -> None:
    save_project(
        Project(
            "基盤",
            tasks=[
                Task("API 設計", status=Status.RUNNING),
                Task("画面", kind=TaskKind.SUMMARY, children=["child"]),
                Task("一覧", id="child"),
                Task("api の試験", status=Status.DONE),
                Task(
                    "リリース",
                    kind=TaskKind.CHECKPOINT,
                    deadline=datetime(2026, 12, 25, 18),
                ),
                ref("外部 API", "外部", "nested"),  # 参照行の名前は見るが、たどらない
            ],
        ),
        folder,
    )
    save_project(Project("外部", tasks=[Task("API 連携")]), folder)
    save_project(Project("画面", tasks=[Task("一覧の API")]), folder)


def test_tasks_inside_the_targets_are_found_case_insensitively(tmp_path: Path) -> None:
    save_targets(tmp_path)
    project = Project("親", tasks=[ref("基盤の参照", "基盤", "r1")])
    result = search_references(project, resolver(tmp_path), "  Api ")
    assert [(h.row_name, h.task_name, h.status) for h in result.hits] == [
        ("基盤の参照", "API 設計", Status.RUNNING),
        ("基盤の参照", "api の試験", Status.DONE),
        ("基盤の参照", "外部 API", Status.NOT_STARTED),
    ]
    assert result.hits[0].row_id == "r1"
    assert result.more == 0 and result.unreadable == []


def test_summaries_and_checkpoints_are_searched(tmp_path: Path) -> None:
    save_targets(tmp_path)
    project = Project("親", tasks=[ref("基盤の参照", "基盤", "r1")])
    names = [
        h.task_name for h in search_references(project, resolver(tmp_path), "画面").hits
    ]
    assert names == ["画面"]
    names = [
        h.task_name
        for h in search_references(project, resolver(tmp_path), "リリース").hits
    ]
    assert names == ["リリース"]


def test_rows_follow_the_display_order_and_skip_unreadable_targets(
    tmp_path: Path,
) -> None:
    save_targets(tmp_path)
    project = Project(
        "親",
        sections=[Section("前", tasks=[ref("画面の参照", "画面", "r2")])],
        tasks=[ref("ない参照", "ない", "r3"), ref("基盤の参照", "基盤", "r1")],
    )
    result = search_references(project, resolver(tmp_path), "api")
    # 表示順(セクションなしのタスク、続いてセクション)。同じ参照行の中は参照先での並び順
    assert [(h.row_name, h.task_name) for h in result.hits] == [
        ("基盤の参照", "API 設計"),
        ("基盤の参照", "api の試験"),
        ("基盤の参照", "外部 API"),
        ("画面の参照", "一覧の API"),
    ]
    assert result.unreadable == ["ない"]


def test_an_empty_query_finds_nothing(tmp_path: Path) -> None:
    save_targets(tmp_path)
    project = Project("親", tasks=[ref("基盤の参照", "基盤", "r1")])
    result = search_references(project, resolver(tmp_path), "  ")
    assert result.hits == [] and result.more == 0


def test_the_hits_are_capped(tmp_path: Path) -> None:
    save_project(Project("多い", tasks=[Task(f"作業 {n}") for n in range(5)]), tmp_path)
    project = Project("親", tasks=[ref("多い参照", "多い", "r1")])
    result = search_references(project, resolver(tmp_path), "作業", limit=3)
    assert [h.task_name for h in result.hits] == ["作業 0", "作業 1", "作業 2"]
    assert result.more == 2


def test_a_reference_to_itself_is_skipped(tmp_path: Path) -> None:
    save_project(Project("親", tasks=[Task("API")]), tmp_path)
    project = Project("親", tasks=[ref("自分", "親", "r1")])
    assert search_references(project, resolver(tmp_path), "api").hits == []


def test_a_hit_is_found_again_by_id_even_when_moved_or_renamed(tmp_path: Path) -> None:
    same = [Task("設計", id="a"), Task("設計", id="b")]
    save_project(Project("基盤", tasks=same), tmp_path)
    project = Project("親", tasks=[ref("基盤の参照", "基盤", "r1")])
    second = search_references(project, resolver(tmp_path), "設計").hits[1]
    assert find_hit(Project("基盤", tasks=same), second) == "b"
    moved = [Task("詳細設計", id="b"), Task("設計", id="a")]
    assert find_hit(Project("基盤", tasks=moved), second) == "b"


def test_a_hit_without_a_stable_id_is_found_by_position_and_name(
    tmp_path: Path,
) -> None:
    save_project(Project("基盤", tasks=[Task("設計"), Task("設計")]), tmp_path)
    project = Project("親", tasks=[ref("基盤の参照", "基盤", "r1")])
    second = search_references(project, resolver(tmp_path), "設計").hits[1]
    # id のない古いファイルは、読むたびに新しい id が振られる
    reloaded = [Task("設計", id="x"), Task("設計", id="y")]
    assert find_hit(Project("基盤", tasks=reloaded), second) == "y"
    assert find_hit(Project("基盤", tasks=[Task("設計")]), second) is None
    assert find_hit(Project("基盤", tasks=[Task("甲"), Task("乙")]), second) is None
