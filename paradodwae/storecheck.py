"""가게 점검: 물건 여러 개를 같은 엔진으로 판정해 급한 것부터 묶어 보인다. 저장·지우기 도구의 글도 여기서 만든다.

입력 items는 한 줄에 물건 하나, "물건 이름 | 분류 | 그 물건에 대해 사용자가 한 말". 분류·말은 비워도 된다."""

from __future__ import annotations

import re
from datetime import date

from . import reminders as rm
from . import store as st
from .clock import today as _today
from .engine import Result, decide
from .formatting import ICON, RULE, _contacts, _footer, _steps, josa
from .lawchange import notes as law_notes
from .lawchange import used_laws
from .parse import Parsed, _as_text, parse, resolve_category
from .tables import Tables

MAX_CHARS = 4000
MAX_INPUT = 2000
MAX_LINE = 200
MAX_NAME = 20
ORDER = ("팔 수 없음", "조건부", "판정 불가", "ask", "팔 수 있음")
GROUP_TITLE = {
    "팔 수 없음": "❌ 지금 방식으로는 못 팔아요",
    "조건부": "⚠️ 할 일을 마치면 팔 수 있어요",
    "판정 불가": "❔ 규칙표로 정할 수 없어요",
    "ask": "❓ 답이 더 필요해요",
    "팔 수 있음": "✅ 바로 팔 수 있어요",
}
COUNT_ICON = {"팔 수 없음": "❌", "조건부": "⚠️", "판정 불가": "❔", "ask": "❓", "팔 수 있음": "✅"}
COUNT_LABEL = {"팔 수 없음": "못 팔아요", "조건부": "할 일 있음", "판정 불가": "규칙표 밖", "ask": "답이 더 필요", "팔 수 있음": "바로 팔아요"}
_CODE_WORDS = re.compile(r"(내\s*)?가게\s*코드(는|가|를)?\s*:?\s*")


# ---- 입력 ----

def split_items(text: str) -> tuple[list[tuple[str, str, str]], int]:
    """(이름, 분류, 말) 줄들과 버린 줄 수. 입력 2,000자·줄 200자까지."""
    out: list[tuple[str, str, str]] = []
    dropped = 0
    lines = _as_text(text)[:MAX_INPUT].splitlines()
    filled = [l for l in lines if l.strip()]
    pieces = re.split(r"[,，、]", filled[0]) if len(filled) == 1 else []
    if len(pieces) > 1 and "|" not in filled[0] and "/" not in filled[0] \
            and all(len(x.strip()) <= 15 and not (re.search(r"(?:다|고|서|며)\s*$", x.strip()) or (x.strip().endswith("요") and (len(x.strip()) >= 4 or " " in x.strip())))
            for x in pieces):
        lines = re.split(r"[,，、]", filled[0])  # "반찬, 고춧가루, 수제 비누"처럼 한 줄에 쉼표로 나열한 것은 물건 여러 개
    for raw in lines:
        line = raw.strip().lstrip("-•*").strip()
        line = re.sub(r"^(?:\d{1,2}\s*[.)]|[①-⑳])\s*", "", line)  # "1. 반찬", "2) 고춧가루"
        line = line.strip(" []\"'")  # '["반찬", "고춧가루"]'처럼 목록 모양으로 보낸 것
        if not line:
            continue
        cells = [c.strip() for c in line[:MAX_LINE].split("|", 2)]
        cells += [""] * (3 - len(cells))
        name, cat, said = cells
        if "/" in name and ":" in name:
            # 도구가 알려 준 답 모양("반찬 / 어디서 만드나: 공유주방")을 그대로 보낸 경우: 이름과 답을 가른다
            name, answer = (x.strip() for x in name.split("/", 1))
            said = f"{answer} {said}".strip()
        said = _CODE_WORDS.sub("", said)
        code = st.find_code(said)
        if code:
            said = re.sub(r"(?<![A-Za-z0-9])" + code[:3] + r"-?" + code[3:] + r"(?![A-Za-z0-9])", "", said, flags=re.I)
        said = said.strip(" ,·")
        if not name and not said:
            dropped += 1
            continue
        out.append((name, cat, said))
    return out, dropped


def analyze(t: Tables, name: str, cat: str, said: str) -> tuple[Parsed, Result]:
    p = parse(t, message=said or name, item=name, category=cat)
    return p, decide(t, p)


def analyze_stored(t: Tables, it: st.StoredItem) -> tuple[Parsed, Result]:
    p = parse(t, message="", item=it.name, category=it.category, claims=", ".join(it.claims),
              certs=", ".join(it.certs), **it.facts)
    return p, decide(t, p)


def _safe_name(t: Tables, p: Parsed) -> str:
    """전화번호·주소·메일이 이름에 섞이지 않게: 20자 넘거나 숫자 4개 연속이거나 @가 있으면 품목표 이름이나 분류 이름."""
    name = (p.name or "").strip()
    if not name or len(name) > MAX_NAME or re.search(r"\d{4}", name) or "@" in name:
        name = p.item.name if p.item else (p.category or (p.confirm[0] if p.confirm else ""))
    return name


def to_stored(t: Tables, p: Parsed, given_cat: str) -> st.StoredItem | None:
    """저장할 값만 뽑는다(원문 문장은 버린다). 물건도 분류도 모르면 None."""
    if p.category is None and not p.confirm:
        return None
    name = _safe_name(t, p)
    if not name:
        return None
    facts = {k: v for k, v in p.facts.items() if k not in p.inferred}
    cat = p.category or (resolve_category(t, given_cat) or "")
    return st.StoredItem(name, cat, facts, p.certs, tuple(w.display for w in p.claims))


# ---- 출력 ----

def _status(res: Result) -> str:
    if res.kind == "decided" and res.outcome:
        return res.outcome.verdict
    if res.kind == "not_implemented":
        return "판정 불가"
    return "ask"


def _link(t: Tables, res: Result) -> str:
    o = res.outcome
    if not o or not o.deciding.sources:
        return ""
    s = t.sources[o.deciding.sources[0]]
    return f"  근거: [{s.law} {s.article}]({s.url})"


def _item_lines(t: Tables, name: str, p: Parsed, res: Result, common: list[str], code: str | None, level: int,
                done: frozenset[str] = frozenset()) -> list[str]:
    status = _status(res)
    lines: list[str] = []
    if status == "ask":
        if res.kind == "confirm":
            a, b = p.confirm
            lines.append(f"- **{name}** — 분류가 엇갈려요: {josa(a, '으로', '로')} 볼까요, {josa(b, '으로', '로')} 볼까요?")
            answer = f"{name} | {a} |"
        elif res.kind == "no_item":
            lines.append(f"- **{name}** — 무엇인지 몰라요. 분류를 함께 적어 주세요")
            answer = f"{name} | (분류) |"
        else:
            f = t.facts[res.asks[0]]
            cases = []
            for c in res.cases:
                icon = ICON[c.outcome.verdict] if c.outcome else "/".join(ICON[v] for v in c.verdicts)
                cases.append(f"{'·'.join(c.values)} → {icon}")
            lines.append(f"- **{name}** — {f.question} ({' · '.join(cases)})")
            answer = f"{name} / {f.label}: {f.example_value}"
        prefix = f"가게 코드 {code}, " if code else ""
        lines.append(f'  답은 "{prefix}{answer}"처럼 보내 주세요')
        return lines
    if res.kind == "not_implemented":
        lines.append(f"- **{name}** — '{p.category}' 분류는 아직 판정 근거를 다 갖추지 못했어요")
        return lines
    o = res.outcome
    assert o is not None
    line = f"- **{name}** — {o.deciding.reason}"
    if res.alt and level < 2:
        phrase, alt = res.alt
        line += f" · 💡 {phrase} → {ICON[alt.verdict]} {alt.verdict}"
    lines.append(line)
    if status in ("조건부", "팔 수 있음") and level < 3:
        all_own = [s for s in _steps(t, o.fired) if s not in common]
        own = [t.steps[s].title for s in all_own if s not in done]
        finished = len(all_own) - len(own)
        if own:
            lines.append("  할 일: " + " → ".join(own[:4]) + (" 외" if len(own) > 4 else "") + (f" ({finished}개 끝냄)" if finished else ""))
        elif finished:
            lines.append(f"  할 일: ✅ {finished}개 모두 끝냈다고 적었어요")
    if p.claims:
        lines.append("  🚫 쓰면 안 되는 표현: " + ", ".join(f'"{w.display}"' for w in p.claims))
    if level < 1:
        link = _link(t, res)
        if link:
            lines.append(link)
    return lines


def _shared_steps(t: Tables, entries) -> list[tuple[tuple[str, ...], list[str]]]:
    """판정이 정해진 물건 2개 이상에 같이 나온 할 일을, 걸리는 물건 묶음별로(steps.yaml 순서).
    [(물건 이름들, 할 일 id들)] — 묶음 순서는 처음 나온 할 일 순서."""
    if len(entries) < 2:
        return []
    who: dict[str, list[str]] = {}
    for name, _, res in entries:
        if res.kind == "decided" and res.outcome and res.outcome.verdict in ("조건부", "팔 수 있음"):
            for s in _steps(t, res.outcome.fired):
                who.setdefault(s, []).append(name)
    groups: list[tuple[tuple[str, ...], list[str]]] = []
    for s in t.steps:
        names = tuple(who.get(s, ()))
        if len(names) < 2:
            continue
        for g in groups:
            if g[0] == names:
                g[1].append(s)
                break
        else:
            groups.append((names, [s]))
    return groups


SELLER_STEPS = ("BIZ_REG", "BIZ_REG_FARM", "ESCROW_CERT", "ECOM_REPORT")
SELLER_SOURCES = ("VAT_8", "ECOM_ENF13", "ECOM_EXEMPT_2")


def _seller_block(t: Tables, entries, done: frozenset[str] = frozenset()) -> str | None:
    """판매자 한 사람에게 한 번만 걸리는 준비를 법이 정한 순서로. 온라인으로 파는(통신판매업 신고가 나온) 물건이 있을 때만.
    사업자등록증명과 구매안전서비스 이용 확인증이 통신판매업 신고 서류라서 이 순서다(전자상거래법 시행령 제13조)."""
    used: set[str] = set()
    for _, _, res in entries:
        if res.kind == "decided" and res.outcome and res.outcome.verdict in ("조건부", "팔 수 있음"):
            used.update(_steps(t, res.outcome.fired))
    if "ECOM_REPORT" not in used:
        return None
    biz = t.steps["BIZ_REG"].title
    if "BIZ_REG_FARM" in used:
        biz += "(가공하지 않은 농산물만 팔면 면세사업자로)"
    lines = [
        "**🧾 판매자 준비 순서** (가게 전체에 한 번)",
        f"1. **{biz}** — {t.steps['BIZ_REG'].detail} 통신판매업 신고 때 사업자등록증명을 확인해요",
        f"2. **{t.steps['ESCROW_CERT'].title}** — {t.steps['ESCROW_CERT'].detail}",
        f"3. **{t.steps['ECOM_REPORT'].title}** — 직전 해 거래가 50회 미만이거나 간이과세자면 하지 않아도 돼요. "
        "청약철회(반품 등)된 거래는 횟수에 넣지 않아요. 면제여도 입점할 곳이 신고증을 내라고 하면 신고해야 입점할 수 있어요(가입 안내 확인)",
        "- 근거: " + " · ".join(f"[{t.sources[i].law} {t.sources[i].article}]({t.sources[i].url})" for i in SELLER_SOURCES),
    ]
    for i, sids in enumerate((("BIZ_REG", "BIZ_REG_FARM"), ("ESCROW_CERT",), ("ECOM_REPORT",)), 1):  # 가게 공통으로 끝낸 것은 표시
        if any(x in done for x in sids):
            lines[i] = lines[i].replace(f"{i}. **", f"{i}. ✅ **", 1) + " (끝냄)"
    return "\n".join(lines)


def _contact_ids(t: Tables, entries) -> list[str]:
    ids: list[str] = []
    for _, p, res in entries:
        rules = list(res.outcome.fired) if res.outcome else [r for c in res.cases if c.outcome for r in c.outcome.fired]
        cat = t.categories.get(p.category or "", {})
        for i in [c for r in rules for c in r.contacts] + list(cat.get("contacts", [])):
            if i not in ids:
                ids.append(i)
    return ids[:5]


def render_check(
    t: Tables,
    entries: list[tuple[str, Parsed, Result]],
    today: date,
    code: str | None = None,
    baseline: str | None = None,
    top: list[str] | None = None,
    extra_notes: list[str] | None = None,
    reminders: str = "",
    done: dict[str, frozenset[str]] | None = None,
) -> str:
    """entries: (이름, Parsed, Result). code가 있으면 저장된 가게, baseline이 있으면 '바뀐 법'도 본다."""
    done = done or {}
    seller = _seller_block(t, entries, done.get("", frozenset()))
    shared = _shared_steps(t, entries)
    if seller:  # 판매자 준비 순서에 이미 적은 것은 빼고, 물건별 할 일에서도 뺀다
        shared = [(n, [s for s in ids if s not in SELLER_STEPS]) for n, ids in shared]
        shared = [(n, ids) for n, ids in shared if ids]
    common = [s for _, ids in shared for s in ids] + (list(SELLER_STEPS) if seller else [])
    decided = [n for n, _, r in entries if r.kind == "decided" and r.outcome and r.outcome.verdict in ("조건부", "팔 수 있음")]
    item_laws = [(name, used_laws(t, res)) for name, _, res in entries]
    changed, upcoming, same = law_notes(t, item_laws, baseline, today)
    groups: dict[str, list] = {k: [] for k in ORDER}
    for e in entries:
        groups[_status(e[2])].append(e)
    counts = " · ".join(f"{COUNT_ICON[k]} {COUNT_LABEL[k]} {len(groups[k])}" for k in ORDER)

    def build(level: int) -> str:
        blocks: list[str] = list(top or [])
        blocks.append(f"### 🏪 가게 점검 — 물건 {len(entries)}개 ({today.isoformat()})\n{counts}")
        for k in ORDER:
            if groups[k]:
                lines = [f"**{GROUP_TITLE[k]}**"]
                for name, p, res in groups[k]:
                    lines += _item_lines(t, name, p, res, common, code, level, done.get(name, frozenset()))
                blocks.append("\n".join(lines))
        if seller:
            blocks.append(seller)
        if shared:
            lines = ["**📋 여러 물건에 같이 걸리는 할 일** (한 번만 하면 돼요)"]
            for names, ids in shared:
                label = "팔 수 있는 물건 모두" if len(names) == len(decided) else "·".join(names)
                lines.append(f"- {label}: " + " → ".join(t.steps[s].title for s in ids))
            blocks.append("\n".join(lines))
        if baseline is not None and baseline < today.isoformat():
            title = f"**📅 지난 점검({baseline}) 뒤 바뀐 법**"
            blocks.append(title + "\n" + ("\n".join(changed) if changed else "- 이 가게 물건 판정에 쓰는 법 중 새로 시행된 개정은 없어요"))
        if level < 4:
            body = "\n".join(upcoming) if upcoming else "- 1년 안에 시행될 개정 중 쓰는 조문이 바뀌는 것은 없어요"
            if same:
                body += f"\n- 그 밖에 개정 {same}건은 원문을 대조해 보니 쓰는 조문이 그대로예요"
            blocks.append("**📅 곧 바뀌는 법**\n" + body)
        if reminders:
            blocks.append(reminders)
        contacts = _contact_ids(t, entries)
        if contacts:
            blocks.append(_contacts(t, contacts))
        if extra_notes:
            blocks.append("**참고:** " + " / ".join(extra_notes))
        first = entries[0][0] if entries else "반찬"
        tail = [RULE, f'물건마다 자세한 할 일·근거는 "{first} 팔아도 돼?"처럼 하나씩 물어 보세요.']
        if code:
            if not (top and top[0].startswith("### 🏪 가게를 저장했어요")):  # 방금 저장했으면 맨 위에 이미 있다
                tail.append(f'**가게 코드:** {code}\n30일 동안 쓰지 않으면 지워져요. 바로 지우려면 "가게 코드 {code} 지워 줘"라고 해 주세요.')
        else:
            tail.append('저장하려면 "가게에 저장해 줘"라고 해 주세요(물건 이름·판매 방식만 30일 저장).')
        tail.append(_footer(t))
        blocks.append("\n\n".join(tail))
        return "\n\n".join(blocks)

    text = build(0)
    for level in (1, 2, 3, 4):
        if len(text) <= MAX_CHARS:
            break
        text = build(level)
    return text if len(text) <= MAX_CHARS else text[: MAX_CHARS - 1] + "…"


# ---- 고정 문장 ----

def _simple(t: Tables, head: str, body: str) -> str:
    return f"### {head}\n{body}\n\n{RULE}\n\n{_footer(t)}"


def not_found(t: Tables, code: str) -> str:
    return _simple(
        t, f"🔎 가게 코드 {code}를 찾지 못했어요",
        "30일 넘게 쓰지 않았거나, 서버를 새로 올리면서 지워졌을 수 있어요(이 서버에는 따로 저장 공간이 없어요). "
        "파는 물건을 다시 알려 주시면 새 코드로 저장할게요.",
    )


def bad_code(t: Tables) -> str:
    return _simple(t, "❓ 가게 코드 모양이 달라요", "가게 코드는 영문 대문자·숫자 6자예요(예: K7M2QX). 받은 코드를 다시 확인해 주세요.")


def locked(t: Tables) -> str:
    return _simple(t, "⏳ 잠시 뒤에 다시 해 주세요", "코드 조회가 너무 많이 실패해서 10분 동안 멈췄어요. 받은 코드를 확인한 뒤 다시 해 주세요.")


def usage(t: Tables) -> str:
    return _simple(
        t, "🏪 가게 점검 쓰는 법",
        "파는 물건을 한 줄에 하나씩 알려 주시면 한꺼번에 점검해요(예: 반찬, 고춧가루, 블루투스 이어폰). "
        '저장해 두려면 "가게에 저장해 줘", 저장한 가게를 다시 보려면 "가게 코드 K7M2QX 점검해 줘"처럼 말해 주세요.',
    )


SAVE_FAILED = "저장 중 문제가 생겨 저장하지 못했어요. 저장 없이 점검한 결과예요"


def save_header(code: str) -> str:
    return (
        f"### 🏪 가게를 저장했어요 — 가게 코드 **{code}**\n"
        f'코드를 메모해 두세요. 다음에 "가게 코드 {code} 점검해 줘"라고 하면 이어서 봐 드려요.\n'
        "\n"
        "- 저장한 것: 물건 이름·분류·판매 방식만(이름·연락처·주소·원래 문장은 저장 안 함)\n"
        "- 30일 동안 쓰지 않으면 지워져요\n"
        f'- 코드를 아는 사람은 누구나 볼 수 있어요. 지우려면 "가게 코드 {code} 지워 줘"'
    )


# ---- 도구 ----

def _entries_from_lines(t: Tables, lines) -> tuple[list[tuple[str, Parsed, Result]], list[tuple[st.StoredItem, str]], list[str]]:
    """줄마다 판정. (점검 항목, 저장할 값, 알아듣지 못한 이름)."""
    entries, saves, unknown = [], [], []
    for name, cat, said in lines:
        p, res = analyze(t, name, cat, said)
        item = to_stored(t, p, cat)
        if item is None:
            unknown.append(name or said[:10])
            continue
        entries.append((item.name, p, res))
        saves.append((item, cat))
    return entries, saves, unknown


def _unknown_note(unknown: list[str]) -> list[str]:
    return [f"알아듣지 못해 뺀 줄: {', '.join(unknown)} — 물건 이름과 분류를 함께 적어 주세요"] if unknown else []


def _reminders(t: Tables, shop: st.Store, day) -> str:
    try:
        rm.refresh_keep(t, shop, day)
    except st.StoreError:
        pass
    return rm.reminder_block(t, shop, day)


def check_store(t: Tables, code: str = "", items: str = "") -> str:
    day = _today()
    lines, _ = split_items(items)
    if not code.strip() and not lines:
        return usage(t)
    extra, _, unknown = _entries_from_lines(t, lines)
    notes = _unknown_note(unknown)
    if not code.strip():
        if not extra:
            return usage(t)
        return render_check(t, extra, day, extra_notes=notes)
    norm = st.normalize_code(code)
    if not norm:
        return bad_code(t)
    try:
        shop = st.load_store(norm, day)
        if shop is None:
            return not_found(t, norm)
        baseline = st.mark_checked(shop, day)
    except st.Locked:
        return locked(t)
    except st.StoreError:
        return render_check(t, extra, day, extra_notes=["가게를 읽는 중 문제가 생겼어요"] + notes) if extra else _simple(t, "⚠️ 가게를 읽지 못했어요", "잠시 뒤 다시 해 주세요.")
    if not shop.items and not extra:
        return _simple(t, f"🏪 가게 {norm}에 저장된 물건이 없어요",
                       f'"가게 코드 {norm}, 반찬 | 조리식품 | 공유주방에서 만들어 택배로 팔아요"처럼 물건을 저장하거나, 가게째 지우려면 "가게 코드 {norm} 지워 줘"라고 해 주세요.')
    entries = [(it.name, *analyze_stored(t, it)) for it in shop.items]
    if extra:
        notes = ["이번에 함께 보낸 물건은 저장하지 않았어요. 저장하려면 \"가게에 저장해 줘\"라고 해 주세요"] + notes
    return render_check(t, entries + extra, day, code=norm, baseline=baseline, extra_notes=notes,
                        reminders=_reminders(t, shop, day), done=_done_map(shop))


def _done_map(shop: st.Store) -> dict[str, frozenset[str]]:
    """하나씩 안내에서 끝냈다고 적은 할 일을 물건별로(가게 공통 "" 포함) 모은다."""
    done: dict[str, frozenset[str]] = {}
    for (who, sid) in shop.progress:
        done[who] = done.get(who, frozenset()) | {sid}
    for it in shop.items:
        done[it.name] = done.get(it.name, frozenset()) | done.get("", frozenset())
    return done


def save_store(t: Tables, items: str = "", code: str = "", orders: str = "") -> str:
    day = _today()
    lines, _ = split_items(items)
    entries, saves, unknown = _entries_from_lines(t, lines)
    notes = _unknown_note(unknown)
    said_orders = rm.parse_orders(orders, day)
    if orders.strip() and said_orders is None:
        notes = ['거래 횟수를 알아듣지 못했어요. "작년 거래 30번"처럼 한 해씩 정확한 숫자로 알려 주세요'] + notes
    if not entries and said_orders and code.strip():
        return _save_orders(t, code, said_orders, day, notes)
    if not entries:
        return usage(t) if not unknown else _simple(t, "❓ 저장할 물건을 알아듣지 못했어요", notes[0])
    stored = [s for s, _ in saves]
    norm = None
    if code.strip():
        norm = st.normalize_code(code)
        if not norm:
            return bad_code(t)
    try:
        if norm:
            found, over = st.save_items(norm, stored, day)
            if not found:
                return not_found(t, norm)
            top: list[str] = []
        else:
            norm, over = st.create_store(stored, day)
            if norm is None:
                return render_check(t, entries, day, extra_notes=["지금은 새 가게를 저장할 수 없어요. 저장 없이 점검한 결과예요"] + notes)
            top = [save_header(norm)]
        shop = st.load_store(norm, day)
        assert shop is not None
        baseline = st.mark_checked(shop, day)
        if said_orders:
            st.set_orders(shop, *said_orders, day)
        from .guide import inherit_progress  # guide가 이 모듈을 불러 쓰므로 여기서 불러온다
        got = inherit_progress(t, shop, day)
    except st.Locked:
        return locked(t)
    except st.StoreError:
        return render_check(t, entries, day, extra_notes=[SAVE_FAILED] + notes)
    if over:
        notes = [f"가게에는 물건을 {st.MAX_ITEMS}개까지 저장해요. 저장하지 못한 물건: {', '.join(over)}"] + notes
    if got:
        notes = [f"같은 영업이라 이미 끝낸 일을 이어받았어요: {', '.join(got)}"] + notes
    if not top:
        names = ", ".join(s.name for s in stored)
        top = [f"### 🏪 가게 {norm}에 저장했어요 — {names}"]
    all_entries = [(it.name, *analyze_stored(t, it)) for it in shop.items]
    return render_check(t, all_entries, day, code=norm, baseline=baseline, top=top, extra_notes=notes,
                        reminders=_reminders(t, shop, day), done=_done_map(shop))


def _save_orders(t: Tables, code: str, said: tuple[int, int], day, notes: list[str]) -> str:
    """물건 없이 거래 횟수만 보낸 경우: 횟수만 적고 가게를 점검해 보인다."""
    norm = st.normalize_code(code)
    if not norm:
        return bad_code(t)
    try:
        shop = st.load_store(norm, day)
        if shop is None:
            return not_found(t, norm)
        st.set_orders(shop, *said, day)
        baseline = st.mark_checked(shop, day)
    except st.Locked:
        return locked(t)
    except st.StoreError:
        return _simple(t, "⚠️ 가게를 읽지 못했어요", "잠시 뒤 다시 해 주세요.")
    top = [f"### 🏪 가게 {norm}에 {said[0]}년 거래 횟수 {said[1]}회를 적었어요"]
    entries = [(it.name, *analyze_stored(t, it)) for it in shop.items]
    return render_check(t, entries, day, code=norm, baseline=baseline, top=top, extra_notes=notes,
                        reminders=_reminders(t, shop, day), done=_done_map(shop))


def delete_store(t: Tables, code: str = "", item: str = "") -> str:
    day = _today()
    norm = st.normalize_code(code)
    if not norm:
        return bad_code(t)
    try:
        done = st.delete(norm, item, day)
    except st.Locked:
        return locked(t)
    except st.StoreError:
        return _simple(t, "⚠️ 지우지 못했어요", "잠시 뒤 다시 해 주세요.")
    if not done:
        return _simple(t, "🗑️ 이미 없어요", f"가게 코드 {norm}" + (f"에 '{item.strip()}'" if item.strip() else "") + "는 서버에 없어요.")
    if item.strip():
        try:
            left = st.load_store(norm, day)
        except (st.Locked, st.StoreError):
            left = None
        rest = (f"가게 코드 {norm}의 다른 물건({', '.join(i.name for i in left.items)})은 그대로예요." if left and left.items
                else f'가게 코드 {norm}에 남은 물건이 없어요. 물건을 다시 저장하거나, 가게째 지우려면 "가게 코드 {norm} 지워 줘"라고 해 주세요.')
        return _simple(t, f"🗑️ {josa(item.strip(), '을', '를')} 지웠어요", rest)
    return _simple(t, f"🗑️ 가게 {josa(norm, '을', '를')} 지웠어요", "서버에 남은 기록이 없어요.")
