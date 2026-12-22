"""キーボードショートカットの割り当てと判定(NiceGUI に依存しない純粋関数)。"""

from dataclasses import dataclass
from enum import Enum


class Screen(Enum):
    """キーを受ける画面。プレビューとダッシュボードは、ヘッダーを隠している。"""

    MAIN = "main"
    PREVIEW = "preview"
    DASHBOARD = "dashboard"


@dataclass(frozen=True)
class Shortcut:
    key: str  # 小文字で持つ
    action: str
    desc: str
    ctrl: bool = False  # Ctrl(macOS では Cmd)
    shift: bool = False  # ctrl のときだけ区別する(文字キーでは、`?` のように Shift が要るため見ない)
    aliases: tuple[
        str, ...
    ] = ()  # 同じ操作にする別のキー(配列によって `+` を打つキーが違う)
    any_shift: bool = (
        False  # Shift の有無を見ない(`+` は、配列によって Shift が要る・要らない)
    )
    always: bool = False  # ダイアログが開いていても、プレビュー・ダッシュボードでも効く
    in_inputs: bool = True  # False のキーは、入力欄にフォーカスがあるとき、アプリが受けず、ブラウザの標準動作も止めない(Ctrl/Cmd+Z の文字の取り消し)

    def label(self) -> str:
        if self.key == "escape":
            return "ESC"
        if self.key == "delete":
            return "Delete"
        if self.key == "alt":
            return "Ctrl/Cmd+Alt/Option"
        prefix = ("Ctrl/Cmd+" if self.ctrl else "") + ("Shift+" if self.shift else "")
        return (
            prefix + self.key.upper()
            if len(self.key) == 1 and self.key.isalpha()
            else prefix + self.key
        )


SHORTCUTS: tuple[Shortcut, ...] = (
    Shortcut("s", "save", "上書き保存", ctrl=True),
    Shortcut("s", "save_as", "名前をつけて保存", ctrl=True, shift=True),
    Shortcut("o", "open", "開く(ファイル一覧)", ctrl=True),
    Shortcut("n", "new", "新規プロジェクト作成", ctrl=True),
    Shortcut(",", "settings", "設定", ctrl=True),
    Shortcut("m", "members_parameters", "メンバーとパラメータ", ctrl=True, shift=True),
    Shortcut("e", "handoff", "担当者へ書き出し", ctrl=True),
    Shortcut("p", "preview", "チャートプレビュー", ctrl=True),
    Shortcut("k", "git_commit", "コミット", ctrl=True),
    Shortcut("k", "git_push", "プッシュ", ctrl=True, shift=True),
    Shortcut("l", "git_pull", "プル", ctrl=True, shift=True),
    Shortcut("z", "undo", "元に戻す", ctrl=True, in_inputs=False),
    Shortcut("z", "redo", "やり直す", ctrl=True, shift=True, in_inputs=False),
    Shortcut(
        "delete",
        "bulk_delete",
        "選択中のタスクを削除(macOS の delete キーも可)",
        aliases=("backspace",),
    ),
    Shortcut("d", "dashboard", "ダッシュボード"),
    Shortcut("k", "overview", "プロジェクト全体の系統図"),
    Shortcut("/", "search", "タスク名の検索欄へ移る"),
    Shortcut("t", "go_today", "ガントチャートを当日へ移す"),
    Shortcut("b", "go_base", "ガントチャートを基準日へ移す"),
    Shortcut("f", "go_first_task", "ガントチャートを最初のタスクへ移す"),
    Shortcut("g", "go_date", "日付を指定してガントチャートを移す"),
    Shortcut("[", "go_prev_week", "ガントチャートを前の週へ移す"),
    Shortcut("]", "go_next_week", "ガントチャートを次の週へ移す"),
    Shortcut("?", "help", "ショートカットヘルプ"),
    Shortcut(
        "alt",
        "assignment_view",
        "割り当て表示の切り替え",
        ctrl=True,
        aliases=("control", "meta"),  # Alt を先に押した順でも拾う(単独は views で弾く)
    ),
    Shortcut(
        "+",
        "zoom_in",
        "画面を拡大(=・; でも可)",
        ctrl=True,
        aliases=("=", ";"),
        always=True,
        any_shift=True,
    ),
    Shortcut("-", "zoom_out", "画面を縮小", ctrl=True, always=True),
    Shortcut(
        "0", "zoom_reset", "画面の大きさを既定の倍率に戻す", ctrl=True, always=True
    ),
    Shortcut(
        "escape",
        "escape",
        "開いているダイアログを閉じる(プレビュー・ダッシュボードから戻る)",
    ),
)


def resolve(
    key: str, *, ctrl: bool, shift: bool, modal: bool, screen: Screen
) -> str | None:
    """押されたキーに対応する操作名を返す。割り当てがない・今は効かないときは None。

    ESC は常に `escape`(何を閉じるかは呼び出し側が決める)。倍率の操作は、常に効く。それ以外は、
    メイン画面でダイアログが開いていないときだけ効く。
    """
    key = key.lower()
    if key == "escape":
        return "escape"
    for shortcut in SHORTCUTS:
        if key not in (shortcut.key, *shortcut.aliases) or shortcut.ctrl != ctrl:
            continue
        if not shortcut.always and (modal or screen is not Screen.MAIN):
            continue
        if ctrl and not shortcut.any_shift and shortcut.shift != shift:
            continue
        return shortcut.action
    return None


def help_entries() -> list[tuple[str, str]]:
    """ショートカットヘルプの一覧(キー, 機能)。"""
    return [(s.label(), s.desc) for s in SHORTCUTS]


def label_for(action: str) -> str:
    """操作に割り当てたキーの表記(メニューの右端に添える)。"""
    return next(s.label() for s in SHORTCUTS if s.action == action)


def ctrl_keys() -> set[str]:
    """Ctrl/Cmd と組み合わせるキー(ブラウザ既定の動きを止める対象)。"""
    return {
        k for s in SHORTCUTS if s.ctrl and s.key != "alt" for k in (s.key, *s.aliases)
    }  # 修飾キーだけの割り当て(alt)は、止める動作がない


def defers_to_inputs(key: str, ctrl: bool) -> bool:
    """押されたキーが、入力欄のあいだは入力欄に任せる割り当て(`in_inputs=False`)か。"""
    key = key.lower()
    return any(
        not s.in_inputs and s.ctrl == ctrl and key in (s.key, *s.aliases)
        for s in SHORTCUTS
    )


def input_owned_keys() -> set[str]:
    """入力欄のあいだは入力欄に任せる、Ctrl/Cmd と組み合わせるキー。"""
    return {
        k for s in SHORTCUTS if s.ctrl and not s.in_inputs for k in (s.key, *s.aliases)
    }


def plain_keys() -> set[str]:
    """修飾キーなしで割り当てたキー(ESC を含む)。"""
    return {s.key for s in SHORTCUTS if not s.ctrl}


def key_guard_js() -> str:
    """割り当てたキーの既定の動き(`Ctrl+S` の保存・`Ctrl+P` の印刷、macOS の警告音)を止める JS。
    文字キーは、入力欄の中では止めない。ESC は文字でないので、入力欄でも止める(変換中の ESC は、変換の取り消しなので止めない)。
    `Ctrl/Cmd+Z` は入力欄では文字の取り消しなので、入力欄の中では止めない。"""
    return (
        "document.addEventListener('keydown', e => {"
        f" const ctrl = {sorted(ctrl_keys())!r}, plain = {sorted(plain_keys())!r}, owned = {sorted(input_owned_keys())!r};"
        " const key = e.key.toLowerCase(), t = e.target || {}, tag = (t.tagName || '').toLowerCase();"
        " const editable = ['input', 'textarea', 'select'].includes(tag) || t.isContentEditable === true;"
        " const typing = editable && !(key === 'escape' && !e.isComposing);"
        " const held = e.ctrlKey || e.metaKey;"
        " if (held ? ctrl.includes(key) && !(editable && owned.includes(key)) : plain.includes(key) && !typing) e.preventDefault();"
        " }, true);"
    )
