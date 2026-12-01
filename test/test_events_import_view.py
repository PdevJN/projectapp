"""要望 173: セクションを右クリック → イベントに取り込み。"""

from datetime import date, datetime
from pathlib import Path

import httpx2
from nicegui import ui
from nicegui.testing import User

from projectapp.events_import_dialog import open_events_import_dialog
from projectapp.events import SectionSpan
from projectapp.models import Project, Section, Task
from projectapp.views import MainView
from test_gantt import mount_chart


def dated(name: str, start: str, end: str) -> Task:
    return Task(
        name,
        planned_start=datetime.fromisoformat(f"{start}T09:00"),
        planned_end=datetime.fromisoformat(f"{end}T18:00"),
    )


def make_project() -> Project:
    return Project(
        "p",
        base_date=date(2026, 10, 5),
        sections=[
            Section("設計", [dated("a", "2026-10-06", "2026-10-08")]),
            Section("空", [Task("日付なし")]),
        ],
    )


async def test_section_menu_offers_the_events_import(user: User) -> None:
    charts, recorder = mount_chart(make_project())
    await user.open("/")
    charts[0].open_section_menu((0,))
    user.find(marker="section-context-events").click()
    assert recorder.events == [("events_section", ((0,),))]


async def test_dialog_checks_the_clicked_section_and_disables_the_ones_without_period(
    user: User,
) -> None:
    got: list = []
    spans = [
        SectionSpan((0,), "設計", 0, date(2026, 10, 6), date(2026, 10, 8)),
        SectionSpan((0,), "a", 1, date(2026, 10, 6), date(2026, 10, 8), "t1"),
        SectionSpan((1,), "空", 0, None, None),
    ]

    @ui.page("/")
    def index() -> None:
        open_events_import_dialog(
            spans, (0,), lambda paths, closed: got.append((paths, closed))
        )

    await user.open("/")
    first = user.find(marker="events-import-0").elements.pop()
    second = user.find(marker="events-import-2").elements.pop()
    assert first.value is True
    assert second.value is False and not second.enabled
    user.find(marker="events-import-submit").click()
    assert got == [([((0,), None)], set())]


async def test_dialog_passes_the_closed_mark_per_row(user: User) -> None:
    got: list = []
    spans = [
        SectionSpan((0,), "設計", 0, date(2026, 10, 6), date(2026, 10, 8)),
        SectionSpan((0,), "a", 1, date(2026, 10, 6), date(2026, 10, 8), "t1"),
    ]

    @ui.page("/")
    def index() -> None:
        open_events_import_dialog(spans, (0,), lambda paths, closed: got.append(closed))

    await user.open("/")
    assert not user.find(marker="events-import-closed-1").elements.pop().enabled
    user.find(marker="events-import-1").elements.pop().set_value(True)
    user.find(marker="events-import-closed-1").elements.pop().set_value(True)
    user.find(marker="events-import-submit").click()
    assert got == [{((0,), "t1")}]


async def test_submit_is_disabled_when_nothing_is_checked(user: User) -> None:
    spans = [SectionSpan((0,), "設計", 0, date(2026, 10, 6), date(2026, 10, 8))]

    @ui.page("/")
    def index() -> None:
        open_events_import_dialog(spans, (0,), lambda paths, closed: None)

    await user.open("/")
    user.find(marker="events-import-0").elements.pop().set_value(False)
    assert not user.find(marker="events-import-submit").elements.pop().enabled


async def test_view_adds_events_and_undo_removes_them(
    user: User, tmp_path: Path
) -> None:
    views: list[MainView] = []

    @ui.page("/")
    def index() -> None:
        view = MainView(
            tmp_path, httpx2.MockTransport(lambda request: httpx2.Response(200))
        )
        views.append(view)
        view.build()
        view.project = make_project()
        view.mark_clean()
        view.reset_history()
        view.gantt.set_project(view.project)

    await user.open("/")
    view = views[0]
    view.apply_events_import([((0,), None), ((1,), None)], {((0,), None)})
    assert [(e.text, e.color, e.closed) for e in view.project.events] == [
        ("設計", "gray", True)
    ]
    assert view.is_dirty()
    view.undo()
    assert view.project.events == []


async def test_dialog_can_pick_a_single_task(user: User) -> None:
    got: list = []
    spans = [
        SectionSpan((0,), "設計", 0, date(2026, 10, 6), date(2026, 10, 8)),
        SectionSpan((0,), "a", 1, date(2026, 10, 6), date(2026, 10, 8), "t1"),
    ]

    @ui.page("/")
    def index() -> None:
        open_events_import_dialog(spans, (0,), lambda picks, closed: got.append(picks))

    await user.open("/")
    user.find(marker="events-import-0").elements.pop().set_value(False)
    user.find(marker="events-import-1").elements.pop().set_value(True)
    user.find(marker="events-import-submit").click()
    assert got == [[((0,), "t1")]]
