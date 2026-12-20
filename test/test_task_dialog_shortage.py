"""タスクのダイアログの、割り当ての不足の行(要望 158)。"""

from datetime import datetime, time

from nicegui import ui
from nicegui.testing import User

from projectapp.models import Assignee, Member, Project, Task
from projectapp.task_dialog import open_task_dialog

NOW = datetime(2026, 10, 5, 9, 0)  # 月曜
TANAKA = Member("田中", 1.0)


def project_of() -> Project:
    return Project("p", daily_hours=8.0, work_start=time(9, 0), members=[TANAKA])


def task_of(**changes: object) -> Task:
    values: dict[str, object] = {
        "planned_start": datetime(2026, 10, 5, 9, 0),
        "deadline": datetime(2026, 10, 9, 17, 0),  # 金曜の終業。5 日 × 8h = 40h
        "effort_hours": 40.0,
        "assignees": [Assignee("田中", 0.5)],
    }
    values.update(changes)
    return Task("設計", **values)  # type: ignore[arg-type]


def mount(task: Task | None, project: Project | None) -> None:
    @ui.page("/")
    def index() -> None:
        ui.button(
            "open",
            on_click=lambda: open_task_dialog(
                task,
                lambda _t: None,
                work_start=time(9, 0),
                daily_hours=8.0,
                holidays={},
                members=[TANAKA],
                now=lambda: NOW,
                project=project,
            ),
        )


async def open_dialog(user: User) -> None:
    await user.open("/")
    user.find("open").click()


def text_of(user: User) -> str:
    """不足の行の文字(見えているときだけ見つかる)。"""
    return user.find(marker="task-shortage").elements.pop().text  # type: ignore[attr-defined]


async def test_the_shortage_follows_the_allocation(user: User) -> None:
    mount(task_of(), project_of())
    await open_dialog(user)
    await user.should_see(marker="task-shortage")
    # 残り 40h、稼働 5 日 × 8h × 50% = 20h
    assert text_of(user) == "締切 10/09 まで: あと 20.0h 足りません(約 0.5 人)"
    with user.client:
        user.find(marker="task-allocation").elements.pop().set_value(100)
    assert text_of(user) == "締切 10/09 まで: ちょうど"
    user.find(marker="task-effort").clear().type("20")
    assert text_of(user) == "締切 10/09 まで: 余裕 20.0h(約 0.5 人)"


async def test_the_shortage_follows_the_deadline(user: User) -> None:
    mount(task_of(), project_of())
    await open_dialog(user)
    user.find(marker="task-deadline-date").clear().type("2026-10-12")
    # 10/12(月)17:00 まで 6 日 × 8h × 50% = 24h
    assert text_of(user) == "締切 10/12 まで: あと 16.0h 足りません(約 0.3 人)"


async def test_the_shortage_hides_without_a_deadline(user: User) -> None:
    mount(task_of(deadline=None), project_of())
    await open_dialog(user)
    await user.should_not_see(marker="task-shortage")


async def test_the_shortage_hides_without_a_project(user: User) -> None:
    mount(task_of(), None)
    await open_dialog(user)
    await user.should_not_see(marker="task-shortage")
