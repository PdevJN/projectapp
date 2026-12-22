"""アプリ設定(~/.projectapp/config.json)。"""

import json
import os
import secrets
from math import isfinite
from pathlib import Path

from projectapp.csv_profile import CsvProfile, profile_to_config, profiles_from_config
from projectapp.dashboard_views import ViewSpec, views_from_config, views_to_config
from projectapp.history_log import (
    DEFAULT_DETAIL_DAYS,
    DEFAULT_MAX_EVENTS,
    MAX_DETAIL_DAYS,
    MAX_MAX_EVENTS,
    MIN_DETAIL_DAYS,
    MIN_MAX_EVENTS,
    HistoryKeep,
)
from projectapp.storage import BASE_DIR
from projectapp.timeline import DEFAULT_FISCAL_START_MONTH
from projectapp.theme import (
    CustomTheme,
    custom_theme_to_dict,
    parse_custom_theme,
    parse_today_color,
    parse_warning_color,
)

THEMES = ("auto", "light", "dark", "custom")
TASK_SECTION_KEYS = (
    "assignees",
    "actuals",
    "related",
)  # タスクのダイアログの、折りたためる節(基本は常に開く)
DEFAULT_NAME_WIDTH_PX = 200  # ガントチャートの名前の欄の幅
MIN_NAME_WIDTH_PX = 120
MAX_NAME_WIDTH_PX = 480
MIN_ZOOM_PERCENT = 70  # 画面全体の拡大・縮小(%)
DEFAULT_ZOOM_PERCENT = 70  # 既定の倍率(要望 143)の既定値
NO_ZOOM_PERCENT = 100  # 倍率をかけていない状態
MAX_ZOOM_PERCENT = 200
ZOOM_STEP_PERCENT = 10


def parse_name_width(value: object) -> int | None:
    """名前の欄の幅(px)の検証。有限の数(真偽値でない)を、丸めて、範囲に収める。それ以外は None。"""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if isinstance(value, float) and not isfinite(value):
        return None
    return min(max(round(value), MIN_NAME_WIDTH_PX), MAX_NAME_WIDTH_PX)


def read_config(base_dir: Path) -> dict:
    """設定ファイルの中身。ファイルがないか、オブジェクトでなければ、空。"""
    path = base_dir / "config.json"
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def update_config(updates: dict, base_dir: Path) -> None:
    """指定のキーだけを更新して書く(ほかのキーは残す)。一時ファイル経由で置き換え、失敗しても元のファイルを残す。"""
    base_dir.mkdir(parents=True, exist_ok=True)
    path = base_dir / "config.json"
    data = json.dumps({**read_config(base_dir), **updates})
    tmp = path.with_name(f".config.json.{secrets.token_hex(4)}.tmp")
    try:
        tmp.write_text(data, encoding="utf-8")
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


def load_theme(base_dir: Path = BASE_DIR) -> str:
    theme = read_config(base_dir).get("theme", "auto")
    return theme if theme in THEMES else "auto"


def save_theme(theme: str, base_dir: Path = BASE_DIR) -> None:
    update_config({"theme": theme}, base_dir)


def load_custom_theme(base_dir: Path = BASE_DIR) -> CustomTheme:
    return parse_custom_theme(read_config(base_dir).get("custom_theme"))


def save_custom_theme(
    theme: CustomTheme, base_dir: Path = BASE_DIR, select: bool = False
) -> None:
    """カスタムの色を保存する。`select`が真なら、テーマも`custom`にして、1 回の書き込みで保存する。"""
    updates: dict = {"custom_theme": custom_theme_to_dict(theme)}
    if select:
        updates["theme"] = "custom"
    update_config(updates, base_dir)


def load_today_color(base_dir: Path = BASE_DIR) -> str | None:
    """今日の線の色(`#rrggbb`)。未設定・不正は None(既定の色)。"""
    return parse_today_color(read_config(base_dir).get("today_color"))


def save_today_color(color: str | None, base_dir: Path = BASE_DIR) -> None:
    """None は既定に戻す(キーを消す代わりに null を書く)。"""
    update_config({"today_color": color}, base_dir)


def load_warning_color(base_dir: Path = BASE_DIR) -> str | None:
    """警告の色(`#rrggbb`)。未設定・不正は None(既定の色)。"""
    return parse_warning_color(read_config(base_dir).get("warning_color"))


def save_warning_color(color: str | None, base_dir: Path = BASE_DIR) -> None:
    """None は既定に戻す(キーを消す代わりに null を書く)。"""
    update_config({"warning_color": color}, base_dir)


def load_task_sections(base_dir: Path = BASE_DIR) -> list[str] | None:
    """開いている節のキー(節の順)。保存がない・不正(リストでない、未知のキーを含む)は None。"""
    value = read_config(base_dir).get("task_sections")
    if not isinstance(value, list) or any(
        key not in TASK_SECTION_KEYS for key in value
    ):
        return None
    return [key for key in TASK_SECTION_KEYS if key in value]


def save_task_sections(keys: list[str], base_dir: Path = BASE_DIR) -> None:
    update_config(
        {"task_sections": [key for key in TASK_SECTION_KEYS if key in keys]}, base_dir
    )


def load_dashboard_views(base_dir: Path = BASE_DIR) -> list[ViewSpec]:
    """保存したダッシュボードのビュー(`標準` を含まない)。読めないときは空。"""
    try:
        raw = read_config(base_dir).get("dashboard_views")
    except (OSError, ValueError):
        return []
    return views_from_config(raw)


def save_dashboard_views(views: list[ViewSpec], base_dir: Path = BASE_DIR) -> None:
    update_config({"dashboard_views": views_to_config(views)}, base_dir)


def load_dashboard_view_last(base_dir: Path = BASE_DIR) -> str | None:
    """最後に使ったダッシュボードのビューの名前。読めないときは None。"""
    try:
        name = read_config(base_dir).get("dashboard_view_last")
    except (OSError, ValueError):
        return None
    return name if isinstance(name, str) and name else None


def save_dashboard_view_last(name: str, base_dir: Path = BASE_DIR) -> None:
    update_config({"dashboard_view_last": name}, base_dir)


def load_name_width(base_dir: Path = BASE_DIR) -> int:
    width = parse_name_width(read_config(base_dir).get("name_width"))
    return DEFAULT_NAME_WIDTH_PX if width is None else width


def save_name_width(width: int, base_dir: Path = BASE_DIR) -> None:
    update_config({"name_width": width}, base_dir)


MIN_WIDTH_FACTOR = 1
MAX_WIDTH_FACTOR = 4


def parse_width_factor(value: object) -> int | None:
    """列の幅の倍率(要望 170)の検証。整数 1〜4(真偽値・小数・範囲外は None)。"""
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if MIN_WIDTH_FACTOR <= value <= MAX_WIDTH_FACTOR else None


def load_width_factor(base_dir: Path = BASE_DIR) -> int:
    factor = parse_width_factor(read_config(base_dir).get("width_factor"))
    return MIN_WIDTH_FACTOR if factor is None else factor


def save_width_factor(factor: int, base_dir: Path = BASE_DIR) -> None:
    update_config({"width_factor": factor}, base_dir)


def parse_zoom(value: object) -> int | None:
    """画面の倍率(%)の検証。有限の数(真偽値でない)を、丸めて、範囲に収める。それ以外は None。"""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if isinstance(value, float) and not isfinite(value):
        return None
    return min(max(round(value), MIN_ZOOM_PERCENT), MAX_ZOOM_PERCENT)


def step_zoom(current: int, direction: int, default: int = DEFAULT_ZOOM_PERCENT) -> int:
    """倍率を 1 刻み動かす(+1 拡大・-1 縮小)。刻みからずれた値は、次の刻みへそろえる。0 は既定の倍率へ戻す。"""
    if direction == 0:
        return default
    step = ZOOM_STEP_PERCENT
    if direction > 0:
        value = (current // step + 1) * step
    else:
        value = (-(-current // step) - 1) * step
    return min(max(value, MIN_ZOOM_PERCENT), MAX_ZOOM_PERCENT)


def load_zoom(base_dir: Path = BASE_DIR) -> int:
    """保存した倍率。ないときは既定の倍率。"""
    zoom = parse_zoom(read_config(base_dir).get("zoom"))
    return load_default_zoom(base_dir) if zoom is None else zoom


def load_default_zoom(base_dir: Path = BASE_DIR) -> int:
    """既定の倍率(要望 143)。保存した倍率がないときと、Ctrl/Cmd+0 で使う。"""
    zoom = parse_zoom(read_config(base_dir).get("default_zoom"))
    return DEFAULT_ZOOM_PERCENT if zoom is None else zoom


def save_default_zoom(zoom: int, base_dir: Path = BASE_DIR) -> None:
    update_config({"default_zoom": zoom}, base_dir)


def save_zoom(zoom: int, base_dir: Path = BASE_DIR) -> None:
    update_config({"zoom": zoom}, base_dir)


DEFAULT_MAIN_SPLIT = 100  # ガントチャートの割合(%)。100 は下部パネルを畳む
MIN_MAIN_SPLIT = 30
DEFAULT_OPEN_RATIO = 70  # 下部パネルを開くときの、ガントチャートの割合(%)
MIN_OPEN_RATIO, MAX_OPEN_RATIO, OPEN_RATIO_STEP = 50, 90, 5


def _finite_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if isinstance(value, int):  # 巨大な整数は float にできないので、先に範囲へ寄せる
        value = max(min(value, 10**6), -(10**6))
    return float(value) if isfinite(value) else None


def parse_main_split(value: object) -> int | None:
    """分割の位置(ガントチャートの割合)の検証。有限の数を丸めて 30〜100 に収める。それ以外は None。"""
    number = _finite_number(value)
    if number is None:
        return None
    return min(max(round(number), MIN_MAIN_SPLIT), 100)


def parse_open_ratio(value: object) -> int | None:
    """開くときの割合の検証。有限の数を 5 刻みに丸めて 50〜90 に収める。それ以外は None。"""
    number = _finite_number(value)
    if number is None:
        return None
    stepped = round(number / OPEN_RATIO_STEP) * OPEN_RATIO_STEP
    return min(max(stepped, MIN_OPEN_RATIO), MAX_OPEN_RATIO)


def load_main_split(base_dir: Path = BASE_DIR) -> int:
    value = parse_main_split(read_config(base_dir).get("main_split"))
    return DEFAULT_MAIN_SPLIT if value is None else value


def save_main_split(value: int, base_dir: Path = BASE_DIR) -> None:
    update_config({"main_split": value}, base_dir)


def load_open_ratio(base_dir: Path = BASE_DIR) -> int:
    value = parse_open_ratio(read_config(base_dir).get("bottom_open_ratio"))
    return DEFAULT_OPEN_RATIO if value is None else value


def save_open_ratio(value: int, base_dir: Path = BASE_DIR) -> None:
    update_config({"bottom_open_ratio": value}, base_dir)


def parse_fiscal_start_month(value: object) -> int | None:
    """会計年度の開始月(1〜12の整数)の検証。それ以外は None(既定)。"""
    number = _finite_number(value)
    if number is None or number != int(number) or not 1 <= number <= 12:
        return None
    return int(number)


def load_fiscal_start_month(base_dir: Path = BASE_DIR) -> int:
    value = parse_fiscal_start_month(read_config(base_dir).get("fiscal_start_month"))
    return DEFAULT_FISCAL_START_MONTH if value is None else value


def save_fiscal_start_month(value: int, base_dir: Path = BASE_DIR) -> None:
    update_config({"fiscal_start_month": value}, base_dir)


def _clamped_int(value: object, low: int, high: int, default: int) -> int:
    number = _finite_number(value)
    return default if number is None else min(max(round(number), low), high)


def parse_history_keep(raw: dict) -> HistoryKeep:
    """履歴の残し方の検証。有限の数を丸めて範囲に収め、それ以外は既定にする。"""
    return HistoryKeep(
        _clamped_int(
            raw.get("history_detail_days"),
            MIN_DETAIL_DAYS,
            MAX_DETAIL_DAYS,
            DEFAULT_DETAIL_DAYS,
        ),
        _clamped_int(
            raw.get("history_max_events"),
            MIN_MAX_EVENTS,
            MAX_MAX_EVENTS,
            DEFAULT_MAX_EVENTS,
        ),
    )


def load_history_keep(base_dir: Path = BASE_DIR) -> HistoryKeep:
    return parse_history_keep(read_config(base_dir))


def save_history_keep(keep: HistoryKeep, base_dir: Path = BASE_DIR) -> None:
    update_config(
        {"history_detail_days": keep.days, "history_max_events": keep.max_events},
        base_dir,
    )


PROJECT_DIR_MISSING_MESSAGE = "格納先が見つからないため、既定の場所を使っています"


def load_project_dir(base_dir: Path = BASE_DIR) -> Path | None:
    """プロジェクトの格納先。未設定・文字列でない・空・相対パスは None(`~` は展開する)。"""
    value = read_config(base_dir).get("project_dir")
    if not isinstance(value, str) or not value.strip():
        return None
    path = Path(value.strip()).expanduser()
    return path if path.is_absolute() else None


def save_project_dir(path: Path, base_dir: Path = BASE_DIR) -> None:
    update_config({"project_dir": str(path)}, base_dir)


def check_project_dir(path: Path) -> str | None:
    """格納先として使えるか。使えなければ理由を返す(ファイルは作らない。空のフォルダは使える)。"""
    if not path.exists():
        return "フォルダが見つかりません"
    if not path.is_dir():
        return "フォルダではありません"
    if not os.access(path, os.W_OK | os.X_OK):
        return "書き込めません"
    return None


def resolve_project_dir(base_dir: Path = BASE_DIR) -> tuple[Path, str | None]:
    """起動時に使う格納先と、通知する文言。保存した格納先が使えなければ、`base_dir` を使う(設定は書き換えない)。"""
    saved = load_project_dir(base_dir)
    if saved is None:
        return base_dir, None
    if check_project_dir(saved) is not None:
        return base_dir, PROJECT_DIR_MISSING_MESSAGE
    return saved, None


def load_csv_profiles(base_dir: Path = BASE_DIR) -> list[CsvProfile]:
    """保存した CSV のプロファイル(`Smartsheet`を含まない)。読めないときは空。"""
    try:
        return profiles_from_config(read_config(base_dir).get("csv_profiles"))
    except (OSError, ValueError):
        return []


def save_csv_profiles(profiles: list[CsvProfile], base_dir: Path = BASE_DIR) -> None:
    update_config({"csv_profiles": [profile_to_config(p) for p in profiles]}, base_dir)


def load_csv_profile_last(base_dir: Path = BASE_DIR) -> str | None:
    """直近に使ったプロファイル名。読めない・文字列でないときは None。"""
    try:
        value = read_config(base_dir).get("csv_profile_last")
    except (OSError, ValueError):
        return None
    return value if isinstance(value, str) and value else None


def save_csv_profile_last(name: str | None, base_dir: Path = BASE_DIR) -> None:
    update_config({"csv_profile_last": name or ""}, base_dir)
