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
    on_submit: Callable[[list[SectionPath], bool], object],
) -> None:
    """全セクションのチェック一覧。`initial`を最初からチェックし、期間が出ないセクションは選べない。"""
    checked = {s.path for s in spans if s.path == initial and s.start is not None}
    with disposable(ui.dialog()) as dialog, ui.card().classes("w-96"):
        ui.label("イベントに取り込み").classes("text-h6")
        ui.label(
            "選んだセクションを、イベントとして足します(期間は中のタスクから)"
        ).classes("text-caption")
        submit: ui.button | None = None

        def toggle(path: SectionPath, value: bool) -> None:
            checked.add(path) if value else checked.discard(path)
            if submit is not None:
                submit.set_enabled(bool(checked))

        with ui.scroll_area().classes("w-full").style("max-height: 50vh"):
            for index, span in enumerate(spans):
                ui.checkbox(
                    span_label(span),
                    value=span.path in checked,
                    on_change=lambda e, path=span.path: toggle(path, e.value),
                ).set_enabled(span.start is not None).style(
                    f"margin-left: {span.depth * INDENT_REM}rem"
                ).mark(f"events-import-{index}")

        closed = ui.checkbox("稼働日を休みにする(全員の休みとして扱う)").mark(
            "events-import-closed"
        )

        def accept() -> None:
            dialog.close()
            on_submit([s.path for s in spans if s.path in checked], bool(closed.value))

        with ui.row():
            ui.button("キャンセル", on_click=dialog.close).props("flat")
            submit = ui.button("取り込む", on_click=accept).mark("events-import-submit")
            submit.set_enabled(bool(checked))
    dialog.open()
