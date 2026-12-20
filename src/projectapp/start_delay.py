"""着工遅れ・停止の判定(要望 161)。NiceGUI に依存しない。

日付で比べ、時刻は見ない。日数は稼働日で数える。担当者がいるタスクは、その日の担当(週ごと・日ごとを含む)の
誰か 1 人でも稼働する日を稼働日とし(個人の稼働日の上書き・休みを反映)、いなければ全体の稼働日
(土日・祝日・休みのイベント)で数える(要望 162)。結果は保存せず、表示のたびに算出する。
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from projectapp.models import (
    DelayKind,
    Project,
    RefStartDelay,
    Status,
    Task,
    TaskKind,
)
from projectapp.timeline import Schedule, crew_on, effective_start, is_workday
from projectapp.workdays import work_day_map

FILL_PERCENT = 35  # 帯の塗りの濃さ(色の何%を、透明に混ぜるか)
CHIP_STYLE = (
    "border-radius: 8px; padding: 0 6px; font-size: 11px;"
    " white-space: nowrap; flex: 0 0 auto"
)
LIGHT_TEXT, DARK_TEXT = "#fff", "#212121"  # チップの文字色の候補


def _luminance(color: str) -> float:
    """WCAG の相対輝度(#rrggbb)。"""

    def channel(value: int) -> float:
        c = value / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(int(color[i : i + 2], 16)) for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: float, b: float) -> float:
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def chip_text_color(color: str) -> str:
    """チップの文字色(要望 174)。白と濃い灰色のうち、地の色とのコントラスト比が高いほう。読めない値は白。"""
    try:
        back = _luminance(color)
    except ValueError:
        return LIGHT_TEXT
    light = _contrast(back, _luminance("#ffffff"))
    dark = _contrast(back, _luminance(DARK_TEXT))
    return LIGHT_TEXT if light >= dark else DARK_TEXT


def band_style(color: str) -> str:
    """帯の塗りと枠(位置と大きさは除く)。半透明の塗りと点線の枠で、斜線は使わない(割り当て超過の縞と区別する)。
    ガントチャートと設定の見本(要望 174)で共有する。"""
    return (
        f"background: color-mix(in srgb, {color} {FILL_PERCENT}%, transparent);"
        f" border: 1.5px dashed {color}; box-sizing: border-box; border-radius: 3px"
    )


def chip_style(color: str) -> str:
    """チップの見た目。ガントチャートと設定の見本(要望 174)で共有する。文字色は地の色に合わせて選ぶ。"""
    return f"color: {chip_text_color(color)}; {CHIP_STYLE}; background: {color}"


@dataclass(frozen=True)
class StartDelay:
    kind: DelayKind
    since: datetime  # 帯の始まり
    until: datetime  # 帯の終わり
    days: int  # 稼働日数(上限を超えたときは上限の値)
    ongoing: bool = False  # until が今(まだ続いている)か
    capped: bool = False  # 日数の上限を超えたか(要望 166)。表示は`n+日`


def days_text(days: int, capped: bool) -> str:
    """日数の表記。上限を超えたものは`365+`。"""
    return f"{days}+" if capped else str(days)


def workday_rule(
    task: Task, project: Project, holidays: dict[date, str], start: date
) -> Callable[[date], bool]:
    """日付が、このタスクの稼働日か。その日の担当の誰かが稼働すれば稼働日。担当者がいない・メンバー表にいない名前は全体の稼働日。
    `start`は実効の開始の日(週ごとの担当の週の起点)。"""
    overrides = {m.name: work_day_map(m.work_days) for m in project.members}

    def is_open(day: date) -> bool:
        crew = crew_on(task, start, day)
        if not crew:
            return is_workday(day, holidays)
        return any(is_workday(day, holidays, overrides.get(a.name)) for a in crew)

    return is_open


def missed_workdays(
    first: date,
    last: date,
    is_open: Callable[[date], bool],
    *,
    include_first: bool,
    include_last: bool,
    limit: int = 0,
) -> int:
    """first から last までの稼働日の数。端の日を数えるかは引数で決める。last が first より前なら 0。
    limit(1 以上)があれば、limit を超えた時点で数えるのをやめ、limit + 1 を返す(要望 166)。"""
    if last < first:
        return 0
    total = 0
    current = first
    while current <= last:
        edge = (current == first and not include_first) or (
            current == last and not include_last
        )
        if not edge and is_open(current):
            total += 1
            if limit and total > limit:
                return total
        current += timedelta(days=1)
    return total


def start_delays(
    task: Task,
    project: Project,
    holidays: dict[date, str],
    schedule: Schedule,
    now: datetime,
) -> list[StartDelay]:
    """タスクの着工遅れ・停止。猶予日数(`project.start_delay_grace`)を超えたものだけ。
    先頭は着工か未着手(あれば 1 つ)、続けて停止(実績の区間の順)。対象外(通常タスク以外・開始が決まらない)は空。"""
    if task.kind is not TaskKind.NORMAL:
        return []
    planned = effective_start(task, project, holidays, schedule)
    if planned is None:
        return []
    grace = project.start_delay_grace
    cap = project.start_delay_cap
    is_open = workday_rule(task, project, holidays, planned.date())
    found: list[StartDelay] = []

    def count(first: date, last: date, include_first: bool) -> int:
        return missed_workdays(
            first,
            last,
            is_open,
            include_first=include_first,
            include_last=False,
            limit=max(cap, grace)
            if cap
            else 0,  # 猶予が上限より大きくても、猶予との比較は正しく
        )

    def add(
        kind: DelayKind, since: datetime, until: datetime, days: int, ongoing: bool
    ) -> None:
        if days <= grace:
            return
        capped = bool(cap) and days > cap
        found.append(
            StartDelay(kind, since, until, cap if capped else days, ongoing, capped)
        )

    actuals = task.actuals
    if actuals:
        began = min(
            a.start for a in actuals
        )  # 手で編集したファイルは逆順もありうるので、一番早い開始
        add(
            DelayKind.START,
            planned,
            began,
            count(planned.date(), began.date(), True),
            False,
        )
    elif task.status is Status.NOT_STARTED:
        add(
            DelayKind.UNSTARTED,
            planned,
            now,
            count(planned.date(), now.date(), True),
            True,
        )
    for before, after in zip(actuals, actuals[1:]):
        if before.end is None or after.start <= before.end:
            continue  # 進行中の区間の後ろ・重なり・逆順(手で編集したファイル)は、停止にしない
        add(
            DelayKind.STOP,
            before.end,
            after.start,
            count(before.end.date(), after.start.date(), False),
            False,
        )
    if actuals and task.status is Status.PAUSED and actuals[-1].end is not None:
        ended = actuals[-1].end
        if now > ended:
            add(
                DelayKind.STOP, ended, now, count(ended.date(), now.date(), False), True
            )
    return found


def _moment(value: datetime) -> str:
    return value.strftime("%m/%d %H:%M")


def chip_texts(delays: list[StartDelay]) -> list[tuple[DelayKind, str, str]]:
    """名前の欄のチップ(種類・文言・ホバー)。停止は複数あっても 1 つにまとめ、日数は合計、ホバーは区間ごとに 1 行。"""
    chips: list[tuple[DelayKind, str, str]] = []
    stops = [d for d in delays if d.kind is DelayKind.STOP]
    for delay in delays:
        if delay.kind is DelayKind.START:
            chips.append(
                (
                    delay.kind,
                    f"着工 +{days_text(delay.days, delay.capped)}日",
                    f"予定の開始 {delay.since.strftime('%m/%d')} → 着工 {_moment(delay.until)}",
                )
            )
        elif delay.kind is DelayKind.UNSTARTED:
            chips.append(
                (
                    delay.kind,
                    f"未着手 +{days_text(delay.days, delay.capped)}日",
                    f"予定の開始 {delay.since.strftime('%m/%d')} を過ぎても着手していません",
                )
            )
    if stops:
        lines = [
            f"{_moment(s.since)} 〜 {'(今)' if s.ongoing else _moment(s.until)}({days_text(s.days, s.capped)}日)"
            for s in stops
        ]
        total = days_text(sum(s.days for s in stops), any(s.capped for s in stops))
        chips.append((DelayKind.STOP, f"停止 +{total}日", "\n".join(lines)))
    return chips


REFERENCE_TIP_ROWS = 10  # 参照行のホバーに 1 件ずつ出す数。超えた分は「ほか n 件」
DELAY_LABELS = {DelayKind.UNSTARTED: "未着手", DelayKind.STOP: "停止"}


def reference_delay_tip(delays: Sequence[RefStartDelay]) -> str:
    """参照行の`着工遅れ n件`のホバー(要望 167)。内訳(0 の種類は書かない)、続けて 1 件 1 行。"""
    breakdown = "・".join(
        f"{label} {count}"
        for kind, label in DELAY_LABELS.items()
        if (count := sum(1 for d in delays if d.kind is kind))
    )
    lines = [breakdown] + [
        f"{DELAY_LABELS.get(d.kind, d.kind.value)} +{days_text(d.days, d.capped)}日 {d.task}"
        for d in delays[:REFERENCE_TIP_ROWS]
    ]
    if len(delays) > REFERENCE_TIP_ROWS:
        lines.append(f"ほか {len(delays) - REFERENCE_TIP_ROWS} 件")
    return "\n".join(lines)


RESCHEDULE_LOOKAHEAD = 366  # 次の稼働日を探す日数の上限


def reschedule_target(
    project: Project,
    holidays: dict[date, str],
    schedule: Schedule,
    now: datetime,
) -> tuple[Task, StartDelay] | None:
    """仕切り直しを提案するタスク(要望 166)。日数の上限を超えた未着手のうち、予定の開始が最も早い 1 件
    (同じなら`all_tasks`の順で先)。表示オフ・上限なし・提案オフ・該当なしは None。"""
    if (
        not project.start_delay_enabled
        or not project.start_delay_cap
        or not project.start_delay_propose
    ):
        return None
    best: tuple[Task, StartDelay] | None = None
    for task in project.all_tasks():
        if task.kind is not TaskKind.NORMAL or task.status is not Status.NOT_STARTED:
            continue
        for delay in start_delays(task, project, holidays, schedule, now):
            if delay.kind is DelayKind.UNSTARTED and delay.capped:
                if best is None or delay.since < best[1].since:
                    best = (task, delay)
    return best


def reschedule_day(
    task: Task, project: Project, holidays: dict[date, str], start: date, today: date
) -> date:
    """仕切り直しの新しい開始日。今日がこのタスクの稼働日なら今日、でなければ次の稼働日(見つからなければ今日)。"""
    is_open = workday_rule(task, project, holidays, start)
    for offset in range(RESCHEDULE_LOOKAHEAD):
        day = today + timedelta(days=offset)
        if is_open(day):
            return day
    return today
