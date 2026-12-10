"""판정에 쓴 법이 지난 점검 뒤 바뀌었거나 곧 바뀌는지(data/laws.csv). 런타임에 외부를 부르지 않는다."""

from __future__ import annotations

from datetime import date, timedelta

from .engine import Result
from .tables import Tables

MAX_UPCOMING = 5


def used_laws(t: Tables, res: Result) -> list[str]:
    """이 판정(되묻는 중이면 경우별 결과)에 쓴 규칙과 그 할 일의 근거 법 이름들."""
    rules = []
    if res.outcome:
        rules += list(res.outcome.fired)
    for c in res.cases:
        if c.outcome:
            rules += list(c.outcome.fired)
    laws: list[str] = []
    sids = [sid for r in rules for sid in r.sources]
    sids += [sid for r in rules for step in r.steps for sid in t.steps[step].sources]  # 할 일의 근거(위생교육 등)도
    for sid in sids:
        law = t.sources[sid].law
        if law not in laws:
            laws.append(law)
    return laws


def _url(ref: str, effective: str) -> str:
    return f"https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq={ref}&efYd={effective.replace('-', '')}"


def _line(t: Tables, d, names: list[str]) -> str:
    who = "·".join(names)
    what = d.note or "쓰는 조문이 바뀌는지는 아직 확인하지 못했어요"
    law = f"[{d.law}]({_url(d.ref, d.effective)})" if d.ref else d.law
    return f"- {d.effective} {law} 개정 시행 — {who} 판정에 쓰는 법이에요. {what}"


def notes(t: Tables, item_laws: list[tuple[str, list[str]]], baseline: str | None, today: date) -> tuple[list[str], list[str], int]:
    """(바뀐 법 줄, 곧 바뀌는 법 줄, 확인해 보니 쓰는 조문이 그대로인 개정 수).
    바뀐 법: baseline < 시행일 ≤ 오늘. 곧 바뀌는 법: 오늘 < 시행일 ≤ 오늘+365일(시행일 순 최대 5줄)."""
    users: dict[str, list[str]] = {}
    for name, laws in item_laws:
        for law in laws:
            users.setdefault(law, [])
            if name not in users[law]:
                users[law].append(name)
    d_today = today.isoformat()
    horizon = (today + timedelta(days=365)).isoformat()
    changed: list[str] = []
    upcoming: list[str] = []
    same = 0
    rows = sorted((d for d in t.laws if d.status == "예정" and d.law in users), key=lambda d: (d.effective, d.law))
    for d in rows:
        if baseline is not None and baseline < d.effective <= d_today:
            if d.touches == "그대로":
                continue
            line = _line(t, d, users[d.law])
            if d.effective > t.version:
                line += f" 규칙표({t.version}판)는 이 개정 전 기준이에요."
            changed.append(line)
        elif d_today < d.effective <= horizon:
            if d.touches == "그대로":
                same += 1
            elif len(upcoming) < MAX_UPCOMING:
                upcoming.append(_line(t, d, users[d.law]))
    return changed, upcoming, same
