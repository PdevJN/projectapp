"""セクションをイベントに取り込むダイアログ(要望 173)。期間の算出は`events.py`の純粋関数。"""

from collections.abc import Callable, Sequence

from nicegui import ui

from projectapp.events import SectionSpan
from projectapp.forms import disposable
from projectapp.models import SectionPath

INDENT_REM = 1.5  # サブセクション 1 段あたりの字下げ


def span_label(span: SectionSpan) -> str:
    if span.start is None or span.end is None:
        return f"{span.name}(期間なし)"
    return f"{span.name}({span.start:%Y-%m-%d} 〜 {span.end:%Y-%m-%d})"


def open_events_import_dialog(
    spans: Sequence[SectionSpan],
    initial: SectionPath,
    on_submit: Callable[[list[tuple[SectionPath, str | None]], bool], object],
) -> None:
    """全セクションと、その直下のタスクのチェック一覧。`initial`を最初からチェックし、期間が出ないセクションは選べない。"""
    checked = {
        s.key
        for s in spans
        if s.path == initial and s.task_id is None and s.start is not None
    }
    with disposable(ui.dialog()) as dialog, ui.card().classes("w-96"):
        ui.label("イベントに取り込み").classes("text-h6")
        ui.label("選んだセクション・タスクを、イベントとして足します").classes(
            "text-caption"
        )
        submit: ui.button | None = None

        def toggle(key: tuple[SectionPath, str | None], value: bool) -> None:
            checked.add(key) if value else checked.discard(key)
            if submit is not None:
                submit.set_enabled(bool(checked))

        with ui.scroll_area().classes("w-full").style("max-height: 50vh"):
            for index, span in enumerate(spans):
                ui.checkbox(
                    span_label(span),
                    value=span.key in checked,
                    on_change=lambda e, key=span.key: toggle(key, e.value),
                ).set_enabled(span.start is not None).style(
                    f"margin-left: {span.depth * INDENT_REM}rem"
                ).mark(f"events-import-{index}")

        closed = ui.checkbox("稼働日を休みにする(全員の休みとして扱う)").mark(
            "events-import-closed"
        )

        def accept() -> None:
            dialog.close()
            on_submit([s.key for s in spans if s.key in checked], bool(closed.value))

        with ui.row():
            ui.button("キャンセル", on_click=dialog.close).props("flat")
            submit = ui.button("取り込む", on_click=accept).mark("events-import-submit")
            submit.set_enabled(bool(checked))
    dialog.open()
