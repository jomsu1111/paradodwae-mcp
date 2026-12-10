"""공급처 증빙 서류 체크리스트(data/supplier_docs.csv).

위탁판매·사입처럼 남이 만든 물건을 받아 팔 때, 공급처에서 받을 서류·받은 뒤 확인할 곳·상세페이지에 적을 것을
판정 아래에 붙인다. 판정 규칙은 서류 사실(supplier_docs)을 보지 않는다. 사용자가 서류를 말했을 때만 블록을 붙이고
(기존 출력은 그대로), '못 받음'이면 표의 근거로 판정 제목을 '팔 수 없음'으로 바꾼다. '받음'은 판정을 바꾸지 않는다
(서류가 있어도 KC 게시·영업 등록 같은 다른 의무는 남는다)."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache

from .parse import Parsed
from .tables import DATA_DIR, Tables

FACT = "supplier_docs"
KEEP = "받은 서류는 파는 동안 보관하세요. 신고가 들어오거나 판매가 중지될 때 정상 제품임을 보여 줄 소명 자료가 돼요."


@dataclass(frozen=True)
class SupplierDoc:
    id: str
    category: str
    routes: tuple[str, ...]
    when: dict[str, tuple[str, ...]]
    get: str
    check: str
    post: str
    no_reason: str
    sources: tuple[str, ...]


@lru_cache(maxsize=1)
def table() -> tuple[SupplierDoc, ...]:
    with open(DATA_DIR / "supplier_docs.csv", encoding="utf-8", newline="") as f:
        rows = [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]
    return tuple(
        SupplierDoc(
            r["id"],
            r["category"],
            tuple(r["routes"].split("|")),
            {k: tuple(v.split("|")) for k, v in (kv.split("=", 1) for kv in r["when"].split(";") if kv)},
            r["get"],
            r["check"],
            r["post"],
            r["no_reason"],
            tuple(s for s in r["sources"].split("|") if s),
        )
        for r in rows
    )


def check(t: Tables) -> list[str]:
    """분류·경로·조건 사실이 규칙표에 있고, 근거가 있으며 모두 확신도 A·B인지."""
    errors: list[str] = []
    if FACT not in t.facts:
        errors.append(f"supplier: 사실 {FACT}가 facts.yaml에 없음")
    if any(FACT in r.when for r in t.rules):
        errors.append(f"supplier: 판정 규칙이 {FACT}를 보면 안 됨(되묻게 되어 기존 출력이 바뀜)")
    sources = t.facts["source"].values
    seen: set[str] = set()
    for d in table():
        if d.id in seen:
            errors.append(f"supplier {d.id}: id 중복")
        seen.add(d.id)
        if d.category not in t.categories:
            errors.append(f"supplier {d.id}: 분류 {d.category}")
        for r in d.routes:
            if r not in sources:
                errors.append(f"supplier {d.id}: 경로 {r}")
        for k, vs in d.when.items():
            if k not in t.facts or any(v not in t.facts[k].values for v in vs):
                errors.append(f"supplier {d.id}: 조건 {k}={'|'.join(vs)}")
        if not (d.get and d.check and d.no_reason and d.sources):
            errors.append(f"supplier {d.id}: 빈 칸")
        for s in d.sources:
            if s not in t.sources:
                errors.append(f"supplier {d.id}: 근거 {s} 없음")
            elif t.sources[s].grade not in ("A", "B"):
                errors.append(f"supplier {d.id}: 근거 {s} 확신도 {t.sources[s].grade}")
    return errors


def stated(p: Parsed) -> str | None:
    """사용자가 말한 서류 상태. 말하지 않았으면 None(블록을 붙이지 않는다)."""
    if FACT in p.inferred:
        return None
    return p.facts.get(FACT)


def matching(p: Parsed, facts: dict[str, str]) -> tuple[SupplierDoc, ...]:
    """이 물건·경로에 해당하는 서류 줄. 조건 사실은 판정에 쓴 사실(facts)과 원문 사실에서 본다."""
    known = {**p.facts, **facts}
    return tuple(
        d
        for d in table()
        if d.category == p.category
        and known.get("source") in d.routes
        and all(known.get(k) in vs for k, vs in d.when.items())
    )


def _src(t: Tables, ids: tuple[str, ...]) -> str:
    seen: list[str] = []
    for i in ids:
        if i not in seen:
            seen.append(i)
    return " · ".join(f"[{t.sources[i].law} {t.sources[i].article}]({t.sources[i].url})" for i in seen[:3])


def block(t: Tables, state: str, docs: tuple[SupplierDoc, ...]) -> str:
    if not docs:
        return (
            "**📦 공급처 서류:** 이 물건·경로에 맞는 서류 목록은 아직 규칙표에 없어요. "
            "지어내지 않을게요. 아래 문의처에 확인하세요"
        )
    title = {
        "받음": "**📦 공급처 서류 (받았다고 하셨어요 — 진짜인지 대조하세요)**",
        "못 받음": "**⚠️ 공급처 서류를 못 받았어요 — 팔기 전에 아래 방법으로 직접 확인하세요**",
    }.get(state, "**📦 공급처에서 받을 서류**")
    lines = [title]
    for i, d in enumerate(docs, 1):
        line = f"{i}. **{d.get}**\n   - 확인: {d.check}"
        if d.post:
            line += f"\n   - 상세페이지에 적을 것: {d.post}"
        lines.append(line)
    lines.append(f"- 🗂️ 보관: {KEEP}")
    # 서류를 내라는 조항은 없다. 의무는 '확인되지 않은(표시 없는) 제품을 팔지 않기'라서 그렇게 적는다
    lines.append(f"- ⛔ 서류가 없어도 위 방법으로 확인할 수 있어요. 확인하지 못하면 팔면 안 돼요: {docs[0].no_reason}")
    lines.append("- 근거: " + _src(t, tuple(s for d in docs for s in d.sources)))
    return "\n".join(lines)
