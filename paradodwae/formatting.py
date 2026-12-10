"""판정 결과를 정해진 줄 순서의 일반 텍스트로 만든다(마크다운 없음, 1,900자 이하)."""

from __future__ import annotations

from .engine import Outcome, Result, _wording_rules, domain, evaluate
from .tables import Rule, Tables

MAX_CHARS = 1900
GRADE_LABEL = {"A": "원문 확인", "B": "해석 포함", "C": "참고 자료"}
DISCLAIMER = "법률 자문이 아니에요. 표의 근거까지만 말해요."


def _has_batchim(word: str) -> bool:
    ch = (word or " ")[-1]
    return "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 != 0


def josa(word: str, with_batchim: str, without: str) -> str:
    """을/를, 은/는, 으로/로 등. 받침이 ㄹ이면 '으로' 대신 '로'."""
    if with_batchim == "으로":
        ch = (word or " ")[-1]
        rieul = "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 == 8
        return word + ("로" if rieul or not _has_batchim(word) else "으로")
    return word + (with_batchim if _has_batchim(word) else without)


def _footer(t: Tables) -> str:
    return f"규칙표 {t.version}판 · {DISCLAIMER}"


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
    parts = [x for x in (p.name, p.category) if x] or ["(무엇을 파는지 모름)"]
    order = res.relevant or t.fact_order
    for f in order:
        if f in p.inferred and not _decisive(t, res, f):
            continue  # 품목표로만 채운 사실이 판정을 가르지 않으면 보이지 않는다
        if f in p.facts:
            if p.facts[f] != p.name:  # "술 · 판매 제한 품목 · 술"처럼 이름을 되풀이하지 않는다
                parts.append(t.facts[f].shown(p.facts[f]))
        elif f in p.assumed and f in res.facts:
            parts.append(f"{t.facts[f].shown(p.assumed[f])}(추정)")
    if p.certs:
        parts.append("보유: " + "·".join(p.certs))
    return "이렇게 이해했어요: " + " · ".join(parts)


def _source_line(t: Tables, rule: Rule) -> str:
    if not rule.sources:
        return "근거: 이 경우를 정한 법 조문을 규칙표에 넣지 못했어요. 아래 문의처에 확인하세요"
    out = []
    for sid in rule.sources[:2]:
        s = t.sources[sid]
        out.append(f"{s.law} {s.article} [{GRADE_LABEL[s.grade]} {s.checked}] {s.url}")
    return "근거: " + " / ".join(out)


def _contacts(t: Tables, ids: list[str]) -> str:
    seen: list[str] = []
    for i in ids:
        if i not in seen:
            seen.append(i)
    parts = []
    for i in seen:
        c = t.contacts[i]
        parts.append(f"{c['name']}({c['phone']})" if c["phone"] else c["name"])
    return "문의: " + " · ".join(parts)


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
    return [sid for sid in t.steps if sid in wanted]


def _docs(t: Tables, rules: tuple[Rule, ...]) -> list[str]:
    wanted = {d for r in rules for d in r.docs}
    return [t.docs[d] for d in t.docs if d in wanted]


def _claims_line(t: Tables, rules: tuple[Rule, ...]) -> str | None:
    hits = [r for r in rules if r.id.startswith("W_")]
    if not hits:
        return None
    parts = []
    for r in hits:
        s = t.sources[r.sources[0]]
        parts.append(f"{r.reason}(근거 {s.law} {s.article})")
    return "쓰면 안 되는 표현: " + " / ".join(parts)


def _outcome_short(o: Outcome) -> str:
    return f"{o.verdict} — {o.deciding.reason}"


def _fit(blocks: list[tuple[str, str]]) -> str:
    """(이름, 내용) 블록을 이어 붙이고, 넘치면 정한 순서로 줄인다."""
    drop_order = ["alt", "maybe", "docs", "step_detail", "sources"]
    text = "\n".join(b for _, b in blocks if b)
    for name in drop_order:
        if len(text) <= MAX_CHARS:
            break
        if name == "step_detail":
            blocks = [(n, _strip_details(b) if n == "steps" else b) for n, b in blocks]
        else:
            blocks = [(n, b) for n, b in blocks if n != name]
        text = "\n".join(b for _, b in blocks if b)
    if len(text) > MAX_CHARS:
        text = text[: MAX_CHARS - 1] + "…"
    return text


def _strip_details(block: str) -> str:
    return "\n".join(line.split(" — ")[0] for line in block.split("\n"))


def render(t: Tables, res: Result) -> str:
    p = res.parsed
    blocks: list[tuple[str, str]] = [("understood", _understood(t, res))]
    notes = "참고: " + " / ".join(p.notes) if p.notes else ""

    if res.kind == "no_item":
        menu = ", ".join(t.categories)
        blocks += [
            ("verdict", "판정: 아직 정할 수 없어요 — 무엇을 파는지 모르겠어요"),
            ("ask", f"질문: 무엇을 파나요? 물건 이름과 함께 분류를 하나 골라 주세요: {menu}"),
            ("notes", notes),
            ("contacts", _contacts(t, ["MFDS", "KATS"])),
            ("footer", _footer(t)),
        ]
        return _fit(blocks)

    if res.kind == "confirm":
        table_cat, agent_cat = p.confirm
        blocks += [
            ("verdict", "판정: 아직 정할 수 없어요 — 분류가 엇갈려요"),
            ("ask", f"질문: {josa(p.name, '을', '를')} {josa(table_cat, '으로', '로')} 볼까요, {josa(agent_cat, '으로', '로')} 볼까요? 제품 포장의 표시나 인증 마크를 보고 골라 주세요."),
            ("notes", notes),
            ("contacts", _contacts(t, list(t.categories[table_cat].get("contacts", [])))),
            ("footer", _footer(t)),
        ]
        return _fit(blocks)

    cat = t.categories[p.category]  # type: ignore[index]
    if res.kind == "not_implemented":
        blocks += [
            (
                "verdict",
                f"판정: 판정 불가 — '{p.category}' 분류는 아직 규칙표에 근거를 다 넣지 못했어요. "
                "추측으로 답하지 않을게요",
            ),
            ("notes", notes),
            ("contacts", _contacts(t, _ask_contacts(res, cat))),
            ("footer", _footer(t)),
        ]
        return _fit(blocks)

    if res.kind == "ask":
        questions = [f"{i}) {t.facts[f].question}" for i, f in enumerate(res.asks, 1)]
        first = t.facts[res.asks[0]]
        case_lines = []
        for c in res.cases:
            label = "·".join(c.values)
            if c.outcome:
                body = _outcome_short(c.outcome)
            else:
                body = " 또는 ".join(c.verdicts)
                if c.depends:
                    body += " — " + ", ".join(t.facts[f].label for f in c.depends) + "에 따라 달라요"
            case_lines.append(f"- {label}: {body}")
        example = f'다시 물을 때: 원래 문장에 답을 붙여 주세요. 예: "{(p.message or p.name).strip()} / {first.label}: {first.example_value}"'
        blocks += [
            ("verdict", "판정: 아직 정할 수 없어요 — 아래 답에 따라 달라져요"),
            ("ask", "질문: " + " ".join(questions)),
            ("cases", f"경우별 결과({first.label}):\n" + "\n".join(case_lines)),
            ("example", example),
            ("claims", _claims_line(t, _wording_rules(t, p)) or ""),
            ("notes", notes),
            ("contacts", _contacts(t, _ask_contacts(res, cat))),
            ("footer", _footer(t)),
        ]
        return _fit(blocks)

    o = res.outcome
    assert o is not None
    rules = o.fired
    blocks.append(("verdict", f"판정: {_outcome_short(o)}"))
    blocks.append(("sources", _source_line(t, o.deciding)))
    if o.verdict in ("팔 수 있음", "조건부"):
        steps = _steps(t, rules)
        if steps:
            lines = [f"{i}) {t.steps[s].title} — {t.steps[s].detail}" for i, s in enumerate(steps, 1)]
            blocks.append(("steps", "할 일 순서:\n" + "\n".join(lines)))
        docs = _docs(t, rules)
        if docs:
            blocks.append(("docs", "서류: " + ", ".join(docs)))
    claims = _claims_line(t, rules)
    if claims:
        blocks.append(("claims", claims))
    if res.maybe and o.verdict in ("팔 수 있음", "조건부"):
        blocks.append(("maybe", "경우에 따라 더: " + " / ".join(r.reason for r in res.maybe[:2])))
    if res.alt:
        phrase, alt = res.alt
        line = f"다르게 하면: {phrase} → {_outcome_short(alt)}"
        alt_steps = _steps(t, alt.fired)
        if alt_steps:
            line += ". 할 일: " + " → ".join(t.steps[s].title for s in alt_steps)
        blocks.append(("alt", line))
    blocks.append(("notes", notes))
    contact_ids = [c for r in rules for c in r.contacts] + list(cat.get("contacts", []))
    blocks.append(("contacts", _contacts(t, contact_ids)))
    blocks.append(("footer", _footer(t)))
    return _fit(blocks)
