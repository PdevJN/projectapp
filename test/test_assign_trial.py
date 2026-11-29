from datetime import date, datetime, timedelta

from projectapp.assign_trial import (
    CellPlan,
    addable_tasks,
    apply_trial,
    is_assignable,
    is_dirty,
    start_trial,
    trial_project,
    trials_assignee_names,
    trials_hidden_ids,
    trials_load_period,
    trials_project,
)
from projectapp.dashboard import Period
from projectapp.models import (
    Assignee,
    Member,
    Project,
    Section,
    Status,
    Task,
    TaskKind,
)


def project() -> Project:
    return Project(
        "demo",
        base_date=date(2026, 10, 5),
        members=[Member("田中", 1.0)],
        sections=[Section("開発", [Task("設計", id="a", effort_hours=8.0)])],
        tasks=[Task("直下", id="t")],
    )


def test_start_trial_copies_the_task() -> None:
    task = Task("設計", id="a")
    trial = start_trial(task)
    assert trial.task == task and trial.task is not task
    assert trial.original is not trial.task


def test_is_dirty_only_when_the_copy_differs() -> None:
    trial = start_trial(Task("設計", id="a"))
    assert is_dirty(trial) is False
    trial.task.assignees = [Assignee("田中")]
    assert is_dirty(trial) is True


def test_is_assignable_excludes_non_normal_and_done_tasks() -> None:
    assert is_assignable(Task("通常", id="a")) is True
    assert is_assignable(Task("実行中", id="b", status=Status.RUNNING)) is True
    assert is_assignable(Task("終了", id="c", status=Status.DONE)) is False
    for kind in (TaskKind.CHECKPOINT, TaskKind.REFERENCE, TaskKind.SUMMARY):
        assert is_assignable(Task("x", id="d", kind=kind)) is False


def test_trial_project_holds_only_the_one_task_and_keeps_the_original_project() -> None:
    base = project()
    trial = start_trial(base.task_map()["a"])
    copy = trial_project(base, trial)
    assert [t.id for t in copy.all_tasks()] == ["a"]
    assert copy.members == base.members and copy.base_date == base.base_date
    assert sorted(t.id for t in base.all_tasks()) == ["a", "t"]  # 元は変えない


def test_apply_trial_writes_the_copy_back_to_the_same_task() -> None:
    base = project()
    trial = start_trial(base.task_map()["a"])
    trial.task.name = "詳細設計"
    assert apply_trial(base, trial) is True
    assert base.task_map()["a"].name == "詳細設計"


def test_apply_trial_returns_false_when_the_task_is_gone() -> None:
    base = project()
    trial = start_trial(base.task_map()["a"])
    base.sections[0].tasks.clear()
    assert apply_trial(base, trial) is False


def test_trial_project_keeps_predecessors_so_the_schedule_matches_the_main_chart() -> (
    None
):
    from projectapp.assign_trial import hidden_ids
    from projectapp.timeline import Schedule

    first = Task(
        "先行", id="a", planned_start=datetime(2026, 11, 16, 9), effort_hours=16
    )
    second = Task("後続", id="b", effort_hours=8, predecessors=["a"])
    base = Project(
        "p", base_date=date(2026, 11, 16), sections=[Section("s", [first, second])]
    )
    trial = start_trial(base.task_map()["b"])
    copy = trial_project(base, trial)
    full = Schedule(base, {})
    part = Schedule(copy, {})
    mine = copy.task_map()["b"]
    assert (part.start(mine), part.end(mine)) == (full.start(second), full.end(second))
    assert hidden_ids(base, trial) == frozenset(
        {"a"}
    )  # 先行は日程のために持つだけで、描かない


def test_team_groups_list_teams_in_order_then_no_team() -> None:
    from projectapp.assign_trial import NO_TEAM, team_groups
    from projectapp.models import Membership, Team

    dev, ops = Team("開発", id="t1"), Team("運用", id="t2")
    members = [
        Member("田中", 1.0, teams=[Membership("t1")]),
        Member("佐藤", 1.0, teams=[Membership("t1", 50), Membership("t2", 50)]),
        Member("鈴木", 1.0),
    ]
    project = Project(
        "p", base_date=date(2026, 11, 16), members=members, teams=[dev, ops]
    )
    groups = team_groups(project)
    assert [(g.name, [m.name for m in g.members]) for g in groups] == [
        ("開発", ["田中", "佐藤"]),
        ("運用", ["佐藤"]),
        (NO_TEAM, ["鈴木"]),
    ]


def test_team_groups_skip_empty_teams_and_handle_no_members() -> None:
    from projectapp.assign_trial import team_groups
    from projectapp.models import Team

    assert team_groups(Project("p", base_date=date(2026, 11, 16))) == []
    empty = Project("p", base_date=date(2026, 11, 16), teams=[Team("空", id="t1")])
    assert team_groups(empty) == []


def test_cell_plan_covers_the_task_span_and_the_defined_weeks() -> None:
    from projectapp.assign_trial import cell_plan

    task = Task(
        "t",
        id="a",
        planned_start=datetime(2026, 11, 16, 9),
        planned_end=datetime(2026, 11, 30, 17),
        effort_hours=40,
    )
    project = Project("p", base_date=date(2026, 11, 16), tasks=[task])
    plan = cell_plan(project, task, {})
    assert plan is not None
    assert plan.origin == date(2026, 11, 16) and plan.weeks >= 2
    no_start = Task("n", id="b")
    assert (
        cell_plan(
            Project("p", base_date=date(2026, 11, 16), tasks=[no_start]), no_start, {}
        )
        is None
    )


def chain_project() -> Project:
    return Project(
        "demo",
        base_date=date(2026, 10, 5),
        members=[Member("田中", 1.0)],
        sections=[],
        tasks=[
            Task("前", id="p", effort_hours=8.0),
            Task("一", id="a", predecessors=["p"]),
            Task("二", id="b", predecessors=["a"]),
            Task("別", id="c"),
        ],
    )


def test_trials_project_holds_every_trial_task_and_their_predecessors_once() -> None:
    base = chain_project()
    tasks = base.task_map()
    trials = [start_trial(tasks["a"]), start_trial(tasks["b"])]
    copy = trials_project(base, trials)
    ids = sorted(t.id for t in copy.all_tasks())
    assert ids == ["a", "b", "p"]  # a は試算でもあり b の先行でもあるが、1 件だけ
    assert trials_hidden_ids(base, trials) == frozenset({"p"})
    assert sorted(t.id for t in base.all_tasks()) == ["a", "b", "c", "p"]


def test_trials_project_uses_each_trials_copy_not_the_originals() -> None:
    base = chain_project()
    trial = start_trial(base.task_map()["a"])
    trial.task.assignees = [Assignee("田中")]
    copy = trials_project(base, [trial])
    assert [x.name for x in copy.task_map()["a"].assignees] == ["田中"]
    assert base.task_map()["a"].assignees == []


def test_trial_project_is_the_single_trial_case_of_trials_project() -> None:
    base = chain_project()
    trial = start_trial(base.task_map()["b"])
    assert trial_project(base, trial) == trials_project(base, [trial])


def test_addable_tasks_skips_trial_done_and_non_normal_tasks() -> None:
    proj = Project(
        "demo",
        tasks=[
            Task("設計", id="a"),
            Task("実装", id="b"),
            Task("終了済み", id="c", status=Status.DONE),
            Task("節目", id="d", kind=TaskKind.CHECKPOINT),
        ],
    )
    trials = {"a": start_trial(proj.tasks[0])}
    assert [t.id for t in addable_tasks(proj, trials)] == ["b"]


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
