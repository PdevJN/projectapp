"""全体の設定のダイアログ(全プロジェクト共通の値)。画面の倍率・既定の倍率・今日の線の色・警告の色(要望 115・143)、
下部パネルを開くときの比率、会計年度の開始月、保存するときの履歴の残し方。"""

from collections.abc import Callable
from dataclasses import dataclass, replace

from nicegui import ui
from nicegui.events import ValueChangeEventArguments

from projectapp.config import (
    MAX_OPEN_RATIO,
    MAX_ZOOM_PERCENT,
    MIN_OPEN_RATIO,
    MIN_ZOOM_PERCENT,
    OPEN_RATIO_STEP,
    ZOOM_STEP_PERCENT,
)
from projectapp.forms import disposable
from projectapp.theme import normalize_hex
from projectapp.theme_dialog import color_field
from projectapp.history_log import (
    MAX_DETAIL_DAYS,
    MAX_MAX_EVENTS,
    MIN_DETAIL_DAYS,
    MIN_MAX_EVENTS,
    HistoryKeep,
)


FISCAL_MONTH_OPTIONS = {month: f"{month}月" for month in range(1, 13)}


@dataclass(frozen=True)
class GlobalSettings:
    """ダイアログで扱う値。色の None は既定の色。"""

    zoom: int
    default_zoom: int
    today_color: str | None
    warning_color: str | None
    open_ratio: int
    keep: HistoryKeep
    fiscal_month: int


def zoom_slider(label: str, value: int, marker: str) -> ui.slider:
    ui.label(label).classes("text-caption")
    return (
        ui.slider(
            min=MIN_ZOOM_PERCENT,
            max=MAX_ZOOM_PERCENT,
            step=ZOOM_STEP_PERCENT,
            value=value,
        )
        .props("label-always")
        .classes("mt-8")  # 値の吹き出しが上の説明と重ならないよう空ける
        .mark(marker)
    )


def open_global_settings_dialog(
    initial: GlobalSettings,
    on_preview: Callable[[GlobalSettings], object],
    on_apply: Callable[[GlobalSettings], bool],
    on_cancel: Callable[[], object],
) -> ui.slider:
    """動かすとすぐ反映し(プレビュー)、`適用`で保存。適用せずに閉じたら`on_cancel`で元に戻す。
    今の倍率のスライダーを返す(開いている間にキーで倍率を変えたとき、呼び出し側が値を映す)。"""
    applied = False
    values = initial
    invalid: set[str] = set()  # 不正な値の色の欄
    with disposable(ui.dialog()) as dialog, ui.card().classes("w-[26rem] max-w-full"):
        ui.label("全体の設定").classes("text-h6")
        ui.label("表示").classes("text-subtitle2")

        def update(**fields: object) -> None:
            nonlocal values
            values = replace(values, **fields)  # type: ignore[arg-type]

        current_zoom = zoom_slider(
            "画面の倍率(%)", initial.zoom, "global-settings-zoom"
        )
        # 値は動かすたびに覚え、画面への反映はつまみを離したとき(動かす最中に倍率が変わると、つまみがずれる)
        current_zoom.on_value_change(lambda e: update(zoom=int(e.value)))
        current_zoom.on("change", lambda _: on_preview(values))
        default_zoom = zoom_slider(
            "既定の倍率(%)", initial.default_zoom, "global-settings-default-zoom"
        )
        default_zoom.on_value_change(lambda e: update(default_zoom=int(e.value)))
        ui.label(
            "既定の倍率は、倍率を保存していないときと、Ctrl/Cmd+0 を押したときに使います"
        ).classes("text-caption text-grey")

        def color_row(key: str, label: str, prefix: str, hint: str) -> None:
            def edit(value: str | None) -> None:
                text = (value or "").strip()
                color = normalize_hex(text)
                if color is None and text:
                    invalid.add(key)
                else:
                    invalid.discard(key)
                    update(**{key: color})
                    on_preview(values)
                apply_button.set_enabled(not invalid)

            with ui.row().classes("w-full items-center no-wrap"):
                field = color_field(
                    label,
                    getattr(initial, key) or "",
                    edit,
                    f"{prefix}-color",
                    allow_empty=True,
                ).classes("grow")
                ui.button("既定に戻す", on_click=lambda: field.set_value("")).props(
                    "flat dense no-caps"
                ).mark(f"{prefix}-reset")
            ui.label(hint).classes("text-caption text-grey")

        color_row(
            "today_color",
            "今日の線の色",
            "today",
            "空欄は既定の色(ライトは赤、ダークは明るい赤)です",
        )
        color_row(
            "warning_color",
            "警告の色",
            "warning",
            "空欄は既定の色(黄)です。警告のタスクの行と名前の欄の背景に、薄く重ねます",
        )
        ui.separator()
        ui.label("下部パネルを開くときの、ガントチャートの割合").classes("text-caption")

        def change(event: ValueChangeEventArguments) -> None:
            update(open_ratio=int(event.value))
            on_preview(values)

        ui.slider(
            min=MIN_OPEN_RATIO,
            max=MAX_OPEN_RATIO,
            step=OPEN_RATIO_STEP,
            value=initial.open_ratio,
            on_change=change,
        ).props("label-always").classes(
            "mt-8"
        ).mark(  # 値の吹き出しが上の説明と重ならないよう空ける
            "global-settings-ratio"
        )
        ui.label(
            "タスクを選んで下部パネルが畳まれているとき、この割合で開きます(下は残り)"
        ).classes("text-caption text-grey")
        ui.separator()

        def set_fiscal(event: ValueChangeEventArguments) -> None:
            if event.value is not None:
                update(fiscal_month=int(event.value))

        ui.select(
            FISCAL_MONTH_OPTIONS,
            label="会計年度の開始月",
            value=initial.fiscal_month,
            on_change=set_fiscal,
        ).classes("w-full").mark("global-settings-fiscal-month")
        ui.label(
            "ガントチャートの`四半期`の区切りと、年度の呼び方に使います(10 月始まりなら 2026-10〜2027-09 が 2026 年度)"
        ).classes("text-caption text-grey")
        ui.separator()
        ui.label("保存するときの履歴の残し方").classes("text-caption")

        def set_days(event: ValueChangeEventArguments) -> None:
            if event.value is not None:
                update(keep=HistoryKeep(int(event.value), values.keep.max_events))

        def set_max(event: ValueChangeEventArguments) -> None:
            if event.value is not None:
                update(keep=HistoryKeep(values.keep.days, int(event.value)))

        ui.number(
            "細かい履歴を残す日数",
            value=initial.keep.days,
            format="%d",
            on_change=set_days,
        ).classes("w-full").mark("global-settings-history-days")
        ui.number(
            "履歴の件数の上限",
            value=initial.keep.max_events,
            format="%d",
            on_change=set_max,
        ).classes("w-full").mark("global-settings-history-max")
        ui.label(
            f"残す日数より古い履歴は、保存のときに日ごとにまとめます({MIN_DETAIL_DAYS}〜{MAX_DETAIL_DAYS} 日)。"
            f"件数が上限({MIN_MAX_EVENTS}〜{MAX_MAX_EVENTS})を超えたら、古い日から捨てます。"
        ).classes("text-caption text-grey")

        def apply() -> None:
            nonlocal applied
            if on_apply(values):
                applied = True
                dialog.close()

        with ui.row().classes("w-full justify-end"):
            ui.button("キャンセル", on_click=dialog.close).props("flat no-caps").mark(
                "global-settings-cancel"
            )
            apply_button = (
                ui.button("適用", on_click=apply)
                .props("no-caps")
                .mark("global-settings-apply")
            )
        dialog.on_value_change(lambda e: None if e.value or applied else on_cancel())
    dialog.open()
    return current_zoom
