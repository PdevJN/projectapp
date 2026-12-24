"""詳細検索: プロジェクト参照の参照先の中のタスク名で、参照行を見つける(要望 120)。NiceGUI に依存しない。

検索を実行したときだけ参照先を読む(読み込みは`ReferenceResolver`が内容のハッシュで使い回す)。方式(常に最新・
スナップショット)に関わらず、参照先の最新の内容を探す。参照先の参照行は名前だけを見て、たどらない(1 段のみ)。"""

from dataclasses import dataclass, field

from projectapp.models import Project, Status, TaskKind
from projectapp.reference import ReferenceResolver

SEARCH_LIMIT = 200  # 結果の件数の上限(超えた分は件数だけ数える)


@dataclass(frozen=True)
class ReferenceHit:
    row_id: str  # このプロジェクトの参照行の id(押したとき、この行の参照先を開く)
    row_name: str  # 参照行の名前
    ref_project: str  # 参照先のプロジェクトの名前
    task_name: str  # 参照先の中で見つかったタスクの名前
    status: Status  # そのタスクの状態
    kind: TaskKind  # そのタスクの種類
    task_id: str  # そのタスクの id
    position: int  # 参照先での並び順(id のない古いファイルで、同じ名前を見分ける)


@dataclass(frozen=True)
class ReferenceSearch:
    hits: list[ReferenceHit] = field(default_factory=list)  # 上限までの結果
    more: int = 0  # 上限を超えた件数
    unreadable: list[str] = field(
        default_factory=list
    )  # 見つからない・読めない参照先の名前(重複なし・初出の順)


def search_references(
    project: Project,
    resolver: ReferenceResolver,
    query: str,
    limit: int = SEARCH_LIMIT,
) -> ReferenceSearch:
    """参照先の中のタスク名に、検索語が合う参照行と、そのタスク。検索欄と同じく、前後の空白を除いた部分一致で、
    大文字小文字を区別しない。並びは参照行の表示順で、同じ参照行の中は参照先での並び順。自分自身への参照は飛ばす。"""
    needle = query.strip().casefold()
    if not needle:
        return ReferenceSearch()
    hits: list[ReferenceHit] = []
    more = 0
    unreadable: list[str] = []
    for row in project.all_tasks():
        if row.kind is not TaskKind.REFERENCE or row.ref_project == project.name:
            continue
        target, _ = resolver.project(row.ref_project)
        if target is None:
            if row.ref_project not in unreadable:
                unreadable.append(row.ref_project)
            continue
        for position, task in enumerate(target.all_tasks()):
            if needle not in task.name.casefold():
                continue
            if len(hits) >= limit:
                more += 1
                continue
            hits.append(
                ReferenceHit(
                    row.id,
                    row.name,
                    row.ref_project,
                    task.name,
                    task.status,
                    task.kind,
                    task.id,
                    position,
                )
            )
    return ReferenceSearch(hits, more, unreadable)


def find_hit(project: Project, hit: ReferenceHit) -> str | None:
    """開いた参照先の中の、見つけたタスクの id。id のない古いファイルは読むたびに id が変わるので、
    id で見つからなければ、同じ並び順にある同じ名前のタスクとする。どちらもなければ None。"""
    tasks = project.all_tasks()
    if any(task.id == hit.task_id for task in tasks):
        return hit.task_id
    if hit.position < len(tasks) and tasks[hit.position].name == hit.task_name:
        return tasks[hit.position].id
    return None
