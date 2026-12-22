from pathlib import Path

import pytest
from nicegui import ui
from nicegui.testing import User

from projectapp import config
from projectapp.history_log import HistoryKeep
from projectapp.theme import today_color_js, warning_color_js
from projectapp.views import MainView, zoom_js
from projectapp.calendar import save_cache
from test_views import make_view


async def open_view(user: User, tmp_path: Path) -> MainView:
    save_cache({}, tmp_path)
    views: list[MainView] = []
    make_view(tmp_path, views)
    await user.open("/")
    return views[0]


def marker_order(view: MainView) -> list[str]:
    """ヘッダーの子要素のマーカーを、左から順に返す。"""
    return [
        marker
        for element in view.header_box.descendants()
        for marker in element._markers
    ]


async def test_the_header_has_a_settings_button_left_of_the_theme_button(
    user: User, tmp_path: Path
) -> None:
    view = await open_view(user, tmp_path)
    await user.should_see(marker="open-global-settings")
    order = marker_order(view)
    assert order.index("open-folder") < order.index("open-global-settings")
    assert order.index("open-global-settings") < order.index("menu-theme")


async def test_the_dialog_slider_previews_applies_and_saves(
    user: User, tmp_path: Path
) -> None:
    view = await open_view(user, tmp_path)
    user.find(marker="open-global-settings").click()
    user.find(marker="global-settings-ratio").elements.pop().set_value(80)
    assert view.gantt.open_ratio == 80  # すぐ反映
    user.find(marker="global-settings-apply").click()
    assert config.load_open_ratio(tmp_path) == 80
    assert view.open_ratio == 80


async def test_cancelling_the_dialog_restores_the_open_ratio(
    user: User, tmp_path: Path
) -> None:
    view = await open_view(user, tmp_path)
    user.find(marker="open-global-settings").click()
    user.find(marker="global-settings-ratio").elements.pop().set_value(85)
    user.find(marker="global-settings-cancel").click()
    assert view.gantt.open_ratio == 70
    assert config.load_open_ratio(tmp_path) == 70


async def test_an_open_panel_follows_the_slider_preview_and_cancel_restores_it(
    user: User, tmp_path: Path
) -> None:
    config.save_main_split(70, tmp_path)
    view = await open_view(user, tmp_path)
    user.find(marker="open-global-settings").click()
    user.find(marker="global-settings-ratio").elements.pop().set_value(85)
    assert view.gantt.splitter.value == 85
    user.find(marker="global-settings-cancel").click()
    assert view.gantt.splitter.value == 70


async def test_a_folded_panel_stays_folded_while_the_slider_moves(
    user: User, tmp_path: Path
) -> None:
    view = await open_view(user, tmp_path)
    user.find(marker="open-global-settings").click()
    user.find(marker="global-settings-ratio").elements.pop().set_value(85)
    assert view.gantt.splitter.value == 100


async def test_the_split_is_restored_at_start_and_saved_on_flush(
    user: User, tmp_path: Path
) -> None:
    config.save_main_split(60, tmp_path)
    view = await open_view(user, tmp_path)
    assert view.gantt.splitter.value == 60
    view.set_main_split(45)
    view.flush_main_split()
    assert config.load_main_split(tmp_path) == 45


async def test_flush_with_nothing_pending_writes_nothing(
    user: User, tmp_path: Path
) -> None:
    view = await open_view(user, tmp_path)
    view.flush_main_split()
    assert "main_split" not in config.read_config(tmp_path)


async def test_applying_with_an_open_panel_also_saves_the_new_split(
    user: User, tmp_path: Path
) -> None:
    config.save_main_split(70, tmp_path)
    view = await open_view(user, tmp_path)
    user.find(marker="open-global-settings").click()
    user.find(marker="global-settings-ratio").elements.pop().set_value(85)
    user.find(marker="global-settings-apply").click()
    view.flush_main_split()
    assert config.load_main_split(tmp_path) == 85  # 次回起動でも今の位置で復元される


async def test_the_dialog_shows_the_history_keep_and_applies_and_saves_it(
    user: User, tmp_path: Path
) -> None:
    view = await open_view(user, tmp_path)
    user.find(marker="open-global-settings").click()
    await user.should_see(marker="global-settings-history-days")
    days = user.find(marker="global-settings-history-days").elements.pop()
    maximum = user.find(marker="global-settings-history-max").elements.pop()
    assert days.value == 90 and maximum.value == 50_000
    days.set_value(30)
    maximum.set_value(20_000)
    user.find(marker="global-settings-apply").click()
    assert config.load_history_keep(tmp_path) == HistoryKeep(30, 20_000)
    assert view.history_keep == HistoryKeep(30, 20_000)


async def test_cancelling_does_not_save_the_history_keep(
    user: User, tmp_path: Path
) -> None:
    view = await open_view(user, tmp_path)
    user.find(marker="open-global-settings").click()
    await user.should_see(marker="global-settings-history-days")
    user.find(marker="global-settings-history-days").elements.pop().set_value(30)
    user.find(marker="global-settings-cancel").click()
    assert config.load_history_keep(tmp_path) == HistoryKeep(90, 50_000)
    assert view.history_keep == HistoryKeep(90, 50_000)


async def test_out_of_range_values_are_clamped_when_applied(
    user: User, tmp_path: Path
) -> None:
    view = await open_view(user, tmp_path)
    user.find(marker="open-global-settings").click()
    await user.should_see(marker="global-settings-history-days")
    user.find(marker="global-settings-history-days").elements.pop().set_value(1)
    user.find(marker="global-settings-history-max").elements.pop().set_value(10**9)
    user.find(marker="global-settings-apply").click()
    assert view.history_keep == HistoryKeep(7, 1_000_000)


async def test_the_fiscal_start_month_is_saved_and_redraws_the_quarters(
    user: User, tmp_path: Path
) -> None:
    from projectapp.timeline import Scale

    view = await open_view(user, tmp_path)
    assert view.fiscal_start_month == 10 and view.gantt.fiscal_start_month == 10
    view.gantt.set_scale(Scale.QUARTER)
    user.find(marker="open-global-settings").click()
    user.find(marker="global-settings-fiscal-month").elements.pop().set_value(4)
    user.find(marker="global-settings-apply").click()
    assert config.load_fiscal_start_month(tmp_path) == 4
    assert view.fiscal_start_month == 4 and view.gantt.fiscal_start_month == 4


# --- 表示: 倍率・既定の倍率・今日の線の色・警告の色(要望 115・143) ---


async def open_display_view(
    user: User, tmp_path: Path, zoom: int = 100
) -> tuple[MainView, list[str]]:
    """`run_js`を記録する画面を開き、全体の設定のダイアログを開く。"""
    from projectapp.calendar import save_cache
    from test_views import make_transport

    config.save_zoom(zoom, tmp_path)
    save_cache({}, tmp_path)
    views: list[MainView] = []
    calls: list[str] = []

    @ui.page("/")
    def index() -> None:
        view = MainView(tmp_path, make_transport(200, []))
        view.run_js = lambda script, **_: calls.append(script)
        views.append(view)
        view.build()

    await user.open("/")
    user.find(marker="open-global-settings").click()
    await user.should_see(marker="global-settings-zoom")
    return views[0], calls


def slider(user: User, marker: str) -> ui.slider:
    return user.find(marker=marker).elements.pop()  # type: ignore[return-value]


def field(user: User, marker: str) -> ui.input:
    return user.find(marker=marker).elements.pop()  # type: ignore[return-value]


def apply_enabled(user: User) -> bool:
    return user.find(marker="global-settings-apply").elements.pop().enabled


async def test_the_display_items_start_with_the_saved_values(
    user: User, tmp_path: Path
) -> None:
    config.save_default_zoom(90, tmp_path)
    config.save_today_color("#1e88e5", tmp_path)
    await open_display_view(user, tmp_path, zoom=130)
    assert slider(user, "global-settings-zoom").value == 130
    assert slider(user, "global-settings-default-zoom").value == 90
    assert field(user, "today-color").value == "#1e88e5"
    assert not field(user, "warning-color").value


async def test_the_zoom_previews_on_release_and_apply_saves_it(
    user: User, tmp_path: Path
) -> None:
    view, calls = await open_display_view(user, tmp_path)
    user.find(marker="global-settings-zoom").elements.pop().set_value(150)
    assert view.zoom == 100  # 動かしている最中は変えない
    user.find(marker="global-settings-zoom").trigger("change")  # つまみを離した
    assert view.zoom == 150 and zoom_js(150) in calls
    assert config.load_zoom(tmp_path) == 100  # 保存は適用のとき
    user.find(marker="global-settings-apply").click()
    assert config.load_zoom(tmp_path) == 150 and view.zoom == 150


async def test_cancel_restores_the_zoom_and_the_colors(
    user: User, tmp_path: Path
) -> None:
    view, calls = await open_display_view(user, tmp_path)
    user.find(marker="global-settings-zoom").elements.pop().set_value(150)
    user.find(marker="global-settings-zoom").trigger("change")
    field(user, "today-color").set_value("#1E88E5")
    assert today_color_js("#1e88e5") in calls
    count = len(calls)
    user.find(marker="global-settings-cancel").click()
    assert view.zoom == 100
    assert zoom_js(100) in calls[count:]
    assert today_color_js(None) in calls[count:]  # 保存済み(既定)の色へ戻す
    assert view.today_color is None and config.load_today_color(tmp_path) is None
    assert config.load_zoom(tmp_path) == 100


async def test_the_default_zoom_is_saved_and_used_by_ctrl_0(
    user: User, tmp_path: Path
) -> None:
    from test_views import key_event

    view, _ = await open_display_view(user, tmp_path)
    slider(user, "global-settings-default-zoom").set_value(80)
    user.find(marker="global-settings-apply").click()
    assert config.load_default_zoom(tmp_path) == 80 and view.default_zoom == 80
    view.on_key(key_event("0", ctrl=True))
    assert view.zoom == 80


async def test_the_colors_preview_and_apply_saves_them(
    user: User, tmp_path: Path
) -> None:
    view, calls = await open_display_view(user, tmp_path)
    field(user, "today-color").set_value("#1E88E5")
    field(user, "warning-color").set_value("#FDD835")
    assert today_color_js("#1e88e5") in calls
    assert warning_color_js("#fdd835") in calls
    user.find(marker="global-settings-apply").click()
    assert (view.today_color, view.warning_color) == ("#1e88e5", "#fdd835")
    assert config.load_today_color(tmp_path) == "#1e88e5"
    assert config.load_warning_color(tmp_path) == "#fdd835"


async def test_reset_empties_a_color_and_apply_returns_it_to_the_default(
    user: User, tmp_path: Path
) -> None:
    config.save_warning_color("#fdd835", tmp_path)
    view, _ = await open_display_view(user, tmp_path)
    user.find(marker="warning-reset").click()
    assert not field(user, "warning-color").value
    user.find(marker="global-settings-apply").click()
    assert view.warning_color is None and config.load_warning_color(tmp_path) is None


async def test_an_invalid_color_disables_apply_until_it_is_fixed(
    user: User, tmp_path: Path
) -> None:
    _, calls = await open_display_view(user, tmp_path)
    field(user, "today-color").set_value("#1e88e5")
    count = len(calls)
    for bad in ("#fff", "red", "#1e88e5ff"):
        field(user, "today-color").set_value(bad)
        assert not apply_enabled(user)
    assert len(calls) == count  # 不正な値は画面に映さない
    field(user, "warning-color").set_value("bad")
    field(user, "today-color").set_value("#336699")
    assert not apply_enabled(user)  # 警告の色がまだ不正
    field(user, "warning-color").set_value("")
    assert apply_enabled(user)


async def test_ctrl_plus_while_open_moves_the_slider_without_saving(
    user: User, tmp_path: Path
) -> None:
    from test_views import key_event

    view, _ = await open_display_view(user, tmp_path)
    view.on_key(key_event("=", ctrl=True))
    assert view.zoom == 110
    assert slider(user, "global-settings-zoom").value == 110
    assert config.load_zoom(tmp_path) == 100  # 開いている間は保存しない
    user.find(marker="global-settings-cancel").click()
    assert view.zoom == 100


async def test_ctrl_plus_after_closing_saves_again(user: User, tmp_path: Path) -> None:
    from test_views import key_event

    view, _ = await open_display_view(user, tmp_path)
    user.find(marker="global-settings-apply").click()
    view.on_key(key_event("=", ctrl=True))
    assert config.load_zoom(tmp_path) == 110


async def test_a_failed_save_keeps_the_dialog_open_and_the_saved_values(
    user: User, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_: object, **__: object) -> None:
        raise OSError("読み取り専用")

    monkeypatch.setattr("projectapp.views.save_default_zoom", fail)
    view, _ = await open_display_view(user, tmp_path)
    field(user, "today-color").set_value("#1e88e5")
    user.find(marker="global-settings-apply").click()
    await user.should_see("全体の設定を保存できませんでした")
    assert view.today_color is None
    await user.should_see(marker="global-settings-apply")  # 開いたまま
