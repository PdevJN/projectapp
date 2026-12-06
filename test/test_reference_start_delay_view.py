"""参照行の着工遅れのチップ(要望 167)。"""

from dataclasses import replace
from datetime import date, datetime

from nicegui import ui
from nicegui.testing import User

from projectapp.gantt import GanttChart, ViewOptions
from projectapp.models import (
    DelayKind,
    Project,
    RefStartDelay,
    ReferenceMode,
    ReferenceValue,
    StartDelayStyle,
    Task,
    TaskKind,
)
from projectapp.reference import Reference
from test_gantt import Recorder, tooltips_targeting

VALUE = ReferenceValue(
    planned_start=datetime(2026, 10, 5, 9),
    planned_end=datetime(2026, 10, 16, 17),
    progress=45,
    warned=1,
    start_delays=(
        RefStartDelay(DelayKind.UNSTARTED, 5, "設計レビュー"),
        RefStartDelay(DelayKind.STOP, 4, "移行\n第 2 期"),
    ),
)
MARK = "ref-start-delay-top-0"


def mount(
    value: ReferenceValue,
    *,
    mode: ReferenceMode = ReferenceMode.LIVE,
    options: ViewOptions | None = None,
    **settings: object,
) -> None:
    ref = Task("基盤開発", id="ref", kind=TaskKind.REFERENCE, ref_project="基盤")
    project = Project(
        "p",
        base_date=date(2026, 10, 1),
        reference_mode=mode,
        tasks=[ref],
        **settings,  # type: ignore[arg-type]
    )
    refs = {"ref": Reference(value, "", mode)}

    @ui.page("/")
    def index() -> None:
        chart = GanttChart(
            project,
            {},
            Recorder().actions,
            now=lambda: datetime(2026, 10, 8),
            references=lambda: refs,
        )
        if options is not None:
            chart.options = options
        chart.build()


async def test_the_chip_counts_the_delays_with_a_tip(user: User) -> None:
    mount(VALUE)
    await user.open("/")
    await user.should_see("着工遅れ 2件")
    chip = user.find(marker=MARK).elements.pop()
    assert "#7e57c2" in chip._style["background"]  # 参照元の設定の色(既定は紫)
    tip = tooltips_targeting(chip)[0]
    assert tip.split("\n")[:2] == ["未着手 1・停止 1", "未着手 +5日 設計レビュー"]
    assert "移行\n第 2 期" in tip  # 改行を含む名前でも落ちない


async def test_a_snapshot_shows_the_saved_delays(user: User) -> None:
    mount(replace(VALUE, taken_at=datetime(2026, 10, 7)), mode=ReferenceMode.SNAPSHOT)
    await user.open("/")
    await user.should_see("着工遅れ 2件")


async def test_the_chip_uses_the_referring_projects_color(user: User) -> None:
    mount(VALUE, start_delay_color="#00897b")
    await user.open("/")
    await user.should_see(marker=MARK)
    assert "#00897b" in user.find(marker=MARK).elements.pop()._style["background"]


async def test_chip_only_style_still_shows_it(user: User) -> None:
    mount(VALUE, start_delay_style=StartDelayStyle.CHIP)
    await user.open("/")
    await user.should_see(marker=MARK)


async def test_hidden_when_turned_off(user: User) -> None:
    mount(VALUE, start_delay_enabled=False)
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    await user.should_not_see(marker=MARK)


async def test_hidden_for_band_only(user: User) -> None:
    mount(VALUE, start_delay_style=StartDelayStyle.BAND)
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    await user.should_not_see(marker=MARK)


async def test_band_only_keeps_the_band_tip_line(user: User) -> None:
    """帯だけ: チップは出さないが、参照行の帯のホバーの行は残す(参照行には帯がないため)。"""
    mount(VALUE, start_delay_style=StartDelayStyle.BAND)
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    tip = tooltips_targeting(user.find(marker="bar-top-0").elements.pop())[0]
    assert "着工遅れ 2 件" in tip.split("\n")


async def test_turned_off_has_no_band_tip_line(user: User) -> None:
    mount(VALUE, start_delay_enabled=False)
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    tip = tooltips_targeting(user.find(marker="bar-top-0").elements.pop())[0]
    assert "着工遅れ" not in tip


async def test_hidden_without_delays(user: User) -> None:
    mount(replace(VALUE, start_delays=()))
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    await user.should_not_see(marker=MARK)
    tip = tooltips_targeting(user.find(marker="bar-top-0").elements.pop())[0]
    assert "着工遅れ" not in tip


async def test_hidden_in_the_preview(user: User) -> None:
    mount(VALUE, options=ViewOptions(read_only=True))
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    await user.should_not_see(marker=MARK)


async def test_missing_reference_has_no_chip(user: User) -> None:
    ref = Task("基盤開発", id="ref", kind=TaskKind.REFERENCE, ref_project="基盤")
    project = Project("p", base_date=date(2026, 10, 1), tasks=[ref])
    refs = {"ref": Reference(None, "見つかりません")}

    @ui.page("/")
    def index() -> None:
        GanttChart(
            project,
            {},
            Recorder().actions,
            now=lambda: datetime(2026, 10, 8),
            references=lambda: refs,
        ).build()

    await user.open("/")
    await user.should_see("(参照先が見つかりません)")
    await user.should_not_see(marker=MARK)


async def test_shown_even_when_alerts_are_off(user: User) -> None:
    mount(VALUE, options=ViewOptions(show_alerts=False))
    await user.open("/")
    await user.should_see(marker=MARK)
    await user.should_not_see(marker="ref-warning-top-0")


async def test_the_band_tip_has_a_count_line(user: User) -> None:
    mount(VALUE)
    await user.open("/")
    await user.should_see(marker="bar-top-0")
    lines = tooltips_targeting(user.find(marker="bar-top-0").elements.pop())[0].split(
        "\n"
    )
    assert lines[lines.index("警告 1 件") + 1] == "着工遅れ 2 件"
