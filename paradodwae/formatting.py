"""판정 결과를 정해진 순서의 마크다운으로 만든다(1,900자 이하).

모델이 다듬지 않고 그대로 보여 주도록, 보기 좋은 모양까지 여기서 정한다.
판정은 맨 위 제목, 할 일은 번호 목록, 법령 주소는 링크 글자 속, 이해한 내용과 면책은 맨 아래."""

from __future__ import annotations

import re

from . import supplier
from .engine import Outcome, Result, _wording_rules, domain, evaluate
from .tables import Rule, Tables

MAX_CHARS = 1900
GRADE_LABEL = {"A": "원문 확인", "B": "해석 포함", "C": "참고 자료"}
DISCLAIMER = "법률 자문이 아니에요. 팔기 전에 위 문의처에 한 번 더 확인해 주세요."
ICON = {"팔 수 있음": "✅", "조건부": "⚠️", "판정 불가": "❔", "팔 수 없음": "❌", "아직 정할 수 없어요": "❓"}
RULE = "---"


def _last_char(word: str) -> str:
    """끝 괄호 설명은 건너뛴다: "확인하기(즉석판매제조·가공업)"는 '기'로 본다."""
    w = re.sub(r"\s*\([^()]*\)\s*$", "", word or "") or (word or " ")
    return (w or " ")[-1]


def _has_batchim(word: str) -> bool:
    ch = _last_char(word)
    return "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 != 0


def josa(word: str, with_batchim: str, without: str) -> str:
    """을/를, 은/는, 으로/로 등. 받침이 ㄹ이면 '으로' 대신 '로'."""
    if with_batchim == "으로":
        ch = _last_char(word)
        rieul = "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 == 8
        return word + ("로" if rieul or not _has_batchim(word) else "으로")
    return word + (with_batchim if _has_batchim(word) else without)


def _footer(t: Tables) -> str:
    return f"{DISCLAIMER}\n(규칙표 {t.version}판)"


def _decisive(t: Tables, res: Result, fact: str) -> bool:
    """이 사실 값을 다른 값으로 바꾸면 판정(판정·결정 규칙)이 달라지는가. 되묻는 중이면 늘 보여 준다."""
    if res.kind != "decided" or res.outcome is None or fact not in res.facts:
        return True
    cat = res.parsed.category
    for v in domain(t, cat, fact):
        if v != res.facts[fact]:
            oc = evaluate(t, cat, {**res.facts, fact: v}, stated=frozenset(res.facts))
            if oc.key != res.outcome.key:
                return True
    return False


def _understood(t: Tables, res: Result) -> str:
    p = res.parsed
    what = " · ".join(x for x in (p.name, p.category) if x) or "(무엇을 파는지 모름)"
    parts = [f"물건: {what}"]
    order = res.relevant or t.fact_order
    for f in order:
        if f in p.inferred and not _decisive(t, res, f):
            continue  # 품목표로만 채운 사실이 판정을 가르지 않으면 보이지 않는다
        if f in p.facts:
            if p.facts[f] != p.name:  # "술 · 판매 제한 품목 · 술"처럼 이름을 되풀이하지 않는다
                parts.append(f"{t.facts[f].label}: {p.facts[f]}")
        elif f in p.assumed and f in res.facts:
            parts.append(f"{t.facts[f].label}: {p.assumed[f]}(추정)")
    state = supplier.stated(p)
    if state and supplier.FACT not in order:  # 판정이 보지 않는 사실이라 relevant에 없다
        parts.append(f"{t.facts[supplier.FACT].label}: {state}")
    if p.certs:
        parts.append("이미 받은 것: " + "·".join(p.certs))
    return understood_block(parts)


UNDERSTOOD = "**🔎 이렇게 이해했어요** (다르면 고쳐서 다시 물어 주세요)"


def understood_block(parts: list[str]) -> str:
    """첫 항목은 물건(분류), 나머지는 '이름표: 값' 한 줄씩."""
    return UNDERSTOOD + "\n" + "\n".join(f"- {x}" for x in parts)


def sources_block(links: list[str]) -> str:
    return "**📚 근거**\n" + "\n".join(f"- {x}" for x in links)


RANK = {"팔 수 없음": 0, "판정 불가": 1, "조건부": 2, "팔 수 있음": 3}


def alt_line(base: str, phrase: str, alt: Outcome) -> str:
    """한 가지를 바꿨을 때의 결과. 나아지면 '이렇게 하면', 아니면 '~면?'으로 묻듯 보여 준다."""
    body = f"{ICON[alt.verdict]} {alt.verdict} — {alt.deciding.reason}"
    if RANK.get(alt.verdict, 0) > RANK.get(base, 0):
        head = "이렇게 하면 팔 수 있어요" if base in ("팔 수 없음", "판정 불가") else "이렇게 하면 더 간단해요"
        return f"**💡 {head}:** {phrase} {body}"
    return f"**💡 {phrase}?** {body}"


def _link(s) -> str:
    return f"[{s.law} {s.article}]({s.url}) ({GRADE_LABEL[s.grade]} {s.checked})"


def _source_line(t: Tables, rule: Rule) -> str:
    if not rule.sources:
        return "**📚 근거:** 이 경우를 정한 법 조문은 아직 넣지 못했어요. 아래 문의처에 물어보세요"
    return sources_block([_link(t.sources[sid]) for sid in rule.sources[:2]])


def _contacts(t: Tables, ids: list[str]) -> str:
    seen: list[str] = []
    for i in ids:
        if i not in seen:
            seen.append(i)
    parts = []
    for i in seen:
        c = t.contacts[i]
        parts.append(f"{c['name']}({c['phone']})" if c["phone"] else c["name"])
    return "**📞 문의:** " + " · ".join(parts)


def _ask_contacts(res, cat) -> list[str]:
    """되물을 때 문의처: 경우별로 정해진 결과의 규칙 문의처를 먼저, 분류 문의처를 뒤에(최대 4곳).
    직구 질문이면 관세청이, 산 채취 질문이면 산림 담당이 나오게."""
    ids = [i for c in res.cases if c.outcome for i in c.outcome.deciding.contacts]
    ids += list(cat.get("contacts", []))
    out: list[str] = []
    for i in ids:
        if i not in out:
            out.append(i)
    return out[:4]


def _steps(t: Tables, rules: tuple[Rule, ...]) -> list[str]:
    wanted = {s for r in rules for s in r.steps}
    left = [sid for sid in t.steps if sid in wanted]  # 기본은 steps.yaml 순서
    out: list[str] = []
    while left:  # after(먼저 할 것)가 목록에 있으면 그 뒤로 미룬다. 순환은 tables.check가 막는다
        sid = next((s for s in left if all(a in out or a not in wanted for a in t.steps[s].after)), left[0])
        out.append(sid)
        left.remove(sid)
    return out


def _docs(t: Tables, rules: tuple[Rule, ...]) -> list[str]:
    wanted = {d for r in rules for d in r.docs}
    return [t.docs[d] for d in t.docs if d in wanted]


def _claims_line(t: Tables, rules: tuple[Rule, ...]) -> str | None:
    hits = [r for r in rules if r.id.startswith("W_")]
    if not hits:
        return None
    lines = ["**🚫 쓰면 안 되는 표현**"]
    for r in hits:
        s = t.sources[r.sources[0]]
        lines.append(f"- {r.reason} ([{s.law} {s.article}]({s.url}))")
    return "\n".join(lines)


def _outcome_short(o: Outcome) -> str:
    return f"{ICON[o.verdict]} {o.verdict} — {o.deciding.reason}"


def _headline(verdict: str, reason: str) -> str:
    return f"### {ICON[verdict]} 판정: {verdict}\n{reason}"


def _bottom(t: Tables, res: Result) -> str:
    return f"{RULE}\n\n{_understood(t, res)}\n\n{_footer(t)}"


def _fit(blocks: list[tuple[str, str]]) -> str:
    """(이름, 내용) 블록을 이어 붙이고, 넘치면 정한 순서로 줄인다."""
    drop_order = ["alt", "maybe", "docs", "step_detail", "sources"]
    text = _join(blocks)
    for name in drop_order:
        if len(text) <= MAX_CHARS:
            break
        if name == "step_detail":
            blocks = [(n, _strip_details(b) if n == "steps" else b) for n, b in blocks]
        else:
            blocks = [(n, b) for n, b in blocks if n != name]
        text = _join(blocks)
    # 그래도 넘치면 마지막 블록(이렇게 이해했어요·면책)은 두고, 가장 긴 블록의 끝 줄부터 뺀다
    while len(text) > MAX_CHARS and len(blocks) > 1:
        i = max(range(len(blocks) - 1), key=lambda k: len(blocks[k][1]))
        lines = blocks[i][1].rstrip("…").rstrip().split("\n")
        if len(lines) <= 1:
            break
        blocks[i] = (blocks[i][0], "\n".join(lines[:-1]) + "\n…")
        text = _join(blocks)
    if len(text) > MAX_CHARS:
        text = text[: MAX_CHARS - 1] + "…"
    return text


def _join(blocks: list[tuple[str, str]]) -> str:
    """블록 사이를 빈 줄로 띄운다(마크다운 문단)."""
    return "\n\n".join(b for _, b in blocks if b)


def _step_detail(step, p) -> str:
    """품목을 알면 그 품목에만 해당하는 문장(자가품질검사 주기 등)을 붙인다."""
    extra = step.by_item.get(p.item.item_id) if p.item else None
    return f"{step.detail} {extra}" if extra else step.detail


def _strip_details(block: str) -> str:
    return "\n".join(line.split(" — ")[0] for line in block.split("\n"))


def render(t: Tables, res: Result) -> str:
    p = res.parsed
    blocks: list[tuple[str, str]] = []
    notes = "**참고:** " + " / ".join(p.notes) if p.notes else ""
    wait = "아직 정할 수 없어요"

    if res.kind == "no_item":
        menu = ", ".join(t.categories)
        heard = [f for f in t.fact_order if f in p.facts and f not in p.inferred]
        if heard and not p.name:
            # 물건 없이 답만 온 경우("공유주방에서 만들어요"): 앞 질문의 답으로 보고 다시 묻는 법을 알려 준다
            said = " · ".join(t.facts[h].shown(p.facts[h]) for h in heard)
            example = "(파는 물건) 팔래요" + "".join(f" / {t.facts[h].label}: {p.facts[h]}" for h in heard)
            blocks += [
                ("verdict", _headline(wait, f"무엇을 파는지만 알려 주세요. 나머지({said})는 알아들었어요.")),
                ("example", f'**다시 물을 때:** 앞에서 물은 물건과 이번 답을 한 문장으로 보내 주세요. 예: "{example}"\n'
                 f'가게 코드를 받았다면 코드도 함께 보내 주세요. 예: "가게 코드 (영문·숫자 6자), {example}" — 저장된 물건에 이어 붙여요.'),
                ("notes", notes),
                ("contacts", _contacts(t, ["MFDS", "KATS"])),
                ("footer", _bottom(t, res)),
            ]
            return _fit(blocks)
        blocks += [
            ("verdict", _headline(wait, "무엇을 파는지 모르겠어요.")),
            ("ask", f"**질문**\n1. 무엇을 파나요? 물건 이름과 함께 분류를 하나 골라 주세요: {menu}"),
            ("notes", notes),
            ("contacts", _contacts(t, ["MFDS", "KATS"])),
            ("footer", _bottom(t, res)),
        ]
        return _fit(blocks)

    if res.kind == "confirm":
        table_cat, agent_cat = p.confirm
        blocks += [
            ("verdict", _headline(wait, "분류가 엇갈려요.")),
            ("ask", f"**질문**\n1. {josa(p.name, '을', '를')} {josa(table_cat, '으로', '로')} 볼까요, {josa(agent_cat, '으로', '로')} 볼까요? 제품 포장의 표시나 인증 마크를 보고 골라 주세요."),
            ("notes", notes),
            ("contacts", _contacts(t, list(t.categories[table_cat].get("contacts", [])))),
            ("footer", _bottom(t, res)),
        ]
        return _fit(blocks)

    cat = t.categories[p.category]  # type: ignore[index]
    if res.kind == "not_implemented":
        blocks += [
            ("verdict", _headline("판정 불가", f"'{p.category}' 분류는 아직 판정 근거를 다 갖추지 못했어요. 아래 문의처에 물어보세요.")),
            ("notes", notes),
            ("contacts", _contacts(t, _ask_contacts(res, cat))),
            ("footer", _bottom(t, res)),
        ]
        return _fit(blocks)

    if res.kind == "ask":
        questions = [f"{i}. {t.facts[f].question}" for i, f in enumerate(res.asks, 1)]
        first = t.facts[res.asks[0]]
        case_lines = []
        for c in res.cases:
            label = "·".join(c.values)
            if c.outcome:
                body = _outcome_short(c.outcome)
            else:
                if len(c.verdicts) == 1:  # 판정은 하나로 정해지고 할 일만 다른 답에 따라 갈린다
                    body = c.verdicts[0] + (" — 다른 질문의 답에 따라 할 일이 달라요" if c.depends else "")
                else:
                    body = "·".join(c.verdicts) + " 중 하나"
                    if c.depends:
                        body += " — 다른 질문의 답에 따라 달라요"
            case_lines.append(f"- **{label}:** {body}")
        said = re.sub(rf"\s*/\s*{re.escape(first.label)}\s*:[^/]*", "", (p.message or p.name).strip())  # 못 알아들은 앞 답은 빼고 다시
        example = f'**다시 물을 때:** 원래 문장에 답을 붙여 주세요. 예: "{said} / {first.label}: {first.example_value}"'
        blocks += [
            ("verdict", _headline(wait, "아래 답에 따라 달라져요.")),
            ("ask", "**질문**\n" + "\n".join(questions)),
            ("cases", f"**경우별 결과 ({first.label})**\n" + "\n".join(case_lines)),
            ("example", example),
            ("claims", _claims_line(t, _wording_rules(t, p)) or ""),
            ("notes", notes),
            ("contacts", _contacts(t, _ask_contacts(res, cat))),
            ("footer", _bottom(t, res)),
        ]
        return _fit(blocks)

    o = res.outcome
    assert o is not None
    rules = o.fired
    state = supplier.stated(p)
    sdocs = supplier.matching(p, res.facts) if state and o.verdict in ("팔 수 있음", "조건부") else ()
    blocks.append(("verdict", _headline(o.verdict, o.deciding.reason)))
    # 법은 '표시 없는 제품'을 금지하지 서류 자체를 요구하지 않는다. 그래서 서류를 못 받아도 판정은 그대로 두고 경고를 맨 앞에 둔다
    warn_first = state == "못 받음" and bool(sdocs)
    if warn_first:
        blocks.append(("supplier", supplier.block(t, state, sdocs)))
    if o.verdict in ("팔 수 있음", "조건부"):
        steps = _steps(t, rules)
        if steps:
            lines = [f"{i}. **{t.steps[s].title}** — {_step_detail(t.steps[s], p)}" for i, s in enumerate(steps, 1)]
            blocks.append(("steps", "**📋 할 일 순서**\n" + "\n".join(lines)))
        docs = _docs(t, rules)
        if docs:
            blocks.append(("docs", "**📄 서류:** " + ", ".join(docs)))
    if state and o.verdict in ("팔 수 있음", "조건부") and not warn_first:
        blocks.append(("supplier", supplier.block(t, state, sdocs)))
    claims = _claims_line(t, rules)
    if claims:
        blocks.append(("claims", claims))
    if res.maybe and o.verdict in ("팔 수 있음", "조건부"):
        blocks.append(("maybe", "**➕ 이런 경우엔 더 챙겨요**\n" + "\n".join(f"- {r.reason}" for r in res.maybe[:2])))
    if res.alt:
        phrase, alt = res.alt
        line = alt_line(o.verdict, phrase, alt)
        alt_steps = _steps(t, alt.fired)
        if alt_steps:
            line += "\n\n그때 할 일:\n" + "\n".join(f"{i}. {t.steps[s].title}" for i, s in enumerate(alt_steps, 1))
        blocks.append(("alt", line))
    blocks.append(("sources", _source_line(t, o.deciding)))
    contact_ids = [c for r in rules for c in r.contacts] + list(cat.get("contacts", []))
    blocks.append(("contacts", _contacts(t, contact_ids)))
    blocks.append(("notes", notes))
    blocks.append(("footer", _bottom(t, res)))
    return _fit(blocks)
