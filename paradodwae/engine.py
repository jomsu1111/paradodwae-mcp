"""판정 엔진. 같은 입력이면 언제나 같은 결과를 낸다(표 순서만 따르고 무작위·시각에 기대지 않는다).

빠진 사실이 있으면 그 사실이 가질 수 있는 값을 모두 넣어 본다.
- 어떤 값이든 판정과 결정 규칙이 같으면 → 그대로 판정한다(묻지 않는다).
- 값에 따라 달라지면 → 판정을 바꾸는 사실만 묻고(최대 3개) 경우별 결과를 보여 준다.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

from .parse import Parsed
from .tables import SEVERITY, Rule, Tables, _condition_fact

MAX_QUESTIONS = 3
AD_AXIS = "광고"


@dataclass(frozen=True)
class Outcome:
    verdict: str
    deciding: Rule
    fired: tuple[Rule, ...]

    @property
    def key(self) -> tuple[str, str]:
        return (self.verdict, self.deciding.id)


@dataclass
class Case:
    values: tuple[str, ...]  # 첫 질문 사실의 값들(표 순서)
    outcome: Outcome | None  # 하나로 정해지면 그 결과
    verdicts: tuple[str, ...] = ()  # 정해지지 않으면 나올 수 있는 판정(가벼운 것부터)
    depends: tuple[str, ...] = ()  # 정해지지 않으면 더 물어야 할 사실

    def signature(self) -> tuple:
        return (self.outcome.key if self.outcome else None, self.verdicts, self.depends)


@dataclass
class Result:
    kind: str  # no_item | confirm | not_implemented | decided | ask
    parsed: Parsed
    facts: dict[str, str] = field(default_factory=dict)  # 판정에 쓴 사실(확인+추정)
    relevant: tuple[str, ...] = ()
    outcome: Outcome | None = None
    maybe: tuple[Rule, ...] = ()  # 빠진 사실에 따라 더 붙을 수 있는 규칙
    asks: tuple[str, ...] = ()
    cases: tuple[Case, ...] = ()
    alt: tuple[str, Outcome] | None = None  # (바꾼 값 문구, 결과)


def effective_verdict(t: Tables, rule: Rule) -> str:
    if t.rule_grade(rule) == "C" and rule.verdict in ("팔 수 있음", "팔 수 없음"):
        return "판정 불가"
    return rule.verdict


def _fact_of(t: Tables, key: str) -> str | None:
    return _condition_fact(t.facts, key)


def _applies_to(t: Tables, rule: Rule, category: str) -> bool:
    """이 분류가 평가하는 축의 규칙이고, 분류 조건이 맞는가."""
    if rule.axis not in t.categories[category].get("axes", ()):
        return False
    return "category" not in rule.when or category in rule.when["category"]


def domain(t: Tables, category: str, fact: str) -> tuple[str, ...]:
    """이 분류에서 사실이 가질 수 있는 값. 조리식품의 손댄 정도는 제조 묶음뿐이다."""
    values = t.facts[fact].values
    fixed = t.categories[category].get("fixed") or {}
    if fact in fixed:
        return (fixed[fact],)  # 어린이제품은 모두 KC 대상처럼 분류가 정해 둔 값
    pg = t.categories[category].get("processing_group")
    if fact == "processing" and pg:
        return tuple(v for v in values if v in t.facts["processing"].groups[pg])
    return values


def relevant_facts(t: Tables, category: str, explicit: bool = True) -> tuple[str, ...]:
    """이 분류의 규칙이 보는 사실. explicit=False면 말했을 때만 쓰는 사실(규칙의 explicit)은 뺀다
    (그런 사실은 값을 넣어 보며 되묻지 않는다)."""
    used: set[str] = set()
    for r in t.rules:
        if _applies_to(t, r, category):
            for k in r.when:
                f = _fact_of(t, k)
                if f and (explicit or f not in r.explicit):
                    used.add(f)
    return tuple(f for f in t.fact_order if f in used)


def _matches(t: Tables, rule: Rule, category: str, facts: dict[str, str], stated: frozenset[str]) -> bool:
    for k, banned in rule.unless.items():  # 말한 값이 이것이면 이 규칙은 해당 없음
        if k in stated and facts.get(k) in banned:
            return False
    for k, allowed in rule.when.items():
        if k == "category":
            if category not in allowed:
                return False
            continue
        f = _fact_of(t, k)
        value = facts.get(f) if f else None
        if value is None or (f in rule.explicit and f not in stated):
            return False
        if k == f:
            if value not in allowed:
                return False
        else:
            groups = t.facts[f].groups
            if not any(value in groups[g] for g in allowed):
                return False
    return True


def _wording_rules(t: Tables, parsed: Parsed) -> tuple[Rule, ...]:
    return tuple(
        Rule(
            id=f"W_{w.phrase}",
            axis=AD_AXIS,
            when={},
            verdict="조건부",
            reason=f'"{w.display}" 표현은 빼야 해요. {w.reason}',
            steps=(),
            docs=(),
            sources=(w.source_id,),
            contacts=(w.contact_id,),
        )
        for w in parsed.claims
    )


GAP_RULE = Rule(
    id="GAP",
    axis="영업",
    when={},
    verdict="판정 불가",
    reason="규칙표에 이 경우를 정한 규칙이 없어요",
    steps=(),
    docs=(),
    sources=(),
    contacts=(),
)


def evaluate(
    t: Tables,
    category: str,
    facts: dict[str, str],
    wording: tuple[Rule, ...] = (),
    stated: frozenset[str] | None = None,
) -> Outcome:
    """stated: 사용자가 말한(값을 넣어 보는 게 아닌) 사실. None이면 facts 전부."""
    stated = frozenset(facts) if stated is None else stated
    axes = t.categories[category]["axes"]
    fired: list[Rule] = []
    for axis in axes:
        if axis == AD_AXIS:
            fired.extend(wording)
            continue
        for r in t.rules:
            if r.axis == axis and _applies_to(t, r, category) and _matches(t, r, category, facts, stated):
                fired.append(r)
                if axis in t.first_match_axes:
                    break
    if not any(r.axis == axes[0] for r in fired):
        fired.insert(0, GAP_RULE)
    worst = max(fired, key=lambda r: SEVERITY[effective_verdict(t, r)])
    verdict = effective_verdict(t, worst)
    deciding = next(r for r in fired if effective_verdict(t, r) == verdict)
    return Outcome(verdict, deciding, tuple(fired))


def _ruled_out(t: Tables, facts: dict[str, str], guessed: tuple[str, ...]) -> bool:
    """넣어 본 값이 다른 사실과 함께일 수 없으면 True(블루투스가 있는데 전기를 안 쓰는 경우).
    사용자가 말한 값끼리 어긋나는 것은 여기서 거르지 않는다(말한 대로 판정한다)."""
    for f, v in facts.items():
        for g, banned in t.facts[f].rules_out.get(v, {}).items():
            if g in guessed and facts.get(g) in banned:
                return True
    return False


def _enumerate(t: Tables, category: str, known: dict[str, str], missing: tuple[str, ...], wording, given=None):
    """given: 판정에 안 쓰여도 사용자가 말한 사실 전부(넣어 볼 값을 거르는 데만 쓴다)."""
    combos = itertools.product(*(domain(t, category, f) for f in missing))
    for combo in combos:
        facts = dict(known)
        facts.update(zip(missing, combo))
        if _ruled_out(t, {**(given or {}), **facts}, missing):
            continue
        yield combo, evaluate(t, category, facts, wording, frozenset(known))


def _deciding_facts(
    missing: tuple[str, ...], outcomes: dict[tuple[str, ...], Outcome]
) -> tuple[str, ...]:
    """다른 사실을 그대로 두고 이 사실만 바꿨을 때 판정이 바뀌는 사실들."""
    out: list[str] = []
    for i, f in enumerate(missing):
        groups: dict[tuple[str, ...], set[tuple[str, str]]] = {}
        for combo, oc in outcomes.items():
            rest = combo[:i] + combo[i + 1 :]
            groups.setdefault(rest, set()).add(oc.key)
        if any(len(keys) > 1 for keys in groups.values()):
            out.append(f)
    return tuple(out)


def _subset(outcomes, idx: int, value: str):
    return {c: o for c, o in outcomes.items() if c[idx] == value}


def _decided(t: Tables, known, relevant, outcomes, deciding: Rule | None = None) -> Result:
    """모든 경우가 같은 결과면(또는 deciding으로 정했으면) 묻지 않고 판정한다.
    모든 경우에 붙는 규칙은 결과에, 일부 경우에만 붙는 규칙은 '경우에 따라 더'로 보낸다."""
    all_oc = list(outcomes.values())
    first = all_oc[0]
    always = tuple(r for r in first.fired if all(r in oc.fired for oc in all_oc))
    if deciding and deciding not in always:
        always += (deciding,)
    sometimes: list[Rule] = []
    for oc in all_oc:
        for r in oc.fired:
            if r not in always and r not in sometimes:
                sometimes.append(r)
    order = {r.id: i for i, r in enumerate(t.rules)}
    sometimes.sort(key=lambda r: order.get(r.id, len(order)))
    outcome = Outcome(first.verdict, deciding or first.deciding, always)
    return Result("decided", None, known, relevant, outcome, maybe=tuple(sometimes))  # type: ignore[arg-type]


def _banned_anyway(t: Tables, category: str, known, missing, outcomes) -> Rule | None:
    """어느 경우든 '팔 수 없음'이고 근거 조문만 갈리면 되묻지 않는다(답해도 판정이 같으니까).
    모르는 값이 무엇이든 맞는 '팔 수 없음' 규칙을 표 순서로 하나 고른다. 없으면 None(되묻는다)."""
    if {oc.verdict for oc in outcomes.values()} != {"팔 수 없음"}:
        return None
    stated = frozenset(known)
    deciders = {oc.deciding.id for oc in outcomes.values()}
    for r in t.rules:
        if r.id in deciders and all(
            _matches(t, r, category, {**known, **dict(zip(missing, combo))}, stated) for combo in outcomes
        ):
            return r
    return None


def decide_facts(t: Tables, category: str, known: dict[str, str], wording: tuple[Rule, ...] = ()) -> Result:
    """품목 분류와 사실만으로 판정한다(대안 계산에도 쓴다)."""
    relevant = relevant_facts(t, category)
    given = known
    known = {k: v for k, v in known.items() if k in relevant and v in domain(t, category, k)}
    missing = tuple(f for f in relevant_facts(t, category, explicit=False) if f not in known)
    outcomes = dict(_enumerate(t, category, known, missing, wording, given))
    keys = {oc.key for oc in outcomes.values()}

    if len(keys) == 1:
        return _decided(t, known, relevant, outcomes)
    banned = _banned_anyway(t, category, known, missing, outcomes)
    if banned:
        return _decided(t, known, relevant, outcomes, banned)
    if {oc.verdict for oc in outcomes.values()} == {"팔 수 있음"}:
        # 어느 답이든 팔 수 있음이면 묻지 않는다. 근거만 갈리는 규칙은 '경우에 따라 더'로 함께 보인다.
        # 팔 수 없음·판정 불가는 이유가 답에 달려 있어 묻고, 조건부는 답에 따라 할 영업 신고가 달라져 묻는다
        order = {r.id: i for i, r in enumerate(t.rules)}
        first = min((oc.deciding for oc in outcomes.values()), key=lambda r: order.get(r.id, len(order)))
        return _decided(t, known, relevant, outcomes, first)

    deciding = _deciding_facts(missing, outcomes)
    first_ask = deciding[0]
    idx = missing.index(first_ask)
    subsets = {v: _subset(outcomes, idx, v) for v in domain(t, category, first_ask)}
    subsets = {v: sub for v, sub in subsets.items() if sub}  # 다른 사실과 함께일 수 없는 값은 빼고 묻는다
    values = tuple(subsets)
    # 첫 질문의 답이 무엇이든 판정을 가르는 사실만 같이 묻는다(조건부로만 중요한 건 다음 차례에)
    asks = [first_ask]
    for g in deciding[1:]:
        if len(asks) >= MAX_QUESTIONS:
            break
        if all(g in _deciding_facts(missing, sub) for sub in subsets.values()):
            asks.append(g)

    cases: list[Case] = []
    for value in values:
        sub = subsets[value]
        keys = {o.key: o for o in sub.values()}
        banned = None if len(keys) == 1 else _banned_anyway(t, category, known, missing, sub)
        if len(keys) == 1:
            case = Case((value,), next(iter(keys.values())))
        elif banned:  # 이 답이면 나머지가 무엇이든 팔 수 없음: 그 근거 규칙으로 보여 준다
            case = Case((value,), Outcome("팔 수 없음", banned, (banned,)))
        else:
            verdicts = tuple(v for v in SEVERITY if any(o.verdict == v for o in sub.values()))
            depends = tuple(f for f in _deciding_facts(missing, sub) if f != first_ask and f not in asks)
            case = Case((value,), None, verdicts, depends)
        if cases and cases[-1].signature() == case.signature():
            cases[-1].values += (value,)
        else:
            cases.append(case)
    return Result("ask", None, known, relevant, asks=tuple(asks), cases=tuple(cases))  # type: ignore[arg-type]


def decide(t: Tables, parsed: Parsed) -> Result:
    if parsed.confirm:
        return Result("confirm", parsed)
    if parsed.category is None:
        return Result("no_item", parsed)
    cat = t.categories[parsed.category]
    if not cat.get("implemented"):
        return Result("not_implemented", parsed, facts=dict(parsed.facts))

    known = dict(parsed.facts)
    known.update(parsed.assumed)
    wording = _wording_rules(t, parsed)
    res = decide_facts(t, parsed.category, known, wording)
    res.parsed = parsed

    if res.kind == "decided" and res.outcome and res.outcome.verdict != "팔 수 있음":
        res.alt = _alternative(t, parsed.category, res, wording)
    return res


def _alternative(t: Tables, category: str, res: Result, wording) -> tuple[str, Outcome] | None:
    c = t.categories[category].get("contrast")
    if not c or c not in res.facts or res.outcome is None:
        return None
    current = SEVERITY[res.outcome.verdict]
    best: tuple[int, str, Outcome] | None = None
    for value, r in variants(t, category, res.facts, c, wording):
        if r.kind != "decided" or r.outcome is None:
            continue
        sev = SEVERITY[r.outcome.verdict]
        if sev < current and (best is None or sev < best[0]):
            best = (sev, t.facts[c].phrase(value), r.outcome)
    return (best[1], best[2]) if best else None


def variants(t: Tables, category: str, facts: dict[str, str], fact: str, wording=()) -> list[tuple[str, Result]]:
    """fact만 다른 값으로 바꿔 다시 판정한 결과들(지금 값은 빼고 domain 순서). '다르게 하면'과 할 일 안내가 같이 쓴다."""
    out: list[tuple[str, Result]] = []
    for value in domain(t, category, fact):
        if value == facts.get(fact):
            continue
        changed = dict(facts)
        changed[fact] = value
        out.append((value, decide_facts(t, category, changed, wording)))
    return out
