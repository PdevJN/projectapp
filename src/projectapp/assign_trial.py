"""アサイン専用画面(要望 168)の試算の状態。NiceGUI に依存しない純粋関数。

試算は保存しない(ファイル形式は変えない)。開いた時点のタスクのコピーを画面の中で持ち、確定したときだけ
`crew_trial.replace_task`で書き戻す。
"""

from collections.abc import Iterable, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import date, timedelta

from projectapp.crew_trial import replace_task
from projectapp.daily_crew import WEEK_DAYS
from projectapp.dashboard import Period
from projectapp.models import MAX_WEEKS, Member, Project, Status, Task, TaskKind
from projectapp.timeline import Schedule, effective_end, effective_start, week_count


@dataclass
class AssignTrial:
    original: Task  # 開いた時点のタスク(変更の有無を比べる基準)
    task: Task  # 画面の中で編集するコピー


def start_trial(task: Task) -> AssignTrial:
    return AssignTrial(deepcopy(task), deepcopy(task))


def is_dirty(trial: AssignTrial) -> bool:
    return trial.task != trial.original


def is_assignable(task: Task) -> bool:
    """アサインの対象になるタスク: 通常で、終了していないもの。"""
    return task.kind is TaskKind.NORMAL and task.status is not Status.DONE


def addable_tasks(project: Project, trials: Mapping[str, AssignTrial]) -> list[Task]:
    """`タスクを足す`の候補: アサインできて、まだ試算に入っていないタスク。"""
    return [
        task
        for task in project.all_tasks()
        if is_assignable(task) and task.id not in trials
    ]


def trials_hidden_ids(
    project: Project, trials: Sequence[AssignTrial]
) -> frozenset[str]:
    """日程の計算のために複製へ入れる先行タスクの id(たどれる限り。全試算の和集合)。描かない。
    試算のタスク自身は含めない。"""
    tasks = project.task_map()
    own = {trial.task.id for trial in trials}
    found: set[str] = set()
    stack = [pid for trial in trials for pid in trial.task.predecessors]
    while stack:
        pid = stack.pop()
        pred = tasks.get(pid)
        if pid in found or pid in own or pred is None:
            continue
        found.add(pid)
        stack.extend(pred.predecessors)
    return frozenset(found)


def hidden_ids(project: Project, trial: AssignTrial) -> frozenset[str]:
    return trials_hidden_ids(project, [trial])


def trials_project(project: Project, trials: Sequence[AssignTrial]) -> Project:
    """全試算のタスクと、その日程を決める先行タスクだけを持つプロジェクトの複製(ガントチャートの描画用)。

    先行タスクがないと、後続の開始・完了が求まらず、メインと違う描画になる。先行は`trials_hidden_ids`で描かない。
    元は変えない。"""
    copy = deepcopy(project)
    keep = trials_hidden_ids(project, trials)
    others = [task for task in copy.all_tasks() if task.id in keep]
    return replace(
        copy, tasks=[*(deepcopy(t.task) for t in trials), *others], sections=[]
    )


def trial_project(project: Project, trial: AssignTrial) -> Project:
    return trials_project(project, [trial])


def apply_trial(project: Project, trial: AssignTrial) -> bool:
    """試算のコピーを、同じ id のタスクへ書き戻す。タスクがなければ False。"""
    return replace_task(project, deepcopy(trial.task))


NO_TEAM = "チームなし"


@dataclass
class TeamGroup:
    name: str
    members: list[Member]


def team_groups(project: Project) -> list[TeamGroup]:
    """メンバー一覧用: チームの並び順に、所属するメンバー(複数チームの人は各チームに出す)。
    どのチームにも入っていない人は最後に`チームなし`。メンバーのいないチームは出さない。"""
    groups: list[TeamGroup] = []
    for team in project.teams:
        members = [
            m for m in project.members if any(s.team_id == team.id for s in m.teams)
        ]
        if members:
            groups.append(TeamGroup(team.name, members))
    free = [m for m in project.members if not m.teams]
    if free:
        groups.append(TeamGroup(NO_TEAM, free))
    return groups


@dataclass(frozen=True)
class CellPlan:
    origin: date  # 週 0 の最初の日(実効の開始の日)
    weeks: int  # セルの週の数


def cell_plan(
    project: Project, task: Task, holidays: dict[date, str]
) -> CellPlan | None:
    """割り当ての行のセルの原点と週の数。開始日がなければ None(週に分けられない)。"""
    schedule = Schedule(project, holidays)
    start = effective_start(task, project, holidays, schedule)
    if start is None:
        return None
    end = effective_end(task, project, holidays, schedule)
    span = week_count(start, end) if end is not None and end > start else 1
    weeks = min(max(span, len(task.weekly_crew), 1), MAX_WEEKS)
    return CellPlan(start.date(), weeks)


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
