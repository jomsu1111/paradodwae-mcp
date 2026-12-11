"""할 일 하나씩 안내(guide_step). 저장된 물건을 매번 다시 판정해 할 일 목록을 만들고, 끝낸 단계를 빼고, 지금 할 수 있는 단계를 안내한다.

- 진행은 가게 DB에 (물건 이름, 할 일 id, 완료일)만 둔다. 목록은 저장하지 않는다(규칙표·사실이 바뀌어도 맞는 목록이 나오게).
- 완료는 사용자 말로 정한다. 서버는 확인하지 않는다.
- after는 '먼저 하면 좋은 순서'로 정렬에만 쓴다. 완료를 막지 않는다.
- 출력 날짜는 저장된 완료일과 거기서 계산한 다음 기한뿐이다. 오늘 날짜는 기한이 지났는지·곧인지 가를 때만 쓴다.
설계: docs/superpowers/specs/2026-12-10-step-guide-design.md"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import reminders as rm
from . import store as st
from .clock import today as _today
from .engine import Outcome, Result, variants
from .formatting import ICON, RULE, _footer, alt_line, josa, _step_detail, _steps
from .parse import Parsed
from .storecheck import _item_lines, _simple, analyze_stored, bad_code, locked, not_found
from .tables import SEVERITY, Tables

ACTIONS = ("start", "next", "done", "undo", "stuck")
MAX_CHARS = 3000
SHOW_READY = 2  # 자세히 보여 줄 '지금 할 수 있는 단계' 수


@dataclass
class Plan:
    item: str  # 저장된 물건 이름
    parsed: Parsed
    res: Result
    steps: list[str]  # 할 일 id, check_sale과 같은 순서
    done: dict[str, str]  # 할 일 id → 완료일(목록에 있는 것만)
    ready: list[str]  # 안 끝낸 것 중 after가 다 끝난 것
    later: list[str]  # 안 끝낸 나머지


# ---- 계산 ----

def step_ids(t: Tables, res: Result) -> list[str]:
    """check_sale의 '📋 할 일 순서'와 같은 조건·같은 함수."""
    o = res.outcome
    if res.kind != "decided" or o is None or o.verdict not in ("팔 수 있음", "조건부"):
        return []
    return _steps(t, o.fired)


def owner(t: Tables, item: str, sid: str) -> str:
    """진행 기록의 물건 칸. 가게 단위 할 일은 ""."""
    return "" if t.steps[sid].scope == "가게" else item


def _biz(t: Tables, ids) -> frozenset[str]:
    return frozenset(s for s in ids if t.steps[s].scope == "업종")


def siblings(t: Tables, shop: st.Store, it: st.StoredItem, sid: str) -> list[str]:
    """sid가 업종 단위 할 일이면, 같은 영업(업종 단위 할 일 묶음이 같은) 다른 물건 이름들.
    반찬·김치를 같은 즉석판매제조·가공업으로 팔면 신고·위생교육·만들 곳은 한 번이면 된다."""
    if t.steps[sid].scope != "업종":
        return []
    mine = _biz(t, step_ids(t, analyze_stored(t, it)[1]))
    out = []
    for other in shop.items:
        if other.name == it.name:
            continue
        ids = step_ids(t, analyze_stored(t, other)[1])
        if sid in ids and _biz(t, ids) == mine:
            out.append(other.name)
    return out


def inherit_progress(t: Tables, shop: st.Store, day) -> list[str]:
    """새로 저장한 물건이 같은 영업을 하는 물건에서 이미 끝낸 신고·교육·만들 곳을 이어받는다(끝낸 날 그대로).
    이어받은 '물건: 할 일' 목록을 돌려준다."""
    from datetime import date as _date
    ids = {it.name: step_ids(t, analyze_stored(t, it)[1]) for it in shop.items}
    out = []
    for it in shop.items:
        mine = _biz(t, ids[it.name])
        for sid in mine:
            if (it.name, sid) in shop.progress:
                continue
            got = [shop.progress[(o.name, sid)] for o in shop.items
                   if o.name != it.name and (o.name, sid) in shop.progress and _biz(t, ids[o.name]) == mine]
            if got:
                st.set_progress(shop, it.name, sid, day, True, on=_date.fromisoformat(min(got)))
                out.append(f"{it.name}: {t.steps[sid].title}")
    return out


def _keep_doc(t: Tables, sid: str) -> str:
    """끝냈다고 할 때, 그 단계에서 받아야 하는 서류를 갖고 있는지 스스로 확인하게 한다(서버는 서류를 확인하지 못한다)."""
    docs = [t.docs[d] for d in t.steps[sid].gives if d in t.docs]
    return f"\n   받은 서류({', '.join(docs)})를 갖고 있는지 확인해 주세요. 뒤 단계에서 내거나 보여 줘야 해요. 아직 없으면 \"{{n}}번 취소\"라고 해 주세요." if docs else ""


def _mark(t: Tables, shop: st.Store, it: st.StoredItem, sid: str, day, done: bool, renew: bool = False) -> str:
    """진행을 적고, 같은 영업을 하는 물건에도 함께 적는다. 함께 적은 물건이 있으면 덧붙일 말을 돌려준다."""
    st.set_progress(shop, owner(t, it.name, sid), sid, day, done, renew=renew)
    sib = siblings(t, shop, it, sid)
    for name in sib:
        if done != ((name, sid) in shop.progress) or renew:
            st.set_progress(shop, name, sid, day, done, renew=renew)
    return f" (같은 영업이라 {'·'.join(sib)}에도 적었어요)" if sib else ""


def plan_for(t: Tables, it: st.StoredItem, progress: dict[tuple[str, str], str]) -> Plan:
    p, res = analyze_stored(t, it)
    ids = step_ids(t, res)
    done = {s: progress[(owner(t, it.name, s), s)] for s in ids if (owner(t, it.name, s), s) in progress}
    todo = [s for s in ids if s not in done]
    # 목록에 없는 선행 단계는 끝난 것으로 친다
    ready = [s for s in todo if all(a in done or a not in ids for a in t.steps[s].after)]
    later = [s for s in todo if s not in ready]
    return Plan(it.name, p, res, ids, done, ready, later)


def _norm(text: str) -> str:
    return re.sub(r"[\s·()]", "", text or "")


def find_step(t: Tables, plan: Plan, text: str) -> str | list[str] | None:
    """번호('3', '3번')·할 일 id·제목·제목 속 유일한 부분. 여럿이면 후보 id 목록, 없으면 None."""
    raw = (text or "").strip()
    m = re.fullmatch(r"(\d+)\s*(번|단계)?(째)?", raw)
    if m:
        n = int(m.group(1))
        return plan.steps[n - 1] if 1 <= n <= len(plan.steps) else None
    if raw.upper() in plan.steps:
        return raw.upper()
    key = _norm(raw)
    if not key:
        return None
    exact = [s for s in plan.steps if _norm(t.steps[s].title) == key]
    if exact:
        return exact[0]
    part = [s for s in plan.steps if key in _norm(t.steps[s].title)]
    if len(part) == 1:
        return part[0]
    return part or None


def stuck_paths(t: Tables, plan: Plan, sid: str) -> list[tuple[str, str, str, Outcome, bool, bool]]:
    """이 단계가 막혔을 때 사실 하나를 바꿔 본 길. (사실, 값, 문구, 결과, 할 일이 똑같나, 이 단계가 남나).
    지금보다 무거운 판정은 뺀다. 같은 판정·같은 할 일인 길도 보인다(공유주방 대신 점포처럼 '다른 방법'이라서)."""
    o = plan.res.outcome
    cat = plan.parsed.category
    if o is None or cat is None:
        return []
    step = t.steps[sid]
    contrast = t.categories[cat].get("contrast")
    facts = list(step.alt_facts) or ([contrast] if contrast else [])
    out = []
    now = SEVERITY[o.verdict]
    for f in facts:
        if f not in plan.res.facts:
            continue
        for value, r in variants(t, cat, plan.res.facts, f):
            if r.kind != "decided" or r.outcome is None or SEVERITY[r.outcome.verdict] > now:
                continue
            ids = step_ids(t, r)
            # alt_facts를 적지 않은 단계는 분류의 contrast로 찾되, 이 단계가 빠지는 길만 보인다(상관없는 사실을 바꾸라고 하지 않게)
            if not step.alt_facts and sid in ids:
                continue
            out.append((f, value, t.facts[f].phrase(value), r.outcome, ids == plan.steps, sid in ids))
    return out[:4]


# ---- 출력 ----

def _src_date(t: Tables, source_id: str) -> str:
    return t.sources[source_id].checked


def _contact_line(t: Tables, plan: Plan, sid: str) -> str:
    o = plan.res.outcome
    ids: list[str] = []
    for r in o.fired if o else ():
        if sid in r.steps:
            ids += [c for c in r.contacts if c not in ids]
    if not ids and plan.parsed.category:
        ids = list(t.categories[plan.parsed.category].get("contacts", []))
    parts = [f"{t.contacts[i]['name']}({t.contacts[i]['phone']})" if t.contacts[i]["phone"] else t.contacts[i]["name"] for i in ids[:2]]
    return "문의: " + " · ".join(parts) if parts else ""


def _not_for_item(step, parsed) -> bool:
    """품목별 문장이 '대상이 아니에요'면 그 물건에는 주기 안내를 붙이지 않는다(예: 김치는 즉석판매 자가품질검사 대상 아님)."""
    item = getattr(parsed, "item", None)
    return bool(item) and "대상이 아니에요" in step.by_item.get(item.item_id, "")


def _step_block(t: Tables, plan: Plan, sid: str, short: bool) -> str:
    n = plan.steps.index(sid) + 1
    step = t.steps[sid]
    if short:
        return f"{n}. **{step.title}**"
    lines = [f"{n}. **{step.title}** — {step.how or _step_detail(step, plan.parsed)}"]
    for w in step.where:
        lines.append(f"   - 어디서: [{w.name}]({w.url}) (확인 {_src_date(t, w.source)})")
    users = [s for s in plan.steps if sid in t.steps[s].after]
    for d in step.gives:
        tail = " → " + " · ".join(f"{plan.steps.index(u) + 1}. {t.steps[u].title}" for u in users) + " 때 써요" if users else ""
        lines.append(f"   - 끝나면: {t.docs[d]}{tail}")
    if step.renew and not _not_for_item(step, plan.parsed):
        lines.append(f"   - 다시: {step.renew}")
    if step.penalty:
        lines.append(f"   - 안 하면: {step.penalty}")
    if not step.how and not step.where:
        c = _contact_line(t, plan, sid)
        if c:
            lines.append(f"   - {c}")
    return "\n".join(lines)


def _tail(t: Tables, code: str) -> str:
    return f"{RULE}\n\n**가게 코드:** {code}\n\n{_footer(t)}"


def _title(t: Tables, sid: str, plan: Plan) -> str:
    return f"{plan.steps.index(sid) + 1}. {t.steps[sid].title}"


def render_plan(t: Tables, plan: Plan, code: str, head: str = "", extra: str = "", notes: str = "") -> str:
    o = plan.res.outcome
    assert o is not None

    def build(level: int) -> str:
        blocks: list[str] = []
        if head:
            blocks.append(head)
        blocks.append(f"### 🧭 {plan.item} — 할 일 안내 ({len(plan.done)}/{len(plan.steps)} 끝냄)\n{ICON[o.verdict]} {o.verdict} — {o.deciding.reason}")
        if extra:
            blocks.append(extra)
        if plan.done:
            items = [f"{_title(t, s, plan)}({plan.done[s]}{', 가게 공통' if t.steps[s].scope == '가게' else ''})" for s in plan.steps if s in plan.done]
            blocks.append("**✅ 끝낸 단계:** " + " · ".join(items))
        if not plan.ready and not plan.later:
            blocks.append(f"🎉 할 일 {len(plan.steps)}개를 모두 끝냈다고 적었어요. 올리기 전에 앱 정책·광고 문구를 보려면 \"올리기 전 점검해 줘\", "
                          f"법이 바뀌었는지는 \"가게 코드 {code} 점검해 줘\"라고 해 주세요.")
        else:
            # 목록 순서에서 아직 못 하는 단계가 나오기 전까지의 단계만 '지금'으로 보인다(뒤쪽 단계가 앞질러 보이지 않게)
            todo = [s for s in plan.steps if s not in plan.done]
            blocked = next((todo.index(s) for s in todo if s in plan.later), len(todo))
            now = [s for s in todo[:blocked] if s in plan.ready] or plan.ready[:1]
            show = now[:SHOW_READY] if level < 2 else now[:1]
            if show:
                blocks.append("**👉 지금 할 수 있는 단계**\n" + "\n".join(_step_block(t, plan, s, level >= 3) for s in show))
            rest = [s for s in plan.steps if s not in plan.done and s not in show]
            if rest:
                body = " · ".join(_title(t, s, plan) for s in rest) if level < 1 else f"{len(rest)}개"
                blocks.append("**⏭️ 그다음:** " + body)
            first = show[0] if show else rest[0]
            n = plan.steps.index(first) + 1
            blocks.append(f'끝나면 "가게 코드 {code}, {plan.item} {n}번 끝났어요"처럼 알려 주세요. 막히면 "{n}번이 막혀요"라고 해 주세요.')
        if notes:
            blocks.append(notes)
        blocks.append(_tail(t, code))
        return "\n\n".join(blocks)

    text = build(0)
    for level in (1, 2, 3):
        if len(text) <= MAX_CHARS:
            break
        text = build(level)
    return text if len(text) <= MAX_CHARS else text[: MAX_CHARS - 1] + "…"


def _answer_example(t: Tables, code: str, name: str, fact: str, value: str) -> str:
    return f'"가게 코드 {code}, {name} / {t.facts[fact].label}: {value}"'


def _no_steps(t: Tables, plan: Plan, code: str, act: str = "next") -> str:
    """판정이 할 일을 만들지 못할 때: 되묻는 중이면 질문, 팔 수 없으면 다른 길, 판정 불가면 문의처."""
    res, p = plan.res, plan.parsed
    head = f"### 🧭 {plan.item} — 아직 안내를 시작할 수 없어요"
    if act in ("done", "stuck", "undo"):
        head += "\n(안내할 단계가 없어 이번 요청은 기록하지 않았어요)"
    if res.kind != "decided" or res.outcome is None:
        lines = _item_lines(t, plan.item, p, res, [], code, 0)
        body = "\n".join(lines)
        if res.kind == "not_implemented":
            body += "\n" + _contact_line(t, plan, "")
        else:
            body += "\n\n답을 저장하면 그 판정으로 안내를 시작해요."
        return f"{head}\n\n{body}\n\n{_tail(t, code)}"
    o = res.outcome
    blocks = [head, f"{ICON[o.verdict]} {o.verdict} — {o.deciding.reason}"]
    if o.verdict == "팔 수 없음" and res.alt:
        phrase, alt = res.alt
        line = alt_line(o.verdict, phrase, alt)
        c = t.categories[p.category].get("contrast") if p.category else None
        value = next((v for v in t.facts[c].values if t.facts[c].phrase(v) == phrase), None) if c else None
        if value:
            line += f"\n그 길로 바꾸려면 {_answer_example(t, code, plan.item, c, value)}처럼 저장해 주세요. 그러면 바뀐 할 일로 안내해요."
        blocks.append(line)
    else:
        c = _contact_line(t, plan, "")
        if c:
            blocks.append(c)
    blocks.append(_tail(t, code))
    return "\n\n".join(blocks)


def _stuck_block(t: Tables, plan: Plan, code: str, sid: str) -> str:
    title = _title(t, sid, plan)
    paths = stuck_paths(t, plan, sid)
    if not paths:
        c = _contact_line(t, plan, sid)
        return f"**🚧 {josa(title, '이', '가')} 막히면:** 건너뛸 방법이 없어요. 이 단계를 해야 팔 수 있어요." + (f"\n{c}" if c else "")
    lines = [f"**🚧 {josa(title, '이', '가')} 막히면 이런 길이 있어요**"]
    for _, _, phrase, out, same, keeps in paths:
        note = "할 일은 같아요" if same else ("이 단계는 그대로" if keeps else "이 단계 없음")
        lines.append(f"- {phrase} → {ICON[out.verdict]} {out.verdict} · {note}")
    f, v = paths[0][0], paths[0][1]
    lines.append(f"바꾸려면 {_answer_example(t, code, plan.item, f, v)}처럼 저장해 주세요. 끝낸 단계는 그대로 남아요.")
    return "\n".join(lines)


def _pick_item(shop: st.Store, item: str) -> st.StoredItem | None:
    if not item.strip():
        return shop.items[0] if len(shop.items) == 1 else None
    exact = next((i for i in shop.items if st._same(i.name, item)), None)
    if exact:
        return exact
    # "비누"로 "수제 비누"를 찾는다. 둘 이상 걸리면 고르지 않는다(엉뚱한 물건에 진행을 적지 않게)
    key = re.sub(r"\s+", "", item)
    near = [i for i in shop.items if key and (key in re.sub(r"\s+", "", i.name) or re.sub(r"\s+", "", i.name) in key)]
    return near[0] if len(near) == 1 else None


def _usage(t: Tables) -> str:
    return _simple(
        t, "🧭 할 일 안내 쓰는 법",
        '가게에 저장한 물건의 할 일을 하나씩 안내해요. "가게 코드 K7M2QX, 반찬 할 일 안내해 줘"처럼 말해 주세요. '
        '끝내면 "3번 끝났어요", 막히면 "3번이 막혀요", 잘못 말했으면 "3번 취소"라고 해 주세요.',
    )


def _many(step: str) -> list[str]:
    """"1~3", "1-3", "1,2,4", "1번 2번"처럼 번호 여러 개면 번호 목록. 하나면 빈 목록."""
    s = (step or "").strip()
    m = re.fullmatch(r"(\d+)\s*번?\s*[~\-–부]\s*(?:터\s*)?(\d+)\s*번?(?:\s*까지)?", s)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        return [str(i) for i in range(a, b + 1)] if 0 < a < b <= a + 20 else []
    nums = re.findall(r"\d+", s)
    rest = re.sub(r"[\d\s,·번및와과그리고]", "", s)
    return nums if len(nums) > 1 and not rest else []


def guide_step(t: Tables, code: str = "", item: str = "", action: str = "next", step: str = "") -> str:
    day = _today()
    act = (action or "next").strip().lower()
    if act not in ACTIONS:
        return _usage(t)
    if not code.strip():
        return _simple(t, "🧭 먼저 가게에 저장해 주세요",
                       '진행 상황을 기억하려면 가게 코드가 있어야 해요. "가게에 저장해 줘"라고 하면 물건 이름·판매 방식만 30일 저장하고 코드를 드려요.')
    norm = st.normalize_code(code)
    if not norm:
        return bad_code(t)
    try:
        shop = st.load_store(norm, day)
        if shop is None:
            return not_found(t, norm)
        if not shop.items:
            return _simple(t, f"🧭 가게 {norm}에 저장된 물건이 없어요", '안내할 물건을 먼저 "가게에 저장해 줘"로 저장해 주세요.')
        it = _pick_item(shop, item)
        if it is None:
            names = ", ".join(i.name for i in shop.items) or "(없음)"
            what = f"{josa(item.strip(), '은', '는')} 이 가게에 없어요" if item.strip() else "어느 물건을 안내할까요?"
            return _simple(t, f"🧭 {what}", f"저장된 물건: {names}. 물건 이름을 함께 알려 주세요.")
        plan = plan_for(t, it, shop.progress)
        if not plan.steps:
            st.touch(shop, day)
            return _no_steps(t, plan, norm, act)
        head, extra = "", ""
        many = _many(step) if act == "done" else []
        if many:  # "1~3번 끝났어요": 번호를 먼저 다 찾은 뒤 차례로 적는다
            heads = []
            for sid in [s for s in (find_step(t, plan, n) for n in many) if isinstance(s, str)]:
                key = (owner(t, it.name, sid), sid)
                if key in shop.progress:
                    heads.append(f"이미 끝낸 단계예요: {_title(t, sid, plan)}({shop.progress[key]})")
                else:
                    also = _mark(t, shop, it, sid, day, True)
                    heads.append(f"✅ {_title(t, sid, plan)} — 끝냈다고 적었어요({shop.progress[key]}){also}"
                                 + _keep_doc(t, sid).replace("{n}", str(plan.steps.index(sid) + 1)))
            head = "\n".join(heads)
            plan = plan_for(t, it, shop.progress)
        elif act in ("done", "undo", "stuck"):
            found = find_step(t, plan, step)
            if not isinstance(found, str):
                cands = found if isinstance(found, list) else plan.steps
                listing = " · ".join(_title(t, s, plan) for s in cands)
                return _simple(t, "🧭 어느 단계인지 모르겠어요", f"번호나 제목으로 알려 주세요: {listing}")
            key = (owner(t, it.name, found), found)
            shared = " (가게 공통)" if t.steps[found].scope == "가게" else ""
            if act == "done":
                renewable = t.steps[found].renew_months > 0
                if key in shop.progress and renewable and shop.progress[key] < day.isoformat():
                    shared += _mark(t, shop, it, found, day, True, renew=True)
                    nxt = rm.add_months(day, t.steps[found].renew_months).isoformat()
                    head = f"🔁 {_title(t, found, plan)} — 다시 했다고 적었어요({shop.progress[key]}){shared} · 다음 기한 {nxt}"
                elif key in shop.progress:
                    head = f"이미 끝낸 단계예요: {_title(t, found, plan)}({shop.progress[key]}){shared}"
                else:
                    shared += _mark(t, shop, it, found, day, True)
                    head = (f"✅ {_title(t, found, plan)} — 끝냈다고 적었어요({shop.progress[key]}){shared}"
                            + _keep_doc(t, found).replace("{n}", str(plan.steps.index(found) + 1)))
            elif act == "undo":
                if key in shop.progress:
                    shared += _mark(t, shop, it, found, day, False)
                    head = f"↩️ {_title(t, found, plan)} — 완료를 되돌렸어요{shared}"
                else:
                    head = f"{josa(_title(t, found, plan), '은', '는')} 아직 끝낸 단계가 아니에요"
            else:
                extra = _stuck_block(t, plan, norm, found)
            plan = plan_for(t, it, shop.progress)
        if act != "done" and act != "undo":
            st.touch(shop, day)
        rm.refresh_keep(t, shop, day)
        notes = rm.reminder_block(t, shop, day, item=it.name, orders=rm.ECOM_STEP in plan.steps)
        return render_plan(t, plan, norm, head=head, extra=extra, notes=notes)
    except st.Locked:
        return locked(t)
    except st.StoreError:
        return _simple(t, "⚠️ 가게를 읽지 못했어요", "잠시 뒤 다시 해 주세요.")
