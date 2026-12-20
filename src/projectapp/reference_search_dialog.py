"""詳細検索のダイアログ(要望 120)。検索は`reference_search.search_references`、開く操作は呼び出し側が持つ。"""

from collections.abc import Callable

from nicegui import ui

from projectapp.forms import disposable
from projectapp.reference_search import ReferenceHit, ReferenceSearch

# Enter で検索する。IME の変換中の Enter は送らない(検索欄の`SEARCH_ENTER_JS`と同じ)
ENTER_JS = "(e) => { if (!e.isComposing && e.keyCode !== 229) emit(e.target.value); }"
TARGET_REFERENCE_TASKS = "参照先の中のタスク名"  # 対象のチェック(今回はこれだけ。担当者名などを足せる形にする)


def open_reference_search_dialog(
    initial_query: str,
    search: Callable[[str], ReferenceSearch],
    snapshot: bool,
    on_open: Callable[[ReferenceHit], object],
) -> ui.dialog:
    """検索語と対象を選んで、参照先の中のタスク名を探す。結果の行を押すと、ダイアログを閉じて`on_open`を呼ぶ。
    `snapshot`は、参照の方式がスナップショットか(結果に、最新の内容を探した旨を添える)。"""
    with disposable(ui.dialog()) as dialog, ui.card().style("width: 32rem"):
        ui.label("詳細検索").classes("text-h6")
        with ui.row().classes("w-full items-center no-wrap gap-2"):
            query = (
                ui.input("検索語", value=initial_query)
                .props("dense outlined clearable autofocus")
                .classes("col")
                .mark("ref-search-query")
            )
            run_button = ui.button("検索", icon="search").mark("ref-search-run")
        target = ui.checkbox(TARGET_REFERENCE_TASKS, value=True).mark(
            "ref-search-target-reference"
        )
        note = ui.label("").classes("text-caption text-grey").mark("ref-search-note")
        results = (
            ui.column()
            .classes("w-full gap-0")
            .style("max-height: 50vh; overflow: auto")
        )

        def open_hit(hit: ReferenceHit) -> None:
            dialog.close()
            on_open(hit)

        def run(typed: str | None = None) -> None:
            results.clear()
            text = ((query.value or "") if typed is None else typed).strip()
            if not text:
                note.set_text("検索語を入れてください")
                return
            if not target.value:
                note.set_text("対象を選んでください")
                return
            found = search(text)
            notes = []
            if snapshot:
                notes.append("最新の内容を検索しました")
            if found.unreadable:
                notes.append(f"読めない参照先 {len(found.unreadable)} 件")
            if found.more:
                notes.append(f"ほか {found.more} 件")
            note.set_text("・".join(notes))
            with results:
                if not found.hits:
                    ui.label("見つかりません").classes("text-grey").mark(
                        "ref-search-empty"
                    )
                for n, hit in enumerate(found.hits):
                    with (
                        ui.item(on_click=lambda h=hit: open_hit(h))
                        .props("dense clickable")
                        .classes("w-full")
                        .mark(f"ref-search-hit-{n}")
                    ):
                        with ui.item_section():
                            ui.label(f"{hit.row_name} › {hit.task_name}")
                        with ui.item_section().props("side"):
                            ui.label(hit.status.value).classes("text-caption")

        run_button.on_click(lambda: run())
        query.on("keydown.enter", lambda e: run(str(e.args or "")), js_handler=ENTER_JS)
        with ui.row().classes("w-full justify-end"):
            ui.button("閉じる", on_click=dialog.close).props("flat").mark(
                "ref-search-close"
            )
    dialog.open()
    if initial_query.strip():
        run()
    return dialog
