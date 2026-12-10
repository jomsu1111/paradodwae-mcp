"""구현한 분류의 판정에 쓰이는 사실의 모든 조합을 돌린다.

- 영업 축에서 규칙이 빠지는 조합(GAP)이 없어야 한다.
- 모든 사실을 다 알려 주면 질문 없이 판정해야 한다.
- 출력은 1,900자 이하.
분류마다 가능한 값(domain)만 돌리고, 품목이 함축하는 손댄 정도보다 덜 손댄 값은 돌리지 않는다.
말했을 때만 쓰는 규칙(explicit)의 사실도 값으로 넣어 돌린다.

규칙 빈틈 검사는 모든 조합을 돌린다. 문장까지 만드는 검사는 판정 결과
(판정·결정 규칙·붙는 규칙·다르게 하면 값)가 같은 조합끼리는 같은 꼴의 출력이 나오므로
결과 종류마다 대표 조합 하나씩만 돌린다.
"""

import itertools

from paradodwae.engine import decide, domain, evaluate, relevant_facts
from paradodwae.formatting import render
from paradodwae.parse import parse
from paradodwae.tables import load

T = load()
LEVELS = T.facts["processing"].values


def _implemented():
    return [c for c, spec in T.categories.items() if spec.get("implemented")]


def _combos(category, implied=None):
    implied = implied or {}
    rel = relevant_facts(T, category)
    choices = []
    for f in rel:
        values = domain(T, category, f)
        if f == "processing" and implied.get("processing") in values:
            values = values[values.index(implied["processing"]) :]
        choices.append(values)
    for combo in itertools.product(*choices):
        yield dict(zip(rel, combo))


def _distinct(category, implied=None):
    """판정 결과 종류마다 첫 조합 하나."""
    seen = set()
    contrast = T.categories[category].get("contrast")
    for facts in _combos(category, implied):
        oc = evaluate(T, category, facts)
        key = (oc.key, tuple(r.id for r in oc.fired), facts.get(contrast))
        if key not in seen:
            seen.add(key)
            yield facts


def _representatives():
    """분류 × 함축 사실 조합마다 품목 하나."""
    reps = {}
    for it in T.items:
        if T.categories[it.category].get("implemented"):
            reps.setdefault((it.category, tuple(sorted(it.implied.items()))), it)
    return list(reps.values())


def test_no_gap_in_any_combination():
    count = 0
    for cat in _implemented():
        for facts in _combos(cat):
            oc = evaluate(T, cat, facts)
            assert oc.deciding.id != "GAP", (cat, facts)
            count += 1
    assert count > 1000


def test_items_all_facts_known_means_decided_and_short():
    count = 0
    for it in _representatives():
        for facts in _distinct(it.category, it.implied):
            res = decide(T, parse(T, it.alias, **facts))
            assert res.kind == "decided", (it.alias, facts)
            assert len(render(T, res)) <= 1900, (it.alias, facts)
            count += 1
    assert count > 300


def test_agent_category_only_all_combinations():
    """품목표에 없는 물건을 에이전트 분류만으로 받을 때도 모든 조합에서 판정하고 짧게 답한다."""
    count = 0
    for cat in _implemented():
        for facts in _distinct(cat):
            res = decide(T, parse(T, "이거 팔래요", item="처음 보는 물건", category=cat, **facts))
            assert res.kind == "decided", (cat, facts)
            assert len(render(T, res)) <= 1900
            count += 1
    assert count > 300
