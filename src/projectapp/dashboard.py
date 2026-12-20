"""ダッシュボードの集計。NiceGUI に依存しない純粋関数。"""

from calendar import monthrange
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from math import isfinite
from typing import NamedTuple

from projectapp import clock
from projectapp.burndown import BurnTask, Burndown, compute_burndown
from projectapp.events import effective_holidays
from projectapp.forecast import forecast_end
from projectapp.history_log import (
    TaskState,
    effective_progress,
    effort_weight,
    events_by_task,
    is_known,
    state_at,
)
from projectapp.models import (
    Assignee,
    HistoryEvent,
    Member,
    Project,
    Status,
    Task,
    TaskKind,
    WorkDay,
)
from projectapp.pace import warning_pace
from projectapp.ratios import effective_ratio
from projectapp.remaining import overlap_hours, remaining_hours, total_effort
from projectapp.start_delay import DelayKind, start_delays
from projectapp.timeline import (
    OVERLOAD_EPSILON,
    Schedule,
    actual_end,
    assignees_rate,
    counted_pieces,
    crew_on,
    crew_pieces,
    current_progress,
    day_hours,
    is_overdue,
    is_workday,
)
from projectapp.teams import team_scope, team_weights, teams_with_members
from projectapp.workdays import work_day_map


class PeriodKind(StrEnum):
    WEEK = "今週"
    MONTH = "今月"
    ALL = "全期間"
    CUSTOM = "指定"  # 日付で指定した期間(MainView.dashboard_custom)


class LateBasis(StrEnum):
    """遅れの判定の基準(要望 98・103)。`警告を含む`は、予定超過のほかに、警告のタスクも遅れに数える。"""

    DELAY = "遅れのみ"
    WARNING = "警告を含む"


class CatchUpMode(StrEnum):
    """遅れを取り戻す期限の基準(要望 104)。"""

    PERIOD = "期間の終わり"
    TASK = "タスクごと"


@dataclass(frozen=True)
class CatchUp:
    """遅れの取り戻しの期限。`タスクごと`では、警告のタスクは自身の完了予定・締切まで、予定超過のタスクは今日から days 稼働日まで。"""

    mode: CatchUpMode = CatchUpMode.PERIOD
    days: int = 5
    people: float = 0.0  # 遅れを取り戻すために追加する人数(100% の人に換算。要望 130)。0 は試算しない
    invest: tuple[
        str, ...
    ] = ()  # 遅れを取り戻すために投入するメンバー名(要望 131)。空は試算しない
    skip: tuple[
        str, ...
    ] = ()  # 取り戻す試算(要望 130・131)から外すタスクの ID(要望 141)。空は遅れの全タスク


@dataclass(frozen=True)
class LateItem:
    """遅れた 1 タスクの、集計に入れた残りの工数(要望 141。適用するタスクの選択に使う)。"""

    task_id: str
    name: str
    hours: float


@dataclass(frozen=True)
class Recovery:
    """追加した人だけで遅れを取り戻す試算(要望 130)。日付の予測ではなく、稼働時間の算術。"""

    people: float  # 追加する人数
    hours: float  # 取り戻す遅れの残りの工数
    days: float  # 1 人あたり要る稼働時間 ÷ 1 日の稼働時間
    date: date | None  # 取り戻せる日。稼働日が見つからないとき None
    due: date | None = (
        None  # 比べる期限(カードの期間の終わり)。`タスクごと`のときは None
    )


@dataclass(frozen=True)
class Candidate:
    """遅れを取り戻すために投入できるメンバーの候補(要望 131)。"""

    name: str
    spare_hours: float  # 余力(基準の人の時間)= 稼働できる時間 − 担当している残りの工数。負は余力なし
    rate: float  # 相対比率(チームで絞るときは所属の割合を掛けた値)


@dataclass(frozen=True)
class Investment:
    """選んだメンバーを投入したときに、遅れを取り戻せる日の試算(要望 131)。"""

    names: tuple[str, ...]  # 投入する人(余力のある人だけ)
    spare_hours: float  # 余力の合計
    hours: float  # 取り戻す遅れの残りの工数
    date: date | None  # 取り戻せる日。余力が遅れに届かない・日が見つからないとき None
    due: date | None = (
        None  # 比べる期限(カードの期間の終わり)。`タスクごと`のときは None
    )


@dataclass(frozen=True)
class Period:
    start: date
    end: date  # 両端を含む

    def days(self) -> list[date]:
        return [
            self.start + timedelta(days=i)
            for i in range((self.end - self.start).days + 1)
        ]

    def bounds(self) -> tuple[datetime, datetime]:
        """[開始日の 0 時, 終了日の翌日の 0 時)。"""
        return datetime.combine(self.start, time.min), datetime.combine(
            self.end + timedelta(days=1), time.min
        )


MAX_CUSTOM_DAYS = (
    400  # 指定できる期間の長さ(日数)。日ごとの推移の表が重くならないように
)


def custom_period_error(period: Period) -> str | None:
    """指定した期間が長すぎるときの、エラー文。"""
    if len(period.days()) > MAX_CUSTOM_DAYS:
        return f"期間が長すぎます(最大{MAX_CUSTOM_DAYS}日)"
    return None


def period_for(
    kind: PeriodKind,
    today: date,
    project: Project,
    holidays: dict[date, str],
    custom: Period | None = None,
) -> Period:
    if kind is PeriodKind.CUSTOM and custom is not None:
        return custom
    if kind is PeriodKind.CUSTOM:  # 指定がまだないときは、今週
        kind = PeriodKind.WEEK
    if kind is PeriodKind.WEEK:
        start = today - timedelta(days=today.weekday())
        return Period(start, start + timedelta(days=6))
    if kind is PeriodKind.MONTH:
        return Period(
            today.replace(day=1),
            today.replace(day=monthrange(today.year, today.month)[1]),
        )
    moments: list[datetime] = []
    schedule = Schedule(project, holidays)
    for task in _tasks(project):
        for moment in (schedule.start(task), task.deadline, schedule.end(task)):
            if moment is not None:
                moments.append(moment)
        for actual in task.actuals:
            moments.append(actual.start)
            if actual.end is not None:
                moments.append(actual.end)
            else:
                moments.append(
                    datetime.combine(today, time.min)
                )  # 実行中の区間は、今日まで数える
    if not moments:
        return Period(today, today)
    return Period(min(moments).date(), max(moments).date())


def assignee_label(task: Task) -> str | None:
    """担当者の名前を「、」でつなぐ。担当なしは None。"""
    return "、".join(task.assignee_names) or None


@dataclass(frozen=True)
class OverdueRow:
    name: str
    assignee: str | None
    limit: datetime  # 過ぎている基準(締切と完了予定のうち、早いほう)
    assignee_names: tuple[
        str, ...
    ] = ()  # 担当者の名前(アイコンを人ごとに並べる表示用。assignee と同じ並び)
    forecast: datetime | None = None  # 完了見込み(要望 133)。出せないときは None
    task_id: str = field(
        default="", compare=False
    )  # 開いているプロジェクトのタスクの id。参照先のタスクは空(アサイン画面の対象外。要望 168)。行を`==`で比べるテストがあるので、比較には入れない


@dataclass(frozen=True)
class MemberProgress:
    name: str
    percent: (
        float | None
    )  # 工数で重みづけした進捗率(0〜100)。担当のタスクがなければ None
    counts: dict[Status, int]
    warnings: int = 0  # 警告のタスクの数(共同タスクは担当者それぞれの行に数える)
    limit: int | None = None  # そのメンバーの警告の件数の閾値(メンバー別の行だけ)
    warned_tasks: tuple[str, ...] = ()  # 警告のタスクの名前(`warnings`の内訳)
    delta: float | None = (
        None  # 期間中に進んだ分(%ポイント。要望 128 段階 2)。出さないときは None
    )

    @property
    def over_limit(self) -> bool:
        return self.limit is not None and self.warnings >= self.limit


@dataclass(frozen=True)
class UnassignedTask:
    """担当者のいない、終わっていない通常タスク(ダッシュボードから割り当てる対象。要望 39)。"""

    id: str
    name: str


@dataclass(frozen=True)
class WarningTask:
    """警告のタスク(ダッシュボードからメンバーを足す対象。要望 134)。"""

    id: str
    name: str


@dataclass(frozen=True)
class StartDelayRow:
    """今も続いている着工遅れ(未着手のまま開始予定を過ぎた・一時停止のまま)。要望 161 段階 2。"""

    name: str  # 参照先のタスクは`タスク名(参照先名)`
    kind: DelayKind  # UNSTARTED か STOP
    days: int  # 稼働日数(上限を超えたときは上限の値)
    assignee_names: tuple[str, ...] = ()
    task_id: str = field(
        default="", compare=False
    )  # 開いているプロジェクトのタスクの id。参照先のタスクは空(アサイン画面の対象外。要望 168)。行を`==`で比べるテストがあるので、比較には入れない
    capped: bool = False  # 日数の上限を超えたか(要望 166)


@dataclass
class Progress:
    percent: float | None  # 工数で重みづけした進捗率(0〜100)。タスクがなければ None
    counts: dict[Status, int]
    overdue: list[OverdueRow]
    by_member: list[MemberProgress] = field(
        default_factory=list
    )  # メンバーごと。絞り込み中は空
    by_team: list[MemberProgress] = field(
        default_factory=list
    )  # チームごと(メンバーのいるチームだけ)。絞り込み中は空
    warnings: int = 0  # 警告のタスクの数(絞り込みに従う。共同タスクも 1 件)
    unassigned: list[UnassignedTask] = field(
        default_factory=list
    )  # 担当なしのタスク。メンバーがいて絞り込みなしのときだけ
    warning_tasks: list[WarningTask] = field(
        default_factory=list
    )  # 警告の、開いているプロジェクト自身の終わっていない通常タスク(参照先は除く。絞り込みに従う)
    start_delays: list[StartDelayRow] = field(
        default_factory=list
    )  # 今も続いている着工遅れ(日数の多い順。要望 161 段階 2)
    start_delay_enabled: bool = True  # 開いているプロジェクトの設定の`着工遅れ`の表示
    start_delay_color: str = "#7e57c2"  # 同じく帯の色(一覧の文字の色)


Scope = (
    str | frozenset[str] | Mapping[str, float] | None
)  # 絞り込み。文字列は 1 人、集合はそのうちの誰か(チーム)、辞書は名前 → 重み(チームの所属の割合)。None は全員


def _names(scope: Scope) -> frozenset[str] | None:
    """絞り込みを、メンバー名の集合にする。全員は None。"""
    if scope is None:
        return None
    if isinstance(scope, str):
        return frozenset({scope})
    return frozenset(scope)  # 集合はそのまま、辞書はキー


def _factor(scope: Scope, name: str) -> float:
    """メンバーの値に掛ける重み。チーム(辞書)なら所属の割合、それ以外は 1.0。"""
    return scope.get(name, 1.0) if isinstance(scope, Mapping) else 1.0


def _tasks(project: Project, member: Scope = None) -> list[Task]:
    """集計の対象のタスク。まとめは、子の工数・進捗・期限を二重に数えないよう外す。`member`があれば、その人(チームなら誰か)が担当のものだけ。"""
    scoped = _names(member)
    return [
        task
        for task in project.all_tasks()
        if task.kind not in (TaskKind.SUMMARY, TaskKind.REFERENCE)
        and (scoped is None or not scoped.isdisjoint(task.assignee_names))
    ]


@dataclass(frozen=True)
class ChildProject:
    """参照先のプロジェクトと、その休み(参照先自身のイベントを反映したもの)。"""

    project: Project
    holidays: dict[date, str]


class Entry(NamedTuple):
    """集計の 1 件。タスクと、それが属するプロジェクトの日程(参照先のタスクは参照先自身の日程)。"""

    task: Task
    project: Project
    schedule: Schedule
    origin: str  # 参照先のタスクなら参照先の名前。開いているプロジェクトのタスクは空

    @property
    def label(self) -> str:
        return f"{self.task.name}({self.origin})" if self.origin else self.task.name


def _entries(
    project: Project,
    holidays: dict[date, str],
    member: Scope = None,
    children: Mapping[str, ChildProject] | None = None,
) -> list[Entry]:
    """進捗の集計の対象。開いているプロジェクトのタスクに、参照先のタスクが続く(参照先の順)。"""
    own = Schedule(project, holidays)
    entries = [Entry(task, project, own, "") for task in _tasks(project, member)]
    for name, child in (children or {}).items():
        schedule = Schedule(child.project, child.holidays)
        entries += [
            Entry(task, child.project, schedule, name)
            for task in _tasks(child.project, member)
        ]
    return entries


def warning_tasks(entries: Sequence[Entry], now: datetime) -> frozenset[int]:
    """警告のタスクの `id(task)`。判定は、各タスクが属するプロジェクト自身の稼働設定・祝日・イベントで行う(参照先も同じ)。"""
    return frozenset(
        id(entry.task)
        for entry in entries
        if warning_pace(
            entry.task, entry.project, entry.schedule.holidays, now, entry.schedule
        )
        is not None
    )


def _weight(effort_hours: float) -> float:
    return effort_weight(effort_hours)


def _progress_weight(task: Task) -> tuple[float, float] | None:
    """進捗率の重みと、その進み具合(0〜100)。節目は工数がないので None。"""
    if task.kind is TaskKind.CHECKPOINT:
        return None
    return _weight(task.total_effort), 100 if task.status is Status.DONE else (
        current_progress(task) or 0
    )


@dataclass
class TeamProgress:
    percent: float | None = (
        None  # 工数で重みづけした進捗率(0〜100)。タスクがなければ None
    )
    hours: dict[Status, float] = field(
        default_factory=lambda: {status: 0.0 for status in Status}
    )
    period: Period | None = None  # 絞り込んだ期間。None は全期間(すべてのタスク)
    counts: dict[Status, int] = field(
        default_factory=lambda: {status: 0 for status in Status}
    )  # 数えたタスクの件数。節目も数える(`進捗と遅れ`と同じ)。節目の工数は 0
    tasks: dict[Status, list[str]] = field(
        default_factory=lambda: {status: [] for status in Status}
    )  # その名前(並び順)
    unset: int = 0  # 工数が未設定で、1 時間として数えたタスクの件数(節目を除く)

    @property
    def total(self) -> float:
        return sum(self.hours.values())

    def slices(self) -> list[tuple[Status, float, float]]:
        """棒の切片(状態, 工数, 全体に対する割合)。工数のない状態は出さない。"""
        total = self.total
        return [
            (status, hours, hours / total)
            for status, hours in self.hours.items()
            if hours > 0
        ]


def _touches(task: Task, schedule: Schedule, period: Period, now: datetime) -> bool:
    """予定の期間・締切・実績のどれかが、期間にかかる。"""
    low, high = period.bounds()
    start, end = schedule.start(task), schedule.end(task)
    if (
        start is not None
        and end is not None
        and start < high
        and (end > low or start >= low)
    ):
        return True
    if task.deadline is not None and low <= task.deadline < high:
        return True
    return any(a.start < high and (a.end or now) > low for a in task.actuals)


def summarize_team_progress(
    project: Project,
    period: Period | None = None,
    now: datetime | None = None,
    holidays: dict[date, str] | None = None,
    member: Scope = None,
    children: Mapping[str, ChildProject] | None = None,
) -> TeamProgress:
    """チーム全体の進捗。担当者に関わらず、1 タスクを 1 回だけ数える。節目は件数だけ数える。`period` があれば、期間にかかるタスクだけ。参照先のタスクも同列に数える。"""
    hours = {status: 0.0 for status in Status}
    counts = {status: 0 for status in Status}
    names: dict[Status, list[str]] = {status: [] for status in Status}
    weighted = total = 0.0
    unset = 0
    moment = now or clock.now()
    for entry in _entries(project, holidays or {}, member, children):
        task = entry.task
        if period is not None and not _touches(task, entry.schedule, period, moment):
            continue
        counts[task.status] += 1
        names[task.status].append(entry.label)
        weight_and_percent = _progress_weight(task)
        if weight_and_percent is None:  # 節目は件数だけ(工数・進捗率には入れない)
            continue
        weight, percent = weight_and_percent
        hours[task.status] += weight
        weighted += weight * percent
        total += weight
        unset += weight != task.total_effort
    return TeamProgress(
        weighted / total if total else None, hours, period, counts, names, unset
    )


@dataclass(frozen=True)
class ProgressDelta:
    """期間中に進んだ分(要望 128)。`percent`は、期間の始めにあったタスクの工数で重みづけした進捗率の増分(%ポイント)。"""

    period: Period
    percent: float | None  # 対象のタスクがない・履歴が不明のとき None
    scope_hours: float  # 範囲の増加[h]。期間中に増えたタスクの工数と、工数の変更の増分
    known: bool  # 期間の始めまで履歴がある
    since: date | None  # 履歴を記録し始めた日
    counted: int  # 進んだ分を求めたタスクの件数


def previous_period(period: Period) -> Period:
    """同じ長さの、直前の期間。"""
    length = (period.end - period.start).days + 1
    return Period(
        period.start - timedelta(days=length), period.start - timedelta(days=1)
    )


def _effective(state: TaskState) -> float:
    """実効の進捗(0〜100)。終了なら 100、それ以外は進捗度(なければ 0)。"""
    return effective_progress(state)


def summarize_progress_delta(
    project: Project,
    period: Period,
    now: datetime,
    holidays: dict[date, str],
    member: Scope = None,
) -> ProgressDelta:
    """期間中に進んだ分。対象は`チーム全体の進捗`と同じ集合(予定の期間・締切・実績が期間にかかる通常タスク)のうち、
    期間の始めにあったもの。工数のないタスクは 1 時間として数える。期間の始めが記録開始より前なら不明。"""
    low, high = period.bounds()
    since = project.history_since.date() if project.history_since else None
    if not is_known(project, low):
        return ProgressDelta(period, None, 0.0, False, since, 0)
    index = events_by_task(project)
    weighted = total = scope = 0.0
    counted = 0
    for entry in _entries(project, holidays, member, None):
        task = entry.task
        if task.kind is not TaskKind.NORMAL or not _touches(
            task, entry.schedule, period, now
        ):
            continue
        events = index.get(task.id, [])
        end = state_at(task, events, high)
        if end is None:
            continue
        weight = _weight(end.effort)
        start = state_at(task, events, low)
        if start is None:  # 期間の途中で作られた分は、進んだ分ではなく範囲の増加
            scope += weight
            continue
        scope += weight - _weight(start.effort)
        weighted += weight * (_effective(end) - _effective(start))
        total += weight
        counted += 1
    # 期間中に通常タスクでなくなった(分解でまとめになった)タスクは、退場の直前の値で進んだ分に数え、
    # 工数は範囲から引く(子が範囲に足されるので、増減なしになる)
    scoped = _names(member)
    for task in project.all_tasks():
        if task.kind is TaskKind.NORMAL or (
            scoped is not None and scoped.isdisjoint(task.assignee_names)
        ):
            continue
        events = index.get(task.id, [])
        left = next(
            (
                e.at
                for e in events
                if low <= e.at < high
                and any(
                    c.field == "status" and c.before is not None and c.after is None
                    for c in e.changes
                )
            ),
            None,
        )
        if left is None:
            continue
        start, last = state_at(task, events, low), state_at(task, events, left)
        if start is None or last is None:
            continue
        scope -= _weight(start.effort)
        weight = _weight(last.effort)
        weighted += weight * (_effective(last) - _effective(start))
        total += weight
        counted += 1
    return ProgressDelta(
        period, weighted / total if total else None, scope, True, since, counted
    )


def _burn_task(
    task: Task, index: Mapping[str, list[HistoryEvent]], schedule: Schedule
) -> BurnTask:
    start, end = schedule.start(task), schedule.end(task)
    return BurnTask(
        task,
        tuple(index.get(task.id, ())),
        start.date() if start else None,
        end.date() if end else None,
    )


def _member_delta(
    project: Project,
    period: Period,
    now: datetime,
    holidays: dict[date, str],
    name: str,
) -> float | None:
    """メンバー 1 人の担当のタスクの、期間中に進んだ分。履歴が足りない・対象がないときは None。"""
    delta = summarize_progress_delta(project, period, now, holidays, name)
    return delta.percent if delta.known else None


def burndown_whole_period(project: Project, period: Period) -> Period:
    """`全期間`で推移を描く期間。履歴から値を復元できる最初の日(予定の開始のほうが遅ければそこ)から、
    最後の完了予定まで。400 日を超えるときは終わりから 400 日。履歴の記録開始が最後の完了予定より後なら 1 日
    (復元できないので不明になる)。`period`は`period_for(ALL)`の値。"""
    first = period.start
    since = project.history_since
    if since is not None:
        known = (
            since.date() if since.time() == time.min else since.date() + timedelta(1)
        )
        first = max(first, known)
    last = period.end
    first = min(first, last)
    return Period(max(first, last - timedelta(days=MAX_CUSTOM_DAYS - 1)), last)


def summarize_burndown(
    project: Project,
    period: Period,
    now: datetime,
    holidays: dict[date, str],
    member: Scope = None,
    whole: bool = False,
) -> Burndown:
    """期間中の残りの工数の推移(要望 128 段階 2)。対象は`進んだ分`と同じ集合(予定の期間・締切・実績が期間にかかる
    通常タスク)に、期間中に分解でまとめになったタスク(退場まで数える)を足したもの。参照先は含めない。
    `whole`(`全期間`)のときは、期間にかかるかで絞らず、すべての通常タスクを数える(`period`は`burndown_whole_period`)。"""
    index = events_by_task(project)
    schedule = Schedule(project, holidays)
    tasks = [
        _burn_task(entry.task, index, entry.schedule)
        for entry in _entries(project, holidays, member, None)
        if entry.task.kind is TaskKind.NORMAL
        and (whole or _touches(entry.task, entry.schedule, period, now))
    ]
    scoped = _names(member)
    low = period.bounds()[0]
    counted = {item.task.id for item in tasks}
    for task in project.all_tasks():
        if task.kind is TaskKind.NORMAL or (
            scoped is not None and scoped.isdisjoint(task.assignee_names)
        ):
            continue
        # 期間の始め以降に分解で退場し、子のどれかが対象に入るまとめだけ(子が全部期間の外なら、親だけ数えると
        # 退場の日に残りが落ちて「進んだ」ように見える。古い退場は 0 のままで、数えると空の期間が空にならない)
        left = any(
            c.field == "status"
            and c.before is not None
            and c.after is None
            and e.at >= low
            for e in index.get(task.id, ())
            for c in e.changes
        )
        if left and any(child in counted for child in task.children):
            tasks.append(_burn_task(task, index, schedule))
    result = compute_burndown(
        tasks, period.start, period.end, now, project.history_since, holidays
    )
    return replace(result, whole=True) if whole else result


def _member_row(
    name: str, tasks: list[Task], warned: Collection[int] = (), limit: int | None = None
) -> MemberProgress:
    counts = {status: 0 for status in Status}
    weighted = total = 0.0
    for task in tasks:
        counts[task.status] += 1
        if (
            weight_and_percent := _progress_weight(task)
        ) is not None:  # 節目は重みに入れない
            weight, percent = weight_and_percent
            weighted += weight * percent
            total += weight
    return MemberProgress(
        name,
        weighted / total if total else None,
        counts,
        sum(1 for t in tasks if id(t) in warned),
        limit,
        tuple(t.name for t in tasks if id(t) in warned),
    )


def summarize_member_progress(
    project: Project,
    children: Mapping[str, ChildProject] | None = None,
    warned: Collection[int] = (),
) -> list[MemberProgress]:
    """メンバーごとの進捗。共同タスクは担当の全員の行に数える。メンバーが担当にいないタスクは`未割り当て`。参照先のタスクは名前で当てる。"""
    if not project.members:
        return []
    tasks = [entry.task for entry in _entries(project, {}, None, children)]
    names = {member.name for member in project.members}
    rows = [
        _member_row(
            m.name,
            [t for t in tasks if m.name in t.assignee_names],
            warned,
            m.warning_limit,
        )
        for m in project.members
    ]
    # 節目は担当を持てず、進捗の重みもないので、割り当て漏れには数えない
    nobody = [
        t
        for t in tasks
        if t.kind not in (TaskKind.CHECKPOINT, TaskKind.REFERENCE)
        and not names.intersection(t.assignee_names)
    ]
    if nobody:
        rows.append(_member_row(UNASSIGNED, nobody, warned))
    return rows


def summarize_team_rows(
    project: Project,
    children: Mapping[str, ChildProject] | None = None,
    warned: Collection[int] = (),
) -> list[MemberProgress]:
    """チームごとの進捗(メンバーのいるチームだけ)。共同タスクは、担当が所属する全チームの行に数える。"""
    tasks = [entry.task for entry in _entries(project, {}, None, children)]
    rows = []
    for name in teams_with_members(project):
        scoped = team_scope(project, name)
        assert scoped is not None
        rows.append(
            _member_row(
                name,
                [t for t in tasks if not scoped.isdisjoint(t.assignee_names)],
                warned,
            )
        )
    return rows


def unassigned_tasks(project: Project, member: Scope = None) -> list[UnassignedTask]:
    """担当のいない、終わっていない通常タスク。メンバーがいないとき・絞り込み中・参照先のタスクは対象外。"""
    if not project.members or member is not None:
        return []
    return [
        UnassignedTask(task.id, task.name)
        for task in _tasks(project)
        if task.kind is TaskKind.NORMAL
        and task.status is not Status.DONE
        and not task.assignees
        and not task.weekly_crew
    ]


def summarize_progress(
    project: Project,
    holidays: dict[date, str],
    now: datetime,
    member: Scope = None,
    children: Mapping[str, ChildProject] | None = None,
) -> Progress:
    counts = {status: 0 for status in Status}
    weighted = total = 0.0
    overdue: list[OverdueRow] = []
    entries = _entries(project, holidays, member, children)
    warned = warning_tasks(entries, now)
    for entry in entries:
        task = entry.task
        counts[task.status] += 1
        if (
            weight_and_percent := _progress_weight(task)
        ) is not None:  # 節目は進捗率の重みに入れない
            weight, percent = weight_and_percent
            weighted += weight * percent
            total += weight
        if task.status is not Status.DONE and is_overdue(
            task, entry.project, entry.schedule.holidays, now, entry.schedule
        ):
            moment = actual_end(task) or now
            limits = [
                limit
                for limit in (task.deadline, entry.schedule.end(task))
                if limit is not None and moment > limit
            ]
            limit = min(
                limits, default=task.deadline or now
            )  # 見込みの超過は、締切を基準にする
            predicted = forecast_end(
                task, entry.project, entry.schedule.holidays, now, entry.schedule
            )
            overdue.append(
                OverdueRow(
                    entry.label,
                    assignee_label(task),
                    limit,
                    tuple(task.assignee_names),
                    predicted.end if predicted else None,
                    task_id="" if entry.origin else task.id,
                )
            )
    overdue.sort(key=lambda row: row.limit)
    delays = (
        _start_delay_rows(entries, now) if project.start_delay_enabled else []
    )  # 開いているプロジェクトが表示オフなら、参照先がオンでも、件数も一覧も出さない
    by_member = (
        summarize_member_progress(project, children, warned) if member is None else []
    )
    by_team = summarize_team_rows(project, children, warned) if member is None else []
    return Progress(
        weighted / total if total else None,
        counts,
        overdue,
        by_member,
        by_team,
        sum(1 for e in entries if id(e.task) in warned),
        unassigned_tasks(project, member),
        [
            WarningTask(e.task.id, e.task.name)
            for e in entries
            if id(e.task) in warned
            and not e.origin
            and e.task.kind is TaskKind.NORMAL
            and e.task.status is not Status.DONE
        ],
        delays,
        project.start_delay_enabled,
        project.start_delay_color,
    )


def _start_delay_rows(entries: Sequence[Entry], now: datetime) -> list[StartDelayRow]:
    """今も続いている着工遅れ(`ongoing`)だけ。着手済みの過去の着工遅れ・過去の停止・終了したタスクは数えない。
    各タスクは、属するプロジェクト(参照先なら参照先自身)の設定・稼働日で判定する。日数の多い順。"""
    found: list[StartDelayRow] = []
    for entry in entries:
        task = entry.task
        if (
            task.kind is not TaskKind.NORMAL
            or task.status is Status.DONE
            or not entry.project.start_delay_enabled
        ):
            continue
        for delay in start_delays(
            task, entry.project, entry.schedule.holidays, entry.schedule, now
        ):
            if delay.ongoing:
                found.append(
                    StartDelayRow(
                        entry.label,
                        delay.kind,
                        delay.days,
                        tuple(task.assignee_names),
                        task_id="" if entry.origin else task.id,
                        capped=delay.capped,
                    )
                )
    found.sort(key=lambda row: -row.days)
    return found


UNASSIGNED = "未割り当て"
NO_TEAM = "チームなし"
DEADLINE = "締切"
PLANNED_END = "完了予定"


class LoadFailure(NamedTuple):
    name: str
    reason: str


@dataclass(frozen=True)
class LoadStats:
    average: float  # 稼働日ごとの、同時刻の割り当て率の合計の最大(その日の負荷)の平均(1.0 = 100%)
    peak: float
    overload_days: int  # 100% を超えた稼働日の数


@dataclass(frozen=True)
class ProjectLoad:
    project: str
    average: float  # そのプロジェクトだけで見た、稼働日ごとの負荷の平均
    peak: float


@dataclass(frozen=True)
class ProjectPeak:
    project: str
    peak: float  # その日、そのプロジェクトだけで見た割り当て率の合計の最大


@dataclass(frozen=True)
class DayLoad:
    day: date
    total: float  # 全プロジェクトを重ねた、その日の負荷(1.0 = 100%)
    by_project: list[ProjectPeak]  # 0 より大きいプロジェクトだけ


@dataclass(frozen=True)
class CrossLoad:
    total: LoadStats  # 全プロジェクトを重ねた負荷
    by_project: list[ProjectLoad]  # その人がメンバーのプロジェクトごと
    days: list[DayLoad] = field(default_factory=list)  # 稼働日ごと


@dataclass
class CrossSummary:
    loads: dict[str, CrossLoad]
    projects: list[str]  # チェックの並び。開いているプロジェクトが先
    excluded: set[str]
    failures: list[LoadFailure]


@dataclass(frozen=True)
class WorkloadRow:
    name: str
    planned_hours: float
    actual_hours: float


@dataclass(frozen=True)
class DueRow:
    moment: datetime
    kind: str
    name: str
    assignee: str | None
    overdue: bool
    warning: bool = False  # 警告(完了予定を過ぎる見込み)。予定超過の行は警告にしない
    assignee_names: tuple[str, ...] = ()  # 担当者の名前(アイコンを人ごとに並べる表示用)
    task_id: str = field(
        default="", compare=False
    )  # 開いているプロジェクトのタスクの id。参照先のタスクは空(アサイン画面の対象外。要望 168)。行を`==`で比べるテストがあるので、比較には入れない


def _workdays(
    period: Period,
    holidays: dict[date, str],
    work_days: Mapping[date, WorkDay] | None = None,
) -> list[date]:
    return [day for day in period.days() if is_workday(day, holidays, work_days)]


def _covers(start: datetime, end: datetime, day: date) -> bool:
    """[start, end) が、その日(0 時から翌 0 時)と重なる。"""
    return start < datetime.combine(
        day + timedelta(days=1), time.min
    ) and end > datetime.combine(day, time.min)


def _day_peak(items: list[tuple[datetime, datetime, float]], day: date) -> float:
    """その日の、同じ時刻に重なる割り当て率の合計の最大。割り当て超過の縞(同時刻の重なり)と同じ基準。"""
    low = datetime.combine(day, time.min)
    high = low + timedelta(days=1)
    clipped = [
        (max(start, low), min(end, high), a)
        for start, end, a in items
        if start < high and end > low
    ]
    points = sorted({p for start, end, _ in clipped for p in (start, end)})
    return max(
        (
            sum(a for start, end, a in clipped if start <= left and right <= end)
            for left, right in zip(points, points[1:])
        ),
        default=0.0,
    )


Span = tuple[datetime, datetime, float]


def _member_spans(
    project: Project, holidays: dict[date, str], member: Scope
) -> dict[str, list[Span]]:
    """担当者名 → (開始, 終了, 割り当て率)。数えないタスクは入れない。"""
    spans: dict[str, list[Span]] = {}
    schedule = Schedule(project, holidays)
    for task in _tasks(project, member):
        for left, right, crew in counted_pieces(task, project, holidays, schedule):
            for assignee in crew:
                spans.setdefault(assignee.name, []).append(
                    (left, right, assignee.allocation)
                )
    return spans


def _day_totals(items: list[Span], days: list[date]) -> list[float]:
    return [_day_peak(items, day) for day in days]


def _stats_of(totals: list[float]) -> LoadStats:
    return LoadStats(
        sum(totals) / len(totals) if totals else 0.0,
        max(totals, default=0.0),
        sum(1 for total in totals if total > 1.0 + OVERLOAD_EPSILON),
    )


def _load_stats(items: list[Span], days: list[date]) -> LoadStats:
    return _stats_of(_day_totals(items, days))


def _scaled(stats: LoadStats, factor: float) -> LoadStats:
    """平均と最大に重みを掛ける。超過の日数は、掛ける前の値で判定したままにする。"""
    if factor == 1.0:
        return stats
    return LoadStats(stats.average * factor, stats.peak * factor, stats.overload_days)


def summarize_loads(
    project: Project, period: Period, holidays: dict[date, str], member: Scope = None
) -> dict[str, LoadStats]:
    spans = _member_spans(project, holidays, member)
    scoped = _names(member)
    return {
        entry.name: _scaled(
            _load_stats(
                spans.get(entry.name, []),
                _workdays(period, holidays, work_day_map(entry.work_days)),
            ),
            _factor(member, entry.name),
        )
        for entry in project.members
        if scoped is None or entry.name in scoped
    }


def daily_loads(
    project: Project,
    holidays: dict[date, str],
    period: Period,
    member: Scope = None,
) -> dict[str, list[tuple[date, float]]]:
    """アサイン専用画面(要望 168 段階 5): メンバーごと・稼働日ごとの負荷(同時刻の割り当て率の合計の最大。1.0 = 100%)。

    数え方は`summarize_loads`と同じ(終了したタスクは数えない・メンバーごとの稼働日の上書きを反映)。
    稼働日がなければ空のリスト。`member`で対象のメンバーを絞る。"""
    spans = _member_spans(project, holidays, member)
    scoped = _names(member)
    result: dict[str, list[tuple[date, float]]] = {}
    for entry in project.members:
        if scoped is not None and entry.name not in scoped:
            continue
        days = _workdays(period, holidays, work_day_map(entry.work_days))
        result[entry.name] = list(
            zip(days, _day_totals(spans.get(entry.name, []), days))
        )
    return result


def summarize_cross_loads(
    projects: list[Project],
    period: Period,
    holidays: dict[date, str],
    member: Scope = None,
) -> dict[str, CrossLoad]:
    """複数のプロジェクトを重ねた負荷。同じ名前のメンバーを同一人物とみなす。"""
    scoped = _names(member)
    closed_aware = {
        id(p): effective_holidays(p, holidays) for p in projects
    }  # 各プロジェクトの休みのイベントを足す
    open_days = {
        (id(p), m.name): set(
            _workdays(period, closed_aware[id(p)], work_day_map(m.work_days))
        )
        for p in projects
        for m in p.members
    }
    days = sorted(set().union(*open_days.values())) if open_days else []
    per_project = [
        (project, _member_spans(project, closed_aware[id(project)], member))
        for project in projects
    ]
    names = dict.fromkeys(
        m.name
        for p in projects
        for m in p.members
        if scoped is None or m.name in scoped
    )
    loads: dict[str, CrossLoad] = {}
    for name in names:
        rows: list[ProjectLoad] = []
        everything: list[tuple[Project, list[Span]]] = []
        per_day: list[tuple[str, list[float]]] = []
        # 平均は、その人がどこかのプロジェクトで稼働する日だけで数える(他のメンバーの稼働日で薄めない)
        mine = [
            open_days[(id(p), name)] for p in projects if (id(p), name) in open_days
        ]
        own = [i for i, day in enumerate(days) if any(day in opened for opened in mine)]
        for project, spans in per_project:
            if name not in {m.name for m in project.members}:
                continue
            items = spans.get(name, [])
            everything.append((project, items))
            # 自分が稼働しない日は、タスクの期間が通っても数えない
            totals = [
                peak if day in open_days[(id(project), name)] else 0.0
                for peak, day in zip(_day_totals(items, days), days)
            ]
            stats = _stats_of([totals[i] for i in own])
            rows.append(ProjectLoad(project.name, stats.average, stats.peak))
            per_day.append((project.name, totals))
        overall = [
            _day_peak(
                [
                    span
                    for p, items in everything
                    if day in open_days[(id(p), name)]
                    for span in items
                ],
                day,
            )
            for day in days
        ]

        day_rows = [
            DayLoad(
                day,
                overall[i],
                [
                    ProjectPeak(title, totals[i])
                    for title, totals in per_day
                    if totals[i] > 0
                ],
            )
            for i, day in enumerate(days)
        ]
        loads[name] = CrossLoad(_stats_of([overall[i] for i in own]), rows, day_rows)
    return loads


def _shares(
    assignees: list[Assignee], names: list[str]
) -> list[tuple[str, float, float]]:
    """(集計先, 割り当て率, 実績の按分の比)。メンバーでない担当者と担当なしは「未割当」。"""
    if not assignees:
        return [(UNASSIGNED, 1.0, 1.0)]
    total = sum(a.allocation for a in assignees)
    usable = isfinite(total) and total > 0
    return [
        (
            a.name if a.name in names else UNASSIGNED,
            a.allocation,
            a.allocation / total if usable else 1 / len(assignees),
        )
        for a in assignees
    ]


def summarize_workload(
    project: Project,
    period: Period,
    now: datetime,
    holidays: dict[date, str],
    member: Scope = None,
) -> list[WorkloadRow]:
    names = [m.name for m in project.members]
    scoped = _names(member)
    planned = {name: 0.0 for name in (*names, UNASSIGNED)}
    actual = {name: 0.0 for name in (*names, UNASSIGNED)}
    calendars = {m.name: work_day_map(m.work_days) for m in project.members}
    tables: dict[str, list[tuple[date, float]]] = {}

    def table(key: str) -> list[tuple[date, float]]:
        """担当者(未割当は通常カレンダー)の、期間の稼働日と稼働時間。"""
        if key not in tables:
            cal = calendars.get(key)
            rows = (
                (day, day_hours(day, project.daily_hours, holidays, cal))
                for day in period.days()
            )
            tables[key] = [(day, hours) for day, hours in rows if hours > 0]
        return tables[key]

    low, high = period.bounds()
    schedule = Schedule(project, holidays)
    for task in _tasks(project, member):
        start, end = schedule.start(task), schedule.end(task)
        if start is not None and end is not None and end > start:
            for left, right, crew in crew_pieces(
                task, start, end
            ):  # 週ごとのタスクは、週の区間ごとの担当者で数える
                for key, allocation, _ in _shares(crew, names):
                    if isfinite(allocation):
                        planned[key] += allocation * sum(
                            h for day, h in table(key) if _covers(left, right, day)
                        )
        for interval in task.actuals:
            seconds = (
                min(interval.end or now, high) - max(interval.start, low)
            ).total_seconds()
            if seconds <= 0:
                continue
            # 実績は、区間の開始の日の担当者で按分する(週ごとのタスクは、その週の担当者)
            crew = (
                crew_on(task, start.date(), interval.start.date())
                if start is not None
                else task.assignees
            )
            for key, _, share in _shares(crew, names):
                actual[key] += seconds / 3600 * share
    shown = [name for name in names if scoped is None or name in scoped]
    rows = [
        WorkloadRow(
            name,
            planned[name] * _factor(member, name),
            actual[name] * _factor(member, name),
        )
        for name in shown
    ]
    if member is None and (planned[UNASSIGNED] or actual[UNASSIGNED]):
        rows.append(WorkloadRow(UNASSIGNED, planned[UNASSIGNED], actual[UNASSIGNED]))
    return rows


def summarize_due(
    project: Project,
    period: Period,
    now: datetime,
    holidays: dict[date, str],
    member: Scope = None,
) -> list[DueRow]:
    low, high = period.bounds()
    rows: list[DueRow] = []
    schedule = Schedule(project, holidays)
    for task in _tasks(project, member):
        if task.status is Status.DONE:
            continue
        late = is_overdue(task, project, holidays, now, schedule)
        warning = (
            not late
            and warning_pace(task, project, holidays, now, schedule) is not None
        )
        for kind, moment in (
            (DEADLINE, task.deadline),
            (PLANNED_END, schedule.end(task)),
        ):
            if kind == PLANNED_END and moment == task.deadline:
                continue  # 締切だけのタスクは、完了予定が締切と同じになる。同じ日時の 2 行にしない
            if moment is not None and low <= moment < high:
                rows.append(
                    DueRow(
                        moment,
                        kind,
                        task.name,
                        assignee_label(task),
                        late,
                        warning,
                        tuple(task.assignee_names),
                        task_id=task.id,
                    )
                )
    rows.sort(key=lambda row: (row.moment, row.kind))
    return rows


@dataclass(frozen=True)
class Backlog:
    hours: float  # 残りの工数の合計(100% の人の時間)
    unset_count: int  # 工数のない未終了のタスク(合計に入れない)
    days: (
        float | None
    )  # 割る期間の稼働日数(今日は残りの時間を稼働可能時間で割った小数)。決まらないときは None
    required: (
        float | None
    )  # 必要な人数(100% の人に換算)。days が None か 0 のときは None
    supply: float  # 稼働できる人員(相対比率の合計)
    by_member: list[
        tuple[str, float]
    ]  # (担当者, 残りの工数)。共同タスクは割り当て率の比で按分
    by_status: dict[Status, float] = field(
        default_factory=dict
    )  # 状態ごとの残りの工数(0 は除く)
    by_team: list[tuple[str, float]] = field(
        default_factory=list
    )  # (チーム, 残りの工数)。全員のときだけ。メンバーの分を所属の割合で配る
    nominal_supply: float | None = (
        None  # 稼働日の上書きで調整する前の稼働できる人員。調整で値が変わるときだけ
    )
    overdue_hours: float = 0.0  # hours のうち、予定超過のタスクの残りの工数(要望 98)
    overdue_count: int = 0  # 予定超過のタスクの件数
    late_basis: LateBasis = LateBasis.DELAY  # 遅れの判定の基準
    warning_hours: float = (
        0.0  # hours のうち、警告のタスクの残りの工数(`警告を含む`のときだけ。要望 108)
    )
    warning_count: int = 0  # 警告のタスクの件数(`警告を含む`のときだけ)
    catch_up: CatchUp = field(default_factory=CatchUp)  # 取り戻す期限の基準
    overdue_people: float | None = None  # `タスクごと`のときの、予定超過の分の人数
    warning_people: float | None = None  # `タスクごと`のときの、警告の分の人数
    recovery: Recovery | None = None  # 追加人数があり、遅れがあるときの試算(要望 130)
    candidates: list[Candidate] = field(
        default_factory=list
    )  # 投入の候補(余力の多い順。要望 131)
    investment: Investment | None = None  # 選んだメンバーを投入したときの試算
    late_items: list[LateItem] = field(
        default_factory=list
    )  # 遅れのタスクごとの工数(要望 141)

    @property
    def late_hours(self) -> float:
        """予定超過と警告を合わせた、遅れの残りの工数。"""
        return self.overdue_hours + self.warning_hours

    @property
    def late_count(self) -> int:
        return self.overdue_count + self.warning_count

    @property
    def shortfall(self) -> float | None:
        """不足する人数。負なら余裕。"""
        return None if self.required is None else self.required - self.supply

    def _required_for(self, hours: float) -> float | None:
        if self.required is None:
            return None
        return self.required * hours / self.hours if self.hours > 0 else 0.0

    @property
    def overdue_required(self) -> float | None:
        """予定超過の分だけで要る人数(必要人数と同じ期間で割る。`タスクごと`なら各タスクの期限で割る)。出せないときは None。"""
        if self.overdue_people is not None:
            return self.overdue_people
        return self._required_for(self.overdue_hours)

    @property
    def warning_required(self) -> float | None:
        """警告の分だけで要る人数。出せないときは None。"""
        if self.warning_people is not None:
            return self.warning_people
        return self._required_for(self.warning_hours)

    @property
    def late_required(self) -> float | None:
        """予定超過と警告を合わせた分で要る人数。"""
        if self.overdue_people is not None or self.warning_people is not None:
            return (self.overdue_people or 0.0) + (self.warning_people or 0.0)
        return self._required_for(self.late_hours)

    @property
    def shortfall_without_overdue(self) -> float | None:
        """遅れ(予定超過と、`警告を含む`なら警告)がなかった場合の不足する人数(負なら余裕)。遅れの分の人数を、不足から引く。"""
        shortfall, overdue = self.shortfall, self.late_required
        if shortfall is None or overdue is None:
            return None
        return shortfall - overdue


def _next_workday(day: date, holidays: dict[date, str]) -> date:
    """その日以降で最初の稼働日(通常カレンダー)。2 週間見て無ければその日。"""
    return next(
        (
            d
            for d in (day + timedelta(days=i) for i in range(14))
            if is_workday(d, holidays)
        ),
        day,
    )


def _backlog_window(
    project: Project,
    period: Period,
    kind: PeriodKind,
    now: datetime,
    holidays: dict[date, str],
    ends: list[datetime],
) -> tuple[date, date] | None:
    """必要人数の分母にする日の範囲(今日より前は数えない)。決まらないとき(全期間で数えたタスクに終わりがない)は None。
    開始が終了より後なら、期間がすでに終わっている。"""
    today = now.date()
    if kind is PeriodKind.ALL:  # 全期間は、数えたタスクの最も遅い終わりまで
        if not ends:
            return None
        start = max(today, project.base_date)
        end = max(
            max(ends).date(), _next_workday(start, holidays)
        )  # 全部が遅れていても、最初の稼働日で終える場合を示す
        return start, end
    return max(today, period.start), period.end


def _window_hours(
    project: Project,
    holidays: dict[date, str],
    window: tuple[date, date],
    now: datetime,
    work_days: Mapping[date, WorkDay] | None = None,
) -> float:
    """範囲の稼働時間。今日は、今から稼働の枠の終わりまでの残り(始業前は枠の全体、終業後は 0)。
    work_days があれば、その人の上書きを反映する。"""
    start, end = window
    if start > end:
        return 0.0
    today = now.date()
    rest_of_today = datetime.combine(today + timedelta(days=1), time.min)
    return sum(
        overlap_hours(project, holidays, day, now, rest_of_today, work_days)
        if day == today
        else day_hours(day, project.daily_hours, holidays, work_days)
        for day in Period(start, end).days()
    )


RECOVERY_HORIZON_DAYS = 400  # 取り戻せる日を探す日数の上限


def recovery_date(
    project: Project,
    holidays: dict[date, str],
    now: datetime,
    hours: float,
    people: float,
) -> date | None:
    """追加した`people`人(100% の人に換算)だけで`hours`を消化し終える日。今日から稼働時間(通常カレンダー。
    今日は今から枠の終わりまでの残り)を累積して、1 人あたり要る時間に初めて届く日。見つからなければ None。"""
    if hours <= 0 or people <= 0 or project.daily_hours <= 0:
        return None
    need = hours / people
    today = now.date()
    rest_of_today = datetime.combine(today + timedelta(days=1), time.min)
    total = 0.0
    for offset in range(RECOVERY_HORIZON_DAYS):
        day = today + timedelta(days=offset)
        total += (
            overlap_hours(project, holidays, day, now, rest_of_today)
            if offset == 0
            else day_hours(day, project.daily_hours, holidays)
        )
        if total >= need - 1e-9:
            return day
    return None


def investment_date(
    project: Project,
    holidays: dict[date, str],
    now: datetime,
    hours: float,
    picks: Sequence[tuple[float, float, Mapping[date, WorkDay] | None]],
) -> date | None:
    """選んだ人(余力・相対比率・稼働日の上書き)を投入して`hours`を消化し終える日。各人が日 D までに回せる量は
    min(余力, 相対比率 × 今日から D までのその人の稼働時間)で、その合計が初めて届く日。余力の合計が足りない・見つからなければ None。"""
    if hours <= 0 or not picks or project.daily_hours <= 0:
        return None
    if sum(spare for spare, _, _ in picks) < hours - 1e-9:
        return None
    today = now.date()
    rest_of_today = datetime.combine(today + timedelta(days=1), time.min)
    worked = [0.0] * len(picks)
    for offset in range(RECOVERY_HORIZON_DAYS):
        day = today + timedelta(days=offset)
        total = 0.0
        for i, (spare, rate, work_days) in enumerate(picks):
            worked[i] += (
                overlap_hours(project, holidays, day, now, rest_of_today, work_days)
                if offset == 0
                else day_hours(day, project.daily_hours, holidays, work_days)
            )
            total += min(spare, rate * worked[i])
        if total >= hours - 1e-9:
            return day
    return None


def _investment(
    base: Project,
    holidays: dict[date, str],
    now: datetime,
    hours: float,
    candidates: list[Candidate],
    staff: Mapping[str, Member],
    catch_up: CatchUp,
    window: tuple[date, date] | None,
) -> Investment | None:
    """選んだメンバーのうち余力のある人を投入したときの試算。選んでいない・遅れがない・余力のある人がいなければ None。"""
    if hours <= 0 or not catch_up.invest:
        return None
    by_name = {c.name: c for c in candidates if c.spare_hours > 0}
    names = tuple(dict.fromkeys(n for n in catch_up.invest if n in by_name))
    if not names:
        return None
    picks = [
        (
            by_name[n].spare_hours,
            by_name[n].rate,
            work_day_map(staff[n].work_days) if staff[n].work_days else None,
        )
        for n in names
    ]
    due = (
        window[1]
        if window is not None and catch_up.mode is CatchUpMode.PERIOD
        else None
    )
    return Investment(
        names,
        sum(by_name[n].spare_hours for n in names),
        hours,
        investment_date(base, holidays, now, hours, picks),
        due,
    )


def _recovery(
    base: Project,
    holidays: dict[date, str],
    now: datetime,
    hours: float,
    catch_up: CatchUp,
    window: tuple[date, date] | None,
) -> Recovery | None:
    """追加人数と遅れの工数があるときの試算。なければ None。"""
    if catch_up.people <= 0 or hours <= 0:
        return None
    days = hours / catch_up.people / base.daily_hours if base.daily_hours > 0 else 0.0
    due = (
        window[1]
        if window is not None and catch_up.mode is CatchUpMode.PERIOD
        else None
    )
    return Recovery(
        catch_up.people,
        hours,
        days,
        recovery_date(base, holidays, now, hours, catch_up.people),
        due,
    )


def _next_workday_after(window: tuple[date, date], holidays: dict[date, str]) -> bool:
    """範囲の稼働時間が 0 のとき、次の稼働日の 1 日で終える場合を示せるか。"""
    return is_workday(_next_workday(window[1] + timedelta(days=1), holidays), holidays)


class _WorkHours:
    """通常カレンダーの稼働時間の累積。タスクの期間を 1 日ずつ回さずに、日の範囲の合計を出す。"""

    def __init__(
        self, project: Project, holidays: dict[date, str], first: date, last: date
    ) -> None:
        self.first = first
        self.cumulative = [0.0]
        for day in Period(first, last).days():
            self.cumulative.append(
                self.cumulative[-1] + day_hours(day, project.daily_hours, holidays)
            )

    def between(self, low: date, high: date) -> float:
        """[low, high] の稼働時間。表の範囲に収まっていること。"""
        if low > high:
            return 0.0
        return (
            self.cumulative[(high - self.first).days + 1]
            - self.cumulative[(low - self.first).days]
        )


def _counted_fraction(
    task: Task,
    project: Project,
    schedule: Schedule,
    period: Period,
    now: datetime,
    holidays: dict[date, str],
    table: _WorkHours | None,
) -> float:
    """期間の分として数える、工数の割合(0〜1)。期間の終わりより後ろに予定した分と、まだ先の期間までの隙間は数えない。
    予定の終わりを過ぎた遅れと、日程のないタスクは、全量が残っているので数える(締切が期間より後なら除く)。"""
    start, end = schedule.start(task), schedule.end(task)
    if start is None or end is None:
        return (
            0.0
            if task.deadline is not None and task.deadline.date() > period.end
            else 1.0
        )
    if end <= now:
        return 1.0
    if end <= start:
        return float(start.date() <= period.end)
    first, last = (
        start.date(),
        (end - timedelta(microseconds=1)).date(),
    )  # 終わりが 0 時ちょうどなら前日まで
    assert table is not None  # 日程のあるタスクがあれば、呼び出し側が作る

    def weight(low: date, high: date) -> float:
        """[low, high] のうち、タスクの期間と重なる日の稼働時間。初日と最終日は、重なる時間だけ。"""
        low, high = max(low, first), min(high, last)
        if low > high:
            return 0.0
        if first == last:
            return overlap_hours(project, holidays, first, start, end)
        total = table.between(low, high)
        if low == first:
            total += overlap_hours(
                project, holidays, first, start, end
            ) - table.between(first, first)
        if high == last:
            total += overlap_hours(project, holidays, last, start, end) - table.between(
                last, last
            )
        return total

    def days(low: date, high: date) -> int:
        return max(0, (min(high, last) - max(low, first)).days + 1)

    cutoff, gap_end = (
        period.end,
        period.start - timedelta(days=1),
    )  # 隙間は [今日, 期間の始まりの前日]
    total = weight(first, last)
    if total > 0:
        counted = weight(first, cutoff) - weight(now.date(), min(gap_end, cutoff))
        return counted / total
    # 稼働日にかからない(土日だけ)ときは、日数で割る
    return (days(first, cutoff) - days(now.date(), min(gap_end, cutoff))) / days(
        first, last
    )


OPEN_STATUSES = (
    Status.NOT_STARTED,
    Status.RUNNING,
    Status.PAUSED,
)  # 残りの工数に数える状態


def _remaining_shares(
    task: Task,
    project: Project,
    schedule: Schedule,
    holidays: dict[date, str],
    rest: float,
    names: list[str],
) -> list[tuple[str, float, float]]:
    """残りの工数を担当者へ按分する比(`_shares`と同じ形)。週ごとのタスクは、消化分を先の週から差し引き、
    残った分を、その週の担当(割り当て率の比)で配る。週の重みは、週の稼働時間 × その週の換算率。"""
    start, end = schedule.start(task), schedule.end(task)
    if not task.weekly_crew or start is None or end is None or rest <= 0:
        return _shares(task.assignees, names)
    pieces = crew_pieces(task, start, end)
    capacity = [
        sum(
            overlap_hours(project, holidays, day, left, right)
            for day in Period(left.date(), right.date()).days()
        )
        * assignees_rate(
            crew,
            project.members,
            project.parameters,
            task.parameters,
            project.ratio_limits,
        )
        for left, right, crew in pieces
    ]
    total = sum(capacity)
    if not total > 0:
        return _shares(task.assignees, names)
    done = total_effort(task) - rest
    weights: dict[str, float] = {}
    for (_, _, crew), hours in zip(pieces, capacity):
        hours *= total_effort(task) / total  # 工数に合わせる(週の重みの比は変えない)
        left_over = max(0.0, hours - done)
        done = max(0.0, done - hours)
        for key, _, share in _shares(crew, names):
            weights[key] = weights.get(key, 0.0) + left_over * share
    whole = sum(weights.values())
    if not whole > 0:
        return _shares(task.assignees, names)
    return [(key, 0.0, value / whole) for key, value in weights.items()]


def _backlog_by_team(
    project: Project, split: dict[str, float]
) -> list[tuple[str, float]]:
    """メンバーごとの残りの工数を、所属の割合で各チームに配る。チームに入っていない人は`チームなし`、担当なしは`未割り当て`。
    メンバーのいるチームがなければ空(チーム別を出さない)。"""
    names = {entry.id: entry.name for entry in project.teams}
    hours: dict[str, float] = {name: 0.0 for name in teams_with_members(project)}
    if not hours:
        return []
    hours[NO_TEAM] = 0.0
    for member in project.members:
        if not member.teams:
            hours[NO_TEAM] += split.get(member.name, 0.0)
        for membership in member.teams:
            hours[names[membership.team_id]] += (
                split.get(member.name, 0.0) * membership.percent / 100
            )
    hours[UNASSIGNED] = split.get(UNASSIGNED, 0.0)
    return [(name, value) for name, value in hours.items() if value > 0]


def _late_kind(
    task: Task,
    project: Project,
    holidays: dict[date, str],
    now: datetime,
    schedule: Schedule,
    basis: LateBasis = LateBasis.DELAY,
) -> str | None:
    """遅れの種類(要望 98・108)。予定超過(ガントチャートの赤みと同じ判定)なら`overdue`、`警告を含む`で警告なら`warning`、それ以外は None。"""
    if is_overdue(task, project, holidays, now, schedule):
        return "overdue"
    if (
        basis is LateBasis.WARNING
        and warning_pace(task, project, holidays, now, schedule) is not None
    ):
        return "warning"
    return None


@dataclass(frozen=True)
class _LateTask:
    """遅れた 1 タスクの、残りの全量(期間で按分しない)の担当者ごとの内訳と、取り戻す期限(要望 104)。"""

    task_id: str
    name: str
    kind: str  # overdue / warning
    due: (
        date | None
    )  # 警告は完了予定・締切の早いほう。予定超過と、日程のないものは None
    split: dict[str, float]


@dataclass
class _BacklogParts:
    """1 プロジェクトぶんの残りの工数の集計の途中経過(重ねるときは、これを足し合わせる)。"""

    split: dict[
        str, float
    ]  # 担当者(メンバーでない人と担当なしは「未割当」)ごとの残りの工数
    by_status: dict[Status, float]
    unset: int  # 工数のない未終了のタスク
    ends: list[datetime]  # 数えたタスクの完了予定・締切(必要人数の期間を決める)
    overdue_split: dict[str, float] = field(
        default_factory=dict
    )  # split のうち、遅れたタスクの分
    overdue_count: int = 0  # 予定超過のタスクの件数(絞り込みの範囲に担当がいるもの)
    warning_split: dict[str, float] = field(
        default_factory=dict
    )  # split のうち、警告のタスクの分
    warning_count: int = 0  # 警告のタスクの件数
    late_tasks: list[_LateTask] = field(default_factory=list)  # 遅れのタスクごとの内訳


def _backlog_parts(
    project: Project,
    period: Period,
    kind: PeriodKind,
    now: datetime,
    holidays: dict[date, str],
    member: Scope,
    basis: LateBasis = LateBasis.DELAY,
) -> _BacklogParts:
    schedule = Schedule(project, holidays)
    names = [m.name for m in project.members]
    scoped = _names(member)
    unset = 0
    ends: list[datetime] = []
    split = {name: 0.0 for name in (*names, UNASSIGNED)}
    by_status = {status: 0.0 for status in OPEN_STATUSES}
    overdue_split = {name: 0.0 for name in (*names, UNASSIGNED)}
    overdue_count = 0
    warning_split = {name: 0.0 for name in (*names, UNASSIGNED)}
    warning_count = 0
    late_tasks: list[_LateTask] = []
    targets = [
        task
        for task in _tasks(project, member)
        if task.status in OPEN_STATUSES and task.kind is TaskKind.NORMAL
    ]
    spans = [(schedule.start(task), schedule.end(task)) for task in targets]
    dates = [
        moment.date()
        for pair in spans
        if None not in pair
        for moment in pair
        if moment is not None
    ]
    table = (
        _WorkHours(project, holidays, min(dates), max(dates))
        if dates and kind is not PeriodKind.ALL
        else None
    )
    for task in targets:
        fraction = (
            1.0
            if kind is PeriodKind.ALL
            else _counted_fraction(
                task, project, schedule, period, now, holidays, table
            )
        )
        if fraction <= 0:
            continue
        if not (isfinite(total_effort(task)) and total_effort(task) > 0):
            unset += 1
            continue
        ends.extend(
            moment
            for moment in (schedule.end(task), task.deadline)
            if moment is not None
        )
        rest = remaining_hours(task, project, holidays, now)
        due = max(
            0.0, rest - total_effort(task) * (1 - fraction)
        )  # 期間の終わりまでに予定した工数 − 消化分
        late = _late_kind(task, project, holidays, now, schedule, basis)
        if late is not None:
            ends_of_task = [
                moment.date()
                for moment in (schedule.end(task), task.deadline)
                if moment is not None
            ]
            late_tasks.append(
                _LateTask(
                    task.id,
                    task.name,
                    late,
                    min(ends_of_task) if late == "warning" and ends_of_task else None,
                    {
                        key: rest * share
                        for key, _, share in _remaining_shares(
                            task, project, schedule, holidays, rest, names
                        )
                    },
                )
            )
        counted = False
        for key, _, share in _remaining_shares(
            task, project, schedule, holidays, rest, names
        ):
            portion = due * share
            split[key] += portion
            if late == "overdue":
                overdue_split[key] += portion
            elif late == "warning":
                warning_split[key] += portion
            if scoped is None or key in scoped:
                by_status[task.status] += portion * _factor(member, key)
                counted = counted or (late is not None and portion > 0)
        if late == "overdue":
            overdue_count += counted
        elif late == "warning":
            warning_count += counted
    return _BacklogParts(
        split,
        by_status,
        unset,
        ends,
        overdue_split,
        overdue_count,
        warning_split,
        warning_count,
        late_tasks,
    )


def _nth_workday(start: date, count: int, holidays: dict[date, str]) -> date:
    """start を 1 日目として、count 番目の稼働日(通常カレンダー)。1 年見て足りなければ最後に見た日。"""
    found, day = 0, start
    for offset in range(366):
        day = start + timedelta(days=offset)
        found += is_workday(day, holidays)
        if found >= max(1, count):
            break
    return day


def _catch_up_people(
    parts: list[_BacklogParts],
    shown: list[str],
    member: Scope,
    base: Project,
    holidays: dict[date, str],
    now: datetime,
    rule: CatchUp,
    default_capacity: float,
) -> tuple[float, float]:
    """`タスクごと`の、(予定超過の分の人数, 警告の分の人数)。各タスクの残りの全量を、今日からそのタスクの期限までの
    稼働時間で割って足す。今日の残りが 0 などで稼働時間が 0 なら 1 日分、期限が決まらないタスクはカードの期間で割る。"""
    today = max(now.date(), base.base_date)
    people = {"overdue": 0.0, "warning": 0.0}
    for part in parts:
        for task in part.late_tasks:
            hours = sum(task.split.get(n, 0.0) * _factor(member, n) for n in shown)
            if hours <= 0:
                continue
            due = task.due
            if task.kind == "overdue":
                due = _nth_workday(today, rule.days, holidays)
            capacity = (
                default_capacity
                if due is None
                else _window_hours(base, holidays, (today, due), now)
                or base.daily_hours
            )
            people[task.kind] += hours / capacity
    return people["overdue"], people["warning"]


def _assemble_backlog(
    base: Project,
    period: Period,
    kind: PeriodKind,
    now: datetime,
    holidays: dict[date, str],
    member: Scope,
    parts: list[_BacklogParts],
    supply_from: list[tuple[Member, Project]],
    basis: LateBasis = LateBasis.DELAY,
    catch_up: CatchUp = CatchUp(),
    all_parts: list[_BacklogParts] | None = None,
) -> Backlog:
    """部品を足し合わせて Backlog にする。`all_parts`は、絞り込みのない部品(絞り込み中、候補の余力に使う)。割る側の稼働時間は base のカレンダー(holidays は base の休み)で数える。"""
    scoped = _names(member)
    split: dict[str, float] = {}
    for part in parts:
        for key, value in part.split.items():
            split[key] = split.get(key, 0.0) + value
    split.setdefault(UNASSIGNED, 0.0)
    everyone: dict[str, float] = {}  # 候補の余力に使う、絞り込みのない担当の残り
    for part in all_parts if all_parts is not None else parts:
        for key, value in part.split.items():
            everyone[key] = everyone.get(key, 0.0) + value
    shown = [
        name
        for name in (*(k for k in split if k != UNASSIGNED), UNASSIGNED)
        if scoped is None or name in scoped
    ]
    by_status = {
        status: sum(part.by_status[status] for part in parts)
        for status in OPEN_STATUSES
    }
    hours = sum(split[name] * _factor(member, name) for name in shown)
    overdue_split: dict[str, float] = {}
    for part in parts:
        for key, value in part.overdue_split.items():
            overdue_split[key] = overdue_split.get(key, 0.0) + value
    overdue_hours = sum(
        overdue_split.get(name, 0.0) * _factor(member, name) for name in shown
    )
    warning_split: dict[str, float] = {}
    for part in parts:
        for key, value in part.warning_split.items():
            warning_split[key] = warning_split.get(key, 0.0) + value
    warning_hours = sum(
        warning_split.get(name, 0.0) * _factor(member, name) for name in shown
    )
    late_items: list[LateItem] = []
    for part in parts:
        for item in part.late_tasks:
            item_hours = sum(item.split.get(n, 0.0) * _factor(member, n) for n in shown)
            if item_hours > 0:
                late_items.append(LateItem(item.task_id, item.name, item_hours))
    picked_hours = sum(
        item.hours for item in late_items if item.task_id not in catch_up.skip
    )  # 取り戻す試算に入れる遅れの工数(要望 141)
    ends = [moment for part in parts for moment in part.ends]
    window = _backlog_window(base, period, kind, now, holidays, ends)
    standard = 0.0 if window is None else _window_hours(base, holidays, window, now)
    fallback = (
        window is not None
        and window[0] <= window[1]
        and standard <= 0
        and _next_workday_after(window, holidays)
    )
    capacity = None if window is None else base.daily_hours if fallback else standard
    days = None if capacity is None else capacity / base.daily_hours
    required = hours / capacity if capacity else None
    overdue_people = warning_people = None
    if catch_up.mode is CatchUpMode.TASK and required is not None and capacity:
        overdue_people, warning_people = _catch_up_people(
            parts, shown, member, base, holidays, now, catch_up, capacity
        )
        required = (
            (hours - overdue_hours - warning_hours) / capacity
            + overdue_people
            + warning_people
        )
    supply = nominal = 0.0
    candidates: list[Candidate] = []
    staff: dict[str, Member] = {}
    for m, owner in supply_from:
        in_scope = (
            scoped is None or m.name in scoped
        )  # 絞り込みは、供給(必要人数)にだけ効かせる
        weight = effective_ratio(
            m, owner.parameters, None, owner.ratio_limits
        ) * _factor(member, m.name)
        if in_scope:
            nominal += weight
        # 上書きのあるメンバーは、標準の稼働時間に対するその人の稼働時間の比で数える(標準が 0 のときは数えない)
        scale = 1.0
        if m.work_days and window is not None and standard > 0:
            scale = (
                _window_hours(base, holidays, window, now, work_day_map(m.work_days))
                / standard
            )
        if in_scope:
            supply += weight * scale
        if (
            window is not None
        ):  # 余力 = 稼働できる時間(基準の人の時間)− 担当している残りの工数。候補は、絞り込みの外の人も含める
            mine = everyone.get(m.name, 0.0) * _factor(member, m.name)
            candidates.append(
                Candidate(m.name, weight * standard * scale - mine, weight)
            )
            staff[m.name] = m
    candidates.sort(key=lambda c: (-c.spare_hours, c.name))
    rows = [
        (name, split[name] * _factor(member, name)) for name in shown if split[name] > 0
    ]
    by_team = _backlog_by_team(base, split) if scoped is None else []
    return Backlog(
        hours,
        sum(part.unset for part in parts),
        days,
        required,
        supply,
        rows,
        {k: v for k, v in by_status.items() if v > 0},
        by_team,
        nominal if abs(nominal - supply) > 1e-9 else None,
        overdue_hours,
        sum(part.overdue_count for part in parts),
        basis,
        warning_hours,
        sum(part.warning_count for part in parts),
        catch_up,
        overdue_people,
        warning_people,
        _recovery(base, holidays, now, picked_hours, catch_up, window),
        candidates,
        _investment(
            base,
            holidays,
            now,
            picked_hours,
            candidates,
            staff,
            catch_up,
            window,
        ),
        late_items,
    )


def summarize_backlog(
    project: Project,
    period: Period,
    kind: PeriodKind,
    now: datetime,
    holidays: dict[date, str],
    member: Scope = None,
    basis: LateBasis = LateBasis.DELAY,
    catch_up: CatchUp = CatchUp(),
) -> Backlog:
    """残りの工数(未着手の全量と、実行中・一時停止の消化分を除いた分)の合計と、それを期間内に終えるのに要る人数。全期間以外は、期間の終わりまでに予定した分。
    メンバーで絞るときは、共同タスクのその人の分(割り当て率の比)だけを数える。"""
    parts = [_backlog_parts(project, period, kind, now, holidays, member, basis)]
    all_parts = (
        None
        if member is None
        else [_backlog_parts(project, period, kind, now, holidays, None, basis)]
    )
    return _assemble_backlog(
        project,
        period,
        kind,
        now,
        holidays,
        member,
        parts,
        [(m, project) for m in project.members],
        basis,
        catch_up,
        all_parts,
    )


def summarize_cross_backlog(
    projects: list[Project],
    base: Project,
    period: Period,
    kind: PeriodKind,
    now: datetime,
    holidays: dict[date, str],
    member: Scope = None,
    basis: LateBasis = LateBasis.DELAY,
    catch_up: CatchUp = CatchUp(),
) -> Backlog:
    """複数のプロジェクトを重ねた残りの工数と必要人数。同じ名前のメンバーを同一人物とみなす。
    工数は各プロジェクト自身の日程・休みで数え、割る側(稼働時間)は base(開いているプロジェクト)の稼働可能時間・休みで数える。
    稼働できる人員は、名前ごとに 1 回(projects の先頭に近いプロジェクトの相対比率)。"""
    parts = [
        _backlog_parts(
            p, period, kind, now, effective_holidays(p, holidays), member, basis
        )
        for p in projects
    ]
    all_parts = (
        None
        if member is None
        else [
            _backlog_parts(
                p, period, kind, now, effective_holidays(p, holidays), None, basis
            )
            for p in projects
        ]
    )
    owners = {
        m.name: (m, p) for p in reversed(projects) for m in p.members
    }  # 先頭のプロジェクトが勝つ
    names = list(dict.fromkeys(m.name for p in projects for m in p.members))
    return _assemble_backlog(
        base,
        period,
        kind,
        now,
        effective_holidays(base, holidays),
        member,
        parts,
        [owners[name] for name in names],
        basis,
        catch_up,
        all_parts,
    )


@dataclass
class Dashboard:
    period: Period
    progress: Progress
    loads: dict[str, LoadStats]
    workload: list[WorkloadRow]
    due: list[DueRow]
    team: TeamProgress = field(default_factory=TeamProgress)
    member: str | None = None  # 絞り込み中のメンバー。None は全員
    members: list[str] = field(
        default_factory=list
    )  # プルダウンの選択肢(プロジェクトのメンバーの順)
    team_name: str | None = None  # 絞り込み中のチーム名。member とは同時に使わない
    teams: list[str] = field(
        default_factory=list
    )  # プルダウンの選択肢のチーム(メンバーのいるものだけ)
    cross: CrossSummary | None = (
        None  # 全プロジェクトを重ねるとき。None は開いているプロジェクトだけ
    )
    backlog: Backlog = field(
        default_factory=lambda: Backlog(0.0, 0, None, None, 0.0, [])
    )
    references: int = 0  # 進捗に数えた参照先のプロジェクトの数
    heat: CrossSummary | None = (
        None  # 開いているプロジェクト 1 つ分の日ごとの負荷(全プロジェクトがオフのとき用)
    )
    delta: ProgressDelta | None = None  # 期間中に進んだ分。全期間は None
    previous_delta: ProgressDelta | None = None  # 同じ長さの直前の期間の分
    burndown: Burndown | None = None  # 残りの工数の推移。全期間は None

    @property
    def heat_summary(self) -> CrossSummary | None:
        """`負荷の日ごとの推移`に出す値。全プロジェクトがオンならそれ、オフなら開いているプロジェクトだけ。"""
        return self.cross if self.cross is not None else self.heat

    @property
    def planned_total(self) -> float:
        return sum(row.planned_hours for row in self.workload)

    @property
    def actual_total(self) -> float:
        return sum(row.actual_hours for row in self.workload)


def summarize(
    project: Project,
    period: Period,
    now: datetime,
    holidays: dict[date, str],
    kind: PeriodKind = PeriodKind.ALL,
    member: str | None = None,
    team: str | None = None,
    children: Mapping[str, ChildProject] | None = None,
    late_basis: LateBasis = LateBasis.DELAY,
    catch_up: CatchUp = CatchUp(),
) -> Dashboard:
    """`member`があれば`team`は無視する。存在しない・メンバーのいないチームは絞り込まない。"""
    team_members = team_scope(project, team) if member is None else None
    scope: Scope = member if member is not None else team_weights(project, team)
    delta = previous = burndown = None
    if kind is not PeriodKind.ALL:
        delta = summarize_progress_delta(project, period, now, holidays, scope)
        previous = summarize_progress_delta(
            project, previous_period(period), now, holidays, scope
        )
        burndown = summarize_burndown(project, period, now, holidays, scope)
    else:
        burndown = summarize_burndown(
            project,
            burndown_whole_period(project, period),
            now,
            holidays,
            scope,
            whole=True,
        )
    progress = summarize_progress(project, holidays, now, scope, children)
    if kind is not PeriodKind.ALL:
        progress = replace(
            progress,
            by_member=[
                replace(
                    row, delta=_member_delta(project, period, now, holidays, row.name)
                )
                for row in progress.by_member
            ],
        )
    return Dashboard(
        period,
        progress,
        summarize_loads(project, period, holidays, scope),
        summarize_workload(project, period, now, holidays, scope),
        summarize_due(project, period, now, holidays, scope),
        summarize_team_progress(
            project,
            None if kind is PeriodKind.ALL else period,
            now,
            holidays,
            scope,
            children,
        ),
        member,
        [m.name for m in project.members],
        backlog=summarize_backlog(
            project, period, kind, now, holidays, scope, late_basis, catch_up
        ),
        team_name=team if team_members is not None else None,
        teams=teams_with_members(project),
        references=len(children or {}),
        delta=delta,
        previous_delta=previous,
        burndown=burndown,
    )
