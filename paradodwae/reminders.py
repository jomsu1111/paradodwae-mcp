"""저장된 가게의 알림: 다시 해야 하는 할 일의 기한, 통신판매업 신고 면제(직전 해 거래 50회 미만) 알림.

- 기한은 안내(guide_step)에서 끝냈다고 적은 날 + steps.yaml의 renew 주기로만 계산한다(근거 있는 주기만).
- 세금 신고 기한은 data/calendar.yaml의 매년 같은 날짜(근거 조문 있음)를, 그 앞 할 일(사업자등록)을 끝낸 가게에만 보인다.
- 거래 횟수는 사용자가 말한 숫자만 연도별로 둔다(어떤 거래인지는 저장하지 않는다).
- 오늘 날짜(clock.today)와 비교하므로 같은 날에는 같은 글자가 나온다.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta
from functools import lru_cache

import yaml

from . import store as st
from .tables import DATA_DIR, Tables, unsourced_numbers

SOON_DAYS = 30  # 이 날수 안에 다가오면 '곧'으로 표시
ORDER_LIMIT = 50  # 통신판매업 신고 면제 고시 제2조제1호(ECOM_EXEMPT): 직전년도 거래횟수 50회 미만
ORDER_WARN = 40  # 올해 횟수가 이만큼이면 미리 알린다
ECOM_STEP = "ECOM_REPORT"


def add_months(d: date, months: int) -> date:
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def due_entries(t: Tables, shop: st.Store, item: str | None = None) -> list[tuple[date, str, str]]:
    """(기한, 할 일 id, 물건 이름 또는 "") — 기한 순. item을 주면 그 물건과 가게 공통 것만."""
    out = []
    for (owner, sid), done_on in shop.progress.items():
        step = t.steps.get(sid)
        if not step or not step.renew_months:
            continue
        if item is not None and owner not in ("", item):
            continue
        out.append((add_months(date.fromisoformat(done_on), step.renew_months), sid, owner))
    return sorted(out)


def keep_until(t: Tables, shop: st.Store, today: date) -> date | None:
    """가장 늦은 기한(다시 할 일 + 매년 신고 기한의 다음 날짜) + 30일. 기한이 없으면 None."""
    done = {sid for (_, sid) in shop.progress}
    dues = [d for d, _, _ in due_entries(t, shop)] + [next_on(y, today) for y in yearly() if y.after in done]
    return max(dues) + timedelta(days=SOON_DAYS) if dues else None


def refresh_keep(t: Tables, shop: st.Store, today: date) -> None:
    """들를 때마다 보관 기한을 다시 잡는다(기한이 지나면 보통 30일 규칙으로 돌아간다)."""
    st.set_keep_until(shop, keep_until(t, shop, today), today)


def due_lines(t: Tables, shop: st.Store, today: date, item: str | None = None) -> list[str]:
    grouped: dict[tuple[date, str], list[str]] = {}  # 같은 영업으로 함께 적은 할 일은 한 줄로
    for due, sid, owner in due_entries(t, shop, item):
        grouped.setdefault((due, sid), []).append(owner)
    lines = []
    for (due, sid), owners in grouped.items():
        step = t.steps[sid]
        days = (due - today).days
        mark = "⏰ 지났어요" if days < 0 else ("⚠️ 곧" if days <= SOON_DAYS else "📅")
        who = "가게 공통" if "" in owners else "·".join(owners)
        lines.append(f"- {mark} {step.title}({who}) — {due.isoformat()}까지 다시 해요. {step.renew}")
    return lines


_YEAR = re.compile(r"(\d{4})\s*년")
_COUNT = re.compile(r"(\d[\d,]*)\s*(?:회|번|건)")


def parse_orders(text: str, today: date) -> tuple[int, int] | None:
    """'작년 거래 30번', '2026년 45건', '올해 12회' → (연도, 횟수). 횟수가 없으면 None."""
    text = text.strip()
    if not text:
        return None
    if len(_COUNT.findall(text)) > 1:
        return None  # "작년 49번, 올해 12번"처럼 두 해를 한꺼번에 말하면 하나를 버리지 않고 다시 묻는다
    m = _COUNT.search(text) or re.fullmatch(r"(\d[\d,]*)", text)
    if not m:
        return None
    if re.match(r"\s*(?:회|번|건)?\s*(?:미만|이하|아래|안\s*(?:돼|되|넘)|못\s*(?:돼|되|넘)|이내)", text[m.end(1):]):
        return None  # "50회 미만"은 정확한 횟수가 아니다(50으로 적으면 면제가 아니라고 잘못 알린다)
    if text[: m.start(1)].rstrip().endswith(("-", "−", "마이너스")):
        return None  # 음수 횟수는 읽지 않는다
    count = int(m.group(1).replace(",", ""))
    y = _YEAR.search(text)
    if y:
        year = int(y.group(1))
    elif re.search(r"작년|지난\s*해|전년|지난\s*1년|직전\s*해|직전\s*연도|직전\s*년도|작년도", text):
        year = today.year - 1
    else:
        year = today.year
    return year, count


def order_lines(t: Tables, shop: st.Store, today: date) -> list[str]:
    """거래 횟수를 적은 가게만. 통신판매업 신고를 끝냈다고 적었으면 알리지 않는다."""
    if not shop.orders or ("", ECOM_STEP) in shop.progress:
        return []
    last, cur = shop.orders.get(today.year - 1), shop.orders.get(today.year)
    lines = []
    if last is not None:
        if last >= ORDER_LIMIT:
            lines.append(f"- ⚠️ 작년({today.year - 1}년) 거래가 {last}회라 '직전 해 거래 {ORDER_LIMIT}회 미만' 면제에 들지 않아요. "
                         "간이과세자가 아니면 올해 통신판매업 신고를 해요.")
        else:
            lines.append(f"- ✅ 작년({today.year - 1}년) 거래가 {last}회라 올해는 통신판매업 신고 면제 기준({ORDER_LIMIT}회 미만)에 들어요.")
    if cur is not None:
        if cur >= ORDER_LIMIT:
            lines.append(f"- ⚠️ 올해({today.year}년) 거래가 {cur}회로 {ORDER_LIMIT}회를 넘었어요. 내년({today.year + 1}년)에는 간이과세자가 아니면 통신판매업 신고가 필요해요.")
        elif cur >= ORDER_WARN:
            lines.append(f"- 📈 올해({today.year}년) 거래가 {cur}회예요. {ORDER_LIMIT}회가 되면 내년에는 간이과세자가 아니면 통신판매업 신고가 필요해요.")
        else:
            lines.append(f"- 올해({today.year}년) 거래는 {cur}회로 적었어요. {ORDER_WARN}회가 넘으면 미리 알려 드려요.")
    if lines:
        lines.append("- 횟수는 말씀하신 숫자예요. 청약철회(취소·반품)한 거래는 세지 않아요. "
                     f"근거: {t.sources['ECOM_EXEMPT'].law} 제2조")
    return lines


# ---- 매년 돌아오는 신고 기한(세금 등) ----

@dataclass(frozen=True)
class Yearly:
    did: str
    after: str  # 이 할 일을 끝냈다고 적은 가게에만
    month: int
    day: int
    title: str
    text: str
    sources: tuple[str, ...]


@lru_cache(maxsize=1)
def _calendar() -> dict:
    path = DATA_DIR / "calendar.yaml"
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}


def calendar_note() -> tuple[str, tuple[str, ...]]:
    """기한 아래 붙이는 공통 안내(예: 공휴일이면 다음 날) 한 문장과 근거."""
    n = _calendar().get("note") or {}
    return n.get("text", ""), tuple(n.get("sources") or ())


@lru_cache(maxsize=1)
def yearly() -> tuple[Yearly, ...]:
    raw = _calendar()
    out = []
    for did, v in (raw.get("deadlines") or {}).items():
        m, d = (int(x) for x in str(v["date"]).split("-"))
        out.append(Yearly(did, v["after"], m, d, v["title"], v.get("text", ""), tuple(v.get("sources") or ())))
    return tuple(out)


def check(t: Tables) -> list[str]:
    errors = []
    for y in yearly():
        if y.after not in t.steps:
            errors.append(f"calendar {y.did}: 모르는 할 일 {y.after}")
        try:
            date(2027, y.month, y.day)
        except ValueError:
            errors.append(f"calendar {y.did}: 날짜 {y.month}-{y.day}")
        if not y.sources:
            errors.append(f"calendar {y.did}: 근거가 없음")
        errors += [f"calendar {y.did}: 근거 {s}" for s in y.sources if s not in t.sources]
        errors += [f"calendar {y.did}: '{n}'이 근거 발췌에 없음" for n in unsourced_numbers(t, y.title + " " + y.text, y.sources)]
        # 날짜 자체도 발췌로 뒷받침돼야 한다(예: '25일'·'5월 31일'이 발췌에 있어야)
        if y.sources and not any(f"{y.day}일" in t.sources[s].excerpt.replace(" ", "") for s in y.sources if s in t.sources):
            errors.append(f"calendar {y.did}: {y.day}일이 근거 발췌에 없음")
    text, ids = calendar_note()
    if text and not ids:
        errors.append("calendar note: 근거가 없음")
    errors += [f"calendar note: 근거 {s}" for s in ids if s not in t.sources]
    errors += [f"calendar note: '{n}'이 근거 발췌에 없음" for n in unsourced_numbers(t, text, ids)]
    return errors


def next_on(y: Yearly, today: date) -> date:
    d = date(today.year, y.month, y.day)
    return d if d >= today else date(today.year + 1, y.month, y.day)


def shifted(d: date) -> date:
    """토·일이면 다음 월요일(국세기본법 제5조, calendar.yaml note의 근거). 공휴일은 표가 없어 note 문장으로만 알린다."""
    if not calendar_note()[1]:
        return d
    return d + timedelta(days=(7 - d.weekday()) % 7) if d.weekday() >= 5 else d


def yearly_lines(t: Tables, shop: st.Store, today: date) -> list[str]:
    """앞 할 일을 끝낸 가게만. 30일 안 기한은 모두 '곧'으로, 그 밖에는 가장 가까운 것 하나만."""
    done = {sid for (_, sid) in shop.progress}
    items = sorted(((next_on(y, today), y) for y in yearly() if y.after in done), key=lambda p: p[0])
    if not items:
        return []
    soon = [(d, y) for d, y in items if (d - today).days <= SOON_DAYS]
    # 30일 밖이면 가장 가까운 날짜 하나(같은 날 기한은 일반·간이처럼 누구 것인지 달라 모두)
    pick = soon or [(d, y) for d, y in items if d == items[0][0]]
    lines = []
    for d, y in pick:
        real = shifted(d)
        moved = f"({d.month}월 {d.day}일이 주말이라 미뤄짐)" if real != d else ""
        mark = "⚠️ 곧" if (d - today).days <= SOON_DAYS else "📅"
        lines.append(f"- {mark} {y.title} — {real.isoformat()}까지{moved}. {y.text}")
    note, _ = calendar_note()
    if note:
        lines.append(f"- {note}")
    return lines


def reminder_block(t: Tables, shop: st.Store, today: date, item: str | None = None, orders: bool = True) -> str:
    lines = due_lines(t, shop, today, item) + yearly_lines(t, shop, today) + (order_lines(t, shop, today) if orders else [])
    return "**⏰ 기한·알림**\n" + "\n".join(lines) if lines else ""
