import asyncio
from collections.abc import Callable
from dataclasses import replace

import pytest
from types import SimpleNamespace
from datetime import date, datetime, time

from nicegui import events, ui
from nicegui.testing import User

from projectapp.browser import open_url as default_open_url
from projectapp.effortunits import EffortUnit
from projectapp.models import (
    Actual,
    ActualMode,
    Assignee,
    Category,
    ExtraEffort,
    Level,
    Member,
    Membership,
    Parameter,
    Priority,
    RatioLimits,
    Status,
    Task,
    TaskKind,
    TaskUrl,
    Team,
    UrlTemplate,
    WorkDay,
)
from projectapp.forms import ActualTimePolicy
from projectapp.task_dialog import (
    open_detailed_task_dialog,
    open_quick_progress_dialog,
    open_task_dialog,
    open_week_crew_dialog,
)


def mount_dialog(
    task: Task | None,
    saved: list[Task],
    work_start: time = time(9, 0),
    deleted: list[str] | None = None,
    daily_hours: float = 6.5,
    holidays: dict[date, str] | None = None,
    members: list[Member] | None = None,
    actual_mode: ActualMode = ActualMode.SIMPLE,
    link_options: dict[str, str] | None = None,
    finish_of: Callable[[str], datetime | None] | None = None,
    url_templates: list[UrlTemplate] | None = None,
    opened: list[str] | None = None,
    parameters: list[Parameter] | None = None,
    categories: list[Category] | None = None,
    sections: list[str] | None = None,
    on_sections_change: Callable[[list[str]], object] | None = None,
    on_decompose: Callable[[Callable[[], object]], object] | None = None,
    now: Callable[[], datetime] | None = None,
    reference_choices: list[str] | None = None,
    ratio_limits: RatioLimits | None = None,
    teams: list[Team] | None = None,
    actual_time_optional: bool = True,
    assigned: list[Task] | None = None,
) -> None:
    @ui.page("/")
    def index() -> None:
        ui.button(
            "open",
            on_click=lambda: open_task_dialog(
                task,
                saved.append,
                on_save_assign=None if assigned is None else assigned.append,
                work_start=work_start,
                on_delete=None
                if deleted is None
                else lambda: deleted.append("deleted"),
                daily_hours=daily_hours,
                holidays=holidays,
                members=members,
                actual_mode=actual_mode,
                link_options=link_options,
                finish_of=finish_of,
                url_templates=url_templates,
                parameters=parameters,
                ratio_limits=ratio_limits,
                categories=categories,
                sections=sections,
                on_sections_change=on_sections_change,
                on_decompose=on_decompose,
                now=now or datetime.now,
                reference_choices=reference_choices,
                teams=teams,
                actual_time_optional=actual_time_optional,
                open_url=(lambda url: opened.append(url))
                if opened is not None
                else default_open_url,
            ),
        )


async def open_dialog(user: User) -> None:
    await user.open("/")
    user.find("open").click()


@pytest.mark.smoke
async def test_dates_only_fill_the_default_times(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-start-date").type("2026-10-05")
    user.find(marker="task-end-date").type("2026-10-07")
    user.find(marker="task-save").click()
    assert saved[0].planned_start == datetime(2026, 10, 5, 9, 0)
    assert saved[0].planned_end == datetime(2026, 10, 7, 18, 0)


async def test_default_times_follow_the_work_start(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, work_start=time(8, 30))
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-start-date").type("2026-10-05")
    user.find(marker="task-end-date").type("2026-10-07")
    user.find(marker="task-save").click()
    assert saved[0].planned_start == datetime(2026, 10, 5, 8, 30)
    assert saved[0].planned_end == datetime(2026, 10, 7, 17, 30)


async def test_time_inputs_are_hidden_until_the_checkbox_is_checked(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    await user.should_not_see(marker="task-start-time")
    await user.should_not_see(marker="task-end-time")
    user.find(marker="task-start-use-time").click()
    await user.should_see(marker="task-start-time")
    await user.should_not_see(marker="task-end-time")  # 終了は、終了のチェックで出る
    user.find(marker="task-end-use-time").click()
    await user.should_see(marker="task-end-time")


@pytest.mark.smoke
async def test_checked_times_are_used(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-start-date").type("2026-10-05")
    user.find(marker="task-end-date").type("2026-10-07")
    user.find(marker="task-start-use-time").click()
    user.find(marker="task-end-use-time").click()
    user.find(marker="task-start-time").clear().type("10:15")
    user.find(marker="task-end-time").clear().type("16:45")
    user.find(marker="task-save").click()
    assert saved[0].planned_start == datetime(2026, 10, 5, 10, 15)
    assert saved[0].planned_end == datetime(2026, 10, 7, 16, 45)


async def test_unchecking_resets_the_times_to_the_defaults(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-start-date").type("2026-10-05")
    user.find(marker="task-end-date").type("2026-10-07")
    user.find(marker="task-start-use-time").click()
    user.find(marker="task-end-use-time").click()
    user.find(marker="task-start-time").clear().type("10:15")
    user.find(marker="task-end-time").clear().type("16:45")
    user.find(marker="task-start-use-time").click()  # 開始だけ外す
    user.find(marker="task-save").click()
    assert saved[0].planned_start == datetime(2026, 10, 5, 9, 0)  # 開始は補う時刻に戻る
    assert saved[0].planned_end == datetime(2026, 10, 7, 16, 45)  # 終了は変わらない


async def test_a_typed_start_time_is_kept_when_the_checkbox_is_toggled(
    user: User,
) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-start-use-time").click()
    user.find(marker="task-start-time").clear().type("11:00")
    user.find(marker="task-start-use-time").click()  # 外す
    user.find(marker="task-start-use-time").click()  # 入れ直す
    assert user.find(marker="task-start-time").elements.pop().value == "11:00"


async def test_an_existing_end_time_is_kept_when_the_checkbox_is_toggled(
    user: User,
) -> None:
    task = Task(
        "旧",
        planned_start=datetime(2026, 10, 5, 9, 0),
        planned_end=datetime(2026, 10, 5, 15, 30),
    )
    mount_dialog(task, [])
    await open_dialog(user)
    user.find(marker="task-end-use-time").click()  # 外す
    user.find(marker="task-end-use-time").click()  # 入れ直す
    assert user.find(marker="task-end-time").elements.pop().value == "15:30"


async def test_unchecked_end_is_saved_with_the_default_time_even_if_a_time_was_typed(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-start-date").type("2026-10-05")
    user.find(marker="task-end-date").type("2026-10-07")
    user.find(marker="task-end-use-time").click()
    user.find(marker="task-end-time").clear().type("16:45")
    user.find(marker="task-end-use-time").click()  # 外す: 値は残るが、保存には使わない
    user.find(marker="task-save").click()
    assert saved[0].planned_end == datetime(2026, 10, 7, 18, 0)


async def test_a_hidden_time_left_behind_is_not_a_change(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-start-use-time").click()
    user.find(marker="task-start-time").clear().type("11:00")
    user.find(marker="task-start-use-time").click()  # 外す
    user.find(marker="task-cancel").click()
    assert dialog_of(user).value is False


async def test_only_the_start_time_can_be_specified(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-start-date").type("2026-10-05")
    user.find(marker="task-end-date").type("2026-10-07")
    user.find(marker="task-start-use-time").click()
    user.find(marker="task-start-time").clear().type("10:15")
    user.find(marker="task-save").click()
    assert saved[0].planned_start == datetime(2026, 10, 5, 10, 15)
    assert saved[0].planned_end == datetime(2026, 10, 7, 18, 0)  # 終了は補う時刻のまま


async def test_only_the_end_time_can_be_specified(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-start-date").type("2026-10-05")
    user.find(marker="task-end-date").type("2026-10-07")
    user.find(marker="task-end-use-time").click()
    user.find(marker="task-end-time").clear().type("16:45")
    user.find(marker="task-save").click()
    assert saved[0].planned_start == datetime(2026, 10, 5, 9, 0)  # 開始は補う時刻のまま
    assert saved[0].planned_end == datetime(2026, 10, 7, 16, 45)


async def test_a_task_with_non_default_times_opens_with_the_times_shown(
    user: User,
) -> None:
    task = Task(
        "既存",
        planned_start=datetime(2026, 10, 5, 10, 15),
        planned_end=datetime(2026, 10, 7, 16, 45),
    )
    mount_dialog(task, [])
    await open_dialog(user)
    await user.should_see(marker="task-start-time")
    await user.should_see(marker="task-end-time")
    assert user.find(marker="task-start-time").elements.pop().value == "10:15"
    assert user.find(marker="task-end-time").elements.pop().value == "16:45"


async def test_a_task_with_default_times_opens_with_the_times_hidden(
    user: User,
) -> None:
    task = Task(
        "既存",
        planned_start=datetime(2026, 10, 5, 9, 0),
        planned_end=datetime(2026, 10, 7, 18, 0),
    )
    mount_dialog(task, [])
    await open_dialog(user)
    await user.should_not_see(marker="task-start-time")
    await user.should_not_see(marker="task-end-time")


async def test_an_automatic_end_shows_only_the_end_time(user: User) -> None:
    # 開始は始業時刻のままなので、時刻入力が出るのは終了側だけ
    task = Task(
        "旧",
        planned_start=datetime(2026, 10, 5, 9, 0),
        planned_end=datetime(2026, 10, 5, 15, 30),
    )
    mount_dialog(task, [])
    await open_dialog(user)
    await user.should_not_see(marker="task-start-time")
    await user.should_see(marker="task-end-time")


async def test_an_automatic_end_is_kept_when_nothing_is_edited(user: User) -> None:
    # 工数から算出された終了(15:30)は補う終了(18:00)と違うので、時刻を出した状態で開く
    saved: list[Task] = []
    task = Task(
        "旧",
        planned_start=datetime(2026, 10, 5, 9, 0),
        planned_end=datetime(2026, 10, 5, 15, 30),
        effort_hours=0.0,
    )
    mount_dialog(task, saved)
    await open_dialog(user)
    await user.should_see(marker="task-end-time")
    user.find(marker="task-save").click()
    assert saved[0].planned_end == datetime(2026, 10, 5, 15, 30)


async def test_checked_but_empty_time_is_rejected(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-start-date").type("2026-10-05")
    user.find(marker="task-start-use-time").click()
    user.find(marker="task-start-time").clear()
    user.find(marker="task-save").click()
    await user.should_see("時刻の形式が正しくありません")
    assert saved == []


@pytest.mark.smoke
async def test_an_end_date_before_the_start_date_is_rejected(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-start-date").type("2026-10-07")
    user.find(marker="task-end-date").type("2026-10-05")
    user.find(marker="task-save").click()
    await user.should_see("完了予定は開始予定以降の日時にしてください")
    assert saved == []


async def test_an_impossible_date_is_rejected(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-start-date").type("2026-13-45")
    user.find(marker="task-save").click()
    await user.should_see("日時の形式が正しくありません")
    assert saved == []


async def test_clearing_the_end_date_saves_an_empty_end(user: User) -> None:
    saved: list[Task] = []
    task = Task(
        "既存",
        planned_start=datetime(2026, 10, 5, 9, 0),
        planned_end=datetime(2026, 10, 7, 18, 0),
    )
    mount_dialog(task, saved)
    await open_dialog(user)
    user.find(marker="task-end-date").clear()
    user.find(marker="task-save").click()
    assert saved[0].planned_end is None


async def test_start_and_end_are_side_by_side(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    # 日付の入力は、側ごとの列の中の「編集用の入れ物」の、「日付と時刻の行」に入っている
    start_column = (
        user.find(marker="task-start-date")
        .elements.pop()
        .parent_slot.parent.parent_slot.parent.parent_slot.parent
    )
    end_column = (
        user.find(marker="task-end-date")
        .elements.pop()
        .parent_slot.parent.parent_slot.parent.parent_slot.parent
    )
    assert start_column is not end_column
    assert start_column.parent_slot.parent is end_column.parent_slot.parent
    assert isinstance(start_column.parent_slot.parent, ui.row)


async def test_date_picker_and_field_stay_in_sync(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="open-start-date-picker").click()
    picker = user.find(marker="start-date-picker").elements.pop()
    field = user.find(marker="task-start-date").elements.pop()
    with user.client:
        picker.set_value("2026-10-09")
    assert field.value == "2026-10-09"
    user.find(marker="task-start-date").clear().type("2026-10-12")
    assert picker.value == "2026-10-12"


async def test_time_picker_and_field_stay_in_sync(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-end-use-time").click()
    user.find(marker="open-end-time-picker").click()
    picker = user.find(marker="end-time-picker").elements.pop()
    field = user.find(marker="task-end-time").elements.pop()
    assert picker.value == "18:00"
    with user.client:
        picker.set_value("15:30")
    assert field.value == "15:30"


def dialog_of(user: User) -> ui.dialog:
    """画面にある、タスク編集ダイアログ(`persistent` なダイアログ)。"""
    return next(
        e
        for e in user.client.elements.values()
        if isinstance(e, ui.dialog) and e.props.get("persistent")
    )


def confirm_dialog_of(user: User) -> ui.dialog:
    """閉じる確認のダイアログ(「保存」ボタンを含むダイアログ)。"""
    element = user.find(marker="close-save").elements.pop()
    while not isinstance(element, ui.dialog):
        element = element.parent_slot.parent
    return element


def escape_listener_id(dialog: ui.dialog) -> str:
    """ダイアログの ESC を受けるリスナー。persistent の Quasar は escapeKey を送らないので、keydown で受ける。"""
    return next(
        i
        for i, listener in dialog._event_listeners.items()
        if listener.type == "keydown"
    )


def press_escape(dialog: ui.dialog) -> None:
    dialog._handle_event({"listener_id": escape_listener_id(dialog), "args": {}})


async def test_the_dialog_is_persistent_and_listens_for_escape_as_a_keydown(
    user: User,
) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    dialog = dialog_of(user)
    assert dialog.props.get("persistent") is True
    # Quasar は、persistent のダイアログでは escapeKey を送らず、ゆらすだけ(実機で ESC が効かなかった)
    assert "escapeKey" not in {
        listener.type for listener in dialog._event_listeners.values()
    }
    assert "Escape" in (
        dialog._event_listeners[escape_listener_id(dialog)].js_handler or ""
    )


async def test_escape_without_changes_closes_the_dialog(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    press_escape(dialog_of(user))
    assert dialog_of(user).value is False
    assert confirm_dialog_of(user).value is False


async def test_escape_with_changes_asks_first(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    press_escape(dialog_of(user))
    assert confirm_dialog_of(user).value is True
    assert dialog_of(user).value is True
    assert saved == []


def test_the_escape_handler_ignores_other_keys_and_composition():
    import json
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path

    from projectapp.task_dialog import ESCAPE_KEYDOWN_JS

    node = shutil.which("node")
    if node is None:
        pytest.skip("node がないので JS の動作を確かめない")
    script = (
        "let emitted = 0; const emit = () => { emitted += 1; };"
        f"const handler = {ESCAPE_KEYDOWN_JS};"
        "const run = (e) => { emitted = 0; handler({ ...e, stopPropagation() {} }); return emitted; };"
        "console.log(JSON.stringify({"
        " esc: run({ code: 'Escape', isComposing: false }),"
        " ime: run({ code: 'Escape', key: 'Process', keyCode: 229, isComposing: false }),"
        " composing: run({ code: 'Escape', isComposing: true }),"
        " other: run({ code: 'KeyA', isComposing: false }) }));"
    )
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "escape.js"
        path.write_text(script)
        run = subprocess.run([node, str(path)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout) == {
        "esc": 1,
        "ime": 1,
        "composing": 0,
        "other": 0,
    }  # 変換中の ESC は、変換の取り消し


def test_the_escape_handler_stops_the_keydown_so_quasar_does_not_close_the_confirm_on_keyup():
    """ESC の keydown で確認ダイアログを開くと、同じ ESC の keyup を Quasar が受けて、開いたばかりの確認ダイアログを閉じる
    (Quasar は window の keydown で ESC の印を付け、keyup で一番上のダイアログへ伝える)。印を付けさせないため、伝播を止める。"""
    import json
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path

    from projectapp.task_dialog import ESCAPE_KEYDOWN_JS

    node = shutil.which("node")
    if node is None:
        pytest.skip("node がないので JS の動作を確かめない")
    script = (
        "let emitted = 0; const emit = () => { emitted += 1; };"
        f"const handler = {ESCAPE_KEYDOWN_JS};"
        "const run = (init) => { emitted = 0; let stopped = 0;"
        " handler({ ...init, stopPropagation() { stopped += 1; } }); return { emitted, stopped }; };"
        "console.log(JSON.stringify({"
        " esc: run({ code: 'Escape', isComposing: false }),"
        " composing: run({ code: 'Escape', isComposing: true }),"
        " other: run({ code: 'KeyA', isComposing: false }) }));"
    )
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "escape.js"
        path.write_text(script)
        run = subprocess.run([node, str(path)], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout) == {
        "esc": {"emitted": 1, "stopped": 1},
        "composing": {
            "emitted": 0,
            "stopped": 0,
        },  # 変換の取り消しの ESC は、Quasar に任せる
        "other": {"emitted": 0, "stopped": 0},
    }


async def test_cancel_without_changes_closes_without_asking(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-cancel").click()
    assert dialog_of(user).value is False
    assert confirm_dialog_of(user).value is False


async def test_cancel_with_changes_asks_first(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-cancel").click()
    assert confirm_dialog_of(user).value is True
    assert dialog_of(user).value is True
    assert saved == []


async def test_close_confirm_save_saves_and_closes(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-cancel").click()
    user.find(marker="close-save").click()
    assert [t.name for t in saved] == ["設計"]
    assert dialog_of(user).value is False


async def test_close_confirm_discard_closes_without_saving(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-cancel").click()
    user.find(marker="close-discard").click()
    assert saved == []
    assert dialog_of(user).value is False


async def test_close_confirm_back_keeps_the_dialog_and_the_input(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-cancel").click()
    user.find(marker="close-back").click()
    assert dialog_of(user).value is True
    assert user.find(marker="task-name").elements.pop().value == "設計"


async def test_close_confirm_save_with_an_invalid_input_shows_the_error_and_stays(
    user: User,
) -> None:
    # 名前を空にしたまま「保存」を選ぶ: エラーを出して、編集ダイアログに入力を残す
    saved: list[Task] = []
    mount_dialog(Task("既存", effort_hours=2.0), saved)
    await open_dialog(user)
    user.find(marker="task-name").clear()
    user.find(marker="task-cancel").click()
    user.find(marker="close-save").click()
    await user.should_see("名前を入力してください")
    assert dialog_of(user).value is True
    assert saved == []


async def test_changing_only_the_checkbox_is_not_a_change(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-start-use-time").click()
    user.find(marker="task-end-use-time").click()
    user.find(marker="task-cancel").click()
    assert dialog_of(user).value is False


async def test_changing_a_date_counts_as_a_change(user: User) -> None:
    task = Task(
        "既存",
        planned_start=datetime(2026, 10, 5, 9, 0),
        planned_end=datetime(2026, 10, 7, 18, 0),
    )
    mount_dialog(task, [])
    await open_dialog(user)
    user.find(marker="task-end-date").clear().type("2026-10-08")
    user.find(marker="task-cancel").click()
    await user.should_see(marker="close-save")


async def test_priority_changes_count_as_changes(user: User) -> None:
    mount_dialog(Task("既存"), [])
    await open_dialog(user)
    user.find(marker="priority-HIGH").click()
    user.find(marker="task-cancel").click()
    await user.should_see(marker="close-save")


async def test_a_new_task_has_no_delete_button(user: User) -> None:
    mount_dialog(None, [], deleted=[])
    await open_dialog(user)
    await user.should_not_see(marker="task-delete")


async def test_an_existing_task_without_a_delete_callback_has_no_delete_button(
    user: User,
) -> None:
    mount_dialog(Task("既存"), [])
    await open_dialog(user)
    await user.should_not_see(marker="task-delete")


async def test_delete_asks_for_confirmation_and_cancel_keeps_the_task(
    user: User,
) -> None:
    deleted: list[str] = []
    mount_dialog(Task("既存"), [], deleted=deleted)
    await open_dialog(user)
    user.find(marker="task-delete").click()
    await user.should_see("「既存」を削除しますか?")
    user.find(marker="delete-cancel").click()
    assert deleted == []
    assert dialog_of(user).value is True


async def test_delete_confirm_calls_the_callback_and_closes_the_dialog(
    user: User,
) -> None:
    deleted: list[str] = []
    mount_dialog(Task("既存"), [], deleted=deleted)
    await open_dialog(user)
    user.find(marker="task-delete").click()
    user.find(marker="delete-confirm").click()
    assert deleted == ["deleted"]
    assert dialog_of(user).value is False


async def test_delete_does_not_ask_about_unsaved_changes(user: User) -> None:
    deleted: list[str] = []
    mount_dialog(Task("既存"), [], deleted=deleted)
    await open_dialog(user)
    user.find(marker="task-name").type("変更")
    user.find(marker="task-delete").click()
    user.find(marker="delete-confirm").click()
    assert deleted == ["deleted"]
    assert confirm_dialog_of(user).value is False


async def test_a_manual_end_with_a_custom_time_can_still_be_unchecked(
    user: User,
) -> None:
    task = Task(
        "手入力",
        planned_start=datetime(2026, 10, 5, 9, 0),
        planned_end=datetime(2026, 10, 5, 15, 30),
    )
    mount_dialog(task, [])
    await open_dialog(user)
    checkbox = user.find(marker="task-end-use-time").elements.pop()
    assert checkbox.value is True
    assert checkbox.enabled is True


async def test_hiding_the_dialog_removes_its_elements(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    dialog = dialog_of(user)
    assert user.find(marker="task-name").elements
    with user.client:
        dialog.close()
    user.find(kind=ui.dialog).trigger("hide")
    assert dialog.id not in user.client.elements
    await user.should_not_see(marker="task-name")


async def test_reopening_does_not_pile_up_dialogs(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    with user.client:
        dialog_of(user).close()
    user.find(kind=ui.dialog).trigger("hide")
    user.find("open").click()
    assert len(user.find(marker="task-name").elements) == 1


async def test_a_half_typed_date_is_not_passed_to_the_picker(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="open-start-date-picker").click()
    picker = user.find(marker="start-date-picker").elements.pop()
    user.find(marker="task-start-date").clear().type("2026-1")
    await asyncio.sleep(0.3)
    assert picker.value is None
    user.find(marker="task-start-date").clear().type("2026-10-12")
    await asyncio.sleep(0.3)
    assert picker.value == "2026-10-12"


async def test_a_half_typed_time_is_not_passed_to_the_picker(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-end-use-time").click()
    user.find(marker="open-end-time-picker").click()
    picker = user.find(marker="end-time-picker").elements.pop()
    user.find(marker="task-end-time").clear().type("1")
    await asyncio.sleep(0.3)
    assert picker.value is None
    user.find(marker="task-end-time").clear().type("15:30")
    await asyncio.sleep(0.3)
    assert picker.value == "15:30"


async def test_without_effort_the_planned_end_is_editable_and_has_no_manual_check(
    user: User,
) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    await user.should_see(marker="task-end-date")
    await user.should_not_see(marker="task-end-manual")
    await user.should_not_see(marker="task-end-computed")
    assert "翌日" in user.find(marker="task-end-hint").elements.pop().text


async def test_with_effort_the_planned_end_is_computed_and_read_only(
    user: User,
) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-start-date").type("2026-10-09")
    user.find(marker="task-effort").clear().type("15")
    await user.should_see(marker="task-end-manual")
    await user.should_see(marker="task-end-computed")
    await user.should_not_see(marker="task-end-date")
    computed = user.find(marker="task-end-computed").elements.pop()
    assert computed.value == "2026-10-13 11:00"
    assert computed.props.get("readonly") is not None


async def test_the_computed_end_follows_the_start_and_effort(user: User) -> None:
    mount_dialog(None, [], daily_hours=8.0)
    await open_dialog(user)
    user.find(marker="task-start-date").type("2026-10-09")
    user.find(marker="task-effort").clear().type("15")
    computed = user.find(marker="task-end-computed").elements.pop()
    assert computed.value == "2026-10-12 16:00"  # 金8h + 月7h
    user.find(marker="task-start-date").clear().type("2026-10-12")
    assert computed.value == "2026-10-13 16:00"  # 月8h(9-17時) + 火7h


async def test_the_computed_end_follows_the_holidays(user: User) -> None:
    mount_dialog(None, [], holidays={date(2026, 10, 12): "祝日"})
    await open_dialog(user)
    user.find(marker="task-start-date").type("2026-10-09")
    user.find(marker="task-effort").clear().type("15")
    assert (
        user.find(marker="task-end-computed").elements.pop().value == "2026-10-14 11:00"
    )


async def test_manual_check_makes_the_planned_end_editable_and_keeps_the_typed_value(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-start-date").type("2026-10-09")
    user.find(marker="task-end-date").type("2026-10-20")
    user.find(marker="task-effort").clear().type("15")
    await user.should_not_see(
        marker="task-end-date"
    )  # 工数ありで手指定なしなので隠れる
    user.find(marker="task-end-manual").click()
    await user.should_see(marker="task-end-date")
    assert (
        user.find(marker="task-end-date").elements.pop().value == "2026-10-20"
    )  # 値は保たれている
    await user.should_see(
        marker="task-end-computed"
    )  # 手で指定でも、算出値を参考値として出す
    computed = user.find(marker="task-end-computed").elements.pop()
    assert computed.value == "2026-10-13 11:00"
    assert computed.props["label"] == "算出値(参考)"
    assert (
        "遅い" in user.find(marker="task-end-hint").elements.pop().text
    )  # 10/20 は算出値の 10/13 より 7 日遅い
    assert "7 日" in user.find(marker="task-end-hint").elements.pop().text
    user.find(marker="task-save").click()
    assert saved[0].planned_end_manual is True
    assert saved[0].planned_end == datetime(2026, 10, 20, 18, 0)


async def test_unchecking_manual_returns_to_the_computed_value(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-start-date").type("2026-10-09")
    user.find(marker="task-effort").clear().type("15")
    user.find(marker="task-end-manual").click()
    user.find(marker="task-end-manual").click()
    await user.should_see(marker="task-end-computed")
    await user.should_not_see(marker="task-end-date")
    assert (
        user.find(marker="task-end-computed").elements.pop().props["label"] == "算出値"
    )


async def test_clearing_the_effort_while_manual_is_on_makes_the_end_editable_and_not_manual(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-start-date").type("2026-10-09")
    user.find(marker="task-effort").clear().type("15")
    user.find(marker="task-end-manual").click()
    user.find(marker="task-effort").clear()
    await user.should_see(marker="task-end-date")
    await user.should_not_see(marker="task-end-manual")
    user.find(marker="task-save").click()
    assert saved[0].planned_end_manual is False


async def test_the_deadline_is_entered_with_a_date_and_an_optional_time(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-deadline-date").type("2026-10-30")
    await user.should_not_see(marker="task-deadline-time")
    user.find(marker="task-save").click()
    assert saved[0].deadline == datetime(2026, 10, 30, 18, 0)  # 時刻なしは終業時刻
    assert saved[0].planned_start is None


async def test_the_deadline_time_can_be_specified(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-deadline-date").type("2026-10-30")
    user.find(marker="task-deadline-use-time").click()
    user.find(marker="task-deadline-time").clear().type("12:00")
    user.find(marker="task-save").click()
    assert saved[0].deadline == datetime(2026, 10, 30, 12, 0)


async def test_an_existing_task_opens_with_its_values(user: User) -> None:
    task = Task(
        "旧",
        planned_start=datetime(2026, 10, 5, 9),
        planned_end=datetime(2026, 10, 9, 15, 30),
        planned_end_manual=True,
        deadline=datetime(2026, 10, 12, 18),
        effort_hours=8.0,
    )
    mount_dialog(task, [])
    await open_dialog(user)
    assert user.find(marker="task-end-manual").elements.pop().value is True
    assert user.find(marker="task-end-date").elements.pop().value == "2026-10-09"
    assert user.find(marker="task-end-time").elements.pop().value == "15:30"
    assert user.find(marker="task-deadline-date").elements.pop().value == "2026-10-12"


async def test_closing_asks_for_confirmation_after_the_manual_check_changes(
    user: User,
) -> None:
    task = Task("旧", planned_start=datetime(2026, 10, 5, 9), effort_hours=8.0)
    mount_dialog(task, [])
    await open_dialog(user)
    user.find(marker="task-end-manual").click()
    user.find(marker="task-cancel").click()
    await user.should_see(marker="close-save")


async def test_the_dialog_uses_the_planned_wording(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    await user.should_see("開始予定")
    await user.should_see("完了予定")
    await user.should_see("締切")


async def test_the_end_hint_mentions_the_deadline(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    hint = user.find(marker="task-end-hint").elements.pop().text
    assert "締切" in hint
    assert "翌日" in hint


async def test_the_end_hint_is_a_label_outside_the_input_row_so_it_cannot_overlap(
    user: User,
) -> None:
    """入力欄の hint は固定の高さで、時刻の入力が並んで欄が狭まり 2 行に折り返すと、下のチップに重なった(実機で見つけた)。"""
    mount_dialog(None, [])
    await open_dialog(user)
    end = user.find(marker="task-end-date").elements.pop()
    assert "hint" not in end.props
    row = end.parent_slot.parent  # 日付と時刻の行
    hint = user.find(marker="task-end-hint").elements.pop()
    assert (
        hint.parent_slot.parent is row.parent_slot.parent
    )  # 行の下に、同じ列の通常の流れで置く
    assert hint.parent_slot.parent is not row


async def test_the_computed_end_falls_back_to_the_deadline_when_it_cannot_compute(
    user: User,
) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-start-date").type("2026-10-09")
    user.find(marker="task-deadline-date").type("2026-10-30")
    user.find(marker="task-effort").clear().type("1000000000")
    computed = user.find(marker="task-end-computed").elements.pop()
    assert computed.value == "2026-10-30 18:00"  # 締切(時刻なしは終業時刻)


async def test_changing_the_deadline_updates_the_computed_end(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-start-date").type("2026-10-09")
    user.find(marker="task-effort").clear().type("1000000000")
    computed = user.find(marker="task-end-computed").elements.pop()
    assert computed.value == "2026-10-10 09:00"  # 締切なしは開始予定の翌日
    user.find(marker="task-deadline-date").type("2026-10-30")
    assert computed.value == "2026-10-30 18:00"


TANAKA = Member("田中", 1.2)
SUZUKI = Member("鈴木", 1.0)


async def test_the_assignee_is_chosen_from_the_members(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, members=[TANAKA, SUZUKI])
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    select = user.find(marker="task-assignee").elements.pop()
    assert select.options == {"": "(なし)", "田中": "田中", "鈴木": "鈴木"}
    with user.client:
        select.set_value("田中")
    user.find(marker="task-save").click()
    assert saved[0].assignees == [Assignee("田中", 1.0)]


async def test_without_an_assignee_the_allocation_is_hidden_and_nobody_is_saved(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, members=[TANAKA])
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    await user.should_not_see(marker="task-allocation")
    user.find(marker="task-save").click()
    assert saved[0].assignees == []


async def test_the_allocation_shows_with_an_assignee_and_is_saved(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, members=[TANAKA])
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("田中")
    await user.should_see(marker="task-allocation")
    allocation = user.find(marker="task-allocation").elements.pop()
    with user.client:
        allocation.set_value(60)
    user.find(marker="task-save").click()
    assert saved[0].assignees[0].allocation == pytest.approx(0.6)


async def test_returning_the_assignee_to_none_saves_nobody(user: User) -> None:
    saved: list[Task] = []
    task = Task("旧", assignees=[Assignee("田中", 0.5)])
    mount_dialog(task, saved, members=[TANAKA])
    await open_dialog(user)
    assert user.find(marker="task-allocation").elements.pop().value == 50
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("")
    user.find(marker="task-save").click()
    assert saved[0].assignees == []


async def test_the_conversion_is_shown_with_an_assignee_and_effort(user: User) -> None:
    mount_dialog(None, [], members=[TANAKA])
    await open_dialog(user)
    conversion = user.find(marker="task-conversion").elements.pop()
    assert conversion.text == ""
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("田中")
        user.find(marker="task-allocation").elements.pop().set_value(80)
    user.find(marker="task-effort").clear().type("15")
    # 15h / (1.2 * 0.8) / 6.5h = 2.40日
    assert conversion.text == "換算率 96%(田中 120%×80%)→ 15h は約 2.4日分"


async def test_the_conversion_disappears_without_effort_or_assignee(user: User) -> None:
    mount_dialog(None, [], members=[TANAKA])
    await open_dialog(user)
    conversion = user.find(marker="task-conversion").elements.pop()
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("田中")
    user.find(marker="task-effort").clear().type("15")
    assert conversion.text != ""
    user.find(marker="task-effort").clear()
    assert conversion.text == ""
    user.find(marker="task-effort").type("15")
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("")
    assert conversion.text == ""


async def test_the_computed_end_reflects_the_conversion(user: User) -> None:
    mount_dialog(None, [], members=[Member("田中", 1.5)])
    await open_dialog(user)
    user.find(marker="task-start-date").type("2026-10-09")
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("田中")
    user.find(marker="task-effort").clear().type("15")
    # 15h / 1.5 = 10h → 金6.5h + 月3.5h
    assert (
        user.find(marker="task-end-computed").elements.pop().value == "2026-10-12 12:30"
    )


async def test_changing_the_assignee_asks_for_confirmation_on_close(user: User) -> None:
    mount_dialog(Task("旧"), [], members=[TANAKA])
    await open_dialog(user)
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("田中")
    user.find(marker="task-cancel").click()
    await user.should_see(marker="close-save")


async def test_an_assignee_missing_from_the_members_is_kept_when_saving(
    user: User,
) -> None:
    saved: list[Task] = []
    task = Task("旧", assignees=[Assignee("不明", 0.5)])
    mount_dialog(task, saved, members=[TANAKA])
    await open_dialog(user)
    assert user.find(marker="task-assignee").elements.pop().value == "不明"
    assert user.find(marker="task-allocation").elements.pop().value == 50
    user.find(marker="task-save").click()
    assert saved[0].assignees == [Assignee("不明", pytest.approx(0.5))]


def value_of(user: User, marker: str) -> object:
    return user.find(marker=marker).elements.pop().value


async def test_actual_inputs_save_an_actual(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-actual-start-date").type("2026-10-05")
    user.find(marker="task-actual-start-time").type("09:15")
    user.find(marker="task-actual-end-date").type("2026-10-05")
    user.find(marker="task-actual-end-time").type("17:45")
    user.find(marker="task-save").click()
    assert saved[0].actuals == [
        Actual(datetime(2026, 10, 5, 9, 15), datetime(2026, 10, 5, 17, 45))
    ]


async def test_existing_actual_is_shown_in_the_inputs(user: User) -> None:
    task = Task("旧", actuals=[Actual(datetime(2026, 10, 5, 9, 15), None)])
    mount_dialog(task, [])
    await open_dialog(user)
    assert value_of(user, "task-actual-start-date") == "2026-10-05"
    assert value_of(user, "task-actual-start-time") == "09:15"
    assert value_of(user, "task-actual-end-date") == ""


async def test_a_date_without_a_time_is_an_error_and_not_saved(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, actual_time_optional=False)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-actual-start-date").type("2026-10-05")
    user.find(marker="task-save").click()
    assert saved == []
    await user.should_see("日付と時刻を両方入れてください")


async def test_an_end_without_a_start_is_an_error(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-actual-end-date").type("2026-10-05")
    user.find(marker="task-actual-end-time").type("17:00")
    user.find(marker="task-save").click()
    assert saved == []
    await user.should_see("実績の開始を入れてください")


async def test_clearing_the_actual_inputs_removes_the_actual(user: User) -> None:
    saved: list[Task] = []
    task = Task("旧", actuals=[Actual(datetime(2026, 10, 5, 9, 15), None)])
    mount_dialog(task, saved)
    await open_dialog(user)
    user.find(marker="task-actual-start-date").clear()
    user.find(marker="task-actual-start-time").clear()
    user.find(marker="task-save").click()
    assert saved[0].actuals == []


async def test_entering_a_start_suggests_running(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-actual-start-date").type("2026-10-05")
    user.find(marker="task-actual-start-time").type("09:00")
    assert value_of(user, "task-status") == Status.RUNNING
    await user.should_see("実績に合わせて状態を変えました")


async def test_entering_an_end_suggests_done(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    for marker, text in (
        ("task-actual-start-date", "2026-10-05"),
        ("task-actual-start-time", "09:00"),
        ("task-actual-end-date", "2026-10-05"),
        ("task-actual-end-time", "17:00"),
    ):
        user.find(marker=marker).type(text)
    assert value_of(user, "task-status") == Status.DONE


async def test_no_suggestion_while_the_actual_is_empty(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    assert value_of(user, "task-status") == Status.NOT_STARTED
    await user.should_not_see("実績に合わせて状態を変えました")


async def test_a_manual_status_choice_stops_the_suggestions(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-status").elements.pop().set_value(Status.PAUSED)  # 手で選ぶ
    user.find(marker="task-actual-start-date").type("2026-10-05")
    user.find(marker="task-actual-start-time").type("09:00")
    assert value_of(user, "task-status") == Status.PAUSED


async def test_changing_the_actual_counts_as_a_change_when_closing(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-actual-start-date").type("2026-10-05")
    user.find(marker="task-cancel").click()
    await user.should_see(marker="close-save")  # 確認が出る


async def test_two_actuals_are_read_only_and_kept_on_save(user: User) -> None:
    saved: list[Task] = []
    kept = [
        Actual(datetime(2026, 10, 5, 9, 0), datetime(2026, 10, 5, 12, 0)),
        Actual(datetime(2026, 10, 6, 9, 0), None),
    ]
    mount_dialog(Task("旧", actuals=list(kept)), saved)
    await open_dialog(user)
    await user.should_see(marker="task-actuals-readonly")
    await user.should_not_see(marker="task-actual-start-date")
    user.find(marker="task-save").click()
    assert saved[0].actuals == kept


async def test_a_partly_typed_date_does_not_suggest_a_status(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-actual-start-time").type("09:00")  # 時刻を先に入れる
    user.find(marker="task-actual-start-date").type("2026-1")  # 日付は入力の途中
    assert value_of(user, "task-status") == Status.NOT_STARTED
    await user.should_not_see("実績に合わせて状態を変えました")
    user.find(marker="task-actual-start-date").clear().type("2026-10-05")
    assert value_of(user, "task-status") == Status.RUNNING


def start_actual(user: User) -> None:
    user.find(marker="task-actual-start-date").type("2026-10-05")
    user.find(marker="task-actual-start-time").type("09:00")


async def test_the_actual_has_no_progress_input(user: User) -> None:
    """進捗度の入力は、タスクの欄の 1 つだけ(実績の中には置かない)。"""
    mount_dialog(None, [])
    await open_dialog(user)
    await user.should_see(marker="task-progress")
    await user.should_not_see(marker="task-actual-progress")
    assert len(user.find("進捗度").elements) == 1


async def test_the_task_progress_is_editable_even_with_an_actual(user: User) -> None:
    saved: list[Task] = []
    task = Task("旧", progress=10, actuals=[Actual(datetime(2026, 10, 5, 9, 0), None)])
    mount_dialog(task, saved)
    await open_dialog(user)
    field = task_progress_input(user)
    assert field.value == 10 and field.enabled
    field.set_value(70)
    user.find(marker="task-save").click()
    assert saved[0].progress == 70 and saved[0].actuals == task.actuals


async def test_progress_can_be_entered_without_an_actual(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    task_progress_input(user).set_value(0)
    user.find(marker="task-save").click()
    assert saved[0].progress == 0 and saved[0].actuals == []


async def test_hundred_percent_without_an_end_does_not_suggest_a_status(
    user: User,
) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    task_progress_input(user).set_value(100)
    start_actual(user)
    assert value_of(user, "task-status") == Status.NOT_STARTED


async def test_two_actuals_are_kept_when_saved_in_the_simple_mode(user: User) -> None:
    saved: list[Task] = []
    kept = [
        Actual(datetime(2026, 10, 5, 9, 0), datetime(2026, 10, 5, 12, 0)),
        Actual(datetime(2026, 10, 6, 9, 0), None),
    ]
    mount_dialog(Task("旧", actuals=list(kept)), saved)
    await open_dialog(user)
    user.find(marker="task-save").click()
    assert saved[0].actuals == kept


def task_progress_input(user: User):  # noqa: ANN202
    return user.find(marker="task-progress").elements.pop()


async def test_the_task_progress_is_entered_and_saved(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    task_progress_input(user).set_value(40)
    user.find(marker="task-save").click()
    assert saved[0].progress == 40 and saved[0].actuals == []


def slider_of(user: User, marker: str):  # noqa: ANN202
    return user.find(marker=marker).elements.pop()


async def test_the_progress_slider_follows_the_number_and_sets_it(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(Task("旧", progress=70), saved)
    await open_dialog(user)
    slider = slider_of(user, "task-progress-slider")
    assert slider.value == 70
    with user.client:
        task_progress_input(user).set_value(30)
    assert slider.value == 30
    with user.client:
        slider.set_value(85)
    assert task_progress_input(user).value == 85
    user.find(marker="task-save").click()
    assert saved[0].progress == 85


async def test_the_progress_slider_rests_at_zero_and_leaves_an_empty_progress(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(Task("旧"), saved)
    await open_dialog(user)
    assert slider_of(user, "task-progress-slider").value == 0
    assert task_progress_input(user).value is None
    user.find(marker="task-save").click()
    assert saved[0].progress is None


async def test_the_progress_slider_is_a_native_range_input(user: User) -> None:
    # 画面の倍率(body の CSS zoom)の中でも、つまみの位置がずれないように、標準の range 入力を使う
    mount_dialog(Task("旧"), [])
    await open_dialog(user)
    slider = slider_of(user, "task-progress-slider")
    assert slider.tag == "input" and slider.props["type"] == "range"


async def test_clearing_the_number_returns_the_slider_to_zero_without_filling_it(
    user: User,
) -> None:
    mount_dialog(Task("旧", progress=70), [])
    await open_dialog(user)
    with user.client:
        task_progress_input(user).set_value(None)
    assert slider_of(user, "task-progress-slider").value == 0
    assert task_progress_input(user).value is None


async def test_a_progress_of_zero_is_kept_as_zero(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(Task("旧", progress=50), saved)
    await open_dialog(user)
    with user.client:
        slider_of(user, "task-progress-slider").set_value(0)
    user.find(marker="task-save").click()
    assert saved[0].progress == 0


async def test_the_status_is_suggested_when_the_slider_is_released_not_while_dragging(
    user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    import projectapp.task_dialog as dialog_module

    calls: list[int] = []
    original = dialog_module.suggest_status
    monkeypatch.setattr(
        dialog_module,
        "suggest_status",
        lambda *a, **k: (calls.append(1), original(*a, **k))[1],
    )
    mount_dialog(Task("旧"), [])
    await open_dialog(user)
    slider = slider_of(user, "task-progress-slider")
    before = len(calls)
    with user.client:
        for position in (10, 40, 70):  # つまみを動かしている最中(input)
            slider._from_client(SimpleNamespace(args=position))
    assert task_progress_input(user).value == 70
    assert len(calls) == before
    with user.client:
        slider._on_release(None)  # つまみを離した(change)
    assert len(calls) == before + 1


async def test_the_progress_slider_clamps_an_out_of_range_number(user: User) -> None:
    mount_dialog(Task("旧"), [])
    await open_dialog(user)
    with user.client:
        task_progress_input(user).set_value(150)
    assert slider_of(user, "task-progress-slider").value == 100


async def test_the_quick_dialog_progress_slider_sets_the_progress(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_quick_dialog(Task("作業"), saved)
    await open_dialog(user)
    slider = slider_of(user, "quick-progress-slider")
    assert slider.value == 0
    assert user.find(marker="quick-progress").elements.pop().value is None
    with user.client:
        slider.set_value(45)
    assert user.find(marker="quick-progress").elements.pop().value == 45
    user.find(marker="quick-save").click()
    assert saved[0].progress == 45


async def test_the_existing_task_progress_is_shown_and_can_be_cleared(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(Task("旧", progress=70), saved)
    await open_dialog(user)
    assert task_progress_input(user).value == 70
    task_progress_input(user).set_value(None)
    user.find(marker="task-save").click()
    assert saved[0].progress is None


async def test_the_task_progress_is_hidden_for_a_checkpoint_and_cleared_on_save(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(Task("旧", progress=40, deadline=datetime(2026, 10, 9, 17, 0)), saved)
    await open_dialog(user)
    await set_kind(user, TaskKind.CHECKPOINT)
    await user.should_not_see(marker="task-progress")
    user.find(marker="task-save").click()
    assert saved[0].kind is TaskKind.CHECKPOINT and saved[0].progress is None


async def test_changing_the_task_progress_counts_as_a_change_when_closing(
    user: User,
) -> None:
    mount_dialog(Task("旧"), [])
    await open_dialog(user)
    task_progress_input(user).set_value(40)
    user.find(marker="task-cancel").click()
    await user.should_see(marker="close-save")


@pytest.mark.parametrize(("typed", "kept"), [(101, 100), (150, 100), (-5, 0)])
async def test_an_out_of_range_task_progress_is_pulled_into_the_range(
    user: User, typed: int, kept: int
) -> None:
    saved: list[Task] = []
    mount_dialog(Task("旧"), saved)
    await open_dialog(user)
    with user.client:
        task_progress_input(user).set_value(typed)
    assert task_progress_input(user).value == kept
    user.find(marker="task-save").click()
    assert saved[0].progress == kept


INTERVALS = ActualMode.INTERVALS


def interval_inputs(user: User, n: int, start: str, end: str = "") -> None:
    day, clock = start.split(" ")
    user.find(marker=f"task-interval-{n}-start-date").clear().type(day)
    user.find(marker=f"task-interval-{n}-start-time").clear().type(clock)
    if end:
        day, clock = end.split(" ")
        user.find(marker=f"task-interval-{n}-end-date").clear().type(day)
        user.find(marker=f"task-interval-{n}-end-time").clear().type(clock)


async def test_interval_mode_shows_no_rows_for_a_task_without_actuals(
    user: User,
) -> None:
    mount_dialog(None, [], actual_mode=INTERVALS)
    await open_dialog(user)
    await user.should_see(marker="task-interval-add")
    await user.should_not_see(marker="task-interval-0-start-date")
    await user.should_not_see(marker="task-actual-start-date")


async def test_interval_rows_are_added_and_saved(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, actual_mode=INTERVALS)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-interval-add").click()
    interval_inputs(user, 0, "2026-10-05 09:00", "2026-10-05 12:00")
    user.find(marker="task-interval-add").click()
    interval_inputs(user, 1, "2026-10-06 09:00")
    user.find(marker="task-save").click()
    assert saved[0].actuals == [
        Actual(datetime(2026, 10, 5, 9), datetime(2026, 10, 5, 12)),
        Actual(datetime(2026, 10, 6, 9), None),
    ]


async def test_two_actuals_are_editable_in_interval_mode(user: User) -> None:
    saved: list[Task] = []
    two = [
        Actual(datetime(2026, 10, 5, 9), datetime(2026, 10, 5, 12)),
        Actual(datetime(2026, 10, 6, 9), None),
    ]
    mount_dialog(Task("旧", actuals=list(two)), saved, actual_mode=INTERVALS)
    await open_dialog(user)
    await user.should_not_see(marker="task-actuals-readonly")
    assert value_of(user, "task-interval-0-start-date") == "2026-10-05"
    assert value_of(user, "task-interval-1-start-time") == "09:00"
    await user.should_not_see(marker="task-interval-1-progress")
    user.find(marker="task-save").click()
    assert saved[0].actuals == two


async def test_a_row_can_be_removed(user: User) -> None:
    saved: list[Task] = []
    two = [
        Actual(datetime(2026, 10, 5, 9), datetime(2026, 10, 5, 12)),
        Actual(datetime(2026, 10, 6, 9), datetime(2026, 10, 6, 12)),
    ]
    mount_dialog(Task("旧", actuals=list(two)), saved, actual_mode=INTERVALS)
    await open_dialog(user)
    user.find(marker="task-interval-0-remove").click()
    await user.should_not_see(marker="task-interval-0-start-date")
    user.find(marker="task-save").click()
    assert saved[0].actuals == two[1:]


async def test_empty_rows_are_ignored_on_save(user: User) -> None:
    saved: list[Task] = []
    one = Task(
        "旧", actuals=[Actual(datetime(2026, 10, 5, 9), datetime(2026, 10, 5, 12))]
    )
    mount_dialog(one, saved, actual_mode=INTERVALS)
    await open_dialog(user)
    user.find(marker="task-interval-0-remove").click()
    user.find(marker="task-interval-add").click()  # 空の行だけを残す
    user.find(marker="task-save").click()
    assert saved[0].actuals == []


async def test_overlapping_rows_show_the_error_and_keep_the_dialog(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, actual_mode=INTERVALS)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-interval-add").click()
    interval_inputs(user, 0, "2026-10-05 09:00", "2026-10-05 12:00")
    user.find(marker="task-interval-add").click()
    interval_inputs(user, 1, "2026-10-05 11:00", "2026-10-05 13:00")
    user.find(marker="task-save").click()
    await user.should_see("区間 2: 前の区間と重なっています")
    assert saved == []


async def test_the_error_row_number_follows_the_position_after_a_removal(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, actual_mode=INTERVALS)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    for _ in range(3):
        user.find(marker="task-interval-add").click()
    interval_inputs(user, 0, "2026-10-05 09:00", "2026-10-05 12:00")
    interval_inputs(user, 1, "2026-10-06 09:00", "2026-10-06 12:00")
    interval_inputs(user, 2, "2026-10-06 11:00", "2026-10-06 13:00")
    user.find(marker="task-interval-0-remove").click()  # 残りは 2 行。重なりは 2 行目
    user.find(marker="task-save").click()
    await user.should_see("区間 2: 前の区間と重なっています")


async def test_a_half_typed_row_names_its_number(user: User) -> None:
    mount_dialog(None, [], actual_mode=INTERVALS, actual_time_optional=False)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-interval-add").click()
    user.find(marker="task-interval-0-start-date").type("2026-10-05")  # 時刻がない
    user.find(marker="task-save").click()
    await user.should_see("区間 1: 日付と時刻を両方入れてください")


async def test_an_open_interval_in_the_middle_of_a_hand_edited_file_blocks_saving(
    user: User,
) -> None:
    saved: list[Task] = []
    broken = [
        Actual(datetime(2026, 10, 5, 9), None),
        Actual(datetime(2026, 10, 6, 9), datetime(2026, 10, 6, 12)),
    ]
    mount_dialog(Task("旧", actuals=broken), saved, actual_mode=INTERVALS)
    await open_dialog(user)
    user.find(marker="task-save").click()
    await user.should_see("区間 1: 終了のない区間は最後の1つだけにしてください")
    assert saved == []


async def test_interval_mode_suggests_paused_when_the_last_interval_ended(
    user: User,
) -> None:
    mount_dialog(None, [], actual_mode=INTERVALS)
    await open_dialog(user)
    user.find(marker="task-interval-add").click()
    interval_inputs(user, 0, "2026-10-05 09:00")
    assert value_of(user, "task-status") == Status.RUNNING
    user.find(marker="task-interval-0-end-date").type("2026-10-05")
    user.find(marker="task-interval-0-end-time").type("12:00")
    assert value_of(user, "task-status") == Status.PAUSED
    task_progress_input(user).set_value(100)
    assert value_of(user, "task-status") == Status.DONE


async def test_interval_mode_suggestion_follows_the_last_row(user: User) -> None:
    mount_dialog(None, [], actual_mode=INTERVALS)
    await open_dialog(user)
    user.find(marker="task-interval-add").click()
    interval_inputs(user, 0, "2026-10-05 09:00", "2026-10-05 12:00")
    assert value_of(user, "task-status") == Status.PAUSED
    user.find(marker="task-interval-add").click()
    interval_inputs(user, 1, "2026-10-06 09:00")
    assert value_of(user, "task-status") == Status.RUNNING


async def test_closing_without_touching_the_rows_does_not_ask(user: User) -> None:
    mount_dialog(None, [], actual_mode=INTERVALS)
    await open_dialog(user)
    user.find(marker="task-cancel").click()
    assert dialog_of(user).value is False
    assert confirm_dialog_of(user).value is False


async def test_adding_a_row_counts_as_a_change_when_closing(user: User) -> None:
    mount_dialog(None, [], actual_mode=INTERVALS)
    await open_dialog(user)
    user.find(marker="task-interval-add").click()
    user.find(marker="task-cancel").click()
    assert confirm_dialog_of(user).value is True


async def test_simple_mode_keeps_two_actuals_read_only_with_the_mode_argument(
    user: User,
) -> None:
    kept = [
        Actual(datetime(2026, 10, 5, 9), datetime(2026, 10, 5, 12)),
        Actual(datetime(2026, 10, 6, 9), None),
    ]
    mount_dialog(Task("旧", actuals=list(kept)), [], actual_mode=ActualMode.SIMPLE)
    await open_dialog(user)
    await user.should_see(marker="task-actuals-readonly")
    await user.should_not_see(marker="task-interval-add")


DEV = Category("開発", prj_code="PRJ-1", id="aaaaaaaa")
OPS = Category("保守", id="bbbbbbbb")


BIG = Category(
    "あ" * 20, "業務", None, "blue", "PRJ-9", "cccccccc"
)  # 名前が長いカテゴリ


async def test_category_options_show_the_kind_and_the_prj_code(user: User) -> None:
    mount_dialog(
        None,
        [],
        categories=[
            DEV,
            OPS,
            Category("ドキュメント", kind="社内", id="dddddddd"),
            BIG,
        ],
    )
    await open_dialog(user)
    select = user.find(marker="task-category").elements.pop()
    assert list(select.options.values()) == [
        "未定",
        "開発(PRJ-1)",  # DEV は PRJコードだけ
        "保守",  # OPS は名前だけ
        "ドキュメント(社内)",
        "あ" * 12 + "…(業務・PRJ-9)",  # 長い名前だけを省略し、種別と PRJコードは残す
    ]
    assert list(select.options.keys()) == [
        "",
        "aaaaaaaa",
        "bbbbbbbb",
        "dddddddd",
        "cccccccc",
    ]  # 値は id のまま


async def test_an_abbreviated_option_shows_its_full_text_on_hover(user: User) -> None:
    mount_dialog(None, [], categories=[DEV, BIG])
    await open_dialog(user)
    select = user.find(marker="task-category").elements.pop()
    full = "あ" * 20 + "(業務・PRJ-9)"
    for slot in ("option", "selected-item"):
        template = select.slots[slot].template
        assert (
            ":title=" in template and "props.opt.value" in template
        )  # NiceGUI の value は番号。番号で全文を引く
        assert full in template  # 全文が、マウスオーバーの文字として入っている
    option = select.slots["option"].template
    assert (
        "&quot;&quot;" in option
    )  # 省略しない選択肢(未定・開発)の全文は空で、マウスオーバーに何も出さない


async def test_category_is_saved_by_id_even_when_the_label_is_abbreviated(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, categories=[DEV, BIG])
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-category").elements.pop().set_value("cccccccc")
    user.find(marker="task-save").click()
    assert saved[0].category_id == "cccccccc"


async def test_category_select_lists_undecided_first_and_defaults_to_it(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, categories=[DEV, OPS])
    await open_dialog(user)
    select = user.find(marker="task-category").elements.pop()
    assert select.value == ""
    assert list(select.options.values()) == ["未定", "開発(PRJ-1)", "保守"]
    user.find(marker="task-name").type("設計")
    user.find(marker="task-save").click()
    assert saved[0].category_id is None


async def test_category_is_saved(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, categories=[DEV, OPS])
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-category").elements.pop().set_value("bbbbbbbb")
    user.find(marker="task-save").click()
    assert saved[0].category_id == "bbbbbbbb"


async def test_existing_category_is_shown_and_kept(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(Task("旧", category_id="aaaaaaaa"), saved, categories=[DEV, OPS])
    await open_dialog(user)
    assert value_of(user, "task-category") == "aaaaaaaa"
    user.find(marker="task-save").click()
    assert saved[0].category_id == "aaaaaaaa"


async def test_a_category_that_no_longer_exists_is_shown_as_undecided(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(Task("旧", category_id="zzzzzzzz"), saved, categories=[DEV])
    await open_dialog(user)
    assert value_of(user, "task-category") == ""
    user.find(marker="task-save").click()
    assert saved[0].category_id is None


async def test_the_category_can_be_set_back_to_undecided(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(Task("旧", category_id="aaaaaaaa"), saved, categories=[DEV])
    await open_dialog(user)
    user.find(marker="task-category").elements.pop().set_value("")
    user.find(marker="task-save").click()
    assert saved[0].category_id is None


async def test_changing_the_category_counts_as_a_change_when_closing(
    user: User,
) -> None:
    mount_dialog(None, [], categories=[DEV])
    await open_dialog(user)
    user.find(marker="task-category").elements.pop().set_value("aaaaaaaa")
    user.find(marker="task-cancel").click()
    assert confirm_dialog_of(user).value is True


async def test_a_checkpoint_keeps_its_category(user: User) -> None:
    saved: list[Task] = []
    checkpoint = Task(
        "節目",
        kind=TaskKind.CHECKPOINT,
        deadline=datetime(2026, 10, 9, 17),
        category_id="aaaaaaaa",
    )
    mount_dialog(checkpoint, saved, categories=[DEV])
    await open_dialog(user)
    user.find(marker="task-save").click()
    assert saved[0].category_id == "aaaaaaaa"


async def test_predecessors_are_saved_from_the_select(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(
        None, saved, link_options={"aaaaaaaa": "設計", "bbbbbbbb": "開発 / 実装"}
    )
    await open_dialog(user)
    user.find(marker="task-name").type("テスト")
    select = user.find(marker="task-predecessors").elements.pop()
    select.set_value(["aaaaaaaa"])
    user.find(marker="task-save").click()
    assert saved[0].predecessors == ["aaaaaaaa"]


async def test_the_select_lists_only_the_given_options(user: User) -> None:
    mount_dialog(None, [], link_options={"aaaaaaaa": "設計"})
    await open_dialog(user)
    select = user.find(marker="task-predecessors").elements.pop()
    assert select.options == {"aaaaaaaa": "設計"}


async def test_the_hint_shows_only_when_pushed(user: User) -> None:
    task = Task(
        "後続",
        id="bbbbbbbb",
        planned_start=datetime(2026, 10, 5, 9, 0),
        predecessors=["aaaaaaaa"],
    )
    mount_dialog(
        task,
        [],
        link_options={"aaaaaaaa": "設計"},
        finish_of=lambda pid: datetime(2026, 10, 12, 9, 0),
    )
    await open_dialog(user)
    hint = user.find(marker="task-predecessors-hint").elements.pop()
    assert hint.visible
    assert hint.text == "先行の完了により、実際の開始は 10/12 09:00 です"


async def test_the_hint_is_hidden_without_a_push(user: User) -> None:
    task = Task(
        "後続", planned_start=datetime(2026, 10, 12, 9, 0), predecessors=["aaaaaaaa"]
    )
    mount_dialog(
        task,
        [],
        link_options={"aaaaaaaa": "設計"},
        finish_of=lambda pid: datetime(2026, 10, 5, 9, 0),
    )
    await open_dialog(user)
    await user.should_not_see(
        marker="task-predecessors-hint"
    )  # 非表示の要素は、User から見えない


async def test_changing_the_predecessors_counts_as_an_edit(user: User) -> None:
    task = Task("後続", id="bbbbbbbb")
    mount_dialog(task, [], link_options={"aaaaaaaa": "設計"})
    await open_dialog(user)
    user.find(marker="task-predecessors").elements.pop().set_value(["aaaaaaaa"])
    user.find(marker="task-cancel").click()
    await user.should_see(marker="close-save")  # 確認ダイアログが出る


async def set_kind(user: User, kind: TaskKind) -> None:
    user.find(marker="task-kind").elements.pop().set_value(kind)
    await asyncio.sleep(0.1)


async def test_the_kind_toggle_hides_and_shows_the_normal_fields(user: User) -> None:
    mount_dialog(None, [], members=[Member("佐藤")])
    await open_dialog(user)
    await user.should_see(marker="task-start-date")
    await set_kind(user, TaskKind.CHECKPOINT)
    for marker in (
        "task-start-date",
        "task-end-date",
        "task-effort",
        "task-assignee",
        "task-progress",
    ):
        await user.should_not_see(marker=marker)
    for marker in (
        "task-name",
        "task-deadline-date",
        "task-predecessors",
        "task-status",
        "task-category",
    ):
        await user.should_see(marker=marker)
    await set_kind(user, TaskKind.NORMAL)
    await user.should_see(marker="task-start-date")
    await user.should_see(marker="task-effort")


async def test_a_checkpoint_offers_only_two_statuses(user: User) -> None:
    task = Task("c", status=Status.RUNNING)
    mount_dialog(task, [])
    await open_dialog(user)
    await set_kind(user, TaskKind.CHECKPOINT)
    status = user.find(marker="task-status").elements.pop()
    assert list(status.options.values()) == ["未着手", "終了"]
    assert status.value == Status.NOT_STARTED  # 実行中は選べないので、未着手にする
    await set_kind(user, TaskKind.NORMAL)
    assert len(user.find(marker="task-status").elements.pop().options) == 4


async def test_saving_a_checkpoint_clears_the_normal_fields(user: User) -> None:
    saved: list[Task] = []
    task = Task(
        "設計",
        planned_start=datetime(2026, 10, 5, 9, 0),
        effort_hours=5.0,
        assignees=[Assignee("佐藤")],
    )
    mount_dialog(task, saved, members=[Member("佐藤")])
    await open_dialog(user)
    await set_kind(user, TaskKind.CHECKPOINT)
    user.find(marker="task-deadline-date").type("2026-10-12")
    user.find(marker="task-save").click()
    result = saved[0]
    assert result.kind is TaskKind.CHECKPOINT
    assert result.deadline == datetime(
        2026, 10, 12, 18, 0
    )  # 時刻を指定しない締切の、補う時刻
    assert (result.planned_start, result.effort_hours, result.assignees) == (
        None,
        0.0,
        [],
    )


async def test_a_checkpoint_without_a_deadline_shows_the_error(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("レビュー")
    await set_kind(user, TaskKind.CHECKPOINT)
    user.find(marker="task-save").click()
    await user.should_see("チェックポイントには締切を入れてください")
    assert saved == []


async def test_the_hint_warns_that_normal_fields_will_be_cleared(user: User) -> None:
    task = Task("設計", planned_start=datetime(2026, 10, 5, 9, 0), effort_hours=5.0)
    mount_dialog(task, [])
    await open_dialog(user)
    await user.should_not_see(marker="task-kind-hint")
    await set_kind(user, TaskKind.CHECKPOINT)
    hint = user.find(marker="task-kind-hint").elements.pop()
    assert hint.text == "保存すると、開始予定・工数・担当・実績は消えます"
    await set_kind(user, TaskKind.NORMAL)
    await user.should_not_see(marker="task-kind-hint")


async def test_a_new_checkpoint_has_no_hint(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    await set_kind(user, TaskKind.CHECKPOINT)
    await user.should_not_see(marker="task-kind-hint")


async def test_changing_the_kind_counts_as_an_edit(user: User) -> None:
    mount_dialog(Task("設計"), [])
    await open_dialog(user)
    await set_kind(user, TaskKind.CHECKPOINT)
    user.find(marker="task-cancel").click()
    await user.should_see(marker="close-save")


async def test_a_checkpoint_never_shows_the_pushed_start_hint(user: User) -> None:
    """チェックポイントは押し出されないので、「実際の開始」のヒントは出さない。トグルでも更新される。"""
    task = Task(
        "後続", planned_start=datetime(2026, 10, 5, 9, 0), predecessors=["aaaaaaaa"]
    )
    mount_dialog(
        task,
        [],
        link_options={"aaaaaaaa": "設計"},
        finish_of=lambda pid: datetime(2026, 10, 12, 9, 0),
    )
    await open_dialog(user)
    await user.should_see(marker="task-predecessors-hint")  # 通常: 押し出される
    await set_kind(user, TaskKind.CHECKPOINT)
    await user.should_not_see(marker="task-predecessors-hint")
    await set_kind(user, TaskKind.NORMAL)
    await user.should_see(marker="task-predecessors-hint")


async def test_selecting_a_predecessor_of_a_new_checkpoint_shows_no_hint(
    user: User,
) -> None:
    mount_dialog(
        None,
        [],
        link_options={"aaaaaaaa": "設計"},
        finish_of=lambda pid: datetime(2026, 10, 5, 15, 30),
    )
    await open_dialog(user)
    await set_kind(user, TaskKind.CHECKPOINT)
    user.find(marker="task-predecessors").elements.pop().set_value(["aaaaaaaa"])
    await asyncio.sleep(0.1)
    await user.should_not_see(marker="task-predecessors-hint")


TICKET = UrlTemplate("チケット", "https://example.com/{ID}")


def element(user: User, marker: str) -> ui.element:
    return user.find(marker=marker).elements.pop()


async def test_a_link_by_template_is_saved_with_the_id(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, url_templates=[TICKET])
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-url-add").click()
    user.find(marker="task-url-1-title").type("課題")
    element(user, "task-url-1-template").set_value("チケット")
    user.find(marker="task-url-1-value").type("231")
    user.find(marker="task-save").click()
    assert saved[0].urls == [TaskUrl("課題", "チケット", {"ID": "231"})]


async def test_a_plain_url_link_is_the_default(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, url_templates=[TICKET])
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-url-add").click()
    assert element(user, "task-url-1-template").value == ""
    user.find(marker="task-url-1-value").type("https://example.com/a")
    user.find(marker="task-save").click()
    assert saved[0].urls == [TaskUrl("", None, {"URL": "https://example.com/a"})]


async def test_the_value_label_and_text_follow_the_template_choice(user: User) -> None:
    mount_dialog(None, [], url_templates=[TICKET])
    await open_dialog(user)
    user.find(marker="task-url-add").click()
    user.find(marker="task-url-1-value").type("https://example.com/a")
    assert element(user, "task-url-1-value").props["label"] == "URL"
    element(user, "task-url-1-template").set_value("チケット")
    assert element(user, "task-url-1-value").props["label"] == "ID"
    assert (
        element(user, "task-url-1-value").value == ""
    )  # なし → あり では、値を空にする
    user.find(marker="task-url-1-value").type("231")
    element(user, "task-url-1-template").set_value("")
    assert element(user, "task-url-1-value").props["label"] == "URL"
    assert element(user, "task-url-1-value").value == ""


async def test_an_incomplete_link_keeps_the_dialog_open_with_a_row_number(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, url_templates=[TICKET])
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-url-add").click()
    element(user, "task-url-1-template").set_value("チケット")
    user.find(marker="task-save").click()
    await user.should_see("リンク1行目")
    assert saved == []


async def test_empty_rows_are_ignored_and_rows_can_be_removed(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-url-add").click()
    user.find(marker="task-url-add").click()
    user.find(marker="task-url-2-value").type("https://example.com/b")
    user.find(marker="task-url-1-remove").click()
    user.find(marker="task-url-add").click()  # 空の行
    user.find(marker="task-save").click()
    assert saved[0].urls == [TaskUrl("", None, {"URL": "https://example.com/b"})]


async def test_existing_links_are_shown_and_kept(user: User) -> None:
    saved: list[Task] = []
    task = Task("設計", urls=[TaskUrl("課題", "チケット", {"ID": "231"})])
    mount_dialog(task, saved, url_templates=[TICKET])
    await open_dialog(user)
    assert element(user, "task-url-1-title").value == "課題"
    assert element(user, "task-url-1-template").value == "チケット"
    assert element(user, "task-url-1-value").value == "231"
    user.find(marker="task-save").click()
    assert saved[0].urls == task.urls


async def test_the_open_button_opens_the_resolved_url(user: User) -> None:
    opened: list[str] = []
    task = Task("設計", urls=[TaskUrl("", "チケット", {"ID": "a b"})])
    mount_dialog(task, [], url_templates=[TICKET], opened=opened)
    await open_dialog(user)
    user.find(marker="task-url-1-open").click()
    assert opened == ["https://example.com/a%20b"]


async def test_the_open_button_refuses_an_unusable_row(user: User) -> None:
    opened: list[str] = []
    mount_dialog(None, [], opened=opened)
    await open_dialog(user)
    user.find(marker="task-url-add").click()
    user.find(marker="task-url-1-value").type("javascript:alert(1)")
    user.find(marker="task-url-1-open").click()
    assert opened == []
    assert user.notify.contains("http")


async def test_a_failure_to_open_is_notified(user: User) -> None:
    def fail(url: str) -> None:
        raise OSError("ブラウザを開けませんでした")

    task = Task("設計", urls=[TaskUrl("", None, {"URL": "https://example.com/a"})])

    @ui.page("/")
    def index() -> None:
        ui.button(
            "open",
            on_click=lambda: open_task_dialog(task, lambda t: None, open_url=fail),
        )

    await open_dialog(user)
    user.find(marker="task-url-1-open").click()
    assert user.notify.contains("ブラウザを開けませんでした")


async def test_an_untouched_link_section_does_not_ask_when_closing(user: User) -> None:
    task = Task("設計", urls=[TaskUrl("", None, {"URL": "https://example.com/a"})])
    mount_dialog(task, [])
    await open_dialog(user)
    user.find(marker="task-cancel").click()
    assert dialog_of(user).value is False
    assert confirm_dialog_of(user).value is False


async def test_a_link_change_counts_as_an_edit_when_closing(user: User) -> None:
    mount_dialog(Task("設計"), [])
    await open_dialog(user)
    user.find(marker="task-url-add").click()
    user.find(marker="task-url-1-value").type("https://example.com/a")
    user.find(marker="task-cancel").click()
    assert dialog_of(user).value is True
    assert confirm_dialog_of(user).value is True


async def test_a_checkpoint_can_hold_links(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("節目")
    await set_kind(user, TaskKind.CHECKPOINT)
    user.find(marker="task-deadline-date").type("2026-10-20")
    user.find(marker="task-url-add").click()
    user.find(marker="task-url-1-value").type("https://example.com/doc")
    user.find(marker="task-save").click()
    assert saved[0].kind is TaskKind.CHECKPOINT
    assert saved[0].urls == [TaskUrl("", None, {"URL": "https://example.com/doc"})]


SATO = Member("佐藤", 1.0)


async def test_a_second_assignee_row_can_be_added_and_saved(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, members=[TANAKA, SUZUKI])
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("田中")
    user.find(marker="task-assignee-add").click()
    with user.client:
        user.find(marker="task-assignee-2").elements.pop().set_value("鈴木")
        user.find(marker="task-allocation-2").elements.pop().set_value(50)
    user.find(marker="task-save").click()
    assert saved[0].assignees == [
        Assignee("田中", 1.0),
        Assignee("鈴木", pytest.approx(0.5)),
    ]


async def test_a_member_chosen_in_one_row_is_not_offered_in_the_others(
    user: User,
) -> None:
    mount_dialog(None, [], members=[TANAKA, SUZUKI, SATO])
    await open_dialog(user)
    user.find(marker="task-assignee-add").click()
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("田中")
    second = user.find(marker="task-assignee-2").elements.pop()
    assert second.options == {"": "(なし)", "鈴木": "鈴木", "佐藤": "佐藤"}
    first = user.find(marker="task-assignee").elements.pop()
    assert first.options == {
        "": "(なし)",
        "田中": "田中",
        "鈴木": "鈴木",
        "佐藤": "佐藤",
    }


async def test_removing_a_row_returns_the_member_to_the_others(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, members=[TANAKA, SUZUKI])
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-assignee-add").click()
    with user.client:
        user.find(marker="task-assignee-2").elements.pop().set_value("鈴木")
    user.find(marker="task-assignee-remove-2").click()
    user.find(marker="task-save").click()
    assert saved[0].assignees == []


async def test_existing_assignees_open_as_rows(user: User) -> None:
    task = Task("旧", assignees=[Assignee("田中", 0.5), Assignee("鈴木", 0.25)])
    mount_dialog(task, [], members=[TANAKA, SUZUKI])
    await open_dialog(user)
    assert user.find(marker="task-assignee").elements.pop().value == "田中"
    assert user.find(marker="task-allocation").elements.pop().value == 50
    assert user.find(marker="task-assignee-2").elements.pop().value == "鈴木"
    assert user.find(marker="task-allocation-2").elements.pop().value == 25


async def test_the_conversion_adds_up_every_assignee(user: User) -> None:
    mount_dialog(None, [], members=[Member("田中", 1.0), Member("鈴木", 1.0)])
    await open_dialog(user)
    conversion = user.find(marker="task-conversion").elements.pop()
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("田中")
    user.find(marker="task-assignee-add").click()
    with user.client:
        user.find(marker="task-assignee-2").elements.pop().set_value("鈴木")
        user.find(marker="task-allocation-2").elements.pop().set_value(50)
    user.find(marker="task-effort").clear().type("19.5")
    # 換算率 1.0×100% + 1.0×50% = 150% → 19.5h / 1.5 / 6.5h = 2.0日
    assert (
        conversion.text
        == "換算率 150%(田中 100%×100% + 鈴木 100%×50%)→ 19.5h は約 2.0日分"
    )


async def test_two_assignees_shorten_the_computed_end(user: User) -> None:
    mount_dialog(None, [], members=[Member("田中", 1.0), Member("鈴木", 1.0)])
    await open_dialog(user)
    user.find(marker="task-start-date").type("2026-10-09")
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("田中")
    user.find(marker="task-assignee-add").click()
    with user.client:
        user.find(marker="task-assignee-2").elements.pop().set_value("鈴木")
    user.find(marker="task-effort").clear().type("13")
    # 13h / 2.0 = 6.5h → 金のうちに終わる
    assert (
        user.find(marker="task-end-computed").elements.pop().value == "2026-10-09 15:30"
    )


async def test_adding_a_row_counts_as_a_change_on_close(user: User) -> None:
    mount_dialog(Task("旧"), [], members=[TANAKA])
    await open_dialog(user)
    user.find(marker="task-assignee-add").click()
    user.find(marker="task-cancel").click()
    await user.should_see(marker="close-save")


async def test_the_assignee_rows_are_hidden_for_a_checkpoint(user: User) -> None:
    mount_dialog(None, [], members=[TANAKA])
    await open_dialog(user)
    await user.should_see(marker="task-assignee-add")
    with user.client:
        user.find(marker="task-kind").elements.pop().set_value(TaskKind.CHECKPOINT)
    await user.should_not_see(marker="task-assignee-add")


async def test_the_conversion_uses_the_effective_ratio(user: User) -> None:
    members = [Member("田中", 1.0, {"経験": "上級"})]
    mount_dialog(
        None, [], members=members, parameters=[Parameter("経験", [Level("上級", 0.2)])]
    )
    await open_dialog(user)
    conversion = user.find(marker="task-conversion").elements.pop()
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("田中")
    user.find(marker="task-effort").clear().type("15")
    # 実効比率 120%。15h / 1.2 / 6.5h = 1.92日
    assert conversion.text == "換算率 120%(田中 120%×100%)→ 15h は約 1.9日分"


async def test_the_computed_end_follows_the_parameters_in_the_dialog(
    user: User,
) -> None:
    members = [Member("田中", 1.0, {"経験": "上級"})]
    mount_dialog(
        None, [], members=members, parameters=[Parameter("経験", [Level("上級", 0.5)])]
    )
    await open_dialog(user)
    user.find(marker="task-start-date").type("2026-10-09")
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("田中")
    user.find(marker="task-effort").clear().type("15")
    # 15h / 1.5 = 10h → 金6.5h + 月3.5h
    assert (
        user.find(marker="task-end-computed").elements.pop().value == "2026-10-12 12:30"
    )


async def test_the_name_input_is_cut_to_the_limit_in_characters(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    name = user.find(marker="task-name").elements.pop()
    assert (
        name._props.get("maxlength") is None
    )  # ブラウザの maxlength は UTF-16 単位で、文字数とずれる
    name.set_value("あ" * 60)
    assert name.value == "あ" * 50
    name.set_value("😀" * 50)  # 絵文字は 1 文字と数える(UTF-16 では 2 単位)
    assert name.value == "😀" * 50
    name.set_value("a\nb" + "c" * 60)  # 改行は空白に替えてから切る
    assert name.value == "a b" + "c" * 47
    user.find(marker="task-save").click()
    assert len(saved[0].name) == 50


async def test_the_name_input_is_a_full_width_growing_textarea(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    name = user.find(marker="task-name").elements.pop()
    assert isinstance(name, ui.textarea)  # 長い名前は折り返す
    assert "w-full" in name.classes  # 他の入力欄と同じ幅
    assert name._props.get("autogrow") is True
    assert str(name._props.get("rows")) == "1"  # 短いうちは 1 行の高さ


async def test_enter_in_the_name_does_not_add_a_line_break(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    name = user.find(marker="task-name").elements.pop()
    assert any(
        ev.type == "keydown.enter.prevent" for ev in name._event_listeners.values()
    )


async def test_a_pasted_line_break_in_the_name_becomes_a_space(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    name = user.find(marker="task-name").elements.pop()
    name.set_value("a\nb\tc")
    assert name.value == "a b c"
    user.find(marker="task-save").click()
    assert saved[0].name == "a b c"


TODAY = date(2026, 10, 12)  # 月曜


def blur(user: User, marker: str) -> None:
    """入力欄を離れたときの処理(blur)を呼ぶ。User のシミュレーションには、フォーカスの移動がないため。"""
    element = user.find(marker=marker).elements.pop()
    for listener in element._event_listeners.values():
        if listener.type == "blur":
            events.handle_event(
                listener.handler,
                events.GenericEventArguments(
                    sender=element, client=element.client, args={}
                ),
            )


@pytest.fixture
def fixed_today(monkeypatch: pytest.MonkeyPatch) -> date:
    monkeypatch.setattr("projectapp.task_dialog.today", lambda: TODAY)
    return TODAY


async def test_blur_completes_short_dates_and_times(
    user: User, fixed_today: date
) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-start-use-time").click()
    user.find(marker="task-start-date").type("10/15")
    blur(user, "task-start-date")
    assert user.find(marker="task-start-date").elements.pop().value == "2026-10-15"
    user.find(marker="task-start-time").clear().type("930")
    blur(user, "task-start-time")
    assert user.find(marker="task-start-time").elements.pop().value == "09:30"


@pytest.mark.parametrize("key", ["end", "deadline"])
async def test_a_short_end_or_deadline_is_read_after_the_start(
    user: User, fixed_today: date, key: str
) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    field = f"task-{key}-date"
    user.find(marker=field).type("10/01")  # 開始が空なら、少し前の日は今年のまま
    blur(user, field)
    assert user.find(marker=field).elements.pop().value == "2026-10-01"
    user.find(marker="task-start-date").type("2027-01-05")
    user.find(marker=field).clear().type("12/20")
    blur(user, field)
    assert user.find(marker=field).elements.pop().value == "2027-12-20"


async def test_a_short_start_does_not_depend_on_the_deadline(
    user: User, fixed_today: date
) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-deadline-date").type("2027-12-20")
    user.find(marker="task-start-date").type("10/01")
    blur(user, "task-start-date")
    assert user.find(marker="task-start-date").elements.pop().value == "2026-10-01"


async def test_a_short_actual_date_is_not_read_in_the_future(
    user: User, fixed_today: date
) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-actual-start-date").type("12/28")
    blur(user, "task-actual-start-date")
    assert (
        user.find(marker="task-actual-start-date").elements.pop().value == "2025-12-28"
    )


async def test_blur_leaves_unreadable_text_as_typed(
    user: User, fixed_today: date
) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-start-date").type("2026-1")  # 入力の途中
    blur(user, "task-start-date")
    assert user.find(marker="task-start-date").elements.pop().value == "2026-1"


async def test_shortcut_chips_fill_the_date(user: User, fixed_today: date) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-start-shortcut-tomorrow").click()
    user.find(marker="task-deadline-shortcut-next-monday").click()
    assert user.find(marker="task-start-date").elements.pop().value == "2026-10-13"
    assert user.find(marker="task-deadline-date").elements.pop().value == "2026-10-19"
    user.find(marker="task-save").click()
    assert saved[0].planned_start == datetime(2026, 10, 13, 9, 0)
    assert saved[0].deadline == datetime(2026, 10, 19, 18, 0)


async def test_the_end_chips_show_only_while_the_end_is_editable(
    user: User, fixed_today: date
) -> None:
    mount_dialog(Task("a", effort_hours=8.0), [])
    await open_dialog(user)
    await user.should_not_see(
        marker="task-end-shortcut-today"
    )  # 工数があり、算出値のとき
    user.find(marker="task-end-manual").click()
    await user.should_see(marker="task-end-shortcut-today")


async def test_date_and_time_share_a_row_and_the_dialog_is_wider(user: User) -> None:
    mount_dialog(Task("a", planned_start=datetime(2026, 10, 5, 10, 0)), [])
    await open_dialog(user)
    day = user.find(marker="task-start-date").elements.pop()
    clock = user.find(marker="task-start-time").elements.pop()
    assert (
        day.parent_slot.parent is clock.parent_slot.parent
    )  # 日付と時刻は、同じ行の直下
    assert isinstance(day.parent_slot.parent, ui.row)
    card = next(a for a in day.ancestors() if isinstance(a, ui.card))
    assert "w-[44rem]" in card.classes


def set_unit(user: User, unit: EffortUnit) -> None:
    user.find(marker="task-effort-unit").elements.pop().set_value(unit)


async def test_the_effort_unit_converts_to_hours_on_save(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    set_unit(user, EffortUnit.DAYS)
    user.find(marker="task-effort").type("2")
    user.find(marker="task-save").click()
    assert saved[0].effort_hours == 13.0  # 2日 × 6.5h


@pytest.mark.parametrize(
    "unit, typed, hours",
    [
        (EffortUnit.HOURS, "8", 8.0),
        (EffortUnit.WEEKS, "3", 97.5),
        (EffortUnit.MONTHS, "1", 130.0),
    ],
)
async def test_each_unit_converts(
    user: User, unit: EffortUnit, typed: str, hours: float
) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    set_unit(user, unit)
    user.find(marker="task-effort").type(typed)
    user.find(marker="task-save").click()
    assert saved[0].effort_hours == hours


async def test_the_unit_follows_the_daily_hours(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, daily_hours=8.0)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    set_unit(user, EffortUnit.DAYS)
    user.find(marker="task-effort").type("2")
    user.find(marker="task-save").click()
    assert saved[0].effort_hours == 16.0


async def test_switching_the_unit_does_not_change_the_hours(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-effort").type("10")
    set_unit(user, EffortUnit.DAYS)
    assert (
        user.find(marker="task-effort").elements.pop().value == 1.54
    )  # 表示だけ丸める
    set_unit(user, EffortUnit.HOURS)
    assert user.find(marker="task-effort").elements.pop().value == 10
    set_unit(user, EffortUnit.DAYS)  # 日のまま保存しても、時間は 10h
    user.find(marker="task-save").click()
    assert saved[0].effort_hours == 10.0


async def test_a_preset_chip_sets_the_hours_in_the_current_unit(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    set_unit(user, EffortUnit.DAYS)
    user.find(marker="task-effort-preset-4").click()
    assert (
        user.find(marker="task-effort").elements.pop().value == 0.62
    )  # 4h = 0.615日(表示)
    user.find(marker="task-save").click()
    assert saved[0].effort_hours == 4.0


async def test_the_reference_shows_the_month_comparison(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    reference = user.find(marker="task-effort-reference").elements.pop()
    assert reference.text == ""
    set_unit(user, EffortUnit.MONTHS)
    assert reference.text == "1月 = 20日 × 6.5h = 130h / 参考: 標準 8h × 20日 = 160h"
    set_unit(user, EffortUnit.DAYS)
    assert reference.text == "1日 = 6.5h(稼働可能時間)"


async def test_an_existing_effort_opens_in_hours(user: User) -> None:
    mount_dialog(Task("a", effort_hours=12.0), [])
    await open_dialog(user)
    assert user.find(marker="task-effort").elements.pop().value == 12.0
    assert user.find(marker="task-effort-unit").elements.pop().value is EffortUnit.HOURS


async def test_hours_with_three_decimals_are_rejected_with_a_message(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-effort").type("1.234")
    user.find(marker="task-save").click()
    assert saved == []
    await user.should_see("工数は小数点以下2桁")


async def test_an_existing_three_decimal_effort_can_be_saved_untouched(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(Task("a", effort_hours=1.234), saved)
    await open_dialog(user)
    user.find(marker="task-name").clear().type("改名")
    user.find(marker="task-save").click()
    assert saved[0].effort_hours == 1.234


async def test_the_effort_change_updates_the_computed_end_and_the_conversion(
    user: User,
) -> None:
    mount_dialog(None, [], members=[Member("田中", 1.0)])
    await open_dialog(user)
    user.find(marker="task-start-date").type("2026-10-05")
    set_unit(user, EffortUnit.DAYS)
    user.find(marker="task-effort").type("2")
    assert (
        user.find(marker="task-end-computed").elements.pop().value != ""
    )  # 13h から算出


async def test_the_allocation_hides_again_when_cleared_and_keeps_its_value(
    user: User,
) -> None:
    mount_dialog(None, [], members=[TANAKA])
    await open_dialog(user)
    select = user.find(marker="task-assignee").elements.pop()
    with user.client:
        select.set_value("田中")
        user.find(marker="task-allocation").elements.pop().set_value(50)
        select.set_value("")  # (なし)
    await user.should_not_see(marker="task-allocation")
    with user.client:
        select.set_value("田中")
    assert (
        user.find(marker="task-allocation").elements.pop().value == 50
    )  # 隠しても値は残る


def rich_task() -> Task:
    return Task(
        "a",
        category_id="c1",
        assignees=[Assignee("田中", 0.5)],
        predecessors=["p1"],
        priority=Priority.HIGH,
        color="#123456",
        urls=[TaskUrl("仕様", None, {"URL": "https://example.com/spec"})],
    )


RICH_MEMBERS = {
    "link_options": {"p1": "先行"},
    "categories": [Category("開発", id="c1")],
    "members": [Member("田中", 1.0)],
}


def section_of(user: User, key: str) -> ui.expansion:
    return user.find(marker=f"task-section-{key}").elements.pop()


async def test_a_new_task_opens_only_the_basic_fields(user: User) -> None:
    mount_dialog(None, [], **RICH_MEMBERS)
    await open_dialog(user)
    for key in ("assignees", "actuals", "related"):
        assert section_of(user, key).value is False
    for marker in (
        "task-name",
        "task-kind",
        "task-category",
        "task-start-date",
        "task-effort",
        "task-status",
    ):
        await user.should_see(marker=marker)


async def test_an_edit_opens_the_sections_with_values(user: User) -> None:
    mount_dialog(
        Task("a", progress=40, assignees=[Assignee("田中", 0.5)]), [], **RICH_MEMBERS
    )
    await open_dialog(user)
    assert section_of(user, "assignees").value is True
    assert section_of(user, "actuals").value is True
    assert section_of(user, "related").value is False


async def test_a_saved_state_is_used_but_valued_sections_still_open(user: User) -> None:
    mount_dialog(Task("a", progress=40), [], sections=["related"], **RICH_MEMBERS)
    await open_dialog(user)
    assert section_of(user, "related").value is True  # 保存した開閉
    assert section_of(user, "actuals").value is True  # 値があるので開く
    assert section_of(user, "assignees").value is False


async def test_toggling_a_section_reports_the_open_sections(user: User) -> None:
    changed: list[list[str]] = []
    mount_dialog(None, [], on_sections_change=changed.append, **RICH_MEMBERS)
    await open_dialog(user)
    section_of(user, "related").set_value(True)
    section_of(user, "assignees").set_value(True)
    section_of(user, "related").set_value(False)
    assert changed == [["related"], ["assignees", "related"], ["assignees"]]


async def test_toggling_a_section_alone_is_not_a_change(user: User) -> None:
    mount_dialog(rich_task(), [], **RICH_MEMBERS)
    await open_dialog(user)
    section_of(user, "related").set_value(False)
    user.find(marker="task-cancel").click()
    assert dialog_of(user).value is False
    assert confirm_dialog_of(user).value is False


async def test_closed_sections_keep_their_values_through_a_save(user: User) -> None:
    saved: list[Task] = []
    original = rich_task()
    mount_dialog(original, saved, sections=[], **RICH_MEMBERS)
    await open_dialog(user)
    for key in ("assignees", "actuals", "related"):
        section_of(user, key).set_value(False)
    user.find(marker="task-name").clear().type("改名")
    user.find(marker="task-save").click()
    result = saved[0]
    assert result.name == "改名"
    assert result.category_id == "c1"
    assert [(a.name, a.allocation) for a in result.assignees] == [("田中", 0.5)]
    assert result.predecessors == ["p1"]
    assert result.priority is Priority.HIGH
    assert result.color == "#123456"
    assert result.urls == original.urls


async def test_a_closed_section_shows_its_summary_in_the_header(user: User) -> None:
    task = Task(
        "a",
        assignees=[Assignee("田中", 1.0), Assignee("鈴木", 0.5)],
        progress=40,
        predecessors=["p1"],
        priority=Priority.HIGH,
    )
    mount_dialog(
        task,
        [],
        members=[Member("田中", 1.0), Member("鈴木", 1.0)],
        link_options={"p1": "先行"},
    )
    await open_dialog(user)
    assert (
        section_of(user, "assignees").props["caption"] == ""
    )  # 開いている間は出さない
    for key in ("assignees", "actuals", "related"):
        section_of(user, key).set_value(False)
    assert section_of(user, "assignees").props["caption"] == "田中 100%・鈴木 50%"
    assert section_of(user, "actuals").props["caption"] == "進捗 40%"
    assert section_of(user, "related").props["caption"] == "先行 1・優先度 高"
    section_of(user, "actuals").set_value(True)
    assert section_of(user, "actuals").props["caption"] == ""


async def test_an_empty_closed_section_has_no_summary(user: User) -> None:
    mount_dialog(None, [], **RICH_MEMBERS)
    await open_dialog(user)
    for key in ("assignees", "actuals", "related"):
        assert section_of(user, key).props["caption"] == ""


async def test_the_summary_follows_edits_made_while_open(user: User) -> None:
    mount_dialog(None, [], sections=["actuals"], **RICH_MEMBERS)
    await open_dialog(user)
    task_progress_input(user).set_value(70)
    section_of(user, "actuals").set_value(False)
    assert section_of(user, "actuals").props["caption"] == "進捗 70%"


async def test_an_error_in_a_closed_section_opens_it(user: User) -> None:
    mount_dialog(None, [], actual_mode=INTERVALS, actual_time_optional=False)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    section_of(user, "actuals").set_value(True)
    user.find(marker="task-interval-add").click()
    user.find(marker="task-interval-0-start-date").type("2026-10-05")  # 時刻がない
    section_of(user, "actuals").set_value(False)
    user.find(marker="task-save").click()
    assert section_of(user, "actuals").value is True
    await user.should_see("区間 1: 日付と時刻を両方入れてください")


async def test_an_error_in_the_simple_actuals_opens_the_section(user: User) -> None:
    mount_dialog(None, [], actual_time_optional=False)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    section_of(user, "actuals").set_value(True)
    user.find(marker="task-actual-start-date").type("2026-10-05")  # 時刻がない
    section_of(user, "actuals").set_value(False)
    user.find(marker="task-save").click()
    assert section_of(user, "actuals").value is True


async def test_an_out_of_range_year_in_the_simple_actuals_opens_the_section(
    user: User,
) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    section_of(user, "actuals").set_value(True)
    user.find(marker="task-actual-start-date").type("1999-10-05")
    user.find(marker="task-actual-start-time").clear().type("09:00")
    section_of(user, "actuals").set_value(False)
    user.find(marker="task-save").click()
    assert section_of(user, "actuals").value is True


async def test_a_bad_link_opens_the_related_section(user: User) -> None:
    mount_dialog(Task("a"), [])
    await open_dialog(user)
    section_of(user, "related").set_value(True)
    user.find(marker="task-url-add").click()
    user.find(marker="task-url-1-value").type("ftp://example.com")
    section_of(user, "related").set_value(False)
    user.find(marker="task-save").click()
    assert section_of(user, "related").value is True


async def test_opening_a_section_for_an_error_is_not_saved(user: User) -> None:
    changed: list[list[str]] = []
    mount_dialog(None, [], actual_mode=INTERVALS, on_sections_change=changed.append)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    section_of(user, "actuals").set_value(True)
    user.find(marker="task-interval-add").click()
    user.find(marker="task-interval-0-start-date").type("2026-10-05")
    section_of(user, "actuals").set_value(False)
    changed.clear()
    user.find(marker="task-save").click()
    assert changed == []


async def test_a_checkpoint_hides_the_normal_sections(user: User) -> None:
    mount_dialog(None, [], **RICH_MEMBERS)
    await open_dialog(user)
    user.find(marker="task-kind").elements.pop().set_value(TaskKind.CHECKPOINT)
    for marker in (
        "task-start-date",
        "task-effort",
        "task-actual-start-date",
        "task-section-assignees",
        "task-section-actuals",
    ):
        await user.should_not_see(marker=marker)
    await user.should_see(marker="task-deadline-date")
    await user.should_see(marker="task-section-related")
    user.find(marker="task-kind").elements.pop().set_value(TaskKind.NORMAL)
    for marker in ("task-effort", "task-section-assignees", "task-section-actuals"):
        await user.should_see(marker=marker)


async def test_the_conversion_is_shown_in_the_basic_fields(user: User) -> None:
    task = Task("a", effort_hours=13.0, assignees=[Assignee("田中", 0.5)])
    mount_dialog(task, [], members=[Member("田中", 0.5)])
    await open_dialog(user)
    section_of(user, "assignees").set_value(False)
    conversion = user.find(marker="task-conversion").elements.pop()
    assert "換算率" in conversion.text


async def test_clearing_the_assignee_after_editing_the_hidden_allocation_is_not_a_change(
    user: User,
) -> None:
    mount_dialog(None, [], members=[TANAKA])
    await open_dialog(user)
    select = user.find(marker="task-assignee").elements.pop()
    with user.client:
        select.set_value("田中")
        user.find(marker="task-allocation").elements.pop().set_value(50)
        select.set_value("")  # (なし)に戻す。割り当て率は隠れて、値だけが残る
    user.find(marker="task-cancel").click()
    assert (
        dialog_of(user).value is False
    )  # 実質、何も変わっていないので、確認なしで閉じる
    assert confirm_dialog_of(user).value is False


async def test_a_real_allocation_change_still_asks_before_closing(user: User) -> None:
    mount_dialog(None, [], members=[TANAKA])
    await open_dialog(user)
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("田中")
        user.find(marker="task-allocation").elements.pop().set_value(50)
    user.find(marker="task-cancel").click()
    assert confirm_dialog_of(user).value is True


async def test_a_summary_dialog_shows_only_name_category_priority_and_links(
    user: User,
) -> None:
    mount_dialog(Task("m", id="m", kind=TaskKind.SUMMARY, children=["a"]), [])
    await open_dialog(user)
    await user.should_see(marker="task-name")
    await user.should_see(marker="task-category")
    for marker in (
        "task-status",
        "task-kind",
        "task-predecessors",
        "task-color",
        "task-conversion",
    ):
        await user.should_not_see(marker=marker)


async def test_a_summary_dialog_saves_a_summary(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(
        Task("m", id="m", kind=TaskKind.SUMMARY, children=["a"], effort_hours=0.0),
        saved,
    )
    await open_dialog(user)
    user.find(marker="task-name").type("改名")
    user.find(marker="task-save").click()
    assert (saved[0].kind, saved[0].children, saved[0].name.endswith("改名")) == (
        TaskKind.SUMMARY,
        ["a"],
        True,
    )


async def test_the_kind_toggle_never_offers_summary(user: User) -> None:
    mount_dialog(Task("x"), [])
    await open_dialog(user)
    toggle = user.find(marker="task-kind").elements.pop()
    assert TaskKind.SUMMARY not in toggle.options


async def test_decompose_button_calls_back_without_closing_the_edit_dialog(
    user: User,
) -> None:
    calls: list[Callable[[], object]] = []
    mount_dialog(Task("x"), [], on_decompose=calls.append)
    await open_dialog(user)
    user.find(marker="task-decompose").click()
    assert len(calls) == 1
    await user.should_see(
        marker="task-save"
    )  # 閉じて開くと画面が一瞬消えるので、編集は開いたまま重ねる
    assert dialog_of(user).value is True
    calls[0]()  # 分解に成功したときに、呼び出し側が閉じる
    assert dialog_of(user).value is False


async def test_decompose_button_is_not_shown_for_a_new_task(user: User) -> None:
    mount_dialog(None, [], on_decompose=lambda close: None)
    await open_dialog(user)
    await user.should_not_see(marker="task-decompose")


async def test_decompose_button_is_not_shown_for_a_checkpoint(user: User) -> None:
    mount_dialog(
        Task("c", kind=TaskKind.CHECKPOINT, deadline=datetime(2026, 10, 12, 17)),
        [],
        on_decompose=lambda close: None,
    )
    await open_dialog(user)
    await user.should_not_see(marker="task-decompose")


async def test_decompose_button_is_not_shown_for_a_task_with_actuals(
    user: User,
) -> None:
    task = Task(
        "r", actuals=[Actual(datetime(2026, 10, 6, 9), datetime(2026, 10, 6, 12))]
    )
    mount_dialog(task, [], on_decompose=lambda close: None)
    await open_dialog(user)
    await user.should_not_see(marker="task-decompose")


async def test_decompose_button_asks_to_save_first_when_the_form_was_edited(
    user: User,
) -> None:
    calls: list[str] = []
    mount_dialog(Task("x"), [], on_decompose=lambda close: calls.append("go"))
    await open_dialog(user)
    user.find(marker="task-name").type("変更")
    user.find(marker="task-decompose").click()
    assert calls == []
    await user.should_see("保存してから分解")


@pytest.mark.parametrize("fields", [{"status": Status.RUNNING}, {"progress": 40}])
async def test_decompose_button_is_not_shown_for_a_task_with_status_or_progress(
    user: User, fields: dict[str, object]
) -> None:
    mount_dialog(Task("r", **fields), [], on_decompose=lambda close: None)  # type: ignore[arg-type]
    await open_dialog(user)
    await user.should_not_see(marker="task-decompose")


async def test_deleting_a_summary_says_the_children_stay(user: User) -> None:
    summary = Task("まとめ", id="m", kind=TaskKind.SUMMARY, children=["a", "b"])
    mount_dialog(summary, [], deleted=[])
    await open_dialog(user)
    user.find(marker="task-delete").click()
    await user.should_see("子のタスク 2 件は、通常のタスクとして残ります")


REASSIGN_NOW = datetime(2026, 10, 14, 10, 0)  # 水曜
FAST = Member("早", 1.0)
SLOW = Member("遅", 0.5)


def reassign_task(**kwargs) -> Task:
    base = dict(
        name="設計",
        planned_start=datetime(2026, 10, 12, 9, 0),
        effort_hours=16.0,
        status=Status.RUNNING,
        progress=50,
        assignees=[Assignee("早", 1.0)],
    )
    return Task(**{**base, **kwargs})


async def switch_to_slow(user: User, saved: list[Task], task: Task) -> None:
    mount_dialog(task, saved, members=[FAST, SLOW], now=lambda: REASSIGN_NOW)
    await open_dialog(user)
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("遅")
    user.find(marker="task-save").click()


async def test_switching_a_member_with_progress_asks_for_a_review(user: User) -> None:
    saved: list[Task] = []
    await switch_to_slow(user, saved, reassign_task())
    await user.should_see(marker="reassign-text")
    assert saved == []
    assert "2026-10-16 13:00" in user.find(marker="reassign-text").elements.pop().text


async def test_the_review_uses_the_unclamped_ratio_of_the_new_member(
    user: User,
) -> None:
    saved: list[Task] = []
    big = Member(
        "大", 2.0, ratio_unclamped=True
    )  # 200%。丸め直すと 150% になり、完了予定が遅くなる
    mount_dialog(reassign_task(), saved, members=[FAST, big], now=lambda: REASSIGN_NOW)
    await open_dialog(user)
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("大")
    user.find(marker="task-save").click()
    await user.should_see(marker="reassign-text")
    assert (
        "2026-10-14 14:00" in user.find(marker="reassign-text").elements.pop().text
    )  # 残り 8h ÷ 200% = 4h


async def test_applying_the_review_saves_the_end_as_manual(user: User) -> None:
    saved: list[Task] = []
    await switch_to_slow(user, saved, reassign_task())
    user.find(marker="reassign-apply").click()
    assert len(saved) == 1
    assert saved[0].planned_end == datetime(2026, 10, 16, 13, 0)
    assert saved[0].planned_end_manual is True
    assert saved[0].effort_hours == 16.0
    assert saved[0].progress == 50
    assert saved[0].assignees == [Assignee("遅", 1.0)]


async def test_skipping_the_review_saves_without_touching_the_end(user: User) -> None:
    saved: list[Task] = []
    await switch_to_slow(user, saved, reassign_task())
    user.find(marker="reassign-skip").click()
    assert len(saved) == 1
    assert saved[0].planned_end is None
    assert saved[0].planned_end_manual is False
    assert saved[0].assignees == [Assignee("遅", 1.0)]


async def test_going_back_keeps_the_dialog_open_and_saves_nothing(user: User) -> None:
    saved: list[Task] = []
    await switch_to_slow(user, saved, reassign_task())
    user.find(marker="reassign-back").click()
    assert saved == []
    await user.should_see(marker="task-save")


async def test_changing_only_the_allocation_also_asks(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(reassign_task(), saved, members=[FAST, SLOW], now=lambda: REASSIGN_NOW)
    await open_dialog(user)
    with user.client:
        user.find(marker="task-allocation").elements.pop().set_value(50)
    user.find(marker="task-save").click()
    await user.should_see(marker="reassign-text")


async def test_a_task_without_records_is_saved_without_asking(user: User) -> None:
    saved: list[Task] = []
    await switch_to_slow(user, saved, reassign_task(progress=None))
    assert len(saved) == 1


async def test_an_unchanged_rate_is_saved_without_asking(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(reassign_task(), saved, members=[FAST, SLOW], now=lambda: REASSIGN_NOW)
    await open_dialog(user)
    user.find(marker="task-name").type("改")
    user.find(marker="task-save").click()
    assert len(saved) == 1


async def test_a_finished_progress_is_saved_without_asking(user: User) -> None:
    saved: list[Task] = []
    await switch_to_slow(user, saved, reassign_task(progress=100))
    assert len(saved) == 1


async def test_a_new_task_is_saved_without_asking(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, members=[FAST, SLOW], now=lambda: REASSIGN_NOW)
    await open_dialog(user)
    user.find(marker="task-name").type("新規")
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("遅")
    user.find(marker="task-save").click()
    assert len(saved) == 1


SAT_WORKER = Member(
    "田中", 1.0, work_days=[WorkDay(date(2026, 10, 10), time(9), time(15, 30))]
)


async def test_the_computed_end_uses_the_assignees_work_days(user: User) -> None:
    task = Task(
        "t",
        planned_start=datetime(2026, 10, 9, 9),
        effort_hours=13,
        assignees=[Assignee("田中", 1.0)],
    )
    mount_dialog(task, [], members=[SAT_WORKER])
    await open_dialog(user)
    await user.should_see(marker="task-end-computed")
    assert (
        user.find(marker="task-end-computed").elements.pop().value == "2026-10-10 15:30"
    )  # 金曜 6.5h + 土曜 6.5h


async def test_choosing_an_assignee_recomputes_the_end_with_their_work_days(
    user: User,
) -> None:
    mount_dialog(None, [], members=[SAT_WORKER])
    await open_dialog(user)
    user.find(marker="task-start-date").type("2026-10-09")
    user.find(marker="task-effort").clear().type("13")
    await user.should_see(marker="task-end-computed")
    assert (
        user.find(marker="task-end-computed").elements.pop().value == "2026-10-12 15:30"
    )  # 担当なしは通常カレンダー
    with user.client:
        user.find(marker="task-assignee").elements.pop().set_value("田中")
    assert (
        user.find(marker="task-end-computed").elements.pop().value == "2026-10-10 15:30"
    )


PYTHON_JAVA = [
    Parameter("Python", [Level("上級", 0.5)]),
    Parameter("Java", [Level("初級", -0.5)]),
]
SKILLED = Member("田中", 1.0, {"Python": "上級", "Java": "初級"})  # 全合計は 100%


async def test_the_parameter_select_saves_the_choice(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, parameters=PYTHON_JAVA)
    await open_dialog(user)
    with user.client:
        user.find(marker="task-parameters").elements.pop().set_value(["Python"])
    user.find(marker="task-name").type("a")
    user.find(marker="task-save").click()
    assert saved[0].parameters == ["Python"]


async def test_the_parameter_select_starts_with_the_attached_ones_and_hides_unregistered_names(
    user: User,
) -> None:
    mount_dialog(Task("a", parameters=["Java", "ない"]), [], parameters=PYTHON_JAVA)
    await open_dialog(user)
    assert user.find(marker="task-parameters").elements.pop().value == ["Java"]


async def test_no_parameter_select_without_registered_parameters_and_the_attached_ones_are_kept(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(Task("a", parameters=["P"]), saved, parameters=[])
    await open_dialog(user)
    await user.should_not_see(marker="task-parameters")
    user.find(marker="task-save").click()
    assert saved[0].parameters == ["P"]


async def test_the_parameter_select_is_in_the_assignees_section(user: User) -> None:
    mount_dialog(None, [], parameters=PYTHON_JAVA, sections=["assignees"])
    await open_dialog(user)
    await user.should_see(marker="task-parameters")
    assert section_of(user, "assignees").value is True


async def test_the_conversion_follows_the_chosen_parameters(user: User) -> None:
    task = Task("a", effort_hours=13.0, assignees=[Assignee("田中", 1.0)])
    mount_dialog(task, [], members=[SKILLED], parameters=PYTHON_JAVA)
    await open_dialog(user)
    conversion = user.find(marker="task-conversion").elements.pop()
    assert conversion.text.startswith("換算率 100%")
    with user.client:
        user.find(marker="task-parameters").elements.pop().set_value(["Python"])
    assert (
        conversion.text.startswith("換算率 150%") and "Pythonを反映" in conversion.text
    )


async def test_changing_the_parameters_of_a_task_with_progress_asks_for_a_review(
    user: User,
) -> None:
    saved: list[Task] = []
    task = reassign_task(assignees=[Assignee("田中", 1.0)])
    mount_dialog(
        task, saved, members=[SKILLED], parameters=PYTHON_JAVA, now=lambda: REASSIGN_NOW
    )
    await open_dialog(user)
    with user.client:
        user.find(marker="task-parameters").elements.pop().set_value(["Python"])
    user.find(marker="task-save").click()
    await user.should_see(marker="reassign-text")
    assert (
        "担当またはパラメータの変更で"
        in user.find(marker="reassign-text").elements.pop().text
    )
    assert saved == []


WEEKS = [[Assignee("田中")], [Assignee("田中"), Assignee("鈴木", 0.5)]]


def weekly_task_of(**kwargs) -> Task:
    return Task(
        "週",
        assignees=[Assignee("田中"), Assignee("鈴木", 0.5)],
        weekly_crew=[list(w) for w in WEEKS],
        **kwargs,
    )


async def test_the_conversion_lists_each_week(user: User) -> None:
    mount_dialog(weekly_task_of(effort_hours=20.0), [], members=[TANAKA, SUZUKI])
    await open_dialog(user)
    text = user.find(marker="task-conversion").elements.pop().text
    assert (
        text
        == "換算率 第1週: 田中 120%×100% = 120% / 第2週: 田中 120%×100% + 鈴木 100%×50% = 170%"
    )


async def test_the_computed_end_follows_the_weeks(user: User) -> None:
    a, b = Member("田中", 1.0), Member("鈴木", 1.0)
    task = Task(
        "週",
        planned_start=datetime(2026, 10, 7, 9, 0),
        effort_hours=40.0,
        assignees=[Assignee("田中"), Assignee("鈴木")],
        weekly_crew=[[Assignee("田中")], [Assignee("田中"), Assignee("鈴木")]],
    )
    mount_dialog(task, [], members=[a, b])
    await open_dialog(user)
    assert (
        user.find(marker="task-end-computed").elements.pop().value == "2026-10-14 12:45"
    )


async def test_the_decompose_button_is_hidden_for_a_weekly_task(user: User) -> None:
    mount_dialog(
        weekly_task_of(), [], members=[TANAKA, SUZUKI], on_decompose=lambda close: None
    )
    await open_dialog(user)
    await user.should_not_see(marker="task-decompose")


def mount_week_dialog(crew: list[Assignee], saved: list[list[Assignee]]) -> None:
    @ui.page("/")
    def index() -> None:
        ui.button(
            "open",
            on_click=lambda: open_week_crew_dialog(
                2, crew, [TANAKA, SUZUKI], saved.append
            ),
        ).mark("open")


async def test_the_week_dialog_starts_from_that_weeks_crew_and_saves_the_edit(
    user: User,
) -> None:
    saved: list[list[Assignee]] = []
    mount_week_dialog([Assignee("田中", 0.5)], saved)
    await open_dialog(user)
    await user.should_see("第2週")
    assert user.find(marker="week-edit-assignee").elements.pop().value == "田中"
    assert user.find(marker="week-edit-allocation").elements.pop().value == 50
    user.find(marker="week-edit-assignee-add").click()
    await user.should_see(marker="week-edit-assignee-2")
    with user.client:
        user.find(marker="week-edit-assignee-2").elements.pop().set_value("鈴木")
    user.find(marker="week-edit-save").click()
    assert saved == [[Assignee("田中", 0.5), Assignee("鈴木", 1.0)]]


async def test_the_week_dialog_needs_at_least_one_assignee(user: User) -> None:
    saved: list[list[Assignee]] = []
    mount_week_dialog([Assignee("田中")], saved)
    await open_dialog(user)
    with user.client:
        user.find(marker="week-edit-assignee").elements.pop().set_value("")
    user.find(marker="week-edit-save").click()
    assert (
        "担当者を選んでください"
        in user.find(marker="week-edit-error").elements.pop().text
    )
    assert saved == []


async def test_a_plain_task_has_no_weekly_switch_or_note(user: User) -> None:
    mount_dialog(
        Task("通常", assignees=[Assignee("田中")]), [], members=[TANAKA, SUZUKI]
    )
    await open_dialog(user)
    await user.should_see(marker="task-assignee")
    await user.should_not_see(marker="task-weekly")
    await user.should_not_see(marker="task-weekly-note")


async def test_a_weekly_task_is_not_edited_here_and_saves_its_weeks_unchanged(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(weekly_task_of(), saved, members=[TANAKA, SUZUKI])
    await open_dialog(user)
    await user.should_see(marker="task-weekly-note")
    await user.should_not_see(marker="task-assignee")
    await user.should_not_see(marker="task-week-1-assignee")
    user.find(marker="task-name").type("週2")
    user.find(marker="task-save").click()
    assert saved[0].weekly_crew == WEEKS
    assert saved[0].assignees == [Assignee("田中"), Assignee("鈴木", 0.5)]


async def test_the_dialog_saves_a_project_reference(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, reference_choices=["基盤", "共通"])
    await open_dialog(user)
    user.find(marker="task-kind").elements.pop().set_value(TaskKind.REFERENCE)
    await user.should_see(marker="task-ref-project")
    user.find(marker="task-name").type("基盤開発")
    user.find(marker="task-ref-project").elements.pop().set_value("基盤")
    user.find(marker="task-save").click()
    assert [(t.kind, t.ref_project, t.name) for t in saved] == [
        (TaskKind.REFERENCE, "基盤", "基盤開発")
    ]


async def test_the_reference_kind_is_offered_only_with_choices(user: User) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    assert (
        TaskKind.REFERENCE not in user.find(marker="task-kind").elements.pop().options
    )


async def test_a_reference_row_hides_the_normal_fields_and_keeps_its_missing_target(
    user: User,
) -> None:
    saved: list[Task] = []
    task = Task("基盤開発", kind=TaskKind.REFERENCE, ref_project="ない")
    mount_dialog(task, saved, reference_choices=["基盤"])
    await open_dialog(user)
    assert (
        user.find(marker="task-ref-project").elements.pop().value == "ない"
    )  # 見つからない参照先も残す
    await user.should_not_see(marker="task-effort")
    user.find(marker="task-save").click()
    assert saved[0].ref_project == "ない"


async def test_the_conversion_text_names_a_limited_assignee(user: User) -> None:
    params = [Parameter(n, [Level("高", 0.5)]) for n in ("a", "b", "c")]
    member = Member("田中", 1.0, {"a": "高", "b": "高", "c": "高"})
    task = Task(
        "t",
        assignees=[Assignee("田中", 1.0)],
        effort_hours=10.0,
        parameters=["a", "b", "c"],
    )
    mount_dialog(
        task,
        [],
        members=[member],
        parameters=params,
        ratio_limits=RatioLimits(upper=1.0),
    )
    await open_dialog(user)
    text = user.find(marker="task-conversion").elements.pop().text
    assert "換算率 100%" in text and "田中 相対比率 250% → 上限 100% に制限" in text


async def test_the_conversion_text_has_no_limit_note_without_limits(user: User) -> None:
    params = [Parameter(n, [Level("高", 0.5)]) for n in ("a", "b", "c")]
    member = Member("田中", 1.0, {"a": "高", "b": "高", "c": "高"})
    task = Task(
        "t",
        assignees=[Assignee("田中", 1.0)],
        effort_hours=10.0,
        parameters=["a", "b", "c"],
    )
    mount_dialog(task, [], members=[member], parameters=params)
    await open_dialog(user)
    text = user.find(marker="task-conversion").elements.pop().text
    assert "換算率 150%" in text and "制限" not in text


def teamed_members() -> list[Member]:
    return [
        Member("甲", 1.0, teams=[Membership("t1", 100)]),
        Member("乙", 1.0, teams=[Membership("t1", 50), Membership("t2", 50)]),
        Member("丙", 1.0),
    ]


async def test_the_team_row_is_hidden_when_no_team_has_members(user: User) -> None:
    mount_dialog(None, [], members=teamed_members(), teams=[Team("空", id="t9")])
    await open_dialog(user)
    await user.should_not_see(marker="task-team-add")


async def test_adding_a_team_puts_its_members_in_the_crew_at_the_given_rate(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(
        None,
        saved,
        members=teamed_members(),
        teams=[Team("開発", id="t1"), Team("QA", id="t2")],
    )
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    with user.client:
        user.find(marker="task-team-rate").elements.pop().set_value(80)
    user.find(marker="task-team-add").click()
    await user.should_see(marker="task-assignee-2")  # 2 人ぶんの行ができる
    user.find(marker="task-save").click()
    assert saved[0].assignees == [
        Assignee("甲", pytest.approx(0.8)),
        Assignee("乙", pytest.approx(0.8)),
    ]


async def test_adding_a_team_updates_the_rate_of_people_already_in_the_crew(
    user: User,
) -> None:
    saved: list[Task] = []
    task = Task("a", assignees=[Assignee("甲", 0.5), Assignee("丙", 1.0)])
    mount_dialog(task, saved, members=teamed_members(), teams=[Team("開発", id="t1")])
    await open_dialog(user)
    user.find(marker="task-team-add").click()  # 既定の割り当て率は 100%
    await user.should_see(marker="task-assignee-3")
    user.find(marker="task-save").click()
    assert saved[0].assignees == [
        Assignee("甲", 1.0),
        Assignee("丙", 1.0),
        Assignee("乙", 1.0),
    ]


async def test_a_bad_team_rate_notifies_and_changes_nothing(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, members=teamed_members(), teams=[Team("開発", id="t1")])
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    with user.client:
        user.find(marker="task-team-rate").elements.pop().set_value(0)
    user.find(marker="task-team-add").click()
    await user.should_see("割り当て率は 1〜100% で入力してください")
    user.find(marker="task-save").click()
    assert saved[0].assignees == []


async def test_the_team_row_follows_the_assignee_fields_when_the_task_is_weekly(
    user: User,
) -> None:
    task = Task(
        "a", assignees=[Assignee("甲", 1.0)], weekly_crew=[[Assignee("甲", 1.0)]]
    )
    mount_dialog(task, [], members=teamed_members(), teams=[Team("開発", id="t1")])
    await open_dialog(user)
    await user.should_not_see(marker="task-team-add")


def mount_quick_dialog(
    task: Task,
    saved: list[Task],
    intervals: bool = False,
    policy: ActualTimePolicy = ActualTimePolicy(),
) -> None:
    @ui.page("/")
    def index() -> None:
        ui.button(
            "open",
            on_click=lambda: open_quick_progress_dialog(
                task, intervals, saved.append, policy
            ),
        ).mark("open")


async def test_the_quick_dialog_saves_the_progress_and_the_actual(user: User) -> None:
    saved: list[Task] = []
    mount_quick_dialog(Task("作業", progress=20), saved)
    await open_dialog(user)
    assert user.find(marker="quick-title").elements.pop().text == "作業"
    assert user.find(marker="quick-progress").elements.pop().value == 20
    with user.client:
        user.find(marker="quick-progress").elements.pop().set_value(60)
        user.find(marker="task-actual-start-date").elements.pop().set_value(
            "2026-10-05"
        )
        user.find(marker="task-actual-start-time").elements.pop().set_value("09:00")
    user.find(marker="quick-save").click()
    assert len(saved) == 1
    assert saved[0].progress == 60
    assert saved[0].actuals == [Actual(datetime(2026, 10, 5, 9))]
    assert saved[0].status is Status.RUNNING


async def test_the_quick_dialog_pulls_an_out_of_range_progress_into_the_range(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_quick_dialog(Task("作業"), saved)
    await open_dialog(user)
    with user.client:
        user.find(marker="quick-progress").elements.pop().set_value(150)
    assert user.find(marker="quick-progress").elements.pop().value == 100
    user.find(marker="quick-save").click()
    assert saved[0].progress == 100


async def test_the_quick_dialog_only_edits_the_progress_for_several_intervals(
    user: User,
) -> None:
    saved: list[Task] = []
    first = Actual(datetime(2026, 10, 5, 9), datetime(2026, 10, 5, 12))
    second = Actual(datetime(2026, 10, 6, 9))
    mount_quick_dialog(Task("作業", actuals=[first, second]), saved, intervals=True)
    await open_dialog(user)
    await user.should_see(marker="task-actuals-readonly")
    with user.client:
        user.find(marker="quick-progress").elements.pop().set_value(70)
    user.find(marker="quick-save").click()
    assert saved[0].progress == 70 and saved[0].actuals == [first, second]


# --- 要望 105: 追加工数 ---------------------------------------------------------

EXTRA_TASK = Task(
    "設計",
    effort_hours=10.0,
    extra_efforts=[ExtraEffort(date(2026, 10, 7), 5.0, "見落とし")],
)


async def test_the_edit_dialog_shows_the_extra_effort_note(user: User) -> None:
    mount_dialog(EXTRA_TASK, [])
    await open_dialog(user)
    await user.should_see(marker="task-extra-box")
    note = user.find(marker="task-extra-note").elements.pop().text
    assert note == "もとの見積もり 10h。追加 +5h で合計 15h"


async def test_the_extra_effort_box_needs_a_normal_task_with_an_effort(
    user: User,
) -> None:
    mount_dialog(Task("工数なし"), [])
    await open_dialog(user)
    await user.should_not_see(marker="task-extra-box")


async def test_the_history_dialog_edits_the_hours_and_keeps_the_progress(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(replace(EXTRA_TASK, progress=40, status=Status.RUNNING), saved)
    await open_dialog(user)
    user.find(marker="task-extra-history").click()
    await user.should_see(marker="extra-history-row-0")
    with user.client:
        user.find(marker="extra-history-hours-0").elements.pop().set_value(2)
    user.find(marker="extra-history-ok").click()
    user.find(marker="task-save").click()
    assert saved[0].extra_efforts[0].hours == 2.0
    assert saved[0].progress == 40  # 履歴を直しても進捗度は変えない


async def test_the_history_dialog_can_delete_a_row(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(EXTRA_TASK, saved)
    await open_dialog(user)
    user.find(marker="task-extra-history").click()
    await user.should_see(marker="extra-history-row-0")
    user.find(marker="extra-history-delete-0").click()
    user.find(marker="extra-history-ok").click()
    user.find(marker="task-save").click()
    assert saved[0].extra_efforts == []


async def test_the_history_dialog_rejects_zero_hours_and_stays_open(
    user: User,
) -> None:
    mount_dialog(EXTRA_TASK, [])
    await open_dialog(user)
    user.find(marker="task-extra-history").click()
    await user.should_see(marker="extra-history-row-0")
    with user.client:
        user.find(marker="extra-history-hours-0").elements.pop().set_value(0)
    user.find(marker="extra-history-ok").click()
    assert "追加工数" in user.find(marker="extra-history-error").elements.pop().text
    await user.should_see(marker="extra-history-ok")  # 閉じない


async def test_a_date_without_a_time_gets_the_start_and_end_of_the_day(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)  # 始業 9:00・稼働 6.5 時間
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-actual-start-date").type("2026-10-05")
    user.find(marker="task-actual-end-date").type("2026-10-06")
    user.find(marker="task-save").click()
    assert saved[0].actuals == [
        Actual(datetime(2026, 10, 5, 9, 0), datetime(2026, 10, 6, 15, 30))
    ]


async def test_a_time_without_a_date_is_still_an_error_when_optional(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-actual-start-time").type("09:00")
    user.find(marker="task-save").click()
    assert saved == []
    await user.should_see("日付を入れてください")


async def test_the_empty_time_inputs_show_what_will_be_filled_in(user: User) -> None:
    mount_dialog(None, [], work_start=time(8, 30), daily_hours=8.0)
    await open_dialog(user)
    start = user.find(marker="task-actual-start-time").elements.pop()
    end = user.find(marker="task-actual-end-time").elements.pop()
    assert "省略: 始業 08:30" in str(start._props.get("placeholder"))
    assert "省略: 終業 16:30" in str(end._props.get("placeholder"))


async def test_required_shows_no_hint(user: User) -> None:
    mount_dialog(None, [], actual_time_optional=False)
    await open_dialog(user)
    start = user.find(marker="task-actual-start-time").elements.pop()
    assert not start._props.get("placeholder")


async def test_a_half_typed_interval_row_is_filled_and_names_its_number_on_error(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_dialog(None, saved, actual_mode=INTERVALS)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-interval-add").click()
    user.find(marker="task-interval-0-start-date").type("2026-10-05")
    user.find(marker="task-interval-0-end-date").type("2026-10-05")
    user.find(marker="task-save").click()
    assert saved[0].actuals == [
        Actual(datetime(2026, 10, 5, 9, 0), datetime(2026, 10, 5, 15, 30))
    ]


async def test_an_interval_row_with_only_a_time_names_its_number(user: User) -> None:
    mount_dialog(None, [], actual_mode=INTERVALS)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-interval-add").click()
    user.find(marker="task-interval-0-start-time").type("09:00")
    user.find(marker="task-save").click()
    await user.should_see("区間 1: 日付を入れてください")


async def test_the_status_is_suggested_from_a_date_only_actual_when_optional(
    user: User,
) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    user.find(marker="task-actual-start-date").type("2026-10-05")
    await user.should_see("実績に合わせて状態を変えました")


async def test_the_quick_dialog_fills_a_date_only_actual(user: User) -> None:
    saved: list[Task] = []
    mount_quick_dialog(Task("作業"), saved)
    await open_dialog(user)
    with user.client:
        user.find(marker="task-actual-start-date").elements.pop().set_value(
            "2026-10-05"
        )
    user.find(marker="quick-save").click()
    assert saved[0].actuals == [Actual(datetime(2026, 10, 5, 9))]


async def test_the_quick_dialog_refuses_a_date_only_actual_when_required(
    user: User,
) -> None:
    saved: list[Task] = []
    mount_quick_dialog(Task("作業"), saved, policy=ActualTimePolicy(False))
    await open_dialog(user)
    with user.client:
        user.find(marker="task-actual-start-date").elements.pop().set_value(
            "2026-10-05"
        )
    user.find(marker="quick-save").click()
    assert saved == []
    assert "両方" in user.find(marker="quick-error").elements.pop().text


def mount_detail_dialog(
    name: str, created: list[Task], assigned: list[Task] | None = None
) -> None:
    @ui.page("/")
    def index() -> None:
        ui.button(
            "open",
            on_click=lambda: open_detailed_task_dialog(
                name,
                date(2026, 11, 20),
                6.0,
                time(9, 0),
                created.append,
                None if assigned is None else assigned.append,
            ),
        ).mark("open")


async def test_the_detail_dialog_creates_a_task_with_effort_and_dates(
    user: User,
) -> None:
    created: list[Task] = []
    mount_detail_dialog("新規", created)
    await open_dialog(user)
    assert user.find(marker="detail-name").elements.pop().value == "新規"
    with user.client:
        user.find(marker="detail-effort").elements.pop().set_value(8)
        user.find(marker="detail-start").elements.pop().set_value("2026-11-24")
        user.find(marker="detail-deadline").elements.pop().set_value("11/30")
    user.find(marker="detail-save").click()
    assert len(created) == 1
    task = created[0]
    assert (task.name, task.effort_hours) == ("新規", 8)
    assert task.planned_start == datetime(2026, 11, 24, 9, 0)
    assert task.deadline is not None and task.deadline.date() == date(2026, 11, 30)


async def test_the_detail_dialog_keeps_blank_fields_at_their_defaults(
    user: User,
) -> None:
    created: list[Task] = []
    mount_detail_dialog("新規", created)
    await open_dialog(user)
    user.find(marker="detail-save").click()
    assert [(t.name, t.effort_hours, t.planned_start, t.deadline) for t in created] == [
        ("新規", 0.0, None, None)
    ]


async def test_the_detail_dialog_shows_an_error_and_stays_open(user: User) -> None:
    created: list[Task] = []
    mount_detail_dialog("新規", created)
    await open_dialog(user)
    with user.client:
        user.find(marker="detail-start").elements.pop().set_value("2026-12-01")
        user.find(marker="detail-deadline").elements.pop().set_value("2026-11-30")
    user.find(marker="detail-save").click()
    assert created == []
    await user.should_see("締切日は開始日以降にしてください")


async def test_the_detail_dialog_cancel_creates_nothing(user: User) -> None:
    created: list[Task] = []
    mount_detail_dialog("新規", created)
    await open_dialog(user)
    user.find(marker="detail-cancel").click()
    assert created == []
    with user.client:
        dialogs = [e for e in user.client.elements.values() if isinstance(e, ui.dialog)]
    assert dialogs and not any(d.value for d in dialogs)


async def test_enter_in_a_detail_field_creates_the_task(user: User) -> None:
    created: list[Task] = []
    mount_detail_dialog("新規", created)
    await open_dialog(user)
    user.find(marker="detail-start").trigger("keydown.enter")
    assert [t.name for t in created] == ["新規"]


async def test_the_detail_dialog_converts_the_chosen_unit(user: User) -> None:
    created: list[Task] = []
    mount_detail_dialog("新規", created)
    await open_dialog(user)
    with user.client:
        user.find(marker="detail-effort").elements.pop().set_value(2)
        user.find(marker="detail-unit").elements.pop().set_value(EffortUnit.DAYS)
    user.find(marker="detail-save").click()
    assert created[0].effort_hours == 12  # 1 日 = 6 時間


# --- 簡易で 2 区間以上のタスクを、区間の編集に切り替える(要望 165) ---


def two_actuals() -> list[Actual]:
    return [
        Actual(datetime(2026, 10, 5, 9, 0), datetime(2026, 10, 5, 12, 0)),
        Actual(datetime(2026, 10, 7, 9, 0), datetime(2026, 10, 7, 12, 0)),
    ]


async def test_the_switch_button_is_only_for_simple_mode_with_two_or_more_actuals(
    user: User,
) -> None:
    mount_dialog(Task("旧", actuals=two_actuals()), [])
    await open_dialog(user)
    await user.should_see(marker="task-actuals-switch")


@pytest.mark.parametrize("count", [0, 1])
async def test_no_switch_button_with_fewer_than_two_actuals(
    user: User, count: int
) -> None:
    mount_dialog(Task("旧", actuals=two_actuals()[:count]), [])
    await open_dialog(user)
    await user.should_not_see(marker="task-actuals-switch")


async def test_no_switch_button_in_interval_mode(user: User) -> None:
    mount_dialog(Task("旧", actuals=two_actuals()), [], actual_mode=INTERVALS)
    await open_dialog(user)
    await user.should_not_see(marker="task-actuals-switch")
    await user.should_see(marker="task-interval-add")


async def test_switching_shows_one_row_per_actual(user: User) -> None:
    mount_dialog(Task("旧", actuals=two_actuals()), [])
    await open_dialog(user)
    user.find(marker="task-actuals-switch").click()
    await user.should_not_see(marker="task-actuals-readonly")
    await user.should_not_see(marker="task-actuals-switch")
    assert value_of(user, "task-interval-0-start-date") == "2026-10-05"
    assert value_of(user, "task-interval-1-start-date") == "2026-10-07"
    await user.should_see(marker="task-interval-add")


async def test_switching_without_editing_keeps_the_actuals(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(Task("旧", actuals=two_actuals()), saved)
    await open_dialog(user)
    user.find(marker="task-actuals-switch").click()
    user.find(marker="task-save").click()
    assert saved[0].actuals == two_actuals()


async def test_an_edited_row_is_saved(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(Task("旧", actuals=two_actuals()), saved)
    await open_dialog(user)
    user.find(marker="task-actuals-switch").click()
    interval_inputs(user, 1, "2026-10-08 10:00", "2026-10-08 13:00")
    user.find(marker="task-save").click()
    assert saved[0].actuals == [
        two_actuals()[0],
        Actual(datetime(2026, 10, 8, 10, 0), datetime(2026, 10, 8, 13, 0)),
    ]


async def test_an_invalid_row_is_reported_and_nothing_is_saved(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(Task("旧", actuals=two_actuals()), saved)
    await open_dialog(user)
    user.find(marker="task-actuals-switch").click()
    interval_inputs(user, 1, "2026-10-05 10:00", "2026-10-05 13:00")  # 1 行目と重なる
    user.find(marker="task-save").click()
    assert saved == []
    assert "区間" in user.find(marker="form-error").elements.pop().text


async def test_switching_alone_does_not_ask_to_discard(user: User) -> None:
    saved: list[Task] = []
    mount_dialog(Task("旧", actuals=two_actuals()), saved)
    await open_dialog(user)
    user.find(marker="task-actuals-switch").click()
    user.find(marker="task-cancel").click()
    assert confirm_dialog_of(user).value is False  # 確認は出ない


async def test_switching_after_another_edit_still_asks_to_discard(
    user: User,
) -> None:
    mount_dialog(Task("旧", actuals=two_actuals()), [])
    await open_dialog(user)
    user.find(marker="task-name").clear().type("新")
    user.find(marker="task-actuals-switch").click()
    user.find(marker="task-cancel").click()
    assert confirm_dialog_of(user).value is True


async def test_editing_a_row_after_switching_counts_as_a_change(user: User) -> None:
    mount_dialog(Task("旧", actuals=two_actuals()), [])
    await open_dialog(user)
    user.find(marker="task-actuals-switch").click()
    interval_inputs(user, 1, "2026-10-08 10:00", "2026-10-08 13:00")
    user.find(marker="task-cancel").click()
    assert confirm_dialog_of(user).value is True


async def test_editing_the_last_row_after_switching_suggests_the_status(
    user: User,
) -> None:
    mount_dialog(Task("旧", actuals=two_actuals()), [])
    await open_dialog(user)
    assert value_of(user, "task-status") == Status.NOT_STARTED
    user.find(marker="task-actuals-switch").click()
    assert (
        value_of(user, "task-status") == Status.NOT_STARTED
    )  # 切り替えただけでは提案しない
    user.find(marker="task-interval-1-end-date").clear()
    user.find(marker="task-interval-1-end-time").clear()  # 終了のない区間になる
    assert value_of(user, "task-status") == Status.RUNNING


# --- 保存後にアサイン画面を開く(要望 157) ---


async def test_the_add_dialog_hands_the_task_to_assign_when_checked(user: User) -> None:
    saved: list[Task] = []
    assigned: list[Task] = []
    mount_dialog(None, saved, assigned=assigned)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    with user.client:
        user.find(marker="task-assign-after").elements.pop().set_value(True)
    user.find(marker="task-save").click()
    assert [t.name for t in assigned] == ["設計"]
    assert saved == []


async def test_the_add_dialog_saves_normally_when_unchecked(user: User) -> None:
    saved: list[Task] = []
    assigned: list[Task] = []
    mount_dialog(None, saved, assigned=assigned)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    user.find(marker="task-save").click()
    assert [t.name for t in saved] == ["設計"]
    assert assigned == []


async def test_a_done_task_is_saved_normally_even_when_checked(user: User) -> None:
    saved: list[Task] = []
    assigned: list[Task] = []
    mount_dialog(None, saved, assigned=assigned)
    await open_dialog(user)
    user.find(marker="task-name").type("設計")
    with user.client:
        user.find(marker="task-assign-after").elements.pop().set_value(True)
        user.find(marker="task-status").elements.pop().set_value(Status.DONE)
    user.find(marker="task-save").click()
    assert [t.name for t in saved] == ["設計"]
    assert assigned == []


async def test_the_edit_dialog_has_no_assign_checkbox(user: User) -> None:
    mount_dialog(Task("既存"), [], assigned=[])
    await open_dialog(user)
    await user.should_not_see(marker="task-assign-after")


async def test_the_add_dialog_without_a_handler_has_no_assign_checkbox(
    user: User,
) -> None:
    mount_dialog(None, [])
    await open_dialog(user)
    await user.should_not_see(marker="task-assign-after")


async def test_the_detail_dialog_hands_the_task_to_assign_when_checked(
    user: User,
) -> None:
    created: list[Task] = []
    assigned: list[Task] = []
    mount_detail_dialog("新規", created, assigned)
    await open_dialog(user)
    with user.client:
        user.find(marker="detail-assign-after").elements.pop().set_value(True)
    user.find(marker="detail-save").click()
    assert [t.name for t in assigned] == ["新規"]
    assert created == []


async def test_the_detail_dialog_creates_normally_when_unchecked(user: User) -> None:
    created: list[Task] = []
    assigned: list[Task] = []
    mount_detail_dialog("新規", created, assigned)
    await open_dialog(user)
    user.find(marker="detail-save").click()
    assert [t.name for t in created] == ["新規"]
    assert assigned == []
