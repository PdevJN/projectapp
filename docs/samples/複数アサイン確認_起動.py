"""要望 169 段階 1 の確認用。複数のタスクでアサイン画面を開いた状態で、アプリを起動する。

段階 1 には、画面上に複数で開く入口がない(段階 3 以降)ので、このスクリプトから開く。
前提: `複数アサイン確認.json` を `~/.projectapp/` へコピーしておく。
実行: `uv run python docs/samples/複数アサイン確認_起動.py [A B C]`(開くタスクの頭文字。既定は A B C)
"""

import sys

from nicegui import ui

from projectapp.main import STATIC_DIR, register_static_files
from projectapp.views import MainView

NAME = "複数アサイン確認"
IDS = {"A": "ma000001", "B": "mb000002", "C": "mc000003", "D": "md000004"}
picked = [IDS[k] for k in (sys.argv[1:] or ["A", "B", "C"]) if k in IDS]


@ui.page("/")
def index() -> None:
    view = MainView()
    view.build()
    view.open_project(NAME)
    ui.timer(0.8, lambda: view.open_assign_screen(picked), once=True)


register_static_files()
ui.run(
    title="複数アサイン確認",
    favicon=STATIC_DIR / "favicon.svg",
    reload=False,
    language="ja",
    native=False,
    host="127.0.0.1",
    port=8081,
    show=True,
)
