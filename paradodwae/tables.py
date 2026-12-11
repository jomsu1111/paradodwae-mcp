"""규칙표(data/) 읽기와 상호 참조 검사.

모든 표는 한 번만 읽어 불변 구조로 들고 있는다. 출력 순서는 언제나 표에 적힌 순서를 따른다.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass, field
from functools import lru_cache


def particle(word: str, with_batchim: str, without: str) -> str:
    """끝 글자 받침에 맞춘 조사(위탁판매면 / 해외 구매대행이면). 끝 괄호 설명은 건너뛴다."""
    w = re.sub(r"[\s'\"’”)]*$", "", re.sub(r"\s*\([^()]*\)\s*$", "", word or "")) or " "
    ch = w[-1]
    has = "가" <= ch <= "힣" and (ord(ch) - 0xAC00) % 28 != 0
    return word + (with_batchim if has else without)
from pathlib import Path

import yaml

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

VERDICTS = ("팔 수 있음", "조건부", "판정 불가", "팔 수 없음")  # 뒤로 갈수록 심각
SEVERITY = {v: i for i, v in enumerate(VERDICTS)}
GRADES = ("A", "B", "C")


@dataclass(frozen=True)
class Fact:
    name: str
    label: str
    values: tuple[str, ...]
    aliases: dict[str, tuple[str, ...]]
    question: str
    example_value: str
    groups: dict[str, tuple[str, ...]] = field(default_factory=dict)
    combine: str = "first"  # first | max
    prefer: tuple[str, ...] = ()  # 여러 값이 같이 나오면 먼저 고르는 값
    implies: dict[str, dict[str, str]] = field(default_factory=dict)  # 값 → 함께 참인 사실
    rules_out: dict[str, dict[str, tuple[str, ...]]] = field(default_factory=dict)  # 값 → 함께일 수 없는 다른 사실 값
    default: str | None = None
    phrases: dict[str, str] = field(default_factory=dict)
    show_label: bool = False  # 값만으로 뜻이 모호하면 "KC 표시 있음"처럼 이름을 붙여 보인다
    # 값 → 바로 앞에 오면 그 값이 아니게 되는 말("공장에서 만든"의 만든은 직접 제조가 아니다)
    others_before: dict[str, tuple[str, ...]] = field(default_factory=dict)
    own_before: tuple[str, ...] = ()  # others_before 말 앞에 이것이 오면 다시 자기 것("우리 공장에서 만든")
    # 값 → 이 값들이 뒤에 나오면 버린다("재료 사서 반찬 만들어"의 사서는 재료를 산 것)
    dropped_if_later: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # 값 → 약한 별칭. 이 사실의 다른 별칭이 하나도 안 나왔을 때만 쓴다("우리 브랜드로"는 직접 만들어 파는 사람도 쓴다)
    weak: dict[str, tuple[str, ...]] = field(default_factory=dict)
    weak_cues: dict[str, tuple[str, ...]] = field(default_factory=dict)  # 약한 별칭이 힘을 얻으려면 문장에 함께 있어야 하는 말(하나라도)
    # 값 → 그 값이면 의미가 없어 버리는 다른 사실("공장에 맡겨 만든"의 '어디서 만드나'는 판매자가 만드는 곳이 아니다)
    drops: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # 값 → 되물음에 짧게 한 답("집", "가게"). 답 조각·칸 값 전체가 이 말(+조사)일 때만 쓴다(문장 속 "집"은 보지 않는다)
    short: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def shown(self, value: str) -> str:
        return f"{self.label} {value}" if self.show_label and not value.startswith(self.label) else value

    def phrase(self, value: str) -> str:
        return self.phrases.get(value, particle(value, "이면", "면"))


@dataclass(frozen=True)
class Item:
    alias: str
    item_id: str
    name: str
    category: str
    implied: dict[str, str]  # 이름이 함축하는 사실(고춧가루 → processing=분쇄)
    trap: str  # "" | 고정(표 분류가 이긴다) | 확인(에이전트 분류와 다르면 되묻는다)
    note: str


@dataclass(frozen=True)
class Rule:
    id: str
    axis: str
    when: dict[str, tuple[str, ...]]
    verdict: str
    reason: str
    steps: tuple[str, ...]
    docs: tuple[str, ...]
    sources: tuple[str, ...]
    contacts: tuple[str, ...]
    explicit: tuple[str, ...] = ()  # 사용자가 직접 말해야만 이 규칙을 쓰는 사실들
    # 사용자가 말한 사실이 이 값이면 규칙을 쓰지 않는다(말하지 않았으면 영향 없음 → 되묻지도 않는다)
    unless: dict[str, tuple[str, ...]] = field(default_factory=dict)


@dataclass(frozen=True)
class Source:
    source_id: str
    law: str
    article: str
    url: str
    checked: str
    grade: str
    excerpt: str


@dataclass(frozen=True)
class Step:
    step_id: str
    title: str
    detail: str
    sources: tuple[str, ...]
    by_item: dict[str, str] = field(default_factory=dict)  # 품목 id → detail 뒤에 붙일 문장(자가품질검사 주기 등)
    # 아래는 할 일 안내(guide_step)만 쓴다. 비어 있어도 안내는 detail로 동작한다.
    how: str = ""  # 무엇을 어떻게 하는지 1~3문장
    how_sources: tuple[str, ...] = ()  # how 문장의 근거(비용·시간 같은 숫자는 근거가 있어야 쓴다)
    where: tuple["Place", ...] = ()  # 공식 신청·안내 페이지
    gives: tuple[str, ...] = ()  # 끝나면 받는 서류(docs id)
    after: tuple[str, ...] = ()  # 먼저 하면 좋은 할 일(권장 순서, 막지 않음)
    after_sources: tuple[str, ...] = ()  # after의 근거(서류 선후관계가 읽히는 발췌). after가 있으면 필수
    alt_facts: tuple[str, ...] = ()  # 막혔을 때 바꿔 볼 사실
    scope: str = "물건"  # 가게: 한 번 하면 가게의 모든 물건에 통하는 할 일. 업종: 같은 영업(신고·교육·만들 곳)을 하는 물건끼리 함께
    renew_months: int = 0  # 끝낸 뒤 다시 해야 하는 주기(개월). 0이면 한 번으로 끝
    renew: str = ""  # 주기 안내 한 문장(예: "보건증은 1년마다 다시 받아요")
    renew_sources: tuple[str, ...] = ()
    penalty: str = ""  # 안 하고 팔면 받는 벌칙 한 문장(조문 포함)
    penalty_sources: tuple[str, ...] = ()


@dataclass(frozen=True)
class Place:
    name: str
    url: str
    source: str  # sources.csv id(확인일은 그 줄의 checked)


@dataclass(frozen=True)
class Wording:
    phrase: str
    display: str
    unless_cert: str
    reason: str
    source_id: str
    contact_id: str
    categories: tuple[str, ...]  # 이 표현을 검사하는 분류


@dataclass(frozen=True)
class LawDate:
    law: str
    status: str  # 현행 | 예정
    promulgated: str
    effective: str
    ref: str
    touches: str  # 예정 줄만: 바뀜 | 그대로 | 미확인
    note: str


@dataclass(frozen=True)
class Tables:
    version: str
    fact_order: tuple[str, ...]
    facts: dict[str, Fact]
    negations_before: tuple[str, ...]
    false_friends: tuple[str, ...]
    negations_after: tuple[str, ...]
    certs: dict[str, tuple[str, ...]]
    items: tuple[Item, ...]
    categories: dict[str, dict]
    first_match_axes: tuple[str, ...]
    rules: tuple[Rule, ...]
    sources: dict[str, Source]
    steps: dict[str, Step]
    docs: dict[str, str]
    contacts: dict[str, dict]
    wording: tuple[Wording, ...]
    allergens: tuple[str, ...]
    ingredient_allergens: dict[str, tuple[str, ...]]
    laws: tuple[LawDate, ...] = ()

    def rule_grade(self, rule: Rule) -> str:
        """규칙 근거 중 가장 약한 확신도. 근거가 없으면 C."""
        if not rule.sources:
            return "C"
        return max((self.sources[s].grade for s in rule.sources), key=GRADES.index)


def _tuple(v) -> tuple[str, ...]:
    if v is None:
        return ()
    if isinstance(v, (list, tuple)):
        return tuple(str(x) for x in v)
    return (str(v),)


def _read_csv(name: str) -> list[dict[str, str]]:
    with open(DATA_DIR / name, encoding="utf-8", newline="") as f:
        return [{k: (v or "").strip() for k, v in row.items()} for row in csv.DictReader(f)]


def _read_yaml(name: str) -> dict:
    with open(DATA_DIR / name, encoding="utf-8") as f:
        return yaml.safe_load(f)


def _condition_fact(facts: dict[str, Fact], key: str) -> str | None:
    """규칙 조건 이름 → 사실 이름(source_group → source). category처럼 사실이 아니면 None."""
    if key in facts:
        return key
    if key.endswith("_group") and key[: -len("_group")] in facts:
        return key[: -len("_group")]
    return None


def _explicit(facts: dict[str, Fact], spec, when: dict) -> tuple[str, ...]:
    """explicit: true면 조건의 모든 사실, 목록이면 그 사실들만."""
    if spec is True:
        return tuple(f for f in (_condition_fact(facts, k) for k in when) if f)
    return _tuple(spec) if spec else ()


def _load() -> Tables:
    fy = _read_yaml("facts.yaml")
    facts: dict[str, Fact] = {}
    for name in fy["order"]:
        spec = fy["facts"][name]
        aliases = {v: _tuple(a) for v, a in spec["values"].items()}
        facts[name] = Fact(
            name=name,
            label=spec["label"],
            values=tuple(aliases),
            aliases=aliases,
            question=spec["question"],
            example_value=spec["example_value"],
            groups={g: _tuple(vs) for g, vs in (spec.get("groups") or {}).items()},
            combine=spec.get("combine", "first"),
            prefer=tuple(spec.get("prefer") or ()),
            implies={k: dict(v) for k, v in (spec.get("implies") or {}).items()},
            rules_out={
                k: {f2: _tuple(vs) for f2, vs in v.items()} for k, v in (spec.get("rules_out") or {}).items()
            },
            default=spec.get("default"),
            phrases=dict(spec.get("phrases") or {}),
            show_label=bool(spec.get("show_label", False)),
            others_before={k: _tuple(v) for k, v in (spec.get("others_before") or {}).items()},
            own_before=_tuple(spec.get("own_before") or ()),
            dropped_if_later={k: _tuple(v) for k, v in (spec.get("dropped_if_later") or {}).items()},
            weak={k: _tuple(v) for k, v in (spec.get("weak") or {}).items()},
            weak_cues={k: _tuple(v) for k, v in (spec.get("weak_cues") or {}).items()},
            short={k: _tuple(v) for k, v in (spec.get("short") or {}).items()},
            drops={k: _tuple(v) for k, v in (spec.get("drops") or {}).items()},
        )

    items = tuple(
        Item(
            alias=r["alias"].replace(" ", "").lower(),
            item_id=r["item_id"],
            name=r["name"],
            category=r["category"],
            implied=dict(kv.split("=", 1) for kv in r["implied"].split(";") if kv),
            trap=r["trap"],
            note=r["note"],
        )
        for r in _read_csv("items.csv")
    )

    ry = _read_yaml("rules.yaml")
    rules = tuple(
        Rule(
            id=r["id"],
            axis=r["axis"],
            when={k: _tuple(v) for k, v in r["when"].items()},
            verdict=r["verdict"],
            reason=r["reason"],
            steps=_tuple(r.get("steps")),
            docs=_tuple(r.get("docs")),
            sources=_tuple(r.get("sources")),
            contacts=_tuple(r.get("contacts")),
            explicit=_explicit(facts, r.get("explicit", False), r["when"]),
            unless={k: _tuple(v) for k, v in (r.get("unless") or {}).items()},
        )
        for r in ry["rules"]
    )

    sy = _read_yaml("steps.yaml")
    steps = {
        k: Step(
            step_id=k, title=v["title"], detail=v["detail"], sources=_tuple(v.get("sources")),
            by_item=dict(v.get("by_item") or {}),
            how=v.get("how", ""), how_sources=_tuple(v.get("how_sources")),
            where=tuple(Place(w["name"], w["url"], w["source"]) for w in v.get("where") or ()),
            gives=_tuple(v.get("gives")), after=_tuple(v.get("after")), after_sources=_tuple(v.get("after_sources")), alt_facts=_tuple(v.get("alt_facts")),
            scope=v.get("scope", "물건"),
            renew_months=int((v.get("renew") or {}).get("months", 0)), renew=(v.get("renew") or {}).get("text", ""),
            renew_sources=_tuple((v.get("renew") or {}).get("sources")),
            penalty=v.get("penalty", ""), penalty_sources=_tuple(v.get("penalty_sources")),
        )
        for k, v in sy["steps"].items()
    }

    sources = {
        r["source_id"]: Source(
            source_id=r["source_id"],
            law=r["law"],
            article=r["article"],
            url=r["url"],
            checked=r["checked"],
            grade=r["grade"],
            excerpt=r["excerpt"],
        )
        for r in _read_csv("sources.csv")
    }

    ia: dict[str, tuple[str, ...]] = {}
    for r in _read_csv("ingredient_allergens.csv"):
        ia[r["ingredient"]] = tuple(a for a in r["allergens"].split("|") if a)

    return Tables(
        version=(DATA_DIR / "VERSION").read_text(encoding="utf-8").strip(),
        fact_order=tuple(fy["order"]),
        facts=facts,
        negations_before=_tuple(fy["negations"]["before"]),
        negations_after=_tuple(fy["negations"]["after"]),
        false_friends=_tuple(fy.get("false_friends")),
        certs={k: _tuple(v) for k, v in fy["certs"].items()},
        items=items,
        categories=_read_yaml("categories.yaml")["categories"],
        first_match_axes=_tuple(ry["first_match_axes"]),
        rules=rules,
        sources=sources,
        steps=steps,
        docs=dict(sy["docs"]),
        contacts={r["contact_id"]: r for r in _read_csv("contacts.csv")},
        wording=tuple(
            Wording(
                r["phrase"].replace(" ", "").lower(),
                r["display"],
                r["unless_cert"],
                r["reason"],
                r["source_id"],
                r["contact_id"],
                tuple(c for c in r["categories"].split("|") if c),
            )
            for r in _read_csv("wording.csv")
        ),
        allergens=tuple(r["allergen"] for r in _read_csv("allergens.csv")),
        ingredient_allergens=ia,
        laws=tuple(
            LawDate(r["law"], r["status"], r["promulgated"], r["effective"], r["ref"], r["touches"], r["note"])
            for r in _read_csv("laws.csv")
        ),
    )


def check(t: Tables) -> list[str]:
    """표끼리 어긋난 곳을 모두 찾아 돌려준다. 비어 있어야 정상."""
    errors: list[str] = []
    derived = {f"{n}_group": f for n, f in t.facts.items() if f.groups}

    for s in t.sources.values():
        if s.grade not in GRADES:
            errors.append(f"source {s.source_id}: 확신도 {s.grade!r}")
        if len(s.excerpt) > 300:
            errors.append(f"source {s.source_id}: 발췌가 300자를 넘음")
    for f in t.facts.values():
        if f.example_value not in f.values:
            errors.append(f"fact {f.name}: example_value {f.example_value!r}")
        if f.default and f.default not in f.values:
            errors.append(f"fact {f.name}: default {f.default!r}")
        for g, vs in f.groups.items():
            for v in vs:
                if v not in f.values:
                    errors.append(f"fact {f.name}: group {g} 값 {v!r}")
        for v in f.phrases:
            if v not in f.values:
                errors.append(f"fact {f.name}: phrase 값 {v!r}")
        for v in (*f.weak, *f.weak_cues):
            if v not in f.values:
                errors.append(f"fact {f.name}: weak 값 {v!r}")
        for v, gone in f.drops.items():
            if v not in f.values or any(g not in t.facts for g in gone):
                errors.append(f"fact {f.name}: drops {v}→{gone!r}")
        for v, implied in f.implies.items():
            for f2, v2 in implied.items():
                if v not in f.values or f2 not in t.facts or v2 not in t.facts[f2].values:
                    errors.append(f"fact {f.name}: implies {v}→{f2}={v2!r}")
        for v, ruled in f.rules_out.items():
            for f2, vs in ruled.items():
                if v not in f.values or f2 not in t.facts or any(x not in t.facts[f2].values for x in vs):
                    errors.append(f"fact {f.name}: rules_out {v}→{f2}={vs!r}")
                elif set(t.facts[f2].values) <= set(vs):
                    errors.append(f"fact {f.name}: rules_out {v}가 {f2}의 값을 모두 막음")
    for it in t.items:
        if it.category not in t.categories:
            errors.append(f"item {it.alias}: 분류 {it.category!r}")
        for f, v in it.implied.items():
            if f not in t.facts or v not in t.facts[f].values:
                errors.append(f"item {it.alias}: implied {f}={v!r}")
        if it.trap not in ("", "고정", "확인"):
            errors.append(f"item {it.alias}: trap {it.trap!r}")
        if it.trap and not it.note:
            errors.append(f"item {it.alias}: 함정 품목인데 설명이 없음")
    aliases = [it.alias for it in t.items]
    for a in sorted({a for a in aliases if aliases.count(a) > 1}):
        errors.append(f"item 별칭 중복: {a}")
    for name, c in t.categories.items():
        for cid in c.get("contacts", []):
            if cid not in t.contacts:
                errors.append(f"category {name}: 문의처 {cid}")
        if c.get("contrast") and c["contrast"] not in t.facts:
            errors.append(f"category {name}: contrast {c['contrast']}")
        if not c.get("desc"):
            errors.append(f"category {name}: desc 없음")
        for f, v in (c.get("assume") or {}).items():
            if f not in t.facts or v not in t.facts[f].values:
                errors.append(f"category {name}: assume {f}={v!r}")
        for f, v in (c.get("fixed") or {}).items():
            if f not in t.facts or v not in t.facts[f].values:
                errors.append(f"category {name}: fixed {f}={v!r}")
        pg = c.get("processing_group")
        if pg and pg not in t.facts["processing"].groups:
            errors.append(f"category {name}: processing_group {pg}")
    ids = [r.id for r in t.rules]
    for d in sorted({i for i in ids if ids.count(i) > 1}):
        errors.append(f"rule id 중복: {d}")
    for r in t.rules:
        if r.verdict not in VERDICTS:
            errors.append(f"rule {r.id}: verdict {r.verdict!r}")
        for k, vs in r.when.items():
            if k == "category":
                allowed = tuple(t.categories)
            elif k in t.facts:
                allowed = t.facts[k].values
            elif k in derived:
                allowed = tuple(derived[k].groups)
            else:
                errors.append(f"rule {r.id}: 모르는 조건 {k}")
                continue
            for v in vs:
                if v not in allowed:
                    errors.append(f"rule {r.id}: {k}={v!r}")
        for k, vs in r.unless.items():
            if k not in t.facts or any(v not in t.facts[k].values for v in vs):
                errors.append(f"rule {r.id}: unless {k}={vs!r}")
        for s in r.sources:
            if s not in t.sources:
                errors.append(f"rule {r.id}: 근거 {s}")
        for s in r.steps:
            if s not in t.steps:
                errors.append(f"rule {r.id}: 할 일 {s}")
        for d in r.docs:
            if d not in t.docs:
                errors.append(f"rule {r.id}: 서류 {d}")
        for c in r.contacts:
            if c not in t.contacts:
                errors.append(f"rule {r.id}: 문의처 {c}")
        if r.verdict in ("팔 수 있음", "팔 수 없음") and not r.sources:
            errors.append(f"rule {r.id}: {r.verdict}인데 근거가 없음")
        cond_facts = {_condition_fact(t.facts, k) for k in r.when} - {None}
        if r.explicit and not cond_facts:
            errors.append(f"rule {r.id}: explicit인데 사실 조건이 없음")
        for f in r.explicit:
            if f not in cond_facts:
                errors.append(f"rule {r.id}: explicit 사실 {f}가 조건에 없음")
        if r.verdict != "팔 수 있음" and not r.contacts:
            errors.append(f"rule {r.id}: {r.verdict}인데 문의처가 없음")
    item_ids = {it.item_id for it in t.items}
    for st in t.steps.values():
        for s in st.sources:
            if s not in t.sources:
                errors.append(f"step {st.step_id}: 근거 {s}")
        for i in st.by_item:
            if i not in item_ids:
                errors.append(f"step {st.step_id}: 모르는 품목 {i}")
        for s in st.how_sources + st.after_sources + st.renew_sources + st.penalty_sources + tuple(w.source for w in st.where):
            if s not in t.sources:
                errors.append(f"step {st.step_id}: 안내 근거 {s}")
        for name, text, ids in (("how", st.how, st.how_sources), ("renew", st.renew, st.renew_sources), ("penalty", st.penalty, st.penalty_sources)):
            if text and not ids:
                errors.append(f"step {st.step_id}: {name}에 근거가 없음")
            errors += [f"step {st.step_id}: {name}의 '{n}'이 근거 발췌에 없음" for n in unsourced_numbers(t, text, ids)]
        if st.after and not st.after_sources:
            errors.append(f"step {st.step_id}: after에 근거가 없음")
        if bool(st.renew_months) != bool(st.renew) or st.renew_months < 0:
            errors.append(f"step {st.step_id}: renew는 months와 text가 함께 있어야 함")
        elif st.renew_months:
            # 계산에 쓰는 주기도 문장에 그대로 보여야 한다(12개월은 '1년'·'매년'으로 적어도 된다)
            say = ("1년", "매년") if st.renew_months == 12 else (f"{st.renew_months}개월",)
            if not any(w in st.renew for w in say):
                errors.append(f"step {st.step_id}: renew 문장에 주기({st.renew_months}개월)가 없음")
        for w in st.where:
            if not w.url.startswith("https://"):
                errors.append(f"step {st.step_id}: where 주소는 https만 ({w.url})")
        for d in st.gives:
            if d not in t.docs:
                errors.append(f"step {st.step_id}: 모르는 서류 {d}")
        for a in st.after:
            if a not in t.steps or a == st.step_id:
                errors.append(f"step {st.step_id}: after {a}")
        for f in st.alt_facts:
            if f not in t.facts:
                errors.append(f"step {st.step_id}: 모르는 사실 {f}")
        if st.scope not in ("물건", "가게", "업종"):
            errors.append(f"step {st.step_id}: scope {st.scope}")
    errors += _check_after_cycles(t)
    for w in t.wording:
        if w.source_id not in t.sources:
            errors.append(f"wording {w.phrase}: 근거 {w.source_id}")
        if w.contact_id not in t.contacts:
            errors.append(f"wording {w.phrase}: 문의처 {w.contact_id}")
        for c in w.categories:
            if c not in t.categories:
                errors.append(f"wording {w.phrase}: 분류 {c}")
        if w.unless_cert and w.unless_cert not in t.certs:
            errors.append(f"wording {w.phrase}: 인증 {w.unless_cert}")
    errors += _check_laws(t)
    from .market import check as _check_market

    errors += _check_market(t)
    from .reminders import check as _check_calendar

    errors += _check_calendar(t)
    from .supplier import check as _check_supplier

    errors += _check_supplier(t)
    from .notice import check as _check_notice

    errors += _check_notice(t)
    from .pkglabel import check as _check_label

    errors += _check_label(t)
    for ing, als in t.ingredient_allergens.items():
        for a in als:
            if a not in t.allergens:
                errors.append(f"ingredient {ing}: 알레르기 {a}")
    return errors


_NUMBERS = re.compile(r"\d[\d,.]*\s*(?:천만원|억원|만원|천원|원|시간|분|일|주|개월|년)")


def unsourced_numbers(t: "Tables", text: str, source_ids: tuple[str, ...]) -> list[str]:
    """비용·시간·기간·벌금 숫자 중 근거 발췌에 같은 글자(공백 무시)가 없는 것. 지어낸 값이 출력에 나가지 않게."""
    excerpts = [t.sources[i].excerpt.replace(" ", "") for i in source_ids if i in t.sources]
    return [n for n in _NUMBERS.findall(text) if not any(n.replace(" ", "") in e for e in excerpts)]


def _check_after_cycles(t: Tables) -> list[str]:
    """after가 돌고 돌면 '지금 할 수 있는 단계' 정렬이 정해지지 않는다."""
    state: dict[str, int] = {}

    def visit(sid: str, path: tuple[str, ...]) -> str | None:
        if state.get(sid) == 2:
            return None
        if state.get(sid) == 1:
            return " → ".join(path + (sid,))
        state[sid] = 1
        for a in t.steps[sid].after:
            if a in t.steps:
                found = visit(a, path + (sid,))
                if found:
                    return found
        state[sid] = 2
        return None

    for sid in t.steps:
        found = visit(sid, ())
        if found:
            return [f"steps: after가 돌아요 ({found})"]
    return []


NOT_LAW = ("관세청", "광주지방식품의약품안전청", "광진구청", "국립농산물품질관리원", "국립전파연구원", "대법원", "법제처", "서울지방식품의약품안전청", "수입식품정보마루", "언론 보도", "식품안전나라", "식품의약품안전처 법령해석", "식품의약품안전처 시험·검사기관", "정부24", "제품안전정보센터", "한국건강기능식품협회", "한국식품산업협회")  # 지자체 안내 페이지·판결은 법령이 아니라 시행일을 따지지 않는다


def _check_laws(t: Tables) -> list[str]:
    """법령 근거마다 현행 줄이 하나, 날짜 모양, 예정 시행일 > 현행 시행일, touches 값."""
    import re

    errors: list[str] = []
    day = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    current: dict[str, str] = {}
    for d in t.laws:
        if d.status not in ("현행", "예정"):
            errors.append(f"laws {d.law}: status {d.status!r}")
        if not day.match(d.effective) or not day.match(d.promulgated):
            errors.append(f"laws {d.law}: 날짜 모양 {d.promulgated!r} {d.effective!r}")
        if d.status == "현행":
            if d.law in current:
                errors.append(f"laws {d.law}: 현행 줄이 둘")
            current[d.law] = d.effective
        elif d.touches not in ("바뀜", "그대로", "미확인"):
            errors.append(f"laws {d.law}: touches {d.touches!r}")
    for d in t.laws:
        if d.status == "예정" and d.law in current and d.effective <= current[d.law]:
            errors.append(f"laws {d.law}: 예정 시행일 {d.effective}이 현행보다 빠름")
    for law in sorted({s.law for s in t.sources.values()}):
        if not law.startswith(NOT_LAW) and law not in current:
            errors.append(f"laws: {law}의 현행 줄이 없음")
    return errors


@lru_cache(maxsize=1)
def load() -> Tables:
    t = _load()
    errors = check(t)
    if errors:
        raise ValueError("규칙표 오류:\n" + "\n".join(errors))
    return t
