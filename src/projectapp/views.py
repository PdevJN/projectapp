"""メイン画面。"""

import asyncio
from collections.abc import Callable, Collection, Sequence
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from typing import Any
from pathlib import Path

import httpx2
from nicegui import app, run, ui
from nicegui.events import KeyEventArguments

from projectapp import baseline, clock, history_log, notes
from projectapp.calendar import load_cache
from projectapp.events import (
    EffectiveHolidays,
    color_name_events,
    effective_holidays,
    import_sections,
    section_spans,
    with_color_codes,
)
from projectapp.events_import_dialog import open_events_import_dialog
from projectapp.extract import (
    check as check_extraction,
    extract,
    name_error as extract_name_error,
    selection_error,
)
from projectapp.categories import CategoryEdit
from projectapp.icons import ICON_FILE_TYPES, IconError, load_icon
from projectapp.categories import apply_edit as apply_category_edit
from projectapp.categories import count_usage as count_category_usage
from projectapp.linkgraph import drop_task_links, link_options
from projectapp.summary import children_of
from projectapp.calendar import refresh_holidays as download_holidays
from projectapp.config import (
    NO_ZOOM_PERCENT,
    THEMES,
    check_project_dir,
    load_custom_theme,
    load_main_split,
    load_fiscal_start_month,
    load_history_keep,
    load_open_ratio,
    load_today_color,
    load_warning_color,
    load_csv_profile_last,
    load_csv_profiles,
    load_dashboard_view_last,
    load_dashboard_views,
    load_project_dir,
    load_name_width,
    load_width_factor,
    load_task_sections,
    load_theme,
    load_default_zoom,
    load_zoom,
    save_csv_profile_last,
    save_csv_profiles,
    resolve_project_dir,
    save_custom_theme,
    save_main_split,
    parse_history_keep,
    save_fiscal_start_month,
    save_history_keep,
    save_open_ratio,
    save_today_color,
    save_warning_color,
    save_dashboard_view_last,
    save_dashboard_views,
    save_name_width,
    save_width_factor,
    save_project_dir,
    save_task_sections,
    save_theme,
    save_default_zoom,
    save_zoom,
    step_zoom,
)
from projectapp.bulk_dialog import open_bulk_dialog
from projectapp.bulk_edit import (
    BulkChanges,
    BulkResult,
    delete_summary,
    delete_tasks,
    store,
)
from projectapp.bulk_edit import (
    apply_bulk as apply_bulk_changes,
)  # MainView.apply_bulk と紛れないように
from projectapp.overview import Layout, OverviewNode, build_overview
from projectapp.overview_dialog import open_overview_dialog
from projectapp.overview_pdf import OverviewPdfError, render_pdf
from projectapp.reference_search import ReferenceHit, find_hit, search_references
from projectapp.reference_search_dialog import open_reference_search_dialog
from projectapp.forms import (
    MEMBER_TABLE_CSS,
    ActualTimePolicy,
    can_add_extra_effort,
    open_commit_dialog,
    open_conflict_dialog,
    open_merge_conflict_dialog,
    open_file_dialog,
    open_inherit_dialog,
    open_handoff_dialog,
    open_members_parameters_dialog,
    open_confirm_dialog,
    open_name_dialog,
    section_name_error,
    task_name_error,
    open_section_dialog,
    open_settings_dialog,
    open_color_convert_dialog,
    open_stale_reference_dialog,
    open_stale_snapshot_dialog,
    open_unsaved_dialog,
)
from projectapp import arrange
from projectapp.reference import (
    ReferenceResolver,
    build_references,
    compute_reference,
    load_children,
    missing_references,
    take_snapshot,
)
from projectapp.shortcuts import (
    Screen,
    defers_to_inputs,
    help_entries,
    key_guard_js,
    label_for,
    resolve,
)
from projectapp.delay_response import (
    delay_band,
    open_trial_save_dialog,
    trial_dialog,
)
from projectapp.crew_trial import (
    TrialCrew,
    TrialResult,
    confirmed,
    effect_day,
    evaluate,
    replace_task,
)
from projectapp.dashboard import (
    MAX_CUSTOM_DAYS,
    CrossSummary,
    CatchUp,
    LateBasis,
    Period,
    PeriodKind,
    custom_period_error,
    period_for,
    summarize,
    summarize_cross_backlog,
    summarize_cross_loads,
)
from projectapp.assign_dialog import open_assign_dialog
from projectapp.assign_screen import AssignScreen
from projectapp.assign_trial import AssignTrial, apply_trial, is_assignable, is_dirty
from projectapp.rebalance import Edit, apply_edits
from projectapp.rebalance_dialog import open_rebalance_dialog
from projectapp.dashboard_view import DashboardView, ViewActions
from projectapp.dashboard_views import (
    DEFAULT_ORDER,
    MAX_VIEWS,
    STANDARD_NAME,
    CardId,
    ViewSpec,
    ViewState,
    hidden_cards,
    hide_card,
    move_card,
    resolve_member,
    resolve_team,
    show_card,
    standard_view,
)
from projectapp.dashboard_views import validate_name as validate_view_name
from projectapp.portfolio import load_others
from projectapp.export import (
    HTML_TO_IMAGE_URL,
    PNG_FILE_TYPES,
    ExportError,
    ImageExporter,
    NativeImageExporter,
    default_filename,
    exceeds_canvas,
    export_pixel_ratio,
    write_png,
)
from projectapp.handoff import (
    JSON_FILE_TYPES,
    build_todos,
    summary,
    tasks_for,
    write_json,
)
from projectapp.handoff import default_filename as handoff_filename
from projectapp.plantuml import (
    PLANTUML_FILE_TYPES,
    build_plantuml,
    quarter_block_reason,
    day_overload_notice,
    weekly_crew_notice,
    write_text,
)
from projectapp.plantuml import default_filename as plantuml_filename
from projectapp.csv_dialog import (
    ImportChoice,
    open_csv_export_dialog,
    open_csv_import_dialog,
)
from projectapp.csv_export import default_filename as table_filename
from projectapp.csv_export import (
    CSV_SAVE_FILE_TYPES,
    TSV_FILE_TYPES,
    build_table,
    encode_table,
    write_table,
)
from projectapp.csv_import import (
    CSV_OPEN_FILE_TYPES,
    CsvImportError,
    parse_csv,
    sniff_table,
)
from projectapp.csv_profile import MAX_PROFILES, SMARTSHEET, CsvProfile
from projectapp.csv_import import summary as csv_import_summary
from projectapp.settings_io import DEFAULT_FILENAME as SETTINGS_DEFAULT_FILENAME
from projectapp.settings_dialog import open_import_dialog
from projectapp.settings_io import (
    SETTINGS_FILE_TYPES,
    ImportFile,
    ImportResult,
    apply_import,
    build_settings,
)
from projectapp.settings_io import (
    copy_into,
    parse_settings,
    plan_import,
    write_settings,
)
from projectapp.settings_io import summary as settings_import_summary
from projectapp.puml_import import (
    PLANTUML_OPEN_FILE_TYPES,
    PlantUmlImportError,
    parse_plantuml,
    read_plantuml,
)
from projectapp.puml_import import summary as import_summary
from projectapp.filemanager import open_folder
from projectapp.gitops import (
    FileChange,
    GitResult,
    PullKind,
    PullOps,
    default_message,
    list_changes,
)
from projectapp.gitops import commit as commit_files_in_git
from projectapp.gitops import push as push_to_remote
from projectapp.gitstate import GitKind, GitState, describe, read_git_state, tooltip
from projectapp.decompose import ParamMode, Part, can_make_section, decompose, settle
from projectapp.decompose_dialog import open_decompose_dialog
from projectapp.history import History
from projectapp.merge import merge_files
from projectapp.note_pane import NOTE_TIP_CSS, NotePane
from projectapp.daily_crew import crew_spans, merge_week, set_week_days, split_week
from projectapp.gantt import (
    WEEKDAYS,
    GanttActions,
    GanttChart,
    ViewOptions,
    short_date,
)
from projectapp.history_log import HistoryKeep
from projectapp.inherit import InheritScope, inherit_project
from projectapp.models import (
    StartDelaySettings,
    MAX_SECTION_DEPTH,
    MAX_WEEKS,
    ActualMode,
    Assignee,
    Event,
    Member,
    Project,
    RatioLimits,
    ReferenceMode,
    ReferenceValue,
    Section,
    SectionPath,
    Status,
    Task,
    TaskKind,
    Team,
    new_id,
    union_assignees,
)
from projectapp.selection import set_checked
from projectapp.pace import warning_pace
from projectapp.preview import (
    LARGE_IMAGE_MESSAGE,
    NOT_NATIVE_MESSAGE,
    PreviewBar,
    PreviewSettings,
    check_column_count,
    coarser_notice,
    fit_scale,
    format_period,
    split_period,
    validate_period,
)
from projectapp.storage import (
    BASE_DIR,
    ExternalChange,
    backup_file,
    check_external_change,
    file_digest,
    file_version,
    list_project_files,
    load_project,
    referrers_of,
    rename_project_files,
    save_project,
    validate_name,
)
from projectapp.summary import parent_map
from projectapp.task_dialog import (
    open_extra_effort_dialog,
    open_detailed_task_dialog,
    open_quick_progress_dialog,
    open_day_crew_dialog,
    open_task_dialog,
    open_week_crew_dialog,
)
from projectapp.teams import (
    removal_impacts,
    replace_teams,
    team_scope,
    teams_with_members,
)
from projectapp.theme import (
    BODY_CSS,
    CustomTheme,
    theme_js,
    today_color_js,
    warning_color_js,
)
from projectapp.theme_dialog import open_theme_dialog as show_theme_dialog
from projectapp.global_settings_dialog import GlobalSettings
from projectapp.global_settings_dialog import (
    open_global_settings_dialog as show_global_settings_dialog,
)
from projectapp.urls import TemplateEdit, apply_template_edit, count_usage
from projectapp.ratios import ParameterEdit, apply_parameter_edit, impact_lines
from projectapp.reassign import limit_reviews
from projectapp.start_delay import reschedule_day
from projectapp.timeline import (
    Schedule,
    build_columns,
    clip_overloads,
    day_window,
    effective_end,
    effective_start,
    is_overdue,
    overallocations,
    visible_range,
    week_count,
)

THEME_LABELS = {
    "auto": "自動",
    "light": "ライト",
    "dark": "ダーク",
    "custom": "カスタム",
}
CUSTOM_COLORS_LABEL = "カスタムの色…"
THEME_ICONS = {
    "auto": "brightness_auto",
    "light": "light_mode",
    "dark": "dark_mode",
    "custom": "palette",
}


@dataclass(frozen=True)
class MenuItem:
    """ヘッダーのメニューの 1 項目。keyは、割り当てたショートカットのキー(右端に薄く添える。なければ空)。"""

    text: str
    icon: str
    handler: Callable[[], object]
    marker: str
    key: str = ""


@dataclass(frozen=True)
class Submenu:
    """ヘッダーのメニューの中のサブメニュー(右に開く。押すと親のメニューも閉じる)。"""

    text: str
    icon: str
    marker: str
    items: list[MenuItem]


NEW_PROJECT_NAME = "新規プロジェクト"
# ヘッダーは、画面の上端・左右いっぱいの四角い帯(ui.header)。テーマカラーの背景 + 白文字(ダークは暗めのテーマカラー)。フォントは標準の 14px から -2 で 12px、
# メニューのボタンは折り返さない(縮むのはプロジェクト選択のコンボだけ。中のファイル名は 10px)。プロジェクト名は、ヘッダーの外(メイン側の左上)に、12px の太字(24px の text-h5 から。太さで区別する)。メニューのボタンは楕円型(半透明の白の背景)。開いたメニューは body 直下に出るので、`app-menu` で同じ大きさにする
# 画面の倍率(body の CSS zoom)は、中の長さをすべて倍にする。vh・vw(エンジンで倍率の影響が違う)と、Quasar が
# 画面の高さのピクセル値でインラインに入れる最小の高さは合わないので、画面の高さ ÷ 倍率(`--app-vh`)と
# 幅 ÷ 倍率(`--app-vw`。zoom_js が入れ、画面の大きさが変わるたびに入れ直す)を使って合わせる。
# 合わせないと、倍率が 100% を超えたとき、ダイアログの下(ボタン)が画面の外へ出て、ページ全体に不要な縦スクロールが出る
ZOOM_FIT_CSS = """
.q-layout { min-height: var(--app-vh, 100vh) !important; }
.q-page { min-height: calc(var(--app-vh, 100vh) - 48px) !important; }
.q-dialog__inner--minimized > div { max-height: calc(var(--app-vh, 100vh) - 48px) !important; }
"""

HEADER_CSS = """
.app-header { background: var(--app-header, var(--q-primary)); color: var(--app-header-fg, #fff); font-size: 12px; padding: 4px 12px; flex-wrap: nowrap !important; overflow: hidden; }
body.body--dark .app-header { background: var(--app-header, color-mix(in srgb, var(--q-primary) 55%, #000)); }
.app-header .q-btn, .app-header .q-field { font-size: 12px; }
.app-header .q-btn { white-space: nowrap; flex: none; }
.app-header .q-btn__content { white-space: nowrap; flex-wrap: nowrap; }
.app-header .app-project-select { flex: 0 1 16rem; min-width: 8rem; color: var(--app-header-fg, #fff); }
.app-header .app-project-select .q-field__native, .app-header .app-project-select .q-field__input { font-size: 10px; color: var(--app-header-fg, #fff); }
.app-header .app-project-select.q-field--outlined .q-field__control:before { border-color: var(--app-header-border, hsla(0, 0%, 100%, 0.24)); }
.app-header .app-project-select .q-field__label, .app-header .app-project-select .q-field__append { color: var(--app-header-label, rgba(255, 255, 255, 0.7)); }
.app-select-popup .q-item { font-size: 10px; min-height: 28px; }
.app-title { font-size: 12px; font-weight: 700; white-space: nowrap; }
.app-header .app-menu-btn { background: var(--app-header-chip, rgba(255, 255, 255, 0.18)); padding: 0 14px; }
.app-header .app-menu-btn:hover { background: var(--app-header-chip-hover, rgba(255, 255, 255, 0.3)); }
.app-menu .q-item { font-size: 12px; min-height: 26px; padding: 2px 12px; }
.app-menu .q-separator { margin: 2px 0; }
.app-menu .q-item { white-space: nowrap; }
.app-menu .q-item__section--avatar { min-width: 0; padding-right: 8px; }
.app-menu .q-item__section--avatar .q-icon { font-size: 18px; }
.app-menu .q-item__section--side .q-icon { font-size: 18px; }
.app-menu .q-item__section--main ~ .q-item__section--side { padding-left: 12px; }
.app-debug-chip { flex: none; font-size: 10px; line-height: 1; padding: 4px 8px; border-radius: 9999px; background: #ce93d8; color: #311b92; white-space: nowrap; font-weight: 700; }
.app-git-chip { flex: none; font-size: 10px; line-height: 1; padding: 4px 8px; border-radius: 9999px; background: var(--app-header-chip, rgba(255, 255, 255, 0.18)); white-space: nowrap; cursor: pointer; }
.app-git-chip:hover { background: var(--app-header-chip-hover, rgba(255, 255, 255, 0.3)); }
.app-git-chip.app-git-dirty { background: #ffd54f; color: #3e2723; }
.app-git-chip.app-git-behind { background: #ffb74d; color: #3e2723; }
.app-git-chip.app-git-error { background: #ef9a9a; color: #3e2723; }
.q-tooltip { white-space: pre-line; }
"""
HANDOFF_NOT_NATIVE_MESSAGE = "ネイティブウィンドウでのみ、書き出せます"
CHANGE_DIR_NOT_NATIVE_MESSAGE = "ネイティブウィンドウでのみ、格納先を変更できます"
IMPORT_NOT_NATIVE_MESSAGE = "ネイティブウィンドウでのみ、取り込めます"
KEY_GUARD_JS = key_guard_js()


# 倍率の画面で、Quasar の部品の位置を合わせる。WebKit(ネイティブ)の CSS zoom では、要素の位置(getBoundingClientRect)
# は倍率をかける前の px で測れるが、画面の大きさ(documentElement.clientWidth/clientHeight)とマウスの位置
# (clientX/clientY)は、倍率をかけたあとの px になる。そのままでは、メニュー(色の選択・ヘッダーのメニューなど)が
# はみ出しの判定を誤ってボタンに重なる・画面の外に出る、右クリックのメニューが左上にずれる、色の選択のパレットや
# スライダーでドラッグした点が左上にずれる。画面の大きさと、右クリック・Quasar の色の選択とスライダーの上で押してから
# 離すまでのマウスの位置(clientX/clientY と、色の選択のクリックが使う pageX/pageY)を、倍率で割ってそろえる(1 度だけ入れ、倍率はそのつど読む)。ガントチャートのドラッグなど
# 自前の処理は倍率を自分で割るので、対象にしない。Chromium は Quasar が CSS の anchor positioning で置くので補正しない
QUASAR_ZOOM_FIX_JS = (
    " if (!window.appQuasarZoomFix) { window.appQuasarZoomFix = true;"
    " const chromium = navigator.userAgentData?.brands?.some(b => b.brand === 'Chromium') === true;"
    " const z = () => chromium ? 1 : (parseFloat(document.body.style.zoom) || 1);"
    " for (const key of ['clientWidth', 'clientHeight']) {"
    " const get = Object.getOwnPropertyDescriptor(Element.prototype, key).get;"
    " Object.defineProperty(document.documentElement, key,"
    " { configurable: true, get() { return get.call(this) / z(); } }) }"
    " const fit = (e) => { const r = z(); if (r === 1 || e.appFitted) return; e.appFitted = true;"
    " for (const key of ['clientX', 'clientY', 'pageX', 'pageY'])"
    " Object.defineProperty(e, key, { value: e[key] / r }) };"
    " const parts = '.q-color-picker, .q-slider, .q-range';"
    " let held = false;"
    " const down = (e) => { held = e.target instanceof Element && e.target.closest(parts) !== null; if (held) fit(e) };"
    " const move = (e) => { if (held) fit(e) };"
    " const up = (e) => { if (held) { fit(e); setTimeout(() => { held = false }) } };"
    " window.addEventListener('mousedown', down, true);"
    " window.addEventListener('pointerdown', down, true);"
    " window.addEventListener('mousemove', move, true);"
    " window.addEventListener('pointermove', move, true);"
    " window.addEventListener('mouseup', up, true);"
    " window.addEventListener('pointerup', up, true);"
    " window.addEventListener('click', (e) => { if (e.target instanceof Element"
    " && e.target.closest(parts) !== null) fit(e) }, true);"
    " window.addEventListener('contextmenu', fit, true) }"
)


# macOS の WebView は、入力欄の英字の先頭を大文字にし、綴りを自動で直す(OS の自動修正)。タスク名・検索語・
# プロジェクト名などで意図しない書き換えになるので、文字の入力欄では止める(メモの編集欄〔ui.editor〕は対象外)
QUIET_INPUT_PROPS = "autocapitalize=off autocorrect=off spellcheck=false"


def quiet_text_inputs() -> None:
    """これから作る文字の入力欄(input・textarea)の既定に、自動修正を止める属性を入れる(Quasar が中の input に渡す)。"""
    ui.input.default_props(QUIET_INPUT_PROPS)
    ui.textarea.default_props(QUIET_INPUT_PROPS)


def zoom_js(percent: int) -> str:
    """画面全体の倍率をかける JS(CSS の zoom。行の高さ・バー・矢印・文字・ダイアログがそろって変わる)。"""
    ratio = round(percent / 100, 2)
    # `--app-vh`・`--app-vw`は、画面の高さ・幅 ÷ 倍率(gantt.CHART_MAX_HEIGHT などが使う)。
    # 画面の大きさが変わったときも入れ直す(リスナーは 1 度だけ付ける)
    return (
        f"document.body.style.zoom = {ratio};"
        f" document.body.style.setProperty('--app-zoom', '{ratio}');"
        " window.appFit = window.appFit || (() => {"
        " const z = parseFloat(document.body.style.zoom) || 1;"
        " document.body.style.setProperty('--app-vh', (innerHeight / z) + 'px');"
        " document.body.style.setProperty('--app-vw', (innerWidth / z) + 'px') });"
        " if (!window.appFitBound) { window.appFitBound = true;"
        " window.addEventListener('resize', window.appFit) }"
        " window.appFit();" + QUASAR_ZOOM_FIX_JS
    )


ZOOM_DIRECTIONS = {"zoom_in": 1, "zoom_out": -1, "zoom_reset": 0}


GIT_POLL_SECONDS = 10.0  # git の状態を読み直す間隔(秒)


class MainView:
    """メインパネル。現在のプロジェクトと画面部品を保持する。"""

    def __init__(
        self,
        base_dir: Path = BASE_DIR,
        transport: httpx2.AsyncBaseTransport | None = None,
        exporter: ImageExporter | None = None,
        project_dir: Path | None = None,
    ) -> None:
        self.base_dir = base_dir  # 設定(config.json)と祝日のキャッシュの置き場所。固定
        self.startup_notice: str | None = None
        if project_dir is None:
            project_dir, self.startup_notice = resolve_project_dir(base_dir)
        self.project_dir = project_dir  # プロジェクトファイルの格納先
        self.transport = transport
        self.exporter: ImageExporter = exporter or NativeImageExporter()
        self.preview: PreviewSettings | None = None
        self.preview_notice: str | None = (
            None  # スケールを粗くして開いたときのお知らせ。設定を変えたら消す
        )
        self.now: Callable[[], datetime] = clock.now  # テストで差し替える
        self.dashboard_kind: PeriodKind | None = (
            None  # 開いているときの期間。保存しない
        )
        self.dashboard_custom: Period | None = None  # `指定` の期間。保存しない
        self.dashboard_custom_error = ""  # `指定` の欄の入力が不正なときの、エラー文
        self.dashboard_member: str | None = (
            None  # ダッシュボードで絞り込み中のメンバー。保存しない
        )
        self.dashboard_team: str | None = (
            None  # 絞り込み中のチーム名。メンバーとは同時に使わない。保存しない
        )
        self.dashboard_cross = False  # 全プロジェクトを重ねるか。保存しない
        self.dashboard_late_basis = (
            LateBasis.DELAY
        )  # 残りの工数の遅れの判定。保存しない・ビューに入れない
        self.dashboard_catch_up = CatchUp()  # 遅れを取り戻す期限(要望 104)。同上
        self.trials: dict[
            str, TrialCrew
        ] = {}  # 遅延対応の増員の試算(要望 132)。保存しない
        self.trial_pool: dict[
            str, TrialCrew
        ] = {}  # 帯のチップで入れ替えられる試算の候補(要望 141)。保存しない
        self.dashboard_excluded: set[str] = (
            set()
        )  # 重ねるのから外したプロジェクトの名前。保存しない
        self.dashboard_views = load_dashboard_views(
            base_dir
        )  # 保存したビュー(`標準` を含まない)。全プロジェクト共通
        self.dashboard_view_name = (
            load_dashboard_view_last(base_dir) or STANDARD_NAME
        )  # 最後に使ったビュー
        self.dashboard_cards: tuple[CardId, ...] = (
            DEFAULT_ORDER  # 表示するカードの並び。保存するのはビューにしたときだけ
        )
        self.dashboard_names: list[
            str
        ] = []  # 今の名簿(refresh のたびに更新)。保存したメンバーが残っているかの判定に使う
        self.open_folder: Callable[[Path], object] = (
            open_folder  # テストで差し替える(実際にはファイラを開かない)
        )
        self.saving = False
        self.zoom = load_zoom(base_dir)  # 画面全体の倍率(%)。全プロジェクト共通
        self.default_zoom = load_default_zoom(base_dir)  # Ctrl/Cmd+0 で戻る倍率
        self.settings_zoom_slider: ui.slider | None = (
            None  # 全体の設定を開いている間の、今の倍率のスライダー
        )
        self.task_sections = load_task_sections(
            base_dir
        )  # タスクのダイアログで開いている節。全プロジェクト共通
        self.run_js: Callable[..., Any] = ui.run_javascript  # テストで差し替える
        self.project = Project(NEW_PROJECT_NAME)
        self.files: dict[str, Path] = {
            p.stem: p for p in list_project_files(self.project_dir)
        }
        self.origin: str | None = (
            None  # 参照行のクリックで開いたときの、元のプロジェクト名(戻るリンク用。保存しない)
        )
        self.pending_origin: tuple[str, str] | None = (
            None  # (元, 開く先)。開くのが確認で取りやめになったら、次の切り替えでは使わない
        )
        self.pending_hit: ReferenceHit | None = (
            None  # 詳細検索から開くとき、開いたあとに選ぶタスク。pending_origin と同じく 1 回だけ使う
        )
        self.path: Path | None = None
        self.digest: str | None = (
            None  # 読み込み(保存)時のファイルの内容のハッシュ。外部変更の検知用
        )
        self.read_git: Callable[[Path], GitState] = (
            read_git_state  # テストで差し替える(本物の git を呼ばない)
        )
        self.git_state: GitState = GitState(
            GitKind.NOT_REPO
        )  # 最後に読んだ結果。読むまでは出さない
        self.git_pending = (
            0  # 予約したが、まだ終わっていない読み込みの数。定期の読み直しを重ねない
        )
        self.git_generation = 0  # 読み込みのたびに進める。古い結果を捨てる印
        self.read_changes: Callable[[Path], list[FileChange] | GitResult] = (
            list_changes  # テストで差し替える
        )
        self.commit_files: Callable[[Path, list[str], str], GitResult] = (
            commit_files_in_git
        )
        self.push_remote: Callable[[Path], GitResult] = push_to_remote
        self.git_busy = False  # コミット・プッシュの実行中。二重に始めない
        self.pull_ops = PullOps()  # プルの各段階。テストで差し替える
        self.menu_entries: dict[
            str, ui.menu_item
        ] = {}  # メニューの項目(マーカー → 項目)
        self.git_menu_button: ui.button | None = None  # 作業ツリーでないときは隠す
        self.git_menu_tips: dict[str, ui.tooltip] = {}  # 押せない理由を出すツールチップ
        self.mark_clean()
        self.assign_host: ui.element | None = (
            None  # アサイン専用画面を作る、更新されない外側の要素(build で作る)
        )
        self.assign_screen: AssignScreen | None = (
            None  # 開いているアサイン専用画面(要望 168)
        )
        self.history = History()  # 元に戻す・やり直しの履歴。保存しても残し、別のプロジェクトに切り替えると捨てる
        self.note_pane: NotePane | None = None  # タスクのメモの右ペイン(build で作る)
        self.staged_notes: str | None = (
            None  # CSV 取り込みで、保存前に書いたメモのフォルダ名(破棄するときに消す)
        )
        self.note_trash: dict[
            str, str
        ] = {}  # 削除したタスクのメモ(元に戻すで書き戻す。メモリだけ)
        self.committed = deepcopy(
            self.project
        )  # 最後に確定した状態。これと違えば、編集があったとみなして履歴に積む
        self.theme = load_theme(base_dir)
        self.custom_theme = load_custom_theme(base_dir)  # 保存済みのカスタムの色
        self.today_color = load_today_color(
            base_dir
        )  # 今日の線の色。None は既定(テーマに従う)
        self.warning_color = load_warning_color(base_dir)  # 警告の色。None は既定(黄)
        self.main_split = load_main_split(base_dir)  # 分割の位置(ガントチャートの割合)
        self.open_ratio = load_open_ratio(base_dir)  # 下部パネルを開くときの割合
        self.fiscal_start_month = load_fiscal_start_month(base_dir)  # 四半期の区切り
        self.title_editing = False  # タイトルをその場で編集しているか(要望 142)
        self.title_error: ui.label | None = None
        self.dropped_notice: tuple[str, datetime] | None = (
            None  # 履歴を捨てた通知を出した、(プロジェクト名, 記録の開始)。同じ内容は繰り返さない
        )
        self.history_keep: HistoryKeep = load_history_keep(
            base_dir
        )  # 保存するときの履歴の残し方。全プロジェクト共通
        self.pending_split: int | None = None
        self.split_timer: ui.timer | None = None
        self.dark = ui.dark_mode()
        self.dark.value = self.dark_value(self.theme, self.custom_theme)
        cached = load_cache(base_dir)
        self.base_holidays: dict[date, str] = (
            cached or {}
        )  # 祝日だけ。計算には、休みのイベントを足した holidays を使う
        self._effective_holidays = EffectiveHolidays()
        self.needs_first_fetch = cached is None
        self.reference_resolver = ReferenceResolver(
            lambda: self.project_dir, lambda: self.base_holidays
        )
        self.gantt = GanttChart(
            self.project,
            self.base_holidays,
            GanttActions(
                add_section=self.add_section,
                add_task=self.add_task,
                add_top_task=self.add_top_task,
                edit_task=self.edit_task,
                move_task=self.move_task,
                shift_task=self.shift_task,
                set_name_width=self.set_name_width,
                set_width_factor=self.set_width_factor,
                add_subsection=self.add_subsection,
                decompose_task=self.decompose_task,
                bulk_edit=self.bulk_edit,
                search_references=self.open_reference_search,
                reschedule_task=self.reschedule_task,
                bulk_delete=self.confirm_bulk_delete,
                extract_tasks=self.extract_tasks,
                copy_task=self.copy_task_below,
                rename_task=self.rename_task,
                delete_task=self.confirm_delete_task,
                copy_section=self.copy_section,
                rename_section=self.rename_section,
                overview_section=self.open_overview_section,
                events_section=self.open_events_import,
                overview_summary=self.open_overview_summary,
                delete_section=self.confirm_delete_section,
                move_section=self.move_section,
                add_named_task=self.add_named_task,
                add_detailed_task=self.add_detailed_task,
                add_named_child=self.add_named_child,
                add_named_summary=self.add_named_summary,
                add_named_section=self.add_named_section,
                toggle_weeks=self.toggle_weeks,
                edit_week_crew=self.edit_week_crew,
                try_crew=self.open_try_crew,
                drop_trial=self.drop_trial_at,
                pick_trial=self.pick_trial,
                edit_progress=self.edit_progress,
                open_assign=self.open_assign_at,
                open_assign_selected=self.open_assign_screen,
                add_extra_effort=self.add_extra_effort,
                open_note=self.open_note,
                note_html=self.note_html,
                note_at=self.note_at,
                open_reference=self.open_reference,
                refresh_reference=self.refresh_reference,
                set_main_split=self.set_main_split,
            ),
            name_width=load_name_width(base_dir),
            width_factor=load_width_factor(base_dir),
            main_split=self.main_split,
            open_ratio=self.open_ratio,
            fiscal_start_month=self.fiscal_start_month,
            references=lambda: build_references(
                self.project, self.reference_resolver, clock.now()
            ),
        )
        self.preview_bar = PreviewBar(
            self.on_preview_change,
            self.exit_preview,
            self.save_image,
            self.save_plantuml,
            self.on_select_all,
        )
        self.dashboard_view = DashboardView(
            self.close_dashboard,
            self.change_dashboard_period,
            self.change_dashboard_member,
            self.change_dashboard_cross,
            self.change_dashboard_project,
            self.change_dashboard_custom,
            on_team_change=self.change_dashboard_team,
            on_tick=lambda: self.refresh_dashboard(sync_field=False),
            on_late_basis_change=self.change_dashboard_late_basis,
            on_catch_up_change=self.change_dashboard_catch_up,
            on_try_on_gantt=self.try_invest_on_gantt,
            on_assign=self.assign_from_dashboard,
            on_assign_screen=lambda task_id: self.open_assign_screen([task_id]),
            assignable=self.is_assignable_task,
            on_assign_many=self.open_assign_screen,
            on_assign_member=self.open_assign_member,
            member_assignable=lambda name: bool(self.member_assign_ids(name)),
            on_add_crew=self.add_crew_from_dashboard,
            on_rebalance=self.open_rebalance,
            actions=ViewActions(
                select=self.select_dashboard_view,
                save=self.save_dashboard_view,
                save_as=self.save_dashboard_view_as,
                revert=self.revert_dashboard_view,
                rename=self.rename_dashboard_view,
                delete=self.delete_dashboard_view,
                move_card=self.move_dashboard_card,
                hide_card=self.hide_dashboard_card,
                show_card=self.show_dashboard_card,
            ),
        )

    @staticmethod
    def dark_value(theme: str, colors: CustomTheme) -> bool | None:
        """`ui.dark_mode`の値。自動は None、カスタムは基調に従う。"""
        if theme == "custom":
            return colors.base == "dark"
        return None if theme == "auto" else theme == "dark"

    def apply_theme(self, theme: str, custom: CustomTheme | None = None) -> None:
        """テーマを画面に反映する(保存はしない)。`custom`を渡すと、保存済みでなくその色で見せる(プレビュー)。"""
        was_custom = self.theme == "custom"
        self.theme = theme
        colors = custom or self.custom_theme
        self.dark.value = self.dark_value(theme, colors)
        if theme == "custom":
            self.run_js(theme_js(colors))
        elif was_custom:
            self.run_js(theme_js(None))  # カスタムの変数が付いているときだけ外す

    def set_theme(self, theme: str) -> None:
        self.apply_theme(theme)
        self.gantt.refresh_scrollbars()  # 標準のスクロールバーは、切り替えだけでは配色が変わらない
        save_theme(theme, self.base_dir)
        self.theme_menu.refresh()

    def open_theme_dialog(self) -> None:
        """カスタムの色のダイアログ。色を変えると画面に反映し(プレビュー)、キャンセルで開く前に戻す。"""
        previous = self.theme
        show_theme_dialog(
            self.custom_theme,
            self.preview_custom,
            self.apply_custom,
            lambda: self.restore_theme(previous),
        )

    def preview_custom(self, theme: CustomTheme) -> None:
        self.apply_theme("custom", theme)
        self.gantt.refresh_scrollbars()

    def restore_theme(self, theme: str) -> None:
        self.apply_theme(theme)
        self.gantt.refresh_scrollbars()

    def apply_custom(self, theme: CustomTheme) -> bool:
        """色と`theme: custom`を 1 回の書き込みで保存する。失敗したら通知して False(保存済みの色は変えない)。"""
        try:
            save_custom_theme(theme, self.base_dir, select=True)
        except OSError:
            ui.notify("テーマを保存できませんでした", type="warning")
            return False
        self.custom_theme = theme
        self.apply_theme("custom")
        self.theme_menu.refresh()
        return True

    def set_main_split(self, value: int) -> None:
        """分割の位置が変わった。ドラッグ中に書き続けないよう、止まってから保存する。"""
        self.pending_split = value
        if self.split_timer is not None:
            self.split_timer.cancel()
        with self.header_box:  # どこから呼ばれても、画面の寿命と同じ要素に付ける
            self.split_timer = ui.timer(0.6, self.flush_main_split, once=True)

    def flush_main_split(self) -> None:
        """保存待ちの分割の位置を書く(アプリの終了時にも呼ぶ)。保存できなくても画面はそのまま。"""
        value, self.pending_split = self.pending_split, None
        if value is None:
            return
        try:
            save_main_split(value, self.base_dir)
        except OSError:
            ui.notify("分割の位置を保存できませんでした", type="warning")

    def open_global_settings(self) -> None:
        """全体の設定のダイアログ。動かすとすぐ反映し、キャンセルで元の倍率・色・割合・分割の位置に戻す。"""
        before_ratio = self.open_ratio
        before_zoom = self.zoom
        splitter = self.gantt.splitter
        before_split = round(splitter.value) if splitter is not None else 100

        def set_split(value: int) -> None:
            if self.gantt.splitter is not None:
                self.gantt.syncing_split = True  # 試しの値は保存しない
                try:
                    self.gantt.splitter.set_value(value)
                finally:
                    self.gantt.syncing_split = False

        def preview(values: GlobalSettings) -> None:
            if values.zoom != self.zoom and not self.saving:
                self.show_zoom(values.zoom)
            self.run_js(today_color_js(values.today_color))
            self.run_js(warning_color_js(values.warning_color))
            self.gantt.open_ratio = values.open_ratio
            if self.gantt.bottom_open:
                set_split(values.open_ratio)

        def cancel() -> None:
            self.settings_zoom_slider = None
            if self.zoom != before_zoom:
                self.show_zoom(before_zoom)
            self.run_js(today_color_js(self.today_color))
            self.run_js(warning_color_js(self.warning_color))
            self.gantt.open_ratio = before_ratio
            set_split(before_split)

        self.settings_zoom_slider = show_global_settings_dialog(
            GlobalSettings(
                zoom=self.zoom,
                default_zoom=self.default_zoom,
                today_color=self.today_color,
                warning_color=self.warning_color,
                open_ratio=self.open_ratio,
                keep=self.history_keep,
                fiscal_month=self.fiscal_start_month,
            ),
            preview,
            self.apply_global_settings,
            cancel,
        )

    def apply_global_settings(self, values: GlobalSettings) -> bool:
        """全体の設定を保存する。範囲外は範囲に収める。失敗したら通知して False(ダイアログは閉じない)。"""
        keep = parse_history_keep(
            {
                "history_detail_days": values.keep.days,
                "history_max_events": values.keep.max_events,
            }
        )
        try:
            save_zoom(values.zoom, self.base_dir)
            save_default_zoom(values.default_zoom, self.base_dir)
            save_today_color(values.today_color, self.base_dir)
            save_warning_color(values.warning_color, self.base_dir)
            save_history_keep(keep, self.base_dir)
            save_fiscal_start_month(values.fiscal_month, self.base_dir)
        except OSError:
            ui.notify("全体の設定を保存できませんでした", type="warning")
            return False
        if not self.apply_open_ratio(values.open_ratio):
            return False
        self.settings_zoom_slider = None
        if values.zoom != self.zoom:
            self.show_zoom(values.zoom)
        self.default_zoom = values.default_zoom
        self.today_color = values.today_color
        self.warning_color = values.warning_color
        self.run_js(today_color_js(values.today_color))
        self.run_js(warning_color_js(values.warning_color))
        self.history_keep = keep
        fiscal_month = values.fiscal_month
        if fiscal_month != self.fiscal_start_month:
            self.fiscal_start_month = fiscal_month
            self.gantt.fiscal_start_month = fiscal_month
            self.gantt.render.refresh()  # 四半期の列を描き直す
            if self.preview is not None:
                self.preview_bar.set_plantuml_block(
                    quarter_block_reason(self.preview.scale, fiscal_month)
                )
        return True

    def apply_open_ratio(self, value: int) -> bool:
        """開くときの割合を保存する。失敗したら通知して False(ダイアログは閉じない)。"""
        try:
            save_open_ratio(value, self.base_dir)
        except OSError:
            ui.notify("全体の設定を保存できませんでした", type="warning")
            return False
        self.open_ratio = value
        self.gantt.open_ratio = value
        if (
            self.gantt.bottom_open
        ):  # 開いている位置も、次回の起動で復元されるよう保存する
            self.gantt.main_split = value
            self.set_main_split(value)
        return True

    def set_name_width(self, width: int) -> None:
        """名前の欄の幅を、アプリ全体の設定として保存する。プロジェクトのデータには入れない。
        保存できなくても、画面の幅はそのまま(通知だけ出す)。"""
        try:
            save_name_width(width, self.base_dir)
        except OSError:
            ui.notify("名前の欄の幅を保存できませんでした", type="warning")

    def set_width_factor(self, factor: int) -> None:
        """列の幅の倍率を、アプリ全体の設定として保存する。プロジェクトのデータには入れない。"""
        try:
            save_width_factor(factor, self.base_dir)
        except OSError:
            ui.notify("列の幅の倍率を保存できませんでした", type="warning")

    def mark_clean(self) -> None:
        """いまの内容を、保存済み(または開いた直後)の状態として覚える。"""
        self.snapshot = history_log.dirty_key(self.project)

    def is_dirty(self) -> bool:
        return history_log.dirty_key(self.project) != self.snapshot

    def open_note(self, task_id: str) -> None:
        """タスクのメモを右ペインで開く(いまのメモの入力は先に保存する)。"""
        task = self.project.task_map().get(task_id)
        if task is not None and self.note_pane is not None:
            self.note_pane.open(self.project.name, task_id, task.name)

    def note_html(self, task_id: str) -> str:
        """🗒️のツールチップに出すメモ。そのメモを開いて入力中なら、保存前の入力を出す。"""
        pane = self.note_pane
        if (
            pane is not None
            and pane.task_id == task_id
            and pane.name == self.project.name
        ):
            return notes.sanitize(pane.editor.value or "")
        return notes.load(self.project.name, task_id) or ""

    def note_at(self, path: SectionPath, index: int) -> None:
        """右クリックの`メモ…`。"""
        if arrange.has_task(self.project, (path, index)):
            self.open_note(self.tasks_in(path)[index].id)

    def save_note(self, name: str, task_id: str, html: str) -> None:
        """ペインの保存。メモの有無が変わったときだけ、ガントの🗒️を描き直す。"""
        notes.save(name, task_id, html)
        if name != self.project.name:
            return
        ids = notes.note_ids(name)
        if ids != self.gantt.note_ids:
            self.gantt.note_ids = ids
            self.gantt.set_project(self.project)

    def sync_notes(self, before: Project, after: Project) -> None:
        """編集・元に戻す・やり直しのタスク id の増減に、メモを合わせる(外部の変更では呼ばない)。"""
        before_ids = {t.id for t in before.all_tasks()}
        after_ids = {t.id for t in after.all_tasks()}
        if before_ids == after_ids:
            return
        if self.note_pane is not None:
            self.note_pane.flush()  # 消える前に、最後の入力を保存して、ごみ箱に載せる
        gone = notes.sync(self.project.name, before_ids, after_ids, self.note_trash)
        if self.note_pane is not None and self.note_pane.task_id in gone:
            self.note_pane.close(save=False)

    def after_edit(self) -> None:
        """編集のあとの共通の処理。直前の確定した状態と違えば履歴に積み、画面を描き直す(Undo の入口はここだけ)。
        変更履歴(要望 128)も、ここで前後の差から作る。元に戻す側の複製には新しいイベントを入れない。"""
        if self.project != self.committed:
            self.sync_notes(self.committed, self.project)
            self.history.record(self.committed)
            history_log.record_edit(self.committed, self.project, clock.now())
            self.committed = deepcopy(self.project)
        results = self.trial_results()
        self.gantt.trial_results = results  # set_project が描き直す
        self.gantt.trial_pool_ids = frozenset(self.trial_pool)
        self.update_trial_band(results)
        self.gantt.note_ids = notes.note_ids(self.project.name)
        self.gantt.set_project(self.project)

    def save_baseline(self) -> None:
        """今の日程をベースラインにする(要望 164)。あれば上書きを確認する。"""

        def apply() -> None:
            self.project.baseline = baseline.take(
                self.project,
                Schedule(self.project, self.holidays, self.reference_values()),
                clock.now(),
            )
            self.gantt.show_baseline = (
                True  # 取った棒がすぐ見えるように、隠していても出す
            )
            self.after_edit()
            ui.notify(
                f"ベースラインを保存しました({len(self.project.baseline.spans)} 件)"
            )

        current = self.project.baseline
        if current is None:
            apply()
            return
        at = current.taken_at
        open_confirm_dialog(
            f"ベースライン({at.month:02d}/{at.day:02d} {at:%H:%M} に保存)を今の日程で上書きしますか?",
            apply,
            confirm_label="上書き",
        )

    def clear_baseline(self) -> None:
        """ベースラインを消す(要望 164)。"""
        if self.project.baseline is None:
            ui.notify("ベースラインはありません")
            return

        def apply() -> None:
            self.project.baseline = None
            self.after_edit()

        open_confirm_dialog("ベースラインを消しますか?", apply, confirm_label="消す")

    def reset_history(self) -> None:
        """履歴を捨て、いまの内容を確定した状態にする(別のプロジェクトに切り替えたとき・名前をつけて保存したとき)。"""
        self.history.clear()
        if self.note_pane is not None:
            self.note_pane.close()  # 開いていた(切り替え前の)メモは、保存して閉じる
        self.note_trash = {}
        self.gantt.note_ids = notes.note_ids(self.project.name)
        self.trials = {}
        self.trial_pool = {}
        self.gantt.trial_pool_ids = frozenset()
        self.gantt.trial_results = {}  # 切り替え先の描き直し(set_project)で消える
        self.update_trial_band({})
        self.committed = deepcopy(self.project)
        self.gantt.clear_selection()  # 履歴を捨てる場面(開く・新規・取り込み・名前をつけて保存)では、一括操作の選択も解除する

    def restore(self, project: Project) -> None:
        """Undo・Redo で取り出した状態に差し替えて描き直す。折りたたみはセクションの id で引き継ぎ、絞り込み・スクロールは変えない。"""
        self.sync_notes(self.project, project)
        folded = arrange.collapsed_ids(self.project, self.gantt.collapsed)
        self.project = project
        self.gantt.collapsed = arrange.collapsed_paths(project, folded)
        self.committed = deepcopy(project)
        self.gantt.note_ids = notes.note_ids(project.name)
        self.gantt.set_project(self.project)

    def undo(self) -> None:
        restored = self.history.undo(self.project)
        if restored is None:
            ui.notify("これ以上戻せません")
            return
        self.restore(restored)
        ui.notify("元に戻しました")

    def redo(self) -> None:
        restored = self.history.redo(self.project)
        if restored is None:
            ui.notify("やり直す操作がありません")
            return
        self.restore(restored)
        ui.notify("やり直しました")

    def current_name(self) -> str | None:
        return self.path.stem if self.path else None

    def request_open(self, name: str | None) -> None:
        """編集中なら確認してから開く。コンボボックスと一覧ダイアログの共通の入口。"""
        if name is None or name == self.current_name():
            return
        if not self.is_dirty():
            self.open_project(name)
            return
        self.file_select.set_value(self.current_name())  # 確認中は表示を現状に戻す
        open_unsaved_dialog(
            on_save=lambda: self.save_then(lambda: self.open_project(name)),
            on_discard=lambda: self.open_project(name),
        )

    def save_then(self, after: Callable[[], object]) -> None:
        """保存に成功したときだけ、続きの処理を行う(外部変更の確認を挟んだときも、続きは引き継ぐ)。"""
        if self.path is None:
            with (
                self.client
            ):  # 確認ダイアログの中で作ると、確認が閉じて削除されるときに一緒に消える
                open_name_dialog(
                    lambda name: self.save_as_new(name, after),
                    lambda name: validate_name(name, self.project_dir, new=True),
                )
        else:
            self.write(overwrite=True, after=after)

    def open_project(self, name: str) -> None:
        path = self.files[name]
        try:
            digest = file_digest(
                path
            )  # 読み込みの前に取る。間にファイルが変わっても、保存時に CHANGED になる側へ倒れる
            project = load_project(path)
        except (OSError, ValueError, KeyError) as exc:
            ui.notify(f"開けませんでした: {exc}", type="negative")
            self.file_select.set_value(self.current_name())
            return
        self.show_project(project, path, digest)
        self.request_git_refresh()
        self.offer_color_codes(path)

    def offer_color_codes(self, path: Path) -> None:
        """version 18 未満のファイルに色名のイベントがあれば、色のコードへの変換を促す(上書き保存すると 18 になり、出なくなる)。"""
        try:
            old = file_version(path) < 18
        except (OSError, ValueError):
            return
        if old and (named := color_name_events(self.project.events)):
            open_color_convert_dialog(
                len(named),
                lambda: self.apply_events(with_color_codes(self.project.events)),
            )

    def show_project(
        self, project: Project, path: Path | None, digest: str | None = None
    ) -> None:
        """別のプロジェクトに切り替える(開いたとき・新規作成のとき)。保存済みの状態から始める。"""
        self.drop_staged_notes()  # 保存しなかった取り込みのメモは、ここで捨てる
        pending, self.pending_origin = self.pending_origin, None
        hit, self.pending_hit = self.pending_hit, None
        self.origin = (
            pending[0]
            if pending is not None and path is not None and path.stem == pending[1]
            else None
        )
        self.path, self.project, self.digest = path, project, digest
        self.mark_clean()
        self.file_select.set_value(path.stem if path else None)
        self.title.refresh()
        self.gantt.reset_collapsed()  # 折りたたみは保存しない。別のプロジェクトは全展開から始める
        self.gantt.set_period(
            None
        )  # 表示期間も、別のプロジェクトでは古い期間が何も映さないことがあるので自動に戻す
        self.reset_history()
        self.gantt.show_baseline = (
            True  # 元の計画の棒のトグルも保存しない。別のプロジェクトはオンから始める
        )
        self.gantt.set_project(self.project)
        self.gantt.reset_filter()
        self.gantt.scroll_on_open()  # 別のプロジェクトは、先頭に戻してから今日の位置へ(編集後の再描画では動かさない)
        if hit is not None and path is not None and path.stem == hit.ref_project:
            self.show_hit(hit)
        for name in missing_references(project, self.reference_resolver, clock.now()):
            ui.notify(f"参照先のプロジェクトが見つかりません: {name}", type="warning")
        if stale := self.stale_references():
            open_stale_snapshot_dialog(
                stale, "続ける", self.refresh_stale_snapshots, lambda: None
            )

    def show_hit(self, hit: ReferenceHit) -> None:
        """詳細検索で見つけたタスクを選んで見せる。検索のあとに消えていれば、通知だけする。"""
        task_id = find_hit(self.project, hit)
        if task_id is None:
            ui.notify(f"「{hit.task_name}」が見つかりません", type="warning")
            return
        self.gantt.show_found_task(task_id)

    def open_project_folder(self) -> None:
        """プロジェクトの格納フォルダを、ファイラで開く。開けなければ通知する。"""
        try:
            self.open_folder(self.project_dir)
        except OSError as exc:
            ui.notify(f"フォルダを開けませんでした: {exc}", type="negative")

    def request_new(self) -> None:
        """新しいプロジェクトを作る。編集中なら、確認してから。"""
        if not self.is_dirty():
            self.new_project()
            return
        open_unsaved_dialog(
            on_save=lambda: self.save_then(self.new_project),
            on_discard=self.new_project,
            purpose="作成",
        )

    def request_inherit_new(self) -> None:
        """既存のプロジェクトから引き継いで、新しいプロジェクトを作る(要望 77)。編集中なら、確認してから元を選ばせる。"""
        if not self.is_dirty():
            self.pick_inherit_source()
            return
        open_unsaved_dialog(
            on_save=lambda: self.save_then(self.pick_inherit_source),
            on_discard=self.pick_inherit_source,
            purpose="作成",
        )

    def pick_inherit_source(self) -> None:
        """格納先のファイルの一覧から、引き継ぎ元を選ばせる。"""
        self.files = {p.stem: p for p in list_project_files(self.project_dir)}
        with self.client:  # 確認ダイアログの中で作ると、確認が閉じるときに一緒に消える
            open_file_dialog(
                sorted(self.files), self.ask_inherit_scope, "引き継ぎ元のプロジェクト"
            )

    def ask_inherit_scope(self, name: str) -> None:
        """引き継ぎ元を読み、引き継ぐ範囲を選ばせる。読めなければ通知だけして何も変えない。"""
        try:
            source = load_project(self.files[name])
        except (OSError, ValueError, KeyError) as exc:
            ui.notify(f"開けませんでした: {exc}", type="negative")
            return
        with self.client:
            open_inherit_dialog(
                name, lambda scope, reset: self.create_inherited(source, scope, reset)
            )

    def create_inherited(
        self, source: Project, scope: InheritScope, reset: bool
    ) -> None:
        """引き継いだ、保存前の新規プロジェクトにする(元のファイルは変えない)。"""
        self.show_project(inherit_project(source, NEW_PROJECT_NAME, scope, reset), None)
        self.snapshot = None  # どんな中身でも、保存前なので未保存の扱いにする(空の新規と同じ値にならない)
        ui.notify(f"「{source.name}」から引き継ぎました(保存するとファイルになります)")

    def request_import_plantuml(self) -> None:
        """PlantUML の取り込みを始める(ネイティブのみ)。編集中は、確認してからファイルを選ばせる。"""
        self.request_import(self.pick_plantuml)

    def request_import_csv(self) -> None:
        """CSV・TSV の取り込みを始める(ネイティブのみ)。編集中は、確認してからファイルを選ばせる。"""
        self.request_import(self.pick_csv)

    def request_import(self, pick: Callable[[], None]) -> None:
        if not self.exporter.available:
            ui.notify(IMPORT_NOT_NATIVE_MESSAGE, type="warning")
            return
        if not self.is_dirty():
            pick()
            return
        open_unsaved_dialog(
            on_save=lambda: self.save_then(pick),
            on_discard=pick,
            purpose="取り込み",
        )

    def pick_csv(self) -> None:
        """ファイル選択を始める(`pick_plantuml` と同じ理由で、タイマーは画面の直下に置く)。"""
        with self.client:
            ui.timer(0, self.import_csv, once=True)

    async def import_csv(self) -> None:
        """選んだ CSV・TSV を読み、列の対応のダイアログを開く。確定すると、保存前の新規プロジェクトを作る。"""
        path = await self.exporter.ask_open_path(CSV_OPEN_FILE_TYPES)
        if path is None:
            return
        try:
            data = path.read_bytes()
            sniff_table(data)  # 読めるかだけ先に確かめる
        except (OSError, CsvImportError) as exc:
            ui.notify(f"取り込めませんでした: {exc}", type="negative")
            return
        with self.client:
            open_csv_import_dialog(
                data,
                load_csv_profiles(self.base_dir),
                load_csv_profile_last(self.base_dir),
                lambda choice, text: self.apply_csv_import(choice, text, path.stem),
                self.save_csv_profile,
            )

    def save_csv_profile(self, profile: CsvProfile) -> str | None:
        """プロファイルを保存する(同名は上書き)。失敗の文言か None。"""
        profiles = [
            p for p in load_csv_profiles(self.base_dir) if p.name != profile.name
        ]
        if len(profiles) >= MAX_PROFILES:
            return f"プロファイルは {MAX_PROFILES} 件までです"
        try:
            save_csv_profiles([*profiles, profile], self.base_dir)
        except OSError as exc:
            return f"保存できませんでした: {exc}"
        return None

    def apply_csv_import(self, choice: ImportChoice, text: str, stem: str) -> None:
        """ダイアログで決めた対応で取り込み、保存前の新規プロジェクトにする。失敗したら、通知だけして何も変えない。"""
        try:
            result = parse_csv(
                text,
                stem,
                self.holidays,
                profile=choice.profile,
                delimiter=choice.delimiter,
                header_row=choice.header_row,
            )
        except CsvImportError as exc:
            ui.notify(f"取り込めませんでした: {exc}", type="negative")
            return
        try:
            save_csv_profile_last(choice.profile.name, self.base_dir)
        except OSError:
            pass  # 覚えられなくても、取り込みは続ける
        self.drop_staged_notes()  # 前の取り込みのメモと、名前を取り合わない
        result.project.name = self.free_notes_name(stem)
        failed = sum(  # 🗒️とペインが読めるように、先に書く
            not notes.save(result.project.name, task_id, html)
            for task_id, html in result.notes.items()
        )
        self.show_project(result.project, None)
        self.staged_notes = result.project.name if result.notes else None
        self.snapshot = history_log.dirty_key(
            Project(NEW_PROJECT_NAME)
        )  # 空の新規とは別物なので、未保存の扱いにする
        ui.notify(csv_import_summary(result))
        if failed:
            ui.notify(f"メモ {failed} 件を書けませんでした", type="warning")

    def free_notes_name(self, stem: str) -> str:
        """取り込み結果の仮の名前。ファイル名として使え、既存のプロジェクトにもメモのフォルダにも当たらない名前にする。"""
        stem = stem.strip()
        base = (
            stem
            if validate_name(stem, self.project_dir, new=True) is None
            else NEW_PROJECT_NAME
        )
        name, count = base, 2
        while notes.exists(name) or (self.project_dir / f"{name}.json").exists():
            name, count = f"{base} ({count})", count + 1
        return name

    def drop_staged_notes(self) -> None:
        """保存しなかった取り込みのメモのフォルダを消す。"""
        staged, self.staged_notes = self.staged_notes, None
        if staged is not None:
            notes.remove_project(staged)

    def request_import_settings(self) -> None:
        """設定の取り込みを始める(ネイティブのみ)。プロジェクトは置き換えず、今のプロジェクトへ足すので、編集中でも確認しない。"""
        if not self.exporter.available:
            ui.notify(IMPORT_NOT_NATIVE_MESSAGE, type="warning")
            return
        with self.client:  # `pick_csv` と同じ理由で、タイマーは画面の直下に置く
            ui.timer(0, self.import_settings, once=True)

    async def import_settings(self) -> None:
        """選んだ設定ファイルを読み、取り込みのダイアログを開く。失敗したら、通知だけして何も変えない。"""
        path = await self.exporter.ask_open_path(SETTINGS_FILE_TYPES)
        if path is None:
            return
        try:
            incoming = parse_settings(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:  # UnicodeDecodeError は ValueError
            ui.notify(f"取り込めませんでした: {exc}", type="negative")
            return
        plan = plan_import(self.project, incoming)
        if not plan.sections and not plan.project_changes:
            ui.notify("取り込める項目がありません")
            return
        with self.client:
            open_import_dialog(
                plan,
                lambda sections, overwrite: self.apply_settings_import(
                    incoming, sections, overwrite
                ),
            )

    def apply_settings_import(
        self, incoming: ImportFile, sections: set[str], overwrite: set[tuple[str, str]]
    ) -> None:
        """選んだ内容を取り込む。相対比率の上限・下限が変わり、見直しが要るタスクがあるときは、先に選ばせる。"""
        try:
            result = apply_import(self.project, incoming, sections, overwrite)
        except ValueError as exc:
            ui.notify(f"取り込めませんでした: {exc}", type="negative")
            return
        old, new = self.project.ratio_limits, result.project.ratio_limits
        reviews: list[tuple[Task, datetime]] = []
        if new != old:
            before = replace(
                result.project, ratio_limit_upper=old.upper, ratio_limit_lower=old.lower
            )
            reviews = limit_reviews(before, new, self.holidays, clock.now())
        if not reviews:
            self.commit_settings_import(result)
            return
        ends = {task.id: end for task, end in reviews}

        def choose(review: bool | None) -> None:
            if review is None:  # キャンセルは、プロジェクト設定の反映だけを取り消す
                self.apply_settings_import(incoming, sections - {"project"}, overwrite)
            else:
                self.commit_settings_import(result, ends if review else None)

        self.ask_limit_review(
            len(reviews), choose, "プロジェクト設定は取り込みませんでした"
        )

    def commit_settings_import(
        self, result: ImportResult, ends: dict[str, datetime] | None = None
    ) -> None:
        """取り込み後のプロジェクトを今のプロジェクトへ移し、1 回の編集として確定する。"""
        for task in result.project.all_tasks():
            if ends and task.id in ends:
                task.planned_end, task.planned_end_manual = ends[task.id], True
        mode_changed = result.project.reference_mode is not self.project.reference_mode
        copy_into(self.project, result.project)
        if mode_changed:
            self.refresh_all_snapshots()
        self.after_edit()
        ui.notify(settings_import_summary(result))

    async def export_settings(self) -> None:
        """設定値(プロジェクト設定・メンバー・パラメータなど)を書き出す。プロジェクトは変えない(保存も、変更扱いもしない)。"""
        if not self.exporter.available:
            ui.notify(HANDOFF_NOT_NATIVE_MESSAGE, type="warning")
            return
        path = await self.exporter.ask_path(
            SETTINGS_DEFAULT_FILENAME, SETTINGS_FILE_TYPES
        )
        if path is None:
            return
        try:
            written = write_settings(path, build_settings(self.project))
        except (OSError, ValueError) as exc:
            ui.notify(f"保存できませんでした: {exc}", type="negative")
            return
        ui.notify(f"書き出しました({written.name})")

    def csv_references(self) -> dict:
        now = clock.now()
        return {
            tid: ref.value
            for tid, ref in build_references(
                self.project, self.reference_resolver, now
            ).items()
            if ref.value is not None
        }

    async def export_tsv(self) -> None:
        """書き出しの形のダイアログを開く。プロジェクトは変えない(保存も、変更扱いもしない)。"""
        if not self.exporter.available:
            ui.notify(HANDOFF_NOT_NATIVE_MESSAGE, type="warning")
            return
        result = build_table(
            self.project, self.holidays, SMARTSHEET, self.csv_references()
        )
        if (
            result.task_count == 0
            and result.section_count == 0
            and result.references == 0
        ):
            ui.notify("書き出せるタスクがありません", type="warning")
            return
        with self.client:
            open_csv_export_dialog(
                load_csv_profiles(self.base_dir),
                load_csv_profile_last(self.base_dir),
                self.run_csv_export,
                self.save_csv_profile,
            )

    async def run_csv_export(self, profile: CsvProfile) -> None:
        """ダイアログで決めたプロファイルで書き出す。確定は背景タスクで動き、slot がないので、この画面に入って通知する。"""
        with self.client:
            await self.write_csv_export(profile)

    async def write_csv_export(self, profile: CsvProfile) -> None:
        if self.note_pane is not None:
            self.note_pane.flush()  # メモを入力中なら、先に保存してから書き出す
        name = self.project.name
        result = build_table(
            self.project,
            self.holidays,
            profile,
            self.csv_references(),
            note_for=lambda task_id: notes.load(name, task_id),
        )
        try:
            data = encode_table(result.text, profile.encoding)
        except ValueError as exc:
            ui.notify(f"書き出せませんでした: {exc}", type="negative")
            return
        filetypes = TSV_FILE_TYPES if profile.delimiter == "\t" else CSV_SAVE_FILE_TYPES
        path = await self.exporter.ask_path(
            table_filename(profile.delimiter), filetypes
        )
        if path is None:
            return
        try:
            write_table(path, data, profile.delimiter)
            save_csv_profile_last(profile.name if profile.name else None, self.base_dir)
        except OSError as exc:
            ui.notify(f"保存できませんでした: {exc}", type="negative")
            return
        messages = [
            f"{result.skipped} 件(まとめ・節目)は書き出していません"
            if result.skipped
            else "",
            f"担当者が複数の {result.multiple_owners} 件は筆頭だけを書きました"
            if result.multiple_owners
            else "",
            f"参照先が読めない {result.unresolved} 件は、日付と進捗率を空にしました"
            if result.unresolved
            else "",
        ]
        detail = "、".join(note for note in messages if note)
        head = f"書き出しました(タスク {result.task_count} 件、参照 {result.references} 件、セクション {result.section_count} 件)"
        ui.notify(head + (f"。{detail}" if detail else ""))

    def pick_plantuml(self) -> None:
        """ファイル選択を始める。確認ダイアログは閉じると消えるので、タイマーは画面の直下に置く。"""
        with self.client:
            ui.timer(0, self.import_plantuml, once=True)

    async def import_plantuml(self) -> None:
        """選んだ PlantUML から、保存前の新規プロジェクトを作る。失敗したら、通知だけして何も変えない。"""
        path = await self.exporter.ask_open_path(PLANTUML_OPEN_FILE_TYPES)
        if path is None:
            return
        try:
            result = parse_plantuml(read_plantuml(path), path.stem)
        except PlantUmlImportError as exc:
            ui.notify(f"取り込めませんでした: {exc}", type="negative")
            return
        self.show_project(result.project, None)
        self.snapshot = history_log.dirty_key(
            Project(NEW_PROJECT_NAME)
        )  # 空の新規とは別物なので、未保存の扱いにする
        ui.notify(import_summary(result))

    def request_change_project_dir(self) -> None:
        """格納先を変える(ネイティブのみ)。編集中は、確認してからフォルダを選ばせる。"""
        if not self.exporter.available:
            ui.notify(CHANGE_DIR_NOT_NATIVE_MESSAGE, type="warning")
            return
        if not self.is_dirty():
            self.pick_project_dir()
            return
        open_unsaved_dialog(
            on_save=lambda: self.save_then(self.pick_project_dir),
            on_discard=self.pick_project_dir,
            purpose="変更",
        )

    def pick_project_dir(self) -> None:
        """フォルダ選択を始める。確認ダイアログは閉じると消えるので、タイマーは画面の直下に置く。"""
        with self.client:
            ui.timer(0, self.choose_project_dir, once=True)

    async def choose_project_dir(self) -> None:
        path = await self.exporter.ask_directory()
        if path is not None:
            self.change_project_dir(path)

    def change_project_dir(self, path: Path) -> None:
        """検査に通れば、格納先を保存して、ファイル一覧を読み直し、保存前の新規プロジェクトにする。"""
        if path.resolve() == self.project_dir.resolve():
            # 起動時に既定の場所へ戻っていた場合、保存してある(使えない)格納先を、今の場所で直す
            saved = load_project_dir(self.base_dir)
            if saved is not None and saved.resolve() != path.resolve():
                try:
                    save_project_dir(path, self.base_dir)
                except OSError as exc:
                    ui.notify(f"保存できませんでした: {exc}", type="negative")
            return
        if error := check_project_dir(path):
            ui.notify(f"このフォルダは使えません: {error}", type="negative")
            return
        try:
            save_project_dir(path, self.base_dir)
        except OSError as exc:
            ui.notify(f"保存できませんでした: {exc}", type="negative")
            return
        self.project_dir = path
        self.files = {p.stem: p for p in list_project_files(path)}
        self.file_select.set_options(sorted(self.files), value=None)
        self.new_project()
        self.request_git_refresh()

    def new_project(self) -> None:
        """起動時と同じ、保存前の新規プロジェクトにする(ファイルは、保存するまで作らない)。"""
        self.show_project(Project(NEW_PROJECT_NAME), None)

    def save_as(self) -> None:
        """名前をつけて保存する。成功したら、新しいファイルが現在のプロジェクトになる(元のファイルは残る)。"""
        self.save_as_then(None)

    def save_as_then(self, after: Callable[[], object] | None) -> None:
        with (
            self.client
        ):  # 確認ダイアログの中で作ると、確認が閉じて削除されるときに一緒に消える
            open_name_dialog(
                lambda name: self.save_as_new(name, after),
                lambda name: validate_name(name, self.project_dir, new=True),
                title="名前をつけて保存",
                initial=self.project.name,
            )

    def show_file_list(self) -> None:
        """ファイルを走査し直して、一覧ダイアログを出す。"""
        self.files = {p.stem: p for p in list_project_files(self.project_dir)}
        names = sorted(self.files)
        self.file_select.set_options(names, value=self.current_name())
        open_file_dialog(names, self.request_open)

    def open_settings(self) -> None:
        open_settings_dialog(
            self.project.daily_hours,
            self.project.work_start,
            self.apply_settings,
            self.project.actual_mode,
            self.multi_interval_count(),
            templates=self.project.url_templates,
            template_usage=lambda name: count_usage(self.project, name),
            on_templates=self.apply_templates,
            categories=self.project.categories,
            category_usage=lambda category_id: count_category_usage(
                self.project, category_id
            ),
            on_categories=self.apply_categories,
            events=self.project.events,
            on_events=self.apply_events,
            used_ids=self.project.used_ids(),
            base_date=self.project.base_date,
            on_base_date=self.apply_base_date,
            reference_mode=self.project.reference_mode,
            on_reference_mode=self.apply_reference_mode,
            plantuml_notice=self.project.plantuml_overload_notice,
            on_plantuml_notice=self.apply_plantuml_notice,
            actual_time_optional=self.project.actual_time_optional,
            on_actual_time_optional=self.apply_actual_time_optional,
            ratio_limits=self.project.ratio_limits,
            on_ratio_limits=self.apply_ratio_limits,
            start_delay=self.project.start_delay,
            on_start_delay=self.apply_start_delay,
        )

    def multi_interval_count(self) -> int:
        """2区間以上の実績を持つタスクの数。簡易へ戻せるかの判定に使う。"""
        return sum(1 for task in self.project.all_tasks() if len(task.actuals) > 1)

    def change_zoom(self, direction: int) -> None:
        """画面の倍率を 1 刻み変える(+1 拡大・-1 縮小・0 で既定の倍率)。全体の設定として保存する。
        保存できなくても、画面には反映する(通知だけ出す)。画像の書き出し中は変えない。
        全体の設定を開いている間は、保存せずにスライダーへ映す(保存は`適用`、キャンセルで戻す)。"""
        zoom = step_zoom(self.zoom, direction, self.default_zoom)
        if zoom == self.zoom or self.saving:
            return
        self.show_zoom(zoom)
        slider = self.settings_zoom_slider
        if slider is not None and not slider.is_deleted:
            slider.set_value(zoom)
            return
        try:
            save_zoom(zoom, self.base_dir)
        except OSError:
            ui.notify("倍率を保存できませんでした", type="warning")

    def show_zoom(self, zoom: int) -> None:
        """倍率を画面に反映する(保存はしない)。"""
        self.zoom = zoom
        self.run_js(zoom_js(zoom))
        self.apply_select_popup()

    def apply_select_popup(self) -> None:
        """拡大している(100% を超える)あいだ、プルダウンの候補を専用のダイアログで出す。

        Quasar のメニューは、位置を `window.innerHeight` で決める。CSS の `zoom` をかけた画面では、見える範囲が
        その倍率ぶん狭いので、メニューが画面の下にはみ出し、下の候補が見えなくなる(拡大のときだけ)。
        ダイアログ形式なら位置の計算を使わない。これから作るプルダウンは `default_props` で、いま画面にあるものは
        個別に切り替える(`default_props` はクラスに付くので、100% 以下に戻すときは外す)。"""
        zoomed = self.zoom > NO_ZOOM_PERCENT  # 縮小(既定 70%)では候補は画面に収まる
        if zoomed:
            ui.select.default_props("behavior=dialog")
        else:
            ui.select.default_props(remove="behavior")
        for element in list(self.client.elements.values()):
            if isinstance(element, ui.select):
                if zoomed:
                    element.props("behavior=dialog")
                else:
                    element.props(remove="behavior")

    def set_task_sections(self, keys: list[str]) -> None:
        """タスクのダイアログの節の開閉を覚える。保存できなくても、画面には反映する(通知だけ出す)。"""
        self.task_sections = keys
        try:
            save_task_sections(keys, self.base_dir)
        except OSError:
            ui.notify("節の開閉を保存できませんでした", type="warning")

    SHORTCUT_METHODS = {
        "save": "save_project_clicked",
        "save_as": "save_as",
        "open": "show_file_list",
        "new": "request_new",
        "settings": "open_settings",
        "members_parameters": "open_members_parameters",
        "handoff": "open_handoff",
        "preview": "enter_preview",
        "dashboard": "open_dashboard",
        "overview": "open_overview_project",
        "git_commit": "open_git_commit",
        "git_push": "start_git_push",
        "git_pull": "start_git_pull",
        "undo": "undo",
        "redo": "redo",
        "bulk_delete": "delete_selected",
        "go_today": "go_today",
        "go_base": "go_base",
        "go_first_task": "go_first_task",
        "go_date": "go_date",
        "go_prev_week": "go_prev_week",
        "go_next_week": "go_next_week",
        "assignment_view": "toggle_assignment_view",
    }

    def on_plain_key(self, event: KeyEventArguments) -> None:
        if not (event.modifiers.ctrl or event.modifiers.meta):
            self.on_key(event)

    def on_modified_key(self, event: KeyEventArguments) -> None:
        """Ctrl/Cmd 付きは入力欄でも受ける側。ただし、入力欄に任せるキー(Ctrl/Cmd+Z)は、`on_undo_key` が受ける。"""
        ctrl = event.modifiers.ctrl or event.modifiers.meta
        if ctrl and not defers_to_inputs(event.key.name, ctrl):
            self.on_key(event)

    def on_undo_key(self, event: KeyEventArguments) -> None:
        """入力欄に任せるキー(Ctrl/Cmd+Z)を受ける側。入力欄では NiceGUI が送らない。ボタンにフォーカスがあるときは受ける
        (文字キー用は button を無視するので、ダイアログを閉じてフォーカスがボタンに戻ったあとも、Undo が届くように)。"""
        ctrl = event.modifiers.ctrl or event.modifiers.meta
        if ctrl and defers_to_inputs(event.key.name, ctrl):
            self.on_key(event)

    def screen(self) -> Screen:
        if self.preview is not None:
            return Screen.PREVIEW
        return Screen.DASHBOARD if self.dashboard_kind is not None else Screen.MAIN

    def dialog_open(self) -> bool:
        return any(
            isinstance(e, ui.dialog) and e.value for e in self.client.elements.values()
        )

    def on_key(self, event: KeyEventArguments) -> None:
        """キー操作を、メニューと同じ操作へ振り分ける。ESC は、プレビューまたはダッシュボードから戻る
        (ダイアログの ESC は Quasar が閉じる。タスクの編集は、確認を挟む)。"""
        if not event.action.keydown:
            return
        action = resolve(
            event.key.name,
            ctrl=event.modifiers.ctrl or event.modifiers.meta,
            shift=event.modifiers.shift,
            modal=self.dialog_open(),
            screen=self.screen(),
        )
        if action == "assignment_view" and (
            not event.modifiers.alt or event.action.repeat
        ):
            return  # Ctrl/Alt の片方だけ・押しっぱなしの連続入力では切り替えない
        if action == "escape":
            self.escape_pressed()
        elif action == "search":
            self.gantt.focus_search()
        elif action == "help":
            self.help_dialog.open()
        elif action in ZOOM_DIRECTIONS:
            self.change_zoom(ZOOM_DIRECTIONS[action])
        elif action is not None:
            getattr(self, self.SHORTCUT_METHODS[action])()

    def toggle_assignment_view(self) -> None:
        self.gantt.toggle_assignment()

    def go_today(self) -> None:
        self.gantt.scroll_to_today()

    def go_base(self) -> None:
        self.gantt.go_to_base()

    def go_first_task(self) -> None:
        self.gantt.go_to_first_task()

    def go_date(self) -> None:
        self.gantt.open_goto_dialog()

    def go_prev_week(self) -> None:
        self.gantt.shift_weeks(-1)

    def go_next_week(self) -> None:
        self.gantt.shift_weeks(1)

    def delete_selected(self) -> None:
        """Delete キー。選択中のタスクの一括削除を、確認つきで呼ぶ(選択がなければ何もしない)。"""
        ids = self.gantt.selected_ids()
        if ids:
            self.confirm_bulk_delete(ids)

    def escape_pressed(self) -> None:
        """ESC。プレビュー・ダッシュボードから戻る(カードの最大化中は、最大化を戻す)。何もなければ(ダイアログが開いていないとき)一括操作の選択を解除する。"""
        if self.preview is not None:
            self.exit_preview()
        elif self.dashboard_kind is not None:
            if not self.dashboard_view.restore():  # 最大化中は、最大化を戻すだけ
                self.close_dashboard()
        elif not self.dialog_open() and self.gantt.has_selection():
            self.gantt.clear_selection()

    def set_header_visible(self, visible: bool) -> None:
        """ヘッダーと、メイン側のタイトルを、一緒に出す・隠す(プレビューとダッシュボードの出入り)。"""
        self.header_box.set_visibility(visible)
        self.title_box.set_visibility(visible)

    def open_dashboard(self) -> None:
        """メイン画面を、ダッシュボードに切り替える(期間の初期値は今週)。プレビュー中は開かない。"""
        if self.preview is not None or self.dashboard_kind is not None:
            return
        self.dashboard_kind = PeriodKind.WEEK
        self.dashboard_late_basis = LateBasis.DELAY  # 開き直すと遅延のみ
        self.dashboard_catch_up = CatchUp()
        self.dashboard_custom = None
        self.dashboard_custom_error = ""
        self.set_header_visible(False)
        self.gantt.set_visible(False)
        self.apply_dashboard_view(self.saved_dashboard_view(self.dashboard_view_name))
        self.refresh_dashboard()

    def refresh_dashboard(self, sync_field: bool = True) -> None:
        """集計して描き直す。sync_field が偽のときは、`指定` の欄の文字を書き換えない(欄で入力している最中)。"""
        if self.dashboard_kind is None:
            return
        now = self.now()
        period = period_for(
            self.dashboard_kind,
            now.date(),
            self.project,
            self.holidays,
            self.dashboard_custom,
        )
        projects = [self.project]
        failures = []
        if self.dashboard_cross:
            others, failures = load_others(self.project_dir, self.path)
            if self.project.name in {
                p.name for p in others
            }:  # 保存前の新規などが、ファイルと同名のとき
                projects = [
                    replace(self.project, name=f"{self.project.name}(開いている)")
                ]
            projects += others
        names = list(dict.fromkeys(m.name for p in projects for m in p.members))
        self.dashboard_names = names
        if self.dashboard_member not in names:
            self.dashboard_member = (
                None  # 削除・改名・横断オフで見えなくなったメンバーは、全員に戻す
            )
        if self.dashboard_member is not None or self.dashboard_team not in (
            None,
            *teams_with_members(self.project),
        ):
            self.dashboard_team = None  # 消えたチームは全員に戻す。メンバーを選んでいるときはチームを使わない
        data = summarize(
            self.project,
            period,
            now,
            self.holidays,
            self.dashboard_kind,
            self.dashboard_member,
            self.dashboard_team,
            load_children(self.project, self.reference_resolver, self.base_holidays),
            self.dashboard_late_basis,
            self.dashboard_catch_up,
        )
        scope = (
            self.dashboard_member
            if self.dashboard_member is not None
            else team_scope(self.project, self.dashboard_team)
        )
        if not self.dashboard_cross:
            data.heat = CrossSummary(
                summarize_cross_loads(
                    [self.project], period, self.base_holidays, scope
                ),
                [self.project.name],
                set(),
                [],
            )
        if self.dashboard_cross:
            chosen = [p for p in projects if p.name not in self.dashboard_excluded]
            loads = summarize_cross_loads(chosen, period, self.base_holidays, scope)
            data.backlog = summarize_cross_backlog(
                chosen,
                projects[0],
                period,
                self.dashboard_kind,
                now,
                self.base_holidays,
                scope,
                self.dashboard_late_basis,
                self.dashboard_catch_up,
            )
            titles = [p.name for p in projects]
            data.cross = CrossSummary(
                loads, titles, self.dashboard_excluded & set(titles), failures
            )
            data.members = names
        icons = {
            m.name: m.icon for p in reversed(projects) for m in p.members if m.icon
        }
        # 入力が不正なあいだは、欄の文字を書き換えない(入力中の値を残す)
        custom_text = (
            format_period(period.start, period.end)
            if sync_field and not self.dashboard_custom_error
            else None
        )
        self.dashboard_view.show(
            data,
            self.dashboard_kind,
            icons,
            custom_text,
            self.dashboard_custom_error,
            self.dashboard_view_state(),
        )

    def change_dashboard_cross(self, on: bool) -> None:
        if self.dashboard_kind is None:
            return
        self.dashboard_cross = on
        self.refresh_dashboard()

    def open_assign_at(self, path: SectionPath, task_index: int) -> None:
        """ガントチャートの右クリック`アサイン...`(要望 168)。"""
        tasks = self.tasks_in(path)
        if task_index < len(tasks):
            self.open_assign_screen([tasks[task_index].id])

    def open_assign_member(self, name: str) -> None:
        """メンバーのカード・担当の一覧の`この人のタスクをアサイン...`(要望 169 段階 4)。その人が担当で、アサインできるタスクをすべて渡す。"""
        ids = self.member_assign_ids(name)
        if not ids:
            ui.notify(
                f"{name} が担当で、アサインできるタスクはありません", type="warning"
            )
            return
        self.open_assign_screen(ids)

    def member_assign_ids(self, name: str) -> list[str]:
        return [
            task.id
            for task in self.project.all_tasks()
            if is_assignable(task) and name in task.assignee_names
        ]

    def is_assignable_task(self, task_id: str) -> bool:
        task = self.project.task_map().get(task_id)
        return task is not None and is_assignable(task)

    def open_assign_screen(self, task_ids: list[str]) -> None:
        """アサイン専用画面を開く(要望 168・169)。アサインできないタスクは除き、重複は 1 件にする。確定するまでメインは変えない。"""
        task_map = self.project.task_map()
        tasks = [
            task
            for tid in dict.fromkeys(task_ids)
            if (task := task_map.get(tid)) is not None and is_assignable(task)
        ]
        if not tasks:
            ui.notify("このタスクはアサインできません", type="warning")
            return

        def confirm(trials: list[AssignTrial]) -> None:
            dirty = [trial for trial in trials if is_dirty(trial)]
            if not dirty:
                return  # 変更がなければ書き戻さない(開いている間の編集を古いコピーで戻さない)
            # 画面を開いている間に、削除・Undo などで差し替わることがあるので、書き戻せないものは通知する
            applied = [trial for trial in dirty if apply_trial(self.project, trial)]
            failed = len(dirty) - len(applied)
            if failed:
                ui.notify(
                    "タスクが変わったため、反映しませんでした"
                    if len(dirty) == 1
                    else f"{failed} 件のタスクが変わったため、反映しませんでした",
                    type="warning",
                )
            if applied:
                self.after_edit()  # 1 回の確定は、履歴の 1 ステップ
            self.refresh_dashboard(sync_field=False)

        self.assign_screen = AssignScreen(
            self.project,
            tasks,
            self.holidays,
            confirm,
            now=self.now,
            name_width=self.gantt.name_width,
            fiscal_start_month=self.fiscal_start_month,
        )
        self.assign_screen.open(self.assign_host)

    def assign_from_dashboard(self, task_id: str) -> None:
        """ダッシュボードの`担当なし`のタスクに、選んだメンバーを割り当て率 100% で入れる(要望 39)。Undo の履歴に積む。"""
        task = self.project.task_map().get(task_id)
        if task is None or task.assignees:
            return

        def apply(name: str) -> None:
            # ダイアログを開いている間に、Undo・再読み込みなどで差し替わることがあるので引き直す
            current = self.project.task_map().get(task_id)
            if (
                current is None
                or current.assignees
                or name not in {m.name for m in self.project.members}
            ):
                ui.notify("タスクが変わったため、割り当てませんでした", type="warning")
                self.refresh_dashboard(sync_field=False)
                return
            current.assignees = [Assignee(name)]
            self.after_edit()
            self.warn_overallocation(current)
            self.refresh_dashboard(sync_field=False)

        open_assign_dialog(task.name, self.project.members, apply)

    def add_crew_from_dashboard(self, task_id: str) -> None:
        """ダッシュボードの警告のタスクに、選んだメンバーを足す(要望 134)。"""
        task = self.project.task_map().get(task_id)
        if task is None:
            return
        open_assign_dialog(
            task.name,
            [m for m in self.project.members if m.name not in task.assignee_names],
            lambda name: self.add_crew_to_warning(task_id, name),
        )

    def add_crew_to_warning(self, task_id: str, name: str) -> bool:
        """警告のタスクに、翌日から`name`を割り当て率 100% で足す(要望 132 の確定と同じ。増員日を含む週だけ日ごとになる)。
        1 回の編集として元に戻せる。足せないときは通知して False。"""
        now = clock.now()
        start = now.date() + timedelta(days=1)
        schedule = Schedule(self.project, self.holidays)
        task = self.project.task_map().get(task_id)
        done = None
        if (
            task is not None
            and name in {m.name for m in self.project.members}
            and name not in task.assignee_names
            and warning_pace(task, self.project, self.holidays, now, schedule)
            is not None
        ):
            done = confirmed(
                task,
                self.project,
                self.holidays,
                schedule,
                TrialCrew(task_id, (name,), start),
            )
        if done is None or not replace_task(self.project, done):
            ui.notify("タスクが変わったため、足しませんでした", type="warning")
            self.refresh_dashboard(sync_field=False)
            return False
        self.after_edit()
        self.warn_overallocation(done)
        self.refresh_dashboard(sync_field=False)
        self.notify_effect((name,), start)
        return True

    def open_rebalance(self, owner: str) -> None:
        """ダッシュボードの`調整…`。その人の担当を調整するダイアログを開く(要望 145)。"""
        if self.dashboard_kind is None:
            return
        now = self.now()
        period = period_for(
            self.dashboard_kind,
            now.date(),
            self.project,
            self.holidays,
            self.dashboard_custom,
        )
        open_rebalance_dialog(
            owner,
            self.project,
            period,
            self.dashboard_kind,
            now,
            self.holidays,
            lambda edits: self.apply_rebalance(owner, edits),
        )

    def apply_rebalance(self, owner: str, edits: Sequence[Edit]) -> bool:
        """選んだ調整を、元に戻す 1 ステップで適用する(要望 145)。ダイアログを開いている間にタスクが変わったときは、何も変えず通知して False。"""
        try:
            edited = apply_edits(self.project, owner, edits, self.holidays, self.now())
        except ValueError:
            ui.notify("タスクが変わったため、調整しませんでした", type="warning")
            self.refresh_dashboard(sync_field=False)
            return False
        changed = [edited.task_map()[edit.task_id] for edit in edits]
        for task in changed:
            replace_task(self.project, task)
        self.after_edit()
        self.warn_overallocation(*changed)
        self.refresh_dashboard(sync_field=False)
        ui.notify(f"{len(changed)} 件のタスクの担当を調整しました")
        return True

    def notify_effect(self, names: tuple[str, ...], day: date) -> None:
        """増員する人が休みで、day から効かないときは、効き始めの日を知らせる。"""
        for name in names:
            first = effect_day(self.project, self.holidays, name, day)
            if first is not None and first != day:
                ui.notify(
                    f"{name} は {first.month}/{first.day} から効きます(休みのため)"
                )

    def change_dashboard_late_basis(self, basis: LateBasis) -> None:
        """残りの工数の遅れの判定の基準を切り替える。表示だけで、保存しない(ビューにも入れない)。"""
        if self.dashboard_kind is None or basis is self.dashboard_late_basis:
            return
        self.dashboard_late_basis = basis
        self.refresh_dashboard()

    def change_dashboard_catch_up(self, rule: CatchUp) -> None:
        """遅れを取り戻す期限を切り替える。表示だけで、保存しない(ビューにも入れない)。"""
        if self.dashboard_kind is None or rule == self.dashboard_catch_up:
            return
        self.dashboard_catch_up = rule
        self.refresh_dashboard()

    def change_dashboard_project(self, name: str, included: bool) -> None:
        if self.dashboard_kind is None:
            return
        (self.dashboard_excluded.discard if included else self.dashboard_excluded.add)(
            name
        )
        self.refresh_dashboard()

    def starting_custom_period(self) -> Period:
        """`指定` を始めるときの期間 = 直前に見ていた期間。全期間が長いときは、終わりの側の上限の長さに切る。"""
        previous = period_for(
            self.dashboard_kind or PeriodKind.WEEK,
            self.now().date(),
            self.project,
            self.holidays,
            self.dashboard_custom,
        )
        if custom_period_error(previous):
            previous = Period(
                previous.end - timedelta(days=MAX_CUSTOM_DAYS - 1), previous.end
            )
        return previous

    def change_dashboard_period(self, kind: PeriodKind) -> None:
        if self.dashboard_kind is None:
            return
        if kind is PeriodKind.CUSTOM:
            self.dashboard_custom = self.starting_custom_period()
        self.dashboard_custom_error = ""
        self.dashboard_kind = kind
        self.refresh_dashboard()

    def change_dashboard_custom(self, text: str) -> None:
        """`指定` の期間の欄が変わった。不正・長すぎる値はエラーを出して、前の期間のままにする。"""
        if self.dashboard_kind is not PeriodKind.CUSTOM:
            return
        try:
            start, end = validate_period(*split_period(text))
        except ValueError as exc:
            error, period = str(exc), None
        else:
            period = Period(start, end)
            error = custom_period_error(period) or ""
            period = None if error else period
        self.dashboard_custom_error = error
        if period is not None and period != self.dashboard_custom:
            self.dashboard_custom = period
            self.refresh_dashboard(
                sync_field=False
            )  # 期間が変わったときだけ、集計し直す
        else:
            self.dashboard_view.set_custom_error(
                error
            )  # 入力の途中(不正・同じ期間)では、エラー表示だけを更新する

    def change_dashboard_member(self, name: str | None) -> None:
        if self.dashboard_kind is None:
            return
        self.dashboard_member = name
        self.dashboard_team = None  # メンバーとチームは、どちらか一方
        self.refresh_dashboard()

    def change_dashboard_team(self, name: str | None) -> None:
        if self.dashboard_kind is None:
            return
        self.dashboard_team = name
        self.dashboard_member = None
        self.refresh_dashboard()

    def saved_dashboard_view(self, name: str) -> ViewSpec:
        """保存済みのビュー。名前がなければ `標準`。"""
        return next(
            (v for v in self.dashboard_views if v.name == name), standard_view()
        )

    def working_spec(self, name: str) -> ViewSpec:
        """今の画面の条件とカードの並びを、ビューの形にしたもの。"""
        custom = None
        if (
            self.dashboard_kind is PeriodKind.CUSTOM
            and self.dashboard_custom is not None
            and not self.dashboard_custom_error
        ):
            custom = (self.dashboard_custom.start, self.dashboard_custom.end)
        return ViewSpec(
            name,
            self.dashboard_kind or PeriodKind.WEEK,
            self.dashboard_member,
            self.dashboard_cross,
            self.dashboard_cards,
            custom,
            self.dashboard_team,
        )

    def dashboard_dirty(self) -> bool:
        """保存したビューと違うか。保存したメンバーがいないときは、全員に戻した状態を同じとみなす。"""
        saved = self.saved_dashboard_view(self.dashboard_view_name)
        saved = replace(
            saved,
            member=resolve_member(saved.member, self.dashboard_names),
            team=resolve_team(saved.team, teams_with_members(self.project)),
        )
        if saved.member is not None:
            saved = replace(saved, team=None)  # 両方あればメンバー優先
        return self.working_spec(saved.name) != saved

    def custom_save_block(self) -> str | None:
        if self.dashboard_kind is PeriodKind.CUSTOM and (
            self.dashboard_custom_error or self.dashboard_custom is None
        ):
            return "期間の欄を直してください"
        return None

    def dashboard_save_block(self) -> str | None:
        """`保存` できない理由。`標準` は上書きできない。"""
        if self.dashboard_view_name == STANDARD_NAME:
            return "「標準」は上書きできません。名前をつけて保存してください"
        return self.custom_save_block()

    def dashboard_view_state(self) -> ViewState:
        return ViewState(
            (STANDARD_NAME, *(v.name for v in self.dashboard_views)),
            self.dashboard_view_name,
            self.dashboard_dirty(),
            self.dashboard_save_block(),
            self.dashboard_cards,
            hidden_cards(self.dashboard_cards),
        )

    def apply_dashboard_view(self, spec: ViewSpec) -> None:
        """ビューの条件とカードの並びを、画面の状態に取り込む(集計し直さない)。除外したプロジェクトは空に戻る。"""
        self.dashboard_view_name = spec.name
        self.dashboard_kind = spec.period
        if spec.period is PeriodKind.CUSTOM:
            self.dashboard_custom = (
                Period(*spec.custom)
                if spec.custom is not None
                else self.starting_custom_period()
            )
        self.dashboard_custom_error = ""
        self.dashboard_member = spec.member
        self.dashboard_team = None if spec.member is not None else spec.team
        self.dashboard_cross = spec.cross
        self.dashboard_excluded = set()
        self.dashboard_cards = spec.cards

    def persist_dashboard(self, *, views: bool = False, last: bool = False) -> None:
        """設定に書く。書けなくても、画面上のビューは使い続ける(通知だけ出す)。"""
        try:
            if views:
                save_dashboard_views(self.dashboard_views, self.base_dir)
            if last:
                save_dashboard_view_last(self.dashboard_view_name, self.base_dir)
        except (
            OSError,
            ValueError,
        ):  # ValueError = 壊れた config.json(読めないファイルは上書きしない)
            ui.notify(
                "ダッシュボードのビューを保存できませんでした(この画面では使い続けられます)"
            )

    def select_dashboard_view(self, name: str) -> None:
        if self.dashboard_kind is None or (
            name != STANDARD_NAME and all(v.name != name for v in self.dashboard_views)
        ):
            return
        self.apply_dashboard_view(self.saved_dashboard_view(name))
        self.persist_dashboard(last=True)
        self.refresh_dashboard()

    def save_dashboard_view(self) -> None:
        if self.dashboard_kind is None:
            return
        if reason := self.dashboard_save_block():
            ui.notify(reason)
            return
        name = self.dashboard_view_name
        self.dashboard_views = [
            self.working_spec(name) if v.name == name else v
            for v in self.dashboard_views
        ]
        self.persist_dashboard(views=True)
        self.refresh_dashboard()
        ui.notify(f"ビュー「{name}」を保存しました")

    def save_dashboard_view_as(self) -> None:
        if self.dashboard_kind is None:
            return
        if reason := self.custom_save_block():
            ui.notify(reason)
            return

        def validate(clean: str) -> str | None:
            if len(self.dashboard_views) >= MAX_VIEWS:
                return f"ビューは{MAX_VIEWS}件までです"
            return validate_view_name(clean, (v.name for v in self.dashboard_views))

        def apply(name: str) -> None:
            self.dashboard_views = [*self.dashboard_views, self.working_spec(name)]
            self.dashboard_view_name = name
            self.persist_dashboard(views=True, last=True)
            self.refresh_dashboard()

        open_name_dialog(apply, validate, title="ビューの保存", label="ビュー名")

    def revert_dashboard_view(self) -> None:
        if self.dashboard_kind is None:
            return
        self.apply_dashboard_view(self.saved_dashboard_view(self.dashboard_view_name))
        self.refresh_dashboard()

    def rename_dashboard_view(self) -> None:
        old = self.dashboard_view_name
        if self.dashboard_kind is None or old == STANDARD_NAME:
            return

        def apply(name: str) -> None:
            self.dashboard_views = [
                replace(v, name=name) if v.name == old else v
                for v in self.dashboard_views
            ]
            self.dashboard_view_name = name
            self.persist_dashboard(views=True, last=True)
            self.refresh_dashboard()

        others = [v.name for v in self.dashboard_views if v.name != old]
        open_name_dialog(
            apply,
            lambda clean: validate_view_name(clean, others),
            title="ビュー名の変更",
            initial=old,
            label="ビュー名",
        )

    def delete_dashboard_view(self) -> None:
        name = self.dashboard_view_name
        if self.dashboard_kind is None or name == STANDARD_NAME:
            return

        def apply() -> None:
            self.dashboard_views = [v for v in self.dashboard_views if v.name != name]
            self.apply_dashboard_view(standard_view())
            self.persist_dashboard(views=True, last=True)
            self.refresh_dashboard()

        open_confirm_dialog(f"ビュー「{name}」を削除しますか?", apply)

    def move_dashboard_card(self, card_id: CardId, before_id: CardId | None) -> None:
        if self.dashboard_kind is None:
            return
        self.dashboard_cards = move_card(self.dashboard_cards, card_id, before_id)
        self.refresh_dashboard()

    def hide_dashboard_card(self, card_id: CardId) -> None:
        if self.dashboard_kind is None:
            return
        self.dashboard_cards = hide_card(self.dashboard_cards, card_id)
        self.refresh_dashboard()

    def show_dashboard_card(self, card_id: CardId) -> None:
        if self.dashboard_kind is None:
            return
        self.dashboard_cards = show_card(self.dashboard_cards, card_id)
        self.refresh_dashboard()

    def close_dashboard(self) -> None:
        """ダッシュボードから戻る。ガントチャートは作り直さない(絞り込み・スケール・位置はそのまま)。"""
        if self.dashboard_kind is None:
            return
        self.dashboard_kind = None
        self.dashboard_view.hide()
        self.set_header_visible(True)
        self.gantt.set_visible(True)

    def reference_values(self) -> dict[str, ReferenceValue]:
        """参照行(タスクの id)ごとの参照値。読めない参照先は含めない。"""
        refs = build_references(self.project, self.reference_resolver, clock.now())
        return {tid: ref.value for tid, ref in refs.items() if ref.value is not None}

    def enter_preview(self) -> None:
        """メイン画面を、プレビューモードに切り替える。初期値は、メインの期間(指定があれば)か今の表示範囲と、今のスケール。"""
        if self.preview is not None or self.dashboard_kind is not None:
            return
        if self.gantt.period is not None:
            period = (
                self.gantt.period
            )  # メインで期間を指定しているときは、それから始める
            start = period[0]
        else:
            start, end = visible_range(
                self.project, self.holidays, self.reference_values()
            )
            period = (
                start,
                max(end - timedelta(days=1), start),
            )  # タスクがないと、範囲が空になる。基準日の 1 日にする
        scale = fit_scale(
            self.project,
            self.holidays,
            period,
            self.gantt.scale,
            self.gantt.name_width,
            self.reference_values(),
        )
        self.preview_notice = (
            coarser_notice(scale, self.gantt.scale)
            if scale is not self.gantt.scale
            else None
        )
        self.preview = PreviewSettings(
            start, period[1], scale, show_baseline=self.gantt.show_baseline
        )
        self.set_header_visible(False)
        self.preview_bar.show(self.preview, self.project.baseline is not None)
        self.apply_preview(self.preview)

    def exit_preview(self) -> None:
        """プレビューから戻る。通常のヘッダー・ツールバー・描画に戻す(絞り込みは変えない)。"""
        if self.preview is None or self.saving:
            return  # 保存中は、撮っている画面を変えない
        self.preview = None
        self.preview_notice = None
        self.preview_bar.hide()
        self.set_header_visible(True)
        self.gantt.set_options(ViewOptions())

    def on_preview_change(self) -> None:
        """バーの入力が変わったとき。期間が正しければ描き直し、誤りなら理由を出して保存を止める。"""
        if self.preview is None or self.saving:
            return  # 保存中は、撮っている画面を変えない
        self.preview_notice = None  # 利用者が設定を変えたので、お知らせは消す
        start_text, end_text, scale, chips, alerts, events, today, shown_baseline = (
            self.preview_bar.read()
        )
        try:
            start, end = validate_period(start_text, end_text)
        except ValueError as exc:
            self.preview_bar.set_error(str(exc))
            self.preview_bar.set_warning(None)
            self.preview_bar.set_save_enabled(False)
            return
        too_long = check_column_count(
            scale,
            len(
                build_columns(
                    self.project,
                    scale,
                    self.holidays,
                    (start, end),
                    self.reference_values(),
                    fiscal_start_month=self.fiscal_start_month,
                )
            ),
        )
        if too_long is not None:
            self.preview_bar.set_error(too_long)
            self.preview_bar.set_warning(None)
            self.preview_bar.set_save_enabled(False)
            return
        self.preview = PreviewSettings(
            start,
            end,
            scale,
            chips,
            alerts,
            events,
            self.preview.excluded,
            show_today=today,
            show_baseline=shown_baseline,
        )
        self.apply_preview(self.preview)

    def selectable_ids(self) -> list[str]:
        """出力の選択の対象になる全タスクの id(まとめ自身は除く)。"""
        return [
            t.id for t in self.project.all_tasks() if t.kind is not TaskKind.SUMMARY
        ]

    def select_in_preview(self, ids: list[str], checked: bool) -> None:
        """プレビューで、ids を出力する・しないにする。保存中は撮っている画面を変えない。"""
        if self.preview is None or self.saving:
            return
        excluded = set_checked(self.preview.excluded, ids, checked)
        self.preview = replace(self.preview, excluded=excluded)
        self.apply_preview(self.preview)

    def on_select_all(self, checked: bool) -> None:
        self.select_in_preview(self.selectable_ids(), checked)

    def apply_preview(self, settings: PreviewSettings) -> None:
        self.gantt.set_options(settings.to_options(self.select_in_preview))
        ids = self.selectable_ids()
        self.preview_bar.set_selection(
            sum(1 for i in ids if i not in settings.excluded), len(ids)
        )
        self.preview_bar.set_error(None)
        available = self.exporter.available
        self.preview_bar.set_save_enabled(available and not self.saving)
        self.preview_bar.set_plantuml_block(
            quarter_block_reason(settings.scale, self.fiscal_start_month)
        )
        if not available:
            self.preview_bar.set_warning(NOT_NATIVE_MESSAGE)
        elif exceeds_canvas(self.gantt.content_width()):
            self.preview_bar.set_warning(LARGE_IMAGE_MESSAGE)
        else:
            self.preview_bar.set_warning(self.preview_notice)

    async def save_image(self) -> None:
        """プレビューを画像にして、選んだ場所へ保存する。失敗しても、プレビューに留まる。"""
        if self.preview is None or self.saving or not self.exporter.available:
            return
        if self.preview.excluded and len(self.preview.excluded) >= len(
            self.selectable_ids()
        ):
            ui.notify("出力するタスクがありません", type="warning")
            return
        self.saving = True
        self.preview_bar.set_save_enabled(False)
        if self.zoom != 100:
            self.run_js(zoom_js(100))  # 倍率をかけたままだと、画像の大きさがずれる
        try:
            ratio = export_pixel_ratio(self.gantt.content_width())
            # チェックを外した行とチェックボックスは、撮る間だけ描かない(全部チェックのままでも、チェックボックスは出さない)
            self.gantt.set_options(
                replace(self.preview.to_options(), selectable=False, hide_excluded=True)
            )
            await asyncio.sleep(
                0
            )  # 描き直し(バックグラウンドで走る)を先に進めてから撮る
            try:
                data = await self.exporter.capture(ratio)
            except ExportError as exc:
                ui.notify(f"画像を作れませんでした: {exc}", type="negative")
                return
            path = await self.exporter.ask_path(
                default_filename(self.project.name, clock.today()), PNG_FILE_TYPES
            )
            if path is None:
                return
            try:
                write_png(path, data)
            except OSError as exc:
                ui.notify(f"保存できませんでした: {exc}", type="negative")
                return
            ui.notify("保存しました")
        finally:
            self.saving = False
            if self.zoom != 100:
                self.run_js(zoom_js(self.zoom))
            if self.preview is not None:
                self.gantt.set_options(self.preview.to_options(self.select_in_preview))
                self.preview_bar.set_save_enabled(self.exporter.available)

    async def save_plantuml(self) -> None:
        """プレビューの設定で、ガントチャートを PlantUML のテキストにして、選んだ場所へ保存する。失敗しても、プレビューに留まる。"""
        if self.preview is None or self.saving or not self.exporter.available:
            return
        settings = self.preview
        block = quarter_block_reason(settings.scale, self.fiscal_start_month)
        if block is not None:
            ui.notify(block, type="warning")
            return
        result = build_plantuml(
            self.project,
            self.holidays,
            (settings.start, settings.end),
            settings.scale,
            self.gantt.task_filter,
            clock.now(),
            show_chips=settings.show_chips,
            show_alerts=settings.show_alerts,
            show_events=settings.show_events,
            show_today=settings.show_today,
            today_color=self.today_color,
            excluded=settings.excluded,
            references=self.reference_values(),
        )
        if result.task_count == 0:
            ui.notify("出力できるタスクがありません", type="warning")
            return
        self.saving = True
        self.preview_bar.set_save_enabled(False)
        try:
            path = await self.exporter.ask_path(
                plantuml_filename(self.project.name, clock.today()), PLANTUML_FILE_TYPES
            )
            if path is None:
                return
            try:
                write_text(path, result.text)
            except OSError as exc:
                ui.notify(f"保存できませんでした: {exc}", type="negative")
                return
            note = (
                f"(期間の外などで {result.skipped} 件を省きました)"
                if result.skipped
                else ""
            )
            ui.notify(f"保存しました{note}")
            if (
                self.project.plantuml_overload_notice
                and (warning := day_overload_notice(result.day_overloads)) is not None
            ):
                ui.notify(warning, type="warning", timeout=10000)
            if (
                approx := weekly_crew_notice(result.weekly_tasks, result.daily_tasks)
            ) is not None:
                ui.notify(approx, type="warning", timeout=10000)
        finally:
            self.saving = False
            if self.preview is not None:
                self.preview_bar.set_save_enabled(self.exporter.available)

    def open_handoff(self) -> None:
        if not self.exporter.available:
            ui.notify(HANDOFF_NOT_NATIVE_MESSAGE, type="warning")
            return
        if not self.project.members:
            ui.notify("メンバーが登録されていません", type="warning")
            return
        open_handoff_dialog(
            [m.name for m in self.project.members],
            lambda name: len(tasks_for(self.project, name)),
            self.export_handoff,
        )

    async def export_handoff(self, member_name: str) -> bool:
        """選んだ担当の未終了タスクを、todoapp 形式で書き出す。閉じてよいとき(書き出せたとき)だけ True。プロジェクトは変えない。"""
        result = build_todos(self.project, member_name, self.holidays)
        if result.task_count == 0:
            return False
        path = await self.exporter.ask_path(
            handoff_filename(member_name), JSON_FILE_TYPES
        )
        if path is None:
            return False
        try:
            write_json(path, result.data)
        except OSError as exc:
            ui.notify(f"保存できませんでした: {exc}", type="negative")
            return False
        ui.notify(summary(result))
        return True

    def open_members_parameters(self) -> None:
        opened = deepcopy(
            self.project
        )  # 開いた時点。`キャンセル`の「すべて取り消す」で戻る
        saved_history = self.history.snapshot()

        def rollback() -> None:
            self.restore(deepcopy(opened))
            self.history.rollback(saved_history)

        open_members_parameters_dialog(
            get_members=lambda: self.project.members,
            assigned=self.assigned_count,
            on_apply_members=self.apply_members,
            get_parameters=lambda: self.project.parameters,
            impacts=lambda edit: impact_lines(self.project, edit),
            on_apply_parameters=self.apply_parameters,
            get_taken=self.project.used_ids,
            pick_icon=self.pick_member_icon if self.exporter.available else None,
            applied=lambda: self.project != opened,
            rollback=rollback,
            get_limits=lambda: self.project.ratio_limits,
            get_holidays=lambda: self.holidays,
            get_teams=lambda: self.project.teams,
            team_impacts=lambda teams: removal_impacts(self.project, teams),
            on_apply_teams=self.apply_teams,
        )

    async def pick_member_icon(self) -> str | None:
        """メンバーのアイコンにする画像を選ばせる。キャンセルと、画像にできないとき(理由を通知)は None。"""
        path = await self.exporter.ask_open_path(ICON_FILE_TYPES)
        if path is None:
            return None
        try:
            return load_icon(path)
        except (IconError, OSError) as exc:
            ui.notify(f"アイコンにできませんでした: {exc}", type="negative")
            return None

    def assigned_count(self, name: str) -> int:
        return sum(
            1 for task in self.project.all_tasks() if name in task.assignee_names
        )

    def apply_members(self, members: list[Member], renames: dict[str, str]) -> None:
        """メンバーを更新し、改名をタスクの担当者に伝える。保存はしない(編集中の判定に入る)。"""
        if members == self.project.members and not renames:
            return
        self.project.members = members
        if renames:
            for task in self.project.all_tasks():
                for assignee in [
                    *task.assignees,
                    *(a for week in task.weekly_crew for a in week),
                    *(
                        a
                        for days in task.daily_crew.values()
                        for day in days
                        for a in day
                    ),
                ]:
                    if assignee.name in renames:
                        assignee.name = renames[assignee.name]
        self.after_edit()

    def apply_teams(self, teams: list[Team]) -> None:
        """チームを更新し、消えたチームへの所属をメンバーから外す。保存はしない(編集中の判定に入る)。"""
        if [(t.id, t.name) for t in teams] == [
            (t.id, t.name) for t in self.project.teams
        ]:
            return
        replace_teams(self.project, teams)
        self.after_edit()

    def apply_parameters(self, edit: ParameterEdit) -> None:
        """パラメータの定義を更新し、メンバーの選択に改名・削除を伝える。保存はしない(編集中の判定に入る)。"""
        if not edit.changes(self.project.parameters):
            return
        apply_parameter_edit(self.project, edit)
        self.after_edit()

    def apply_settings(self, hours: float, start: time, mode: ActualMode) -> None:
        """稼働設定と記録方式を更新して再描画する。完了予定は表示のたびに計算されるので、再計算の処理は要らない。保存はしない。"""
        if (
            hours == self.project.daily_hours
            and start == self.project.work_start
            and mode is self.project.actual_mode
        ):
            return
        self.project.daily_hours, self.project.work_start = hours, start
        self.project.actual_mode = mode
        self.after_edit()

    def apply_base_date(self, day: date) -> None:
        """基準日(プロジェクト開始日)を更新して再描画する。同じ日なら何もしない。保存はしない。"""
        if day == self.project.base_date:
            return
        self.project.base_date = day
        self.after_edit()

    def apply_plantuml_notice(self, enabled: bool) -> None:
        """PlantUML の保存後の「100% 超に見える」通知の、出す・出さないを変える。保存はしない。"""
        if enabled is self.project.plantuml_overload_notice:
            return
        self.project.plantuml_overload_notice = enabled
        self.after_edit()

    def apply_actual_time_optional(self, enabled: bool) -> None:
        """実績の時刻を省略できるかを変える。保存済みの実績は変えない。保存はしない。"""
        if enabled is self.project.actual_time_optional:
            return
        self.project.actual_time_optional = enabled
        self.after_edit()

    def apply_start_delay(self, settings: StartDelaySettings) -> None:
        """着工遅れ・停止の表示の設定を変える(要望 161)。保存はしない。"""
        if settings == self.project.start_delay:
            return
        self.project.start_delay_enabled = settings.enabled
        self.project.start_delay_style = settings.style
        self.project.start_delay_grace = settings.grace
        self.project.start_delay_color = settings.color
        self.project.start_delay_cap = settings.cap
        self.project.start_delay_propose = settings.propose
        self.after_edit()

    def apply_ratio_limits(self, limits: RatioLimits) -> None:
        """相対比率の下限・上限を変える。実績か進捗のあるタスクの完了予定が変わるときは、見直しを選ばせる。"""
        if limits == self.project.ratio_limits:
            return
        reviews = limit_reviews(self.project, limits, self.holidays, clock.now())

        def commit(review: bool) -> None:
            if review:
                for task, end in reviews:
                    task.planned_end, task.planned_end_manual = end, True
            self.project.ratio_limit_upper, self.project.ratio_limit_lower = (
                limits.upper,
                limits.lower,
            )
            self.after_edit()

        if not reviews:
            commit(False)
            return
        self.ask_limit_review(
            len(reviews),
            lambda review: commit(review) if review is not None else None,
            "上限・下限は変更しませんでした",
        )

    def ask_limit_review(
        self, count: int, on_choice: Callable[[bool | None], None], cancel_message: str
    ) -> None:
        """相対比率の上限・下限の変更で完了予定を見直すかを選ばせる。見直す=True・見直さない=False・キャンセル=None で on_choice を 1 回呼ぶ。"""
        with (
            self.client,
            ui.dialog() as dialog,
            ui.card(),
        ):  # 設定ダイアログの中で作ると、それが閉じるときに一緒に消える
            ui.label(
                f"上限・下限の変更で、実績か進捗のある {count} 件のタスクの換算率が変わります。\n"
                "残りの作業を新しい条件で見直して、完了予定を手で指定の値にしますか。"
            ).classes("whitespace-pre-line")

            decided = [False]

            def choose(review: bool) -> None:
                decided[0] = True
                dialog.close()
                on_choice(review)

            def cancel() -> None:
                """ほかの設定は適用済みなので、制限だけが未適用と知らせる(外側クリックと ESC も同じ)。"""
                if not decided[0]:
                    decided[0] = True
                    ui.notify(cancel_message)
                    on_choice(None)
                dialog.close()

            dialog.on("hide", cancel)

            with ui.row():
                ui.button("見直して適用", on_click=lambda: choose(True)).mark(
                    "limit-review-apply"
                )
                ui.button("見直さずに適用", on_click=lambda: choose(False)).props(
                    "flat"
                ).mark("limit-review-skip")
                ui.button("キャンセル", on_click=cancel).props("flat").mark(
                    "limit-review-cancel"
                )
        dialog.open()

    def apply_reference_mode(self, mode: ReferenceMode) -> None:
        """参照の方式を変える。スナップショットへは全参照行のスナップショットをそのとき取り、常に最新へは捨てる。保存はしない。"""
        if mode is self.project.reference_mode:
            return
        self.project.reference_mode = mode
        self.refresh_all_snapshots()
        self.after_edit()

    def refresh_all_snapshots(self) -> None:
        """全参照行のスナップショットを方式に合わせて取り直す(スナップショットは取得、常に最新は捨てる)。"""
        now = clock.now()
        snapshot = self.project.reference_mode is ReferenceMode.SNAPSHOT
        for task in self.project.all_tasks():
            if task.kind is TaskKind.REFERENCE:
                task.ref_snapshot = (
                    take_snapshot(self.reference_resolver, task.ref_project, now)
                    if snapshot
                    else None
                )

    def refresh_reference(self, path: SectionPath, index: int) -> None:
        """参照行のスナップショットを、今の参照先の値に取り直す(スナップショットの方式のときだけ)。"""
        self.refresh_snapshot(self.tasks_in(path)[index])

    def refresh_snapshot(self, task: Task) -> bool:
        if (
            task.kind is not TaskKind.REFERENCE
            or self.project.reference_mode is not ReferenceMode.SNAPSHOT
        ):
            return False
        taken = take_snapshot(self.reference_resolver, task.ref_project, clock.now())
        if taken is None:
            ui.notify(
                f"「{task.ref_project}」を読めないため、更新できません", type="warning"
            )
            return False
        task.ref_snapshot = taken
        self.after_edit()
        ui.notify(f"「{task.name}」のスナップショットを更新しました")
        return True

    def open_reference(self, task_id: str, hit: ReferenceHit | None = None) -> None:
        """参照先のプロジェクトへ切り替える(hit は、開いたあとに選ぶタスク)。スナップショットが古ければ先に更新の確認を出す(更新すると未保存になるので、続けて保存の確認が出る)。"""
        task = self.project.task_map().get(task_id)
        if task is None or task.kind is not TaskKind.REFERENCE:
            return
        self.files = {p.stem: p for p in list_project_files(self.project_dir)}
        name = task.ref_project
        if name not in self.files:
            ui.notify(f"参照先のプロジェクトが見つかりません: {name}", type="warning")
            return
        ref = build_references(self.project, self.reference_resolver, clock.now()).get(
            task_id
        )
        if ref is not None and ref.stale:

            def update_then_open() -> None:
                self.refresh_snapshot(task)
                self.go_to_reference(name, hit)

            open_stale_reference_dialog(
                name, update_then_open, lambda: self.go_to_reference(name, hit)
            )
            return
        self.go_to_reference(name, hit)

    def open_reference_search(self, query: str) -> None:
        """詳細検索(要望 120)。参照先の中のタスク名で探し、行を押すと参照先を開いてそのタスクを選ぶ。"""
        if not any(t.kind is TaskKind.REFERENCE for t in self.project.all_tasks()):
            ui.notify("プロジェクト参照の行がありません", type="info")
            return
        open_reference_search_dialog(
            query,
            lambda text: search_references(self.project, self.reference_resolver, text),
            self.project.reference_mode is ReferenceMode.SNAPSHOT,
            lambda hit: self.open_reference(hit.row_id, hit),
        )

    def go_to_reference(self, name: str, hit: ReferenceHit | None = None) -> None:
        """参照先を開く。開けたら、元のプロジェクトへ戻るリンクを出す。"""
        current = self.current_name()
        self.pending_origin = (current, name) if current else None
        self.pending_hit = hit
        self.request_open(name)

    def return_to_origin(self) -> None:
        """参照行から開いたプロジェクトから、元のプロジェクトへ戻る(未保存の編集があれば確認する)。"""
        if self.origin is not None:
            self.request_open(self.origin)

    def apply_templates(self, edit: TemplateEdit) -> None:
        """URL テンプレートの編集を反映する(削除分のリンクは URL に展開される)。保存はしない。"""
        apply_template_edit(self.project, edit)
        self.after_edit()

    def apply_categories(self, edit: CategoryEdit) -> None:
        """カテゴリの編集を反映する(削除したカテゴリのタスクは未定に戻る)。保存はしない。"""
        apply_category_edit(self.project, edit)
        self.after_edit()

    def apply_events(self, events: list[Event]) -> None:
        """イベントの編集を反映する。保存はしない(編集中の判定に入る)。"""
        self.project.events = events
        self.after_edit()

    def save_project_clicked(self) -> None:
        if self.path is None:
            open_name_dialog(
                self.save_as_new,
                lambda name: validate_name(name, self.project_dir, new=True),
            )
            return
        if self.trials:
            open_trial_save_dialog(
                len(self.trials),
                on_confirm=lambda: (self.confirm_trials(), self.write(overwrite=True)),
                on_keep=lambda: self.write(overwrite=True),
                on_discard=lambda: (self.clear_trials(), self.write(overwrite=True)),
            )
            return
        self.write(overwrite=True)

    def save_as_new(self, name: str, after: Callable[[], object] | None = None) -> bool:
        previous = self.project.name
        self.project.name = name

        def finish() -> None:
            # `after` が画面を切り替える(仮の名前のメモを破棄する)前に、メモを移しておく
            if self.note_pane is not None:
                self.note_pane.flush()
            copied = notes.copy_project(previous, name)
            if self.staged_notes == previous and previous != name:
                if copied:
                    notes.remove_project(
                        previous
                    )  # 仮の名前のメモは、本来の名前へ移した
                else:
                    ui.notify("メモを新しい名前へ移せませんでした", type="warning")
            self.staged_notes = None  # 保存したので、もう破棄の対象ではない
            self.reset_history()  # 別のファイルになる。名前の変更を、次の編集の 1 ステップにしない
            if after is not None:
                after()

        if self.write(overwrite=False, after=finish):
            return True
        self.project.name = previous
        return False

    def write(
        self, *, overwrite: bool, after: Callable[[], object] | None = None
    ) -> bool:
        """保存して画面を更新する。成功したら `after` を呼ぶ。失敗したら通知だけ出し、状態は変えない。

        上書き保存の直前に、読み込んだあとの外部変更を調べる。変更があれば確認を出して False を返し、
        続きの `after` は、確認の結果の保存に引き継ぐ。
        """
        if overwrite and self.path is not None:
            try:
                change = check_external_change(self.path, self.digest)
            except OSError as exc:
                ui.notify(f"保存できませんでした: {exc}", type="negative")
                return False
            if change is ExternalChange.CHANGED:
                open_conflict_dialog(
                    on_overwrite=lambda: self.overwrite_external(after),
                    on_save_as=lambda: self.save_as_then(after),
                )
                return False
            if change is ExternalChange.MISSING:
                ui.notify(
                    "ファイルが見つかりませんでした。新しく作成します", type="warning"
                )
        return self.commit(overwrite=overwrite, after=after)

    def overwrite_external(self, after: Callable[[], object] | None) -> None:
        """外部変更を承知で上書きする。相手の版は `.bak` に退避し、退避できなければ保存しない。"""
        if self.path is not None:
            try:
                backup_file(self.path)
            except FileNotFoundError:
                pass  # 確認の間に消えた。退避するものがない
            except OSError:
                ui.notify(
                    "バックアップを作れなかったため、保存しませんでした",
                    type="negative",
                )
                return
        self.commit(overwrite=True, after=after)

    def commit(self, *, overwrite: bool, after: Callable[[], object] | None) -> bool:
        """検査なしで保存する(`write` の本体)。"""
        stored = history_log.compacted(self.project, self.now(), self.history_keep)
        try:
            path = save_project(stored, self.project_dir, overwrite=overwrite)
        except FileExistsError:
            ui.notify("同じ名前のファイルがすでにあります", type="negative")
            return False
        except (ValueError, OSError) as exc:
            ui.notify(f"保存できませんでした: {exc}", type="negative")
            return False
        self.path = path
        try:
            self.digest = file_digest(path)  # 書いたファイルを読み直して覚える
        except OSError:
            self.digest = None  # 読めなくても保存は成功している。次の保存では判定しない
        self.mark_clean()
        self.files[path.stem] = path
        self.file_select.set_options(sorted(self.files), value=path.stem)
        self.title.refresh()
        ui.notify("保存しました")
        dropped = stored.history_since
        if (
            dropped
            and dropped != self.project.history_since
            and self.dropped_notice != (self.project.name, dropped)
        ):
            self.dropped_notice = (self.project.name, dropped)
            ui.notify(
                f"履歴が上限を超えたため、{dropped:%m/%d} より前の履歴を捨てました",
                type="warning",
            )
        self.request_git_refresh()
        if after is not None:
            after()
        return True

    def add_section(self) -> None:
        open_section_dialog(self.save_section)

    def save_section(self, name: str) -> None:
        self.project.sections.append(Section(name, id=new_id(self.project.used_ids())))
        self.after_edit()

    def add_subsection(self, path: SectionPath) -> None:
        open_section_dialog(
            lambda name: self.save_subsection(path, name), title="サブセクションの追加"
        )

    def save_subsection(self, path: SectionPath, name: str) -> None:
        """セクションの末尾にサブセクションを足す。親がない・root・3 階層目の親は何もしない。"""
        parent = arrange.section_at(self.project, path)
        if parent is None or len(path) >= MAX_SECTION_DEPTH:
            return
        parent.sections.append(Section(name, id=new_id(self.project.used_ids())))
        self.gantt.expand_section(path)
        self.after_edit()

    def link_args(self, task: Task | None) -> dict[str, Any]:
        """編集ダイアログに渡す、先行タスクとリンクの引数(不足の算出に使うプロジェクトを含む)。"""
        schedule = Schedule(self.project, self.holidays)
        by_id = {t.id: t for t in self.project.all_tasks()}

        def finish_of(task_id: str) -> datetime | None:
            pred = by_id.get(task_id)
            return None if pred is None else schedule.finish(pred)

        return {
            "link_options": link_options(self.project, task),
            "finish_of": finish_of,
            "project": self.project,  # 担当の節の、割り当ての不足(要望 158)
            "url_templates": self.project.url_templates,
            "parameters": self.project.parameters,
            "ratio_limits": self.project.ratio_limits,
            "categories": self.project.categories,
            "sections": self.task_sections,
            "on_sections_change": self.set_task_sections,
            "reference_choices": sorted(
                p.stem
                for p in list_project_files(self.project_dir)
                if p.stem != self.current_name()
            ),  # プロジェクト参照の参照先(自分を除く)
        }

    def actual_policy(self) -> ActualTimePolicy:
        """実績の時刻の扱い(プロジェクトの設定)。"""
        return ActualTimePolicy(
            self.project.actual_time_optional,
            self.project.work_start,
            self.project.daily_hours,
        )

    def add_task(self, path: SectionPath) -> None:
        open_task_dialog(
            None,
            lambda task: self.save_task(path, None, task),
            on_save_assign=lambda task: self.save_task(
                path, None, task, after=lambda: self.open_assign_screen([task.id])
            ),
            work_start=self.project.work_start,
            daily_hours=self.project.daily_hours,
            holidays=self.holidays,
            members=self.project.members,
            actual_mode=self.project.actual_mode,
            actual_time_optional=self.project.actual_time_optional,
            teams=self.project.teams,
            **self.link_args(None),
        )

    def add_top_task(self) -> None:
        open_task_dialog(
            None,
            lambda task: self.save_task((), None, task),
            on_save_assign=lambda task: self.save_task(
                (), None, task, after=lambda: self.open_assign_screen([task.id])
            ),
            work_start=self.project.work_start,
            daily_hours=self.project.daily_hours,
            holidays=self.holidays,
            members=self.project.members,
            actual_mode=self.project.actual_mode,
            actual_time_optional=self.project.actual_time_optional,
            teams=self.project.teams,
            **self.link_args(None),
        )

    def edit_task(self, path: SectionPath, task_index: int) -> None:
        task = self.tasks_in(path)[task_index]
        open_task_dialog(
            task,
            lambda t: self.save_task(path, task_index, t),
            work_start=self.project.work_start,
            daily_hours=self.project.daily_hours,
            holidays=self.holidays,
            members=self.project.members,
            actual_mode=self.project.actual_mode,
            actual_time_optional=self.project.actual_time_optional,
            teams=self.project.teams,
            on_delete=lambda: self.delete_task(path, task_index),
            on_decompose=None  # まとめの子は、入れ子になるので分解できない
            if task.id in parent_map(self.project)
            else lambda close_edit: self.decompose_task(path, task_index, close_edit),
            **self.link_args(task),
        )

    def decompose_task(
        self, path: SectionPath, index: int, on_done: Callable[[], object] | None = None
    ) -> None:
        """分解ダイアログを開く。実行は `apply_decompose`。`on_done` は、分解に成功したあとに呼ぶ(開いたままの編集ダイアログを閉じる)。"""

        def apply(
            parts: list[Part], chain: bool, new_section: bool, params: ParamMode
        ) -> None:
            self.apply_decompose(path, index, parts, chain, new_section, params)
            if on_done is not None:
                on_done()

        task = self.tasks_in(path)[index]
        settled = settle(self.project, task, self.holidays, clock.now())
        open_decompose_dialog(task, can_make_section(path), apply, settled)

    def copy_task_below(self, path: SectionPath, index: int) -> None:
        """タスクを複製して、直後(まとめは子の後ろ)に置く。"""
        src = (path, index)
        self.move_task(src, arrange.after_task(self.project, src), True)

    def rename_task(self, path: SectionPath, index: int) -> None:
        """タスク名だけを変える(名前の入力ダイアログ)。"""
        task = self.tasks_in(path)[index]

        def apply(name: str) -> None:
            self.tasks_in(path)[index] = replace(task, name=name)
            self.after_edit()

        open_name_dialog(
            apply,
            task_name_error,
            title="タスク名の変更",
            initial=task.name,
            label="タスク名",
        )

    # --- 遅延対応(要望 132): 増員の試算 -------------------------------------
    def try_crew(self, task_id: str, names: list[str], start: date) -> bool:
        """増員の試算を入れる(同じタスクは置き換え)。保存せず、元に戻す履歴にも入れない。"""
        task = self.project.task_map().get(task_id)
        trial = TrialCrew(task_id, tuple(names), start)
        schedule = Schedule(self.project, self.holidays)
        if (
            task is None
            or not names
            or evaluate(task, self.project, self.holidays, schedule, trial, clock.now())
            is None
        ):
            ui.notify("このタスクには増員を試せません")
            return False
        self.trials[task_id] = trial
        self.refresh_trials()
        self.notify_effect(trial.names, start)
        return True

    def drop_trial(self, task_id: str) -> None:
        if self.trials.pop(task_id, None) is not None:
            self.refresh_trials()

    def clear_trials(self) -> None:
        if self.trials or self.trial_pool:
            self.trials = {}
            self.trial_pool = {}
            self.refresh_trials()

    def trial_results(self) -> dict[str, TrialResult]:
        """試算の今の結果。消えた・対象外になったタスクの試算は捨てる。"""
        schedule = Schedule(self.project, self.holidays)
        tasks = self.project.task_map()
        results: dict[str, TrialResult] = {}
        for task_id, trial in list(self.trials.items()):
            task = tasks.get(task_id)
            result = (
                evaluate(
                    task, self.project, self.holidays, schedule, trial, clock.now()
                )
                if task is not None
                else None
            )
            if result is None:
                del self.trials[task_id]
            else:
                results[task_id] = result
        return results

    def confirm_trials(self) -> int:
        """試算を確定する(weekly_crew に乗せる)。通常の編集 1 回分(元に戻せる)。確定した件数を返す。"""
        schedule = Schedule(self.project, self.holidays)
        tasks = self.project.task_map()
        count = 0
        for task_id, trial in list(self.trials.items()):
            task = tasks.get(task_id)
            saved = (
                confirmed(task, self.project, self.holidays, schedule, trial)
                if task is not None
                else None
            )
            if saved is not None and replace_task(self.project, saved):
                count += 1
        for names, day in dict.fromkeys(
            (t.names, t.start) for t in self.trials.values()
        ):
            self.notify_effect(names, day)  # 休みで効き始めがずれるときは知らせる
        self.trials = {}
        self.trial_pool = {}
        if count:
            self.after_edit()
        else:
            self.refresh_trials()
        return count

    def refresh_trials(self) -> None:
        """試算の表示(チャートと帯)を描き直す。"""
        results = self.trial_results()
        self.update_trial_band(results)
        self.gantt.set_trials(results, frozenset(self.trial_pool))

    def update_trial_band(self, results: dict[str, TrialResult]) -> None:
        """試算中だけ、ガントチャートの上に `遅延対応` の帯を出す。候補(trial_pool)があれば、全部外しても帯は残す。"""
        self.trial_band.clear()
        names = {t.id: t.name for t in self.project.all_tasks()}
        pool = [
            (task_id, names[task_id], task_id in results)
            for task_id in self.trial_pool
            if task_id in names
        ]
        if not results and not pool:
            return
        recovered = sum(1 for r in results.values() if (r.days_earlier or 0) >= 1)
        with self.trial_band:
            delay_band(
                len(results),
                recovered,
                self.confirm_trials,
                self.clear_trials,
                pool,
                self.pick_trial,
                self.pick_all_trials,
            )

    def pick_trial(self, task_id: str) -> None:
        """帯のチップ。そのタスクの増員の試算を、入れる・外すで切り替える。"""
        if task_id in self.trials:
            del self.trials[task_id]
        elif task_id in self.trial_pool:
            self.trials[task_id] = self.trial_pool[task_id]
        self.refresh_trials()

    def pick_all_trials(self, on: bool) -> None:
        """帯の全選択・全解除。"""
        self.trials = dict(self.trial_pool) if on else {}
        self.refresh_trials()

    def try_invest_on_gantt(
        self, names: tuple[str, ...], skip: tuple[str, ...] = ()
    ) -> int:
        """投入候補で選んだ人を、遅れているタスク(`警告を含む`のときは警告のタスクも)に翌日から増員する試算にして、ガントチャートへ切り替える。
        skip は、ダッシュボードで適用から外したタスクの ID(要望 141)。"""
        now = clock.now()
        schedule = Schedule(self.project, self.holidays)
        self.trials = {}
        self.trial_pool = {}
        for task in self.project.all_tasks():
            if task.kind is not TaskKind.NORMAL or task.status is Status.DONE:
                continue
            late = is_overdue(task, self.project, self.holidays, now, schedule) or (
                self.dashboard_late_basis is LateBasis.WARNING
                and warning_pace(task, self.project, self.holidays, now, schedule)
                is not None
            )  # `警告を含む`のときは、警告のタスクも対象
            if not late:
                continue
            trial = TrialCrew(task.id, names, now.date() + timedelta(days=1))
            if (
                evaluate(
                    task, self.project, self.holidays, schedule, trial, clock.now()
                )
                is not None
            ):
                self.trial_pool[task.id] = trial
                if task.id not in skip:
                    self.trials[task.id] = trial
        if self.dashboard_kind is not None:
            self.close_dashboard()
        self.refresh_trials()
        if not self.trials:
            ui.notify("増員を試せる遅れたタスクがありません")
        else:
            self.notify_effect(names, now.date() + timedelta(days=1))
        return len(self.trials)

    def open_try_crew(self, path: SectionPath, index: int) -> None:
        """右クリックの `増員を試す…`。メンバーと開始日を選んで試算を入れる。"""
        task = self.tasks_in(path)[index]
        trial_dialog(
            [m.name for m in self.project.members],
            clock.now().date() + timedelta(days=1),
            lambda names, day: self.try_crew(task.id, names, day),
        )

    def drop_trial_at(self, path: SectionPath, index: int) -> None:
        self.drop_trial(self.tasks_in(path)[index].id)

    def toggle_weeks(self, path: SectionPath, index: int) -> None:
        """担当を週ごとに分ける(今の担当を、開始から完了までの全部の週に入れる)/ 週ごとをやめる(第1週の担当に戻す)。"""
        task = self.tasks_in(path)[index]
        if task.weekly_crew:
            saved = replace(
                task,
                weekly_crew=[],
                daily_crew={},
                assignees=list(task.weekly_crew[0]),
            )
        elif task.kind is TaskKind.NORMAL and task.assignees:
            schedule = Schedule(self.project, self.holidays)
            start = effective_start(task, self.project, self.holidays, schedule)
            end = effective_end(task, self.project, self.holidays, schedule)
            weeks = (
                week_count(start, end)
                if start is not None and end is not None and end > start
                else 1
            )
            saved = replace(
                task, weekly_crew=[list(task.assignees) for _ in range(weeks)]
            )
        else:
            ui.notify("担当者のいないタスクは、週ごとに分けられません")
            return
        self.tasks_in(path)[index] = saved
        self.after_edit()

    def _replace_task_at(
        self, path: SectionPath, index: int, saved: Task | None
    ) -> None:
        if saved is None:
            ui.notify("この週は日ごとに変えられません")
            return
        self.tasks_in(path)[index] = saved
        self.after_edit()
        self.warn_overallocation(saved)

    def split_week_days(self, path: SectionPath, index: int, week: int) -> None:
        """週を日ごとに分ける(その週の担当を 7 日すべてにコピー。元に戻せる 1 回の編集)。"""
        self._replace_task_at(path, index, split_week(self.tasks_in(path)[index], week))

    def merge_week_days(self, path: SectionPath, index: int, week: int) -> None:
        """日ごとの週を週に戻す(1 日目の担当を週の担当にする)。"""
        self._replace_task_at(path, index, merge_week(self.tasks_in(path)[index], week))

    def save_week_days(
        self, path: SectionPath, index: int, week: int, days: list[list[Assignee]]
    ) -> None:
        """日ごとの週の 7 日ぶんの担当を保存する。"""
        self._replace_task_at(
            path, index, set_week_days(self.tasks_in(path)[index], week, days)
        )

    def edit_week_crew(self, path: SectionPath, index: int, week: int) -> None:
        """週ごとのタスクの、1 週ぶんの担当だけを直す(ガントチャートのチップのクリック)。日ごとの週は、7 日ぶんを直すダイアログを開く。"""
        task = self.tasks_in(path)[index]
        if not task.weekly_crew or week >= MAX_WEEKS:
            return
        period = ""
        first: date | None = None
        schedule = Schedule(self.project, self.holidays)
        if (
            start := effective_start(task, self.project, self.holidays, schedule)
        ) is not None:
            first = start.date() + timedelta(days=7 * week)
            period = f"{short_date(first)}〜{short_date(first + timedelta(days=6))}"
        if week < len(task.weekly_crew) and len(task.daily_crew.get(week, [])) == 7:
            labels = [
                f"{short_date(day)}({WEEKDAYS[day.weekday()]})"
                if first is not None and (day := first + timedelta(days=j))
                else f"{j + 1}日目"
                for j in range(7)
            ]
            open_day_crew_dialog(
                week + 1,
                labels,
                task.daily_crew[week],
                self.project.members,
                lambda days: self.save_week_days(path, index, week, days),
                lambda: self.merge_week_days(path, index, week),
                period,
                frozenset(
                    j
                    for j in range(7)
                    if first is not None
                    and day_window(
                        first + timedelta(days=j),
                        self.project.daily_hours,
                        self.project.work_start,
                        self.holidays,
                    )
                    is None
                ),
            )
            return
        # 定義した週より後は、最後の週の担当(日ごとの週なら 7 日目)が続いている
        tail = crew_spans(task.weekly_crew, task.daily_crew)[-1][1]
        shown = task.weekly_crew[week] if week < len(task.weekly_crew) else tail

        def apply(crew: list[Assignee]) -> None:
            weeks = [list(w) for w in task.weekly_crew]
            while len(weeks) <= week:
                weeks.append(list(tail))  # 間の週は、最後の担当のコピーで足す
            weeks[week] = crew
            saved = replace(task, weekly_crew=weeks, assignees=union_assignees(weeks))
            self.tasks_in(path)[index] = saved
            self.after_edit()
            self.warn_overallocation(saved)

        open_week_crew_dialog(
            week + 1,
            shown,
            self.project.members,
            apply,
            period,
            on_split=lambda: self.split_week_days(path, index, week),
        )

    def edit_progress(self, path: SectionPath, index: int) -> None:
        """棒の Shift クリック。通常タスクの進捗度と実績だけを直す小さなダイアログを開く(保存は元に戻す 1 ステップ)。"""
        if not arrange.has_task(self.project, (path, index)):
            return
        task = self.tasks_in(path)[index]
        if task.kind is not TaskKind.NORMAL:
            return

        def apply(saved: Task) -> None:
            self.save_task(path, index, saved)

        open_quick_progress_dialog(
            task,
            self.project.actual_mode is ActualMode.INTERVALS,
            apply,
            self.actual_policy(),
        )

    def add_extra_effort(self, path: SectionPath, index: int) -> None:
        """右クリックの`追加工数を足す…`。足せる通常タスクだけ、時間と理由の小さなダイアログを開く(保存は元に戻す 1 ステップ)。"""
        if not arrange.has_task(self.project, (path, index)):
            return
        task = self.tasks_in(path)[index]
        if not can_add_extra_effort(task):
            return
        open_extra_effort_dialog(
            task,
            self.now().date(),
            lambda saved: self.save_task(path, index, saved),
            self.project.daily_hours,
        )

    def add_named_task(self, path: SectionPath, index: int, name: str) -> None:
        """名前だけの通常タスクを、セクション(root は ())の index 番目に作る(名前の入力行の確定)。"""
        arrange.insert_named_task(self.project, (path, index), name)
        self.after_edit()

    def add_detailed_task(
        self, path: SectionPath, index: int, name: str, parent_id: str | None
    ) -> None:
        """Shift + Enter。名前・工数・開始日・締切日の小さなダイアログを開き、作成を押したら、通常タスクを index 番目(parent_id があればそのまとめの子として)に作る(元に戻す 1 ステップ)。"""

        def create(details: Task, assign: bool = False) -> None:
            try:
                if parent_id is None:
                    task = arrange.insert_named_task(
                        self.project, (path, index), details.name
                    )
                else:
                    task = arrange.insert_named_child(
                        self.project, (path, index), details.name, parent_id
                    )
            except (ValueError, IndexError):  # 開いている間にプロジェクトが変わった
                ui.notify("作成できませんでした(プロジェクトが変わりました)")
                return
            task.effort_hours = details.effort_hours
            task.planned_start, task.deadline = details.planned_start, details.deadline
            self.after_edit()
            if assign:
                self.open_assign_screen([task.id])

        open_detailed_task_dialog(
            name,
            self.now().date(),
            self.project.daily_hours,
            self.project.work_start,
            create,
            lambda details: create(details, True),
        )

    def add_named_child(
        self, path: SectionPath, index: int, name: str, parent_id: str
    ) -> None:
        """名前だけの通常タスクを、まとめ(parent_id)の子として、index 番目に作る(名前の入力行の確定)。"""
        arrange.insert_named_child(self.project, (path, index), name, parent_id)
        self.after_edit()

    def add_named_summary(self, path: SectionPath, index: int, name: str) -> None:
        """まとめを、最初の子と一緒に、セクション(root は ())の index 番目に作る(名前の入力行の確定)。"""
        arrange.insert_named_summary(self.project, (path, index), name)
        self.after_edit()

    def add_named_section(self, parent: SectionPath, name: str) -> None:
        """名前だけのセクションを、親(最上位は ())の子の末尾に作る(名前の入力行の確定)。"""
        if parent:
            self.save_subsection(parent, name)
        else:
            self.save_section(name)

    def confirm_delete_task(self, path: SectionPath, index: int) -> None:
        """確認してから、タスクを削除する。"""
        task = self.tasks_in(path)[index]
        detail = (
            f"子のタスク {len(task.children)} 件は、通常のタスクとして残ります"
            if task.kind is TaskKind.SUMMARY
            else None
        )
        open_confirm_dialog(
            f"「{task.name}」を削除しますか?",
            lambda: self.delete_task(path, index),
            detail=detail,
        )

    def copy_section(self, path: SectionPath) -> None:
        """セクションを、中のタスク・サブセクションごと複製して、直後に置く。"""
        section = arrange.section_at(self.project, path)
        assert section is not None
        name = section.name
        original_ids = [t.id for t in section.all_tasks()]
        copied = arrange.copy_section(self.project, path)
        notes.copy_many(
            self.project.name,
            list(zip(original_ids, [t.id for t in copied.all_tasks()])),
        )
        self.gantt.remap_collapsed(
            path[:-1], path[-1] + 1, 1
        )  # 後ろの兄弟の番号が 1 つずれる
        self.after_edit()
        ui.notify(f"セクション「{name}」をコピーしました")

    def open_overview_section(self, path: SectionPath) -> None:
        root = build_overview(
            self.project, self.holidays, clock.now(), section_path=path
        )
        self.show_overview(root)

    def open_events_import(self, path: SectionPath) -> None:
        open_events_import_dialog(
            section_spans(self.project, self.holidays), path, self.apply_events_import
        )

    def apply_events_import(
        self,
        paths: list[tuple[SectionPath, str | None]],
        closed: Collection[tuple[SectionPath, str | None]] = (),
    ) -> None:
        """選んだセクション・タスクをイベントに足す(元に戻すの 1 ステップ)。足すものがなければ何も変えない。"""
        merged, skipped = import_sections(self.project, self.holidays, paths, closed)
        added = len(merged) - len(self.project.events)
        if added:
            self.apply_events(merged)
        tail = (
            f"({skipped}件は、期間がない・同じイベントがあるため省きました)"
            if skipped
            else ""
        )
        ui.notify(
            f"イベントを{added}件足しました{tail}"
            if added
            else f"足すイベントはありませんでした{tail}"
        )

    def open_overview_project(self) -> None:
        root = build_overview(
            self.project, self.holidays, clock.now(), whole_project=True
        )
        self.show_overview(root)

    def open_overview_summary(self, task_id: str) -> None:
        root = build_overview(
            self.project, self.holidays, clock.now(), summary_id=task_id
        )
        self.show_overview(root)

    def show_overview(self, root: OverviewNode) -> None:
        open_overview_dialog(root, self.gantt.reveal_task, self.export_overview_pdf)

    async def export_overview_pdf(self, layout: Layout) -> None:
        """系統図を PDF に書き出す。プロジェクトは変えない(保存も、変更扱いもしない)。"""
        if not self.exporter.available:
            ui.notify(HANDOFF_NOT_NATIVE_MESSAGE, type="warning")
            return
        path = await self.exporter.ask_path("overview.pdf", ("PDF (*.pdf)",))
        if path is None:
            return
        try:
            written = render_pdf(layout, path)
        except OverviewPdfError as exc:
            ui.notify(str(exc), type="negative")
            return
        ui.notify(f"書き出しました({written.name})")

    def rename_section(self, path: SectionPath) -> None:
        """セクション名だけを変える(名前の入力ダイアログ)。"""
        section = arrange.section_at(self.project, path)
        assert section is not None

        def apply(name: str) -> None:
            section.name = name
            self.after_edit()

        open_name_dialog(
            apply,
            section_name_error,
            title="セクション名の変更",
            initial=section.name,
            label="セクション名",
        )

    def confirm_delete_section(self, path: SectionPath) -> None:
        """確認してから、セクションを削除する。中のタスクは、セクションなしへ移す。"""
        section = arrange.section_at(self.project, path)
        assert section is not None
        count = len(section.all_tasks())
        detail = (
            f"中のタスク {count} 件(サブセクションのも含む)は、セクションなしへ移します"
            if count
            else None
        )
        open_confirm_dialog(
            f"セクション「{section.name}」を削除しますか?",
            lambda: self.delete_section(path),
            detail=detail,
        )

    def delete_section(self, path: SectionPath) -> None:
        section = arrange.section_at(self.project, path)
        assert section is not None
        name = section.name
        moved = arrange.delete_section(self.project, path)
        self.gantt.remap_collapsed(path[:-1], path[-1], -1)
        self.after_edit()
        tail = (
            f"(タスク {len(moved)} 件は、セクションなしへ移しました)" if moved else ""
        )
        ui.notify(f"セクション「{name}」を削除しました{tail}")

    def move_section(self, src: SectionPath, dst: SectionPath) -> None:
        """セクションを、同じ親の dst の位置へ動かす。親が違う・変化なしなら何もしない(履歴も積まない)。"""
        if not src or not dst or src[:-1] != dst[:-1]:
            return
        if arrange.move_section(self.project, src, dst[-1]):
            self.gantt.reorder_collapsed(src[:-1], src[-1], dst[-1])
            self.after_edit()

    def apply_decompose(
        self,
        path: SectionPath,
        index: int,
        parts: list[Part],
        chain: bool,
        new_section: bool,
        params: ParamMode = ParamMode.INHERIT,
    ) -> None:
        """分解して再描画する(元に戻すの 1 ステップ)。不正なときは ValueError で、何も変えない。"""
        name = self.tasks_in(path)[index].name
        children = decompose(
            self.project,
            path,
            index,
            parts,
            chain=chain,
            new_section=new_section,
            holidays=self.holidays,
            params=params,
        )
        if path:
            self.gantt.expand_section(path)
        self.after_edit()
        ui.notify(f"「{name}」を {len(parts)} 件に分解しました")
        self.warn_overallocation(*children)  # 連結しない分解は、同じ担当の子が重なる

    def delete_task(self, path: SectionPath, task_index: int) -> None:
        """タスクを取り除いて再描画する。保存は自動では行わない(編集中の判定に入る)。"""
        removed = self.tasks_in(path).pop(task_index)
        drop_task_links(self.project, removed.id)
        self.after_edit()

    def bulk_edit(self, ids: list[str]) -> None:
        """選択中のタスクの一括編集ダイアログを開く。"""
        if ids:
            open_bulk_dialog(
                self.project,
                ids,
                self.holidays,
                lambda changes: self.apply_bulk(ids, changes),
            )

    def apply_bulk(self, ids: list[str], changes: BulkChanges) -> None:
        """一括編集を適用する。置き換えで週ごとが解除されるときだけ、先に件数を出して確認する。"""
        result = apply_bulk_changes(self.project, ids, changes, self.holidays)
        if result.weeks_dropped:
            open_confirm_dialog(
                f"週ごとの担当が {result.weeks_dropped} 件のタスクで解除されます",
                lambda: self.commit_bulk(result),
                detail="置き換えると、週ごとの担当は 1 つの担当に戻ります",
                confirm_label="適用",
            )
            return
        self.commit_bulk(result)

    def commit_bulk(self, result: BulkResult) -> None:
        store(self.project, result)
        self.after_edit()  # 適用 1 回 = 元に戻す 1 ステップ
        ui.notify(f"{result.changed} 件を一括編集しました")
        if result.skipped:
            reasons = "・".join(
                f"{reason} {count}" for reason, count in result.skips.items()
            )
            ui.notify(f"スキップ {result.skipped} 項目: {reasons}", type="warning")
        if result.review_needed:
            ui.notify(
                f"完了予定の見直しが要るタスクが {result.review_needed} 件あります",
                type="warning",
            )
        if result.manual_switched:
            ui.notify(
                f"自動算出から手で指定に変わったタスク {result.manual_switched} 件(設定を変えても追従しません)",
                type="warning",
            )
        if result.emptied:
            ui.notify(
                f"担当がいなくなったタスクが {result.emptied} 件あります",
                type="warning",
            )
        if result.filled_weeks:
            ui.notify(
                f"担当のいなくなった週 {result.filled_weeks} 週を、隣の週の担当にしました",
                type="warning",
            )
        self.warn_overallocation(*result.tasks.values(), limit=3)

    def extract_tasks(self, ids: list[str]) -> None:
        """選択中のタスクを子プロジェクトに切り出す(名前の入力ダイアログを開く)。"""
        if self.preview is not None or not ids:
            return
        if (reason := selection_error(self.project, ids)) is not None:
            ui.notify(reason, type="warning")
            return

        def validate(name: str) -> str | None:
            existing = {p.stem for p in self.project_dir.glob("*.json")}
            return extract_name_error(self.project, name, existing) or validate_name(
                name, self.project_dir, new=True
            )

        open_name_dialog(
            lambda name: self.apply_extract(ids, name),
            validate,
            title="子プロジェクトに切り出し",
            label="子プロジェクト名",
            submit="切り出す",
        )

    def apply_extract(self, ids: list[str], name: str) -> bool:
        """子を新規保存し、親を参照行に置き換える(元に戻す 1 ステップ)。失敗は False(親は変えない)。"""
        try:
            result = extract(self.project, ids, name)
            now = self.now()
            if self.project.reference_mode is ReferenceMode.SNAPSHOT:
                value = compute_reference(
                    result.child,
                    effective_holidays(result.child, self.base_holidays),
                    now,
                )
                reference = next(
                    t for t in result.parent.all_tasks() if t.id == result.reference_id
                )
                reference.ref_snapshot = replace(value, taken_at=now)
            check_extraction(result)
            saved = save_project(
                result.child, self.project_dir, overwrite=False
            )  # 子を先に保存する。失敗したら親は変えない
        except (OSError, ValueError) as exc:
            ui.notify(f"切り出せませんでした: {exc}", type="negative")
            return False
        self.files[saved.stem] = saved
        self.file_select.set_options(
            sorted(self.files), value=self.current_name()
        )  # 開いているプロジェクトの選択は変えない
        self.request_git_refresh()
        notes.copy_between(
            self.project.name, saved.stem, [t.id for t in result.child.all_tasks()]
        )  # 親から消えるメモを、子へ渡す(親では after_edit がごみ箱へ移す)
        self.project = result.parent
        self.gantt.clear_selection()
        self.after_edit()
        messages = [
            f"先行 {result.dropped} 件を外しました" if result.dropped else "",
            "親を保存してください",
            "元に戻しても子のファイルは残ります",
        ]
        ui.notify(
            f"「{name.strip()}」に {result.moved} 件を切り出しました。"
            + "。".join(m for m in messages if m)
        )
        return True

    def confirm_bulk_delete(self, ids: list[str]) -> None:
        if not ids:
            return
        info = delete_summary(self.project, ids)
        message = f"{info.total} 件のタスクを削除します(うちまとめ {info.summaries} 件・子 {info.children} 件)"
        detail = (
            f"実行中の記録があるタスクが {info.running} 件あります"
            if info.running
            else None
        )
        open_confirm_dialog(message, lambda: self.bulk_delete(ids), detail=detail)

    def bulk_delete(self, ids: list[str]) -> None:
        delete_tasks(self.project, ids)
        self.gantt.clear_selection()
        self.after_edit()

    def move_task(
        self, src: arrange.Position, dst: arrange.Position, copy: bool
    ) -> None:
        """行を動かす(copy が真なら複製を置く)。位置が不正・変化なしなら何もしない。"""
        if not arrange.has_task(self.project, src) or not arrange.has_list(
            self.project, dst
        ):
            return
        name = arrange.tasks_at(self.project, src[0])[src[1]].name
        if copy:
            original = arrange.tasks_at(self.project, src[0])[src[1]]
            kid_ids = [k.id for k in children_of(original, self.project.task_map())]
            copied = arrange.copy_task(self.project, src, dst)
            notes.copy_many(
                self.project.name,
                [(original.id, copied.id), *zip(kid_ids, copied.children)],
            )
            ui.notify(f"「{name}」をコピーしました")
        elif not arrange.move_task(self.project, src, dst):
            return
        self.after_edit()

    def shift_task(self, path: SectionPath, task_index: int, days: int) -> None:
        """開始予定(と入っていれば完了予定)を days 日ずらす。締切は動かさず、基準日より前へは動かさない。"""
        if days == 0 or not arrange.has_task(self.project, (path, task_index)):
            return
        task = self.tasks_in(path)[task_index]
        schedule = Schedule(self.project, self.holidays)
        shown = schedule.start(task)
        floor = schedule.latest_finish(task)
        days = max(
            days, arrange.min_shift_days(task, self.project.base_date, shown, floor)
        )
        if days == 0:
            return
        if not arrange.shift_task(task, days, shown):
            if task.planned_start is not None:
                ui.notify("日付の範囲を超えるため動かせません", type="warning")
            return
        self.after_edit()
        self.warn_overallocation(task)

    def reschedule_task(self, task_id: str) -> None:
        """着工遅れの仕切り直し(要望 166)。開始予定を今日(か次の稼働日)へ、完了予定も同じ日数ずらす。確認してから動かす。"""
        task = self.project.task_map().get(task_id)
        if task is None or task.planned_start is None:
            return
        shown = Schedule(self.project, self.holidays).start(task)
        if shown is None:
            return
        day = reschedule_day(
            task, self.project, self.holidays, shown.date(), clock.today()
        )
        days = (day - shown.date()).days
        if days <= 0:
            ui.notify("開始予定はすでに今日以降です")
            return
        detail = f"完了予定も同じ日数({days}日)ずらします。締切は動かしません。後続のタスクは、このタスクに合わせて押し出されます。"
        if self.project.baseline is not None:
            detail += "元の計画はベースラインに残ります。"

        def apply() -> None:
            if self.project.task_map().get(task_id) is not task:
                return  # 確認のあいだに消えた・入れ替わった
            if not arrange.shift_task(task, days, shown):
                ui.notify("日付の範囲を超えるため動かせません", type="warning")
                return
            self.after_edit()
            self.warn_overallocation(task)

        open_confirm_dialog(
            f"「{task.name}」の開始予定を {shown:%m/%d} → {day:%m/%d} に移しますか?",
            apply,
            detail=detail,
            confirm_label="仕切り直す",
        )

    def tasks_in(self, path: SectionPath) -> list[Task]:
        """セクション(パス)のタスク一覧。root は (): セクションに属さないタスク。"""
        return arrange.tasks_at(self.project, path)

    def stale_references(self) -> list[str]:
        """スナップショットが今の参照先と違う参照行の、参照先の名前(重複なし)。常に最新のときは空。"""
        refs = build_references(self.project, self.reference_resolver, clock.now())
        tasks = self.project.task_map()
        return list(
            dict.fromkeys(
                tasks[tid].ref_project for tid, ref in refs.items() if ref.stale
            )
        )

    def refresh_stale_snapshots(self, then: Callable[[], object] | None = None) -> None:
        """古いスナップショットをすべて今の参照先の値に取り直す。`then` があれば、その中で再描画する(なければ描き直す)。"""
        now = clock.now()
        refs = build_references(self.project, self.reference_resolver, now)
        for task in self.project.all_tasks():
            if (
                task.kind is TaskKind.REFERENCE
                and refs.get(task.id) is not None
                and refs[task.id].stale
            ):
                taken = take_snapshot(self.reference_resolver, task.ref_project, now)
                if taken is not None:
                    task.ref_snapshot = taken
        if then is None:
            self.after_edit()
        else:
            then()

    def save_task(
        self,
        path: SectionPath,
        task_index: int | None,
        task: Task,
        after: Callable[[], object] | None = None,
    ) -> None:
        """タスクを保存する。スナップショットが古い参照先があるときは、先に確認する(キャンセルなら保存しない)。
        `after`は、保存したあとに呼ぶ(保存しなかったときは呼ばない)。"""
        if stale := self.stale_references():
            open_stale_snapshot_dialog(
                stale,
                "保存",
                lambda: self.refresh_stale_snapshots(
                    lambda: self.apply_task(path, task_index, task, after)
                ),
                lambda: self.apply_task(path, task_index, task, after),
            )
            return
        self.apply_task(path, task_index, task, after)

    def apply_task(
        self,
        path: SectionPath,
        task_index: int | None,
        task: Task,
        after: Callable[[], object] | None = None,
    ) -> None:
        tasks = self.tasks_in(path)
        if task_index is None:
            if task.id in self.project.used_ids():
                task.id = new_id(
                    self.project.used_ids()
                )  # 他のタスク・メンバー・セクションと同じ id にならないように
            tasks.append(task)
        else:
            tasks[task_index] = task
        if task_index is None and path:
            self.gantt.expand_section(path)  # 追加したタスクが、親も含めて見えるように
        self.after_edit()
        self.warn_overallocation(task)
        if after is not None:
            after()

    def warn_overallocation(self, *tasks: Task, limit: int | None = None) -> None:
        """保存したタスクが担当者の割り当て合計の超過に関わるなら、担当者ごとに通知する(保存は妨げない)。
        複数のタスクを渡したときは、担当者ごとに 1 回だけ出す。limit があれば、その人数だけ通知し、残りは件数にまとめる。"""
        if not any(task.assignees for task in tasks):
            return
        overloads = overallocations(self.project, self.holidays)
        mine = [
            o
            for task in tasks
            for o in clip_overloads(task, self.project, self.holidays, overloads)
        ]
        names = dict.fromkeys(name for task in tasks for name in task.assignee_names)
        notified = 0
        for name in names:
            peaks = [o.total for o in mine if o.member == name]
            if not peaks:
                continue
            if limit is not None and notified >= limit:
                notified += 1
                continue
            notified += 1
            ui.notify(
                f"{name} 最大{round(max(peaks) * 100)}%になる期間があります",
                type="warning",
            )
        if limit is not None and notified > limit:
            ui.notify(
                f"ほか {notified - limit} 人も割り当てが 100% を超える期間があります",
                type="warning",
            )

    @property
    def holidays(self) -> dict[date, str]:
        """祝日に、休みにしたイベントの期間を足した辞書。日程の計算・集計はこれを使う。"""
        return self._effective_holidays.get(self.project, self.base_holidays)

    @holidays.setter
    def holidays(self, value: dict[date, str]) -> None:
        self.base_holidays = value

    async def refresh_holidays(self, quiet: bool = False) -> None:
        """祝日を取得してチャートに反映する。失敗しても画面は変えず通知だけ出す。"""
        try:
            self.base_holidays = await download_holidays(self.base_dir, self.transport)
        except (
            httpx2.HTTPError,
            ValueError,
            OSError,
        ):  # OSErrorはキャッシュの書き込み失敗
            ui.notify("祝日データを取得できませんでした", type="warning")
            return
        self.gantt.set_holidays(self.base_holidays)
        if not quiet:
            ui.notify("祝日データを更新しました")

    async def first_fetch(self) -> None:
        await self.refresh_holidays(quiet=True)

    def build(self) -> None:
        quiet_text_inputs()
        app.on_shutdown(self.flush_main_split)
        app.on_shutdown(self.drop_staged_notes)
        ui.add_head_html(f'<script src="{HTML_TO_IMAGE_URL}"></script>')
        ui.add_css(HEADER_CSS)
        ui.add_css(ZOOM_FIT_CSS)
        ui.add_css(NOTE_TIP_CSS)
        ui.add_css(BODY_CSS)
        ui.add_css(MEMBER_TABLE_CSS)
        self.help_dialog = self.build_help_dialog()
        self.header()
        with ui.row().classes("w-full items-center") as title_box:
            self.title_box = title_box
            title_box.mark("title-box")
            self.title()
        self.preview_bar.build()
        self.dashboard_view.build()
        self.trial_band = ui.column().classes("w-full")
        self.assign_host = ui.element("div")  # 更新で消されないよう、画面はここに作る
        self.gantt.note_ids = notes.note_ids(self.project.name)
        self.note_pane = NotePane(save=self.save_note, load=notes.load)
        self.gantt.build()
        self.client = ui.context.client
        self.request_git_refresh()
        self.run_js(KEY_GUARD_JS)
        self.run_js(zoom_js(self.zoom))
        self.apply_select_popup()
        if self.theme == "custom":
            self.run_js(theme_js(self.custom_theme))
        if self.today_color is not None:
            self.run_js(today_color_js(self.today_color))
        if self.warning_color is not None:
            self.run_js(warning_color_js(self.warning_color))
        ui.keyboard(
            on_key=self.on_plain_key
        )  # 入力欄・ボタンにフォーカスがあるときは、受けない
        ui.keyboard(
            on_key=self.on_modified_key, ignore=[]
        )  # Ctrl/Cmd 付きだけは、入力欄でも受ける(Ctrl/Cmd+Z を除く)
        ui.keyboard(
            on_key=self.on_undo_key, ignore=["input", "select", "textarea"]
        )  # Ctrl/Cmd+Z: 入力欄では文字の取り消し
        if self.startup_notice:
            ui.notify(self.startup_notice, type="warning")
        if self.needs_first_fetch:
            ui.timer(0.1, self.first_fetch, once=True)

    def header(self) -> None:
        """ヘッダー(画面の上端に固定する 1 行。左からメニュー 5 つ、右側にコンボ・ダッシュボード・テーマ。プロジェクト名は、ヘッダーの外): タイトル・メニュー 5 つ・(右側)プロジェクトの切り替え・ダッシュボード・テーマ。"""
        with ui.header(elevated=False, wrap=False).classes(
            "row items-center no-wrap gap-1 app-header"
        ) as box:
            self.header_box = box
            box.mark("header-box")
            self.header_menu(
                "ファイル",
                "menu-file",
                [
                    MenuItem("開く", "folder_open", self.show_file_list, "file-open"),
                    MenuItem(
                        "新規プロジェクト作成", "note_add", self.request_new, "file-new"
                    ),
                    MenuItem(
                        "引き継いで作成",
                        "content_copy",
                        self.request_inherit_new,
                        "file-inherit",
                    ),
                    None,
                    Submenu(
                        "インポート",
                        "file_download",
                        "file-import",
                        [
                            MenuItem(
                                "PlantUML を取り込む",
                                "upload_file",
                                self.request_import_plantuml,
                                "file-import-plantuml",
                            ),
                            *(  # ファイル選択はネイティブのみなので、Web では項目を出さない
                                [
                                    MenuItem(
                                        "CSV を取り込む",
                                        "table_view",
                                        self.request_import_csv,
                                        "file-import-csv",
                                    ),
                                    MenuItem(
                                        "設定を取り込む",
                                        "settings_backup_restore",
                                        self.request_import_settings,
                                        "file-import-settings",
                                    ),
                                ]
                                if self.exporter.available
                                else []
                            ),
                        ],
                    ),
                    Submenu(
                        "エクスポート",
                        "file_upload",
                        "file-export",
                        [
                            MenuItem(
                                "担当者へ書き出し",
                                "ios_share",
                                self.open_handoff,
                                "export-handoff",
                            ),
                            MenuItem(
                                "CSV・TSV として書き出す…",
                                "download",
                                self.export_tsv,
                                "export-tsv",
                            ),
                            *(
                                [
                                    MenuItem(
                                        "設定を書き出す",
                                        "save_alt",
                                        self.export_settings,
                                        "export-settings",
                                    )
                                ]
                                if self.exporter.available
                                else []
                            ),
                        ],
                    ),
                    None,  # 水平線(開く・作る / 入出力 / 保存 / データの更新)
                    MenuItem(
                        "上書き保存", "save", self.save_project_clicked, "save-project"
                    ),
                    MenuItem(
                        "名前をつけて保存", "save_as", self.save_as, "file-save-as"
                    ),
                    None,
                    MenuItem(
                        "格納先を変更",
                        "drive_file_move",
                        self.request_change_project_dir,
                        "file-change-dir",
                    ),
                    MenuItem(
                        "祝日を更新",
                        "event_repeat",
                        self.refresh_holidays,
                        "refresh-holidays",
                    ),
                ],
            )
            self.header_menu(
                "プロジェクト",
                "menu-project",
                [
                    MenuItem("設定", "settings", self.open_settings, "open-settings"),
                    MenuItem(
                        "メンバーとパラメータ",
                        "groups",
                        self.open_members_parameters,
                        "open-members-parameters",
                    ),
                    MenuItem(
                        "ダッシュボード",
                        "dashboard",
                        self.open_dashboard,
                        "menu-open-dashboard",
                        "D",
                    ),
                    MenuItem(
                        "系統図…",
                        "account_tree",
                        self.open_overview_project,
                        "menu-open-overview",
                        "K",
                    ),
                    None,
                    MenuItem(
                        "ベースラインを保存…",
                        "flag",
                        self.save_baseline,
                        "menu-save-baseline",
                    ),
                    MenuItem(
                        "ベースラインを消す",
                        "flag_circle",
                        self.clear_baseline,
                        "menu-clear-baseline",
                    ),
                ],
            )
            self.move_menu()
            self.git_menu_button = self.header_menu(
                "Git",
                "menu-git",
                [
                    MenuItem(
                        "コミット…",
                        "commit",
                        self.open_git_commit,
                        "git-commit",
                        label_for("git_commit"),
                    ),
                    MenuItem(
                        "プッシュ",
                        "cloud_upload",
                        self.start_git_push,
                        "git-push",
                        label_for("git_push"),
                    ),
                    MenuItem(
                        "プル",
                        "cloud_download",
                        self.start_git_pull,
                        "git-pull",
                        label_for("git_pull"),
                    ),
                    MenuItem(
                        "状態を読み直す",
                        "refresh",
                        self.request_git_refresh,
                        "git-refresh",
                    ),
                ],
            )
            self.header_menu(
                "ヘルプ",
                "menu-help",
                [
                    MenuItem(
                        "ショートカットヘルプ",
                        "keyboard",
                        self.help_dialog.open,
                        "help-shortcuts",
                    )
                ],
            )
            ui.space()
            self.debug_clock_chip()
            if (sim := clock.simulation()) is not None and not sim.frozen:
                ui.timer(60, self.debug_clock_chip.refresh)  # 時刻が進むので更新
            self.git_chip()
            self.file_select = (
                ui.select(
                    list(self.files),
                    label="プロジェクトファイル",
                    on_change=lambda e: self.request_open(e.value),
                )
                .props("dense outlined dark popup-content-class=app-select-popup")
                .classes("app-project-select")
                .mark("project-select")
            )
            ui.button(icon="visibility", color=None, on_click=self.enter_preview).props(
                "flat round dense"
            ).tooltip(f"チャートプレビュー({label_for('preview')})").mark(
                "open-preview"
            )
            ui.button(icon="dashboard", color=None, on_click=self.open_dashboard).props(
                "flat round dense"
            ).tooltip("ダッシュボード").mark("open-dashboard")
            ui.button(
                icon="folder_special", color=None, on_click=self.open_project_folder
            ).props("flat round dense").tooltip(
                "プロジェクトの格納フォルダを開く"
            ).mark("open-folder")
            ui.button(
                icon="settings", color=None, on_click=self.open_global_settings
            ).props("flat round dense").tooltip("全体の設定").mark(
                "open-global-settings"
            )
            self.theme_menu()
            self.update_git_menu()
            ui.timer(self.git_poll_seconds, self.poll_git)

    def move_menu(self) -> None:
        """ヘッダーの`移動`メニュー(ガントチャートの横位置を動かす)。右端はキー。押せないときは理由に替わる。"""
        with (
            ui.button("移動", color=None)
            .props("unelevated rounded no-caps")
            .classes("app-menu-btn")
            .mark("menu-move")
        ):
            with ui.menu().classes("app-menu").mark("menu-move-items"):
                for action, key, label, icon, handler in (
                    ("go_today", "today", "当日", "today", self.go_today),
                    ("go_base", "base", "基準日", "flag", self.go_base),
                    (
                        "go_first_task",
                        "first",
                        "最初のタスク",
                        "first_page",
                        self.go_first_task,
                    ),
                    ("go_date", "date", "日付を指定…", "event", self.go_date),
                    (
                        "go_prev_week",
                        "prev",
                        "前の週",
                        "chevron_left",
                        self.go_prev_week,
                    ),
                    (
                        "go_next_week",
                        "next",
                        "次の週",
                        "chevron_right",
                        self.go_next_week,
                    ),
                ):
                    entry = self.menu_entry(label, icon, handler, f"move-{key}")
                    hint = ui.label(label_for(action)).classes("text-caption text-grey")
                    side = ui.item_section().props("side")
                    hint.move(side)
                    side.move(entry)
                    self.gantt.move_items[key] = (entry, hint)

    def header_menu(
        self, label: str, marker: str, items: list[MenuItem | Submenu | None]
    ) -> ui.button:
        """ヘッダーのメニュー。項目のマーカーは、押す操作を指す(None は水平線)。メニューのボタンを返す。"""
        with (
            button := ui.button(label, color=None)
            .props("unelevated rounded no-caps")
            .classes("app-menu-btn")
            .mark(marker)
        ):
            with ui.menu().classes("app-menu").mark(f"{marker}-items") as root:
                for item in items:
                    if item is None:
                        ui.separator().mark(f"{marker}-separator")
                        continue
                    if isinstance(item, Submenu):
                        self.submenu_entry(item, root)
                        continue
                    self.menu_entries[item.marker] = self.menu_entry(
                        item.text, item.icon, item.handler, item.marker, item.key
                    )
        return button

    def submenu_entry(self, sub: Submenu, root: ui.menu) -> None:
        """サブメニューの 1 項目(右端に ›)。中の項目を押すと、入れ子のメニューと親の`root`を閉じる。"""
        with ui.menu_item(sub.text, auto_close=False).mark(sub.marker) as entry:
            with ui.item_section().props("avatar") as avatar:
                ui.icon(sub.icon)
            avatar.move(entry, target_index=0)
            with ui.item_section().props("side"):
                ui.icon("chevron_right")
            with (
                ui.menu()
                .props('anchor="top end" self="top start"')
                .classes("app-menu")
                .mark(f"{sub.marker}-items")
            ):
                for item in sub.items:
                    self.menu_entries[item.marker] = self.menu_entry(
                        item.text, item.icon, item.handler, item.marker, item.key
                    ).on_click(root.close)

    @staticmethod
    def menu_entry(
        text: str, icon: str, handler: Callable[[], object], marker: str, key: str = ""
    ) -> ui.menu_item:
        """メニューの 1 項目(左にアイコン、右端にキー)。文言の ItemSection は、menu_item が作る。"""
        with ui.menu_item(text, on_click=handler).mark(marker) as entry:
            with ui.item_section().props("avatar") as avatar:
                ui.icon(icon)
            avatar.move(entry, target_index=0)
            if key:
                ui.item_section(key).props("side").classes("text-caption text-grey")
        return entry

    NOT_WORK_TREE = "git の作業ツリーではありません"
    GIT_MENU = (
        ("commit", "git-commit"),
        ("push", "git-push"),
        ("pull", "git-pull"),
        ("refresh", "git-refresh"),
    )

    def git_reason(self, action: str) -> str | None:
        """Git メニューの操作が、今できない理由(できるときは None)。`action`は commit・push・pull・push_after_commit・refresh。
        `push_after_commit`は、コミットのあとにプッシュするとき(今は未プッシュが 0 でもよい)。"""
        state = self.git_state
        if action == "refresh":
            return None  # 作業ツリーでなくても読み直せる(外で git init したあとの手段)
        if state.kind is not GitKind.OK:
            return self.NOT_WORK_TREE
        if self.git_busy:
            return "実行中です"
        if action in ("push", "push_after_commit"):
            if state.error is not None:
                return "git の状態を読めていません"
            if state.upstream is None:
                return "上流がありません"
            if state.ahead is None:
                return "上流が見つかりません"
            if action == "push" and state.ahead == 0:
                return "未プッシュのコミットがありません"
        if action == "pull":
            if state.error is not None:
                return "git の状態を読めていません"
            if state.upstream is None:
                return "上流がありません"
            if state.ahead is None:
                return "上流が見つかりません"
            if state.dirty:
                return "未コミットの変更があります。先にコミットしてください"
            if self.is_dirty():
                return "保存されていない編集があります。先に保存・コミットしてください"
        return None

    def update_git_menu(self) -> None:
        """Git メニューを、作業ツリーのときだけ出す。項目は、押せるかどうかと、押せない理由のツールチップに合わせる。"""
        if self.git_menu_button is not None:
            self.git_menu_button.set_visibility(self.git_state.kind is GitKind.OK)
        for action, marker in self.GIT_MENU:
            entry = self.menu_entries[marker]
            reason = self.git_reason(action)
            entry.set_enabled(reason is None)
            tip = self.git_menu_tips.get(marker)
            if tip is None:
                with entry:
                    tip = ui.tooltip("")
                self.git_menu_tips[marker] = tip
            tip.set_text(reason or "")
            tip.set_visibility(reason is not None)

    def set_git_busy(self, busy: bool) -> None:
        self.git_busy = busy
        self.update_git_menu()

    def later(self, handler: Callable[[], object]) -> None:
        """処理を画面の直下のタイマーで始める(ダイアログが閉じても残る。同期の入口から、非同期の処理を始める)。"""
        with self.client:
            ui.timer(0, handler, once=True)

    def open_git_commit(self) -> None:
        """コミットのダイアログを開く(メニューとショートカットの入口)。できないときは、理由を通知する。"""
        reason = self.git_reason("commit")
        if reason is not None:
            ui.notify(reason, type="warning")
            return
        self.later(self.show_commit_dialog)

    async def show_commit_dialog(self) -> None:
        changes = await run.io_bound(self.read_changes, self.project_dir)
        if changes is None:  # アプリの終了中
            return
        if isinstance(changes, GitResult):
            ui.notify(changes.message, type="negative")
            return
        if not changes:
            ui.notify("コミットする変更がありません")
            return
        open_commit_dialog(
            changes,
            default_message,
            self.git_reason("push_after_commit"),
            self.is_dirty(),
            lambda names, message, push: self.later(
                lambda: self.run_commit(names, message, push)
            ),
        )

    async def run_commit(self, names: list[str], message: str, push: bool) -> None:
        """選んだファイルをコミットし、`push`ならプッシュする。終わったらチップを読み直す。"""
        if self.git_busy:
            return
        self.set_git_busy(True)
        try:
            result = await run.io_bound(
                self.commit_files, self.project_dir, names, message
            )
            if result is None:  # アプリの終了中
                return
            if not result.ok:
                ui.notify(result.message, type="negative")
                return
            ui.notify(f"コミットしました({result.detail})")
            if push:
                pushed = await run.io_bound(self.push_remote, self.project_dir)
                if pushed is None:
                    return
                if pushed.ok:
                    ui.notify(pushed.message)
                else:
                    ui.notify(
                        f"コミットしました。プッシュに失敗しました: {pushed.message}",
                        type="warning",
                    )
        finally:
            self.set_git_busy(False)
            self.request_git_refresh()

    def start_git_push(self) -> None:
        """プッシュを始める(メニューとショートカットの入口)。できないときは、理由を通知する。"""
        reason = self.git_reason("push")
        if reason is not None:
            ui.notify(reason, type="warning")
            return
        self.later(self.run_push)

    async def run_push(self) -> None:
        if self.git_busy:
            return
        self.set_git_busy(True)
        try:
            result = await run.io_bound(self.push_remote, self.project_dir)
            if result is None:
                return
            ui.notify(result.message, type="positive" if result.ok else "negative")
        finally:
            self.set_git_busy(False)
            self.request_git_refresh()

    def start_git_pull(self) -> None:
        """プルを始める(メニューとショートカットの入口)。できないときは、理由を通知する。"""
        reason = self.git_reason("pull")
        if reason is not None:
            ui.notify(reason, type="warning")
            return
        self.later(self.run_pull)

    async def run_pull(self) -> None:
        """fetch して、最新・早送り・マージのどれかを行う。終わったら、開いているプロジェクトを読み直す。"""
        if self.git_busy:
            return
        self.set_git_busy(True)
        reload_needed = False
        try:
            ops = self.pull_ops
            plan = await run.io_bound(ops.prepare, self.project_dir)
            if plan is None:  # アプリの終了中
                return
            if isinstance(plan, GitResult):
                ui.notify(plan.message, type="negative")
                return
            if plan.kind is PullKind.UP_TO_DATE:
                ui.notify("最新です")
                return
            if (
                self.is_dirty()
            ):  # 取得している間に編集された。読み直しで捨てないよう、始めない
                ui.notify(
                    "保存されていない編集があるため、取り込みを中止しました。先に保存・コミットしてください",
                    type="warning",
                )
                return
            if plan.kind is PullKind.FAST_FORWARD:
                done = await run.io_bound(ops.fast_forward, self.project_dir)
                if done is None:
                    return
                ui.notify(done.message, type="positive" if done.ok else "negative")
                reload_needed = done.ok
                return
            reload_needed = await self.pull_merge(plan.upstream)
        finally:
            self.set_git_busy(False)
            if reload_needed:
                self.reload_after_pull()
            self.request_git_refresh()

    async def pull_merge(self, upstream: str) -> bool:
        """マージを始め、ファイルごとに統合する(衝突は選ばせる)。取り込めたら True。失敗・中止は元に戻す。"""
        ops = self.pull_ops
        session = await run.io_bound(ops.start_merge, self.project_dir, upstream)
        if session is None:
            return False
        if isinstance(session, GitResult):
            ui.notify(session.message, type="negative")
            return False
        merged: dict[str, str] = {}
        notes: list[str] = []
        picked = 0
        try:
            for file in session.files:
                outcome = merge_files(file.name, file.base, file.ours, file.theirs)
                if outcome.conflicts:
                    choices = await self.ask_conflicts(file.name, outcome.conflicts)
                    if choices is None:
                        await self.abort_pull()
                        return False
                    picked += len(outcome.conflicts)
                    outcome = merge_files(
                        file.name, file.base, file.ours, file.theirs, choices
                    )
                merged[file.name] = outcome.text
                notes += outcome.notes
        except Exception as exc:  # ValueError(読めない・検証を通らない)以外でも、マージを途中のまま残さない
            await self.abort_pull(f"統合できませんでした: {exc}")
            return False
        done = await run.io_bound(ops.finish_merge, self.project_dir, session, merged)
        if done is None:
            return False
        if not done.ok:
            ui.notify(f"取り込めませんでした: {done.message}", type="negative")
            return False
        message = "取り込みました" + (f"(衝突 {picked} 件を選択)" if picked else "")
        ui.notify(message, type="positive")
        for note in notes:
            ui.notify(note, type="warning")
        return True

    async def abort_pull(self, reason: str | None = None) -> None:
        """マージを中止して元に戻す。戻せなかったときは、そう通知する(`reason`があれば、中止の理由として出す)。"""
        done = await run.io_bound(self.pull_ops.abort, self.project_dir)
        if done is None:  # アプリの終了中
            return
        if not done.ok:
            ui.notify(
                f"取り込みを中止できませんでした: {done.message}", type="negative"
            )
        elif reason is None:
            ui.notify("取り込みを中止しました")
        else:
            ui.notify(reason, type="negative")

    async def ask_conflicts(self, name: str, conflicts):
        """衝突ダイアログを開き、選択(中止なら None)を待つ。"""
        future = asyncio.get_running_loop().create_future()
        open_merge_conflict_dialog(
            name,
            conflicts,
            lambda choices: future.done() or future.set_result(choices),
            lambda: future.done() or future.set_result(None),
        )
        return await future

    def reload_after_pull(self) -> None:
        """プルで書き換わったかもしれないので、開いているプロジェクトを読み直す(未保存の編集はなかった)。"""
        self.files = {p.stem: p for p in list_project_files(self.project_dir)}
        self.file_select.set_options(sorted(self.files), value=self.current_name())
        name = self.current_name()
        if self.is_dirty():  # 取り込み中に編集された。読み直すと捨ててしまう
            ui.notify(
                "取り込み中に編集があったため、画面は読み直していません。保存すると取り込んだ内容を上書きします",
                type="warning",
            )
        elif name is not None and name in self.files:
            self.open_project(name)

    def request_git_refresh(self) -> None:
        """git の状態の読み直しを予約する(ダイアログが閉じても残るよう、タイマーは画面の直下に置く)。"""
        self.git_pending += 1
        with self.client:
            ui.timer(0, self.refresh_git, once=True)

    git_poll_seconds = GIT_POLL_SECONDS  # テストで差し替える(定期の読み直しを止める)

    def poll_git(self) -> None:
        """一定間隔で読み直す(外で`git init`したら現れ、`.git`を消したら消える)。実行中・読み込み中は見送る。"""
        if not self.git_busy and not self.git_pending:
            self.request_git_refresh()

    async def refresh_git(self) -> None:
        """git の状態を読んでチップを更新する。画面は止めない。あとから始めた読み込みがあれば、この結果は捨てる。"""
        self.git_generation += 1
        generation = self.git_generation
        try:
            state = await run.io_bound(self.read_git, self.project_dir)
        finally:
            self.git_pending = max(0, self.git_pending - 1)
        if state is None or generation != self.git_generation:  # None はアプリの終了中
            return
        self.git_state = state
        self.git_chip.refresh()
        self.update_git_menu()

    @ui.refreshable_method
    def debug_clock_chip(self) -> None:
        """デバッグ用に日時をずらしているときだけ出すチップ(`PROJECTAPP_TODAY`。`clock.py`)。進める設定では 1 分ごとに更新する。"""
        sim = clock.simulation()
        if sim is None:
            return
        text = f"DEBUG {clock.now():%Y-%m-%d %H:%M}" + (" 固定" if sim.frozen else "")
        ui.label(text).classes("app-debug-chip").tooltip(
            f"{clock.ENV_TODAY} で日時をずらしています。実際の日時: {datetime.now():%Y-%m-%d %H:%M}"
        ).mark("debug-clock")

    @ui.refreshable_method
    def git_chip(self) -> None:
        """ヘッダーの git の状態のチップ(読み取り専用。押すと読み直す)。作業ツリーでなければ出さない。"""
        text = describe(self.git_state)
        if not text:
            return
        chip = (
            ui.label(text)
            .classes("app-git-chip")
            .tooltip(tooltip(self.git_state))
            .mark("git-state")
        )
        chip.on("click", self.request_git_refresh)
        if self.git_state.error is not None:
            chip.classes("app-git-error")
        elif self.git_state.behind:
            chip.classes("app-git-behind")
        elif self.git_state.dirty:
            chip.classes("app-git-dirty")

    @ui.refreshable_method
    def title(self) -> None:
        if self.title_editing:
            with ui.row().classes("items-center gap-2 no-wrap"):
                field = (
                    ui.input(value=self.project.name)
                    .props("dense outlined autofocus")
                    .classes("app-title")
                    .style("min-width: 12rem")
                    .mark("title-input")
                )
                field.on("keydown.enter", lambda _: self.commit_title(field.value))
                field.on("keydown.escape", self.end_title_edit)
                field.on("blur", lambda _: self.commit_title(field.value))
                self.title_error = (
                    ui.label("")
                    .classes("text-negative text-caption")
                    .mark("title-error")
                )
        else:
            (
                ui.label(self.project.name)
                .classes("app-title")
                .tooltip("ダブルクリックで名前を変える")
                .mark("project-title")
                .on("dblclick", self.begin_title_edit)
            )
        if (
            self.origin is not None and self.origin in self.files
        ):  # 参照行から開いたときだけ
            ui.button(
                f"{self.origin}に戻る",
                icon="arrow_back",
                on_click=self.return_to_origin,
            ).props("flat dense no-caps size=sm").tooltip(
                "参照した元のプロジェクトに戻る"
            ).mark("back-to-origin")

    def begin_title_edit(self) -> None:
        self.title_editing = True
        self.title.refresh()

    def end_title_edit(self) -> None:
        self.title_editing = False
        self.title_error = None
        self.title.refresh()

    def commit_title(self, value: object) -> None:
        """タイトルの編集を確定する。名前が同じなら何もせず閉じ、不正なら入力を残してエラーを出す。"""
        if not self.title_editing:
            return  # Enter で閉じたあとの blur など
        new = str(value if value is not None else "").strip()
        if new == self.project.name:
            self.end_title_edit()
            return
        if message := validate_name(new, self.project_dir, new=True):
            if self.title_error is not None:
                self.title_error.set_text(message)
            return
        self.end_title_edit()
        count = (
            len(referrers_of(self.project_dir, self.project.name)) if self.path else 0
        )
        if count == 0:
            self.rename_project(new)
            return
        with self.client:
            open_confirm_dialog(
                f"「{self.project.name}」を「{new}」に変えますか?",
                lambda: self.rename_project(new),
                detail=f"{count} 件のプロジェクトの参照も、新しい名前へ書き換えます",
                confirm_label="名前を変える",
            )

    def rename_project(self, new: str) -> bool:
        """保存済みならファイル・メモ・参照元を新しい名前へ移し、保存前なら名前を変え、仮のメモがあれば移す。未保存の編集は未保存のまま残す。"""
        old = self.project.name
        was_dirty = self.is_dirty()
        if self.path is not None:
            if self.note_pane is not None:
                self.note_pane.flush()
            try:
                notes.rename_project(old, new)
            except FileExistsError:
                ui.notify(
                    "同じ名前のメモのフォルダが残っています。名前を変えませんでした",
                    type="negative",
                )
                return False
            except OSError as exc:
                ui.notify(
                    f"メモを移せなかったため、名前を変えませんでした: {exc}",
                    type="negative",
                )
                return False
            try:
                rename_project_files(self.project_dir, old, new)
            except FileExistsError:
                ui.notify("同じ名前のファイルがすでにあります", type="negative")
            except (ValueError, OSError) as exc:
                ui.notify(f"名前を変えられませんでした: {exc}", type="negative")
            else:
                self.path = self.project_dir / f"{new}.json"
                self.files.pop(old, None)
                self.files[new] = self.path
                self.file_select.set_options(sorted(self.files), value=new)
                self.project.name = new
                if not was_dirty:
                    self.mark_clean()
                self.reset_history()
                self.title.refresh()
                self.request_git_refresh()
                ui.notify("名前を変えました")
                return True
            try:
                notes.rename_project(new, old)  # ファイルが動かなかったので、メモも戻す
            except OSError:
                pass
            return False
        if self.note_pane is not None:
            self.note_pane.flush()
        try:
            notes.rename_project(old, new)  # 保存前でも、書いたメモは名前に付いてくる
        except FileExistsError:
            ui.notify(
                "同じ名前のメモのフォルダが残っています。名前を変えませんでした",
                type="negative",
            )
            return False
        except OSError as exc:
            ui.notify(
                f"メモを移せなかったため、名前を変えませんでした: {exc}",
                type="negative",
            )
            return False
        if self.staged_notes == old:
            self.staged_notes = new
        self.project.name = new
        self.title.refresh()
        return True

    @ui.refreshable_method
    def theme_menu(self) -> None:
        """ヘッダー右端のテーマのメニュー。ボタンの絵が今のテーマで、開いたメニューの選択中の項目が強調される。"""
        with (
            ui.button(icon=THEME_ICONS[self.theme], color=None)
            .props("flat round dense")
            .tooltip("テーマ")
            .mark("menu-theme")
        ):
            with ui.menu().classes("app-menu").mark("menu-theme-items"):
                for theme in THEMES:
                    item = self.menu_entry(
                        THEME_LABELS[theme],
                        THEME_ICONS[theme],
                        lambda t=theme: self.set_theme(t),
                        f"theme-{theme}",
                    )
                    if theme == self.theme:
                        item.props("active")
                ui.separator().mark("theme-separator")
                self.menu_entry(
                    CUSTOM_COLORS_LABEL,
                    "tune",
                    self.open_theme_dialog,
                    "theme-custom-settings",
                )

    def build_help_dialog(self) -> ui.dialog:
        """ショートカットヘルプのダイアログ(ヘルプメニューから開く)。"""
        with ui.dialog() as dialog, ui.card():
            ui.label("キー操作").classes("text-h6")
            for key, desc in help_entries():
                ui.label(f"{key}: {desc}")
            ui.label(
                "Ctrl/Cmd+クリック: タスクを選択に加える・外す(名前の欄。まとめは子も)"
            ).mark("help-bulk-click")
            ui.label(
                "Shift+クリック: 最後に選んだ行との間を選ぶ。ESC か選択バーの解除で解除"
            ).mark("help-bulk-range")
            ui.button("閉じる", on_click=dialog.close)
        return dialog
