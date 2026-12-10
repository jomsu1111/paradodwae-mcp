"""상품정보제공고시 채울 칸(data/product_notice.yaml).

통신판매업자는 계약 전에 품목군별 정보와 거래조건 정보를 상품 페이지에 표시해야 한다(공정위 고시).
분류와 원문 사실로 품목군을 고르고, 고시에 적힌 항목을 고시 문구 그대로 빈칸과 함께 돌려준다.
값을 지어내지 않는다: 물건 이름만 채우고, 나머지는 판매자가 포장·공급처 서류를 보고 적는다."""

from __future__ import annotations

from functools import lru_cache

import yaml

from .formatting import MAX_CHARS, RULE, _footer, josa
from .parse import normalize, parse
from .tables import DATA_DIR, Tables

BLANK = "＿＿"
NAME_FIELDS = ("품명", "제품명", "품목 또는 명칭", "품목 및 제품명", "도서명")


@lru_cache(maxsize=1)
def table() -> dict:
    with open(DATA_DIR / "product_notice.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def check(t: Tables) -> list[str]:
    d = table()
    errors: list[str] = []
    groups = d["groups"]
    if "ECOM_13_1" not in t.sources:
        errors.append("notice: 판매자 신원정보 근거 ECOM_13_1 없음")
    for g, fields in groups.items():
        if not fields or len(set(fields)) != len(fields):
            errors.append(f"notice {g}: 항목이 비었거나 겹침")
    for m in d["map"]:
        if m["group"] not in groups:
            errors.append(f"notice map: 모르는 품목군 {m['group']}")
        for c in m["category"]:
            if c not in t.categories:
                errors.append(f"notice map: 분류 {c}")
        for k, vs in (m.get("when") or {}).items():
            if k not in t.facts or any(v not in t.facts[k].values for v in vs):
                errors.append(f"notice map: 조건 {k}")
        if "words" in m and not all(isinstance(w, str) and w for w in m["words"]):
            errors.append(f"notice map {m['group']}: 빈 낱말")
    n = d["notice"]
    if not n["url"].startswith("https://www.law.go.kr/") or len(str(n["checked"])) != 10:
        errors.append("notice: 주소·확인일")
    return errors


def pick(category: str | None, facts: dict[str, str], name: str = "") -> dict | None:
    """name(물건 이름)이 words 중 하나로 끝나는 줄을 먼저 본다. 합성어는 뒤가 머리라서 끝만 본다."""
    head = normalize(name)
    for m in table()["map"]:
        words = m.get("words")
        if words and not (head and any(head.endswith(normalize(w)) for w in words)):
            continue
        if category in m["category"] and all(facts.get(k) in vs for k, vs in (m.get("when") or {}).items()):
            return m
    return None


def _hint(field: str) -> str | None:
    for h in table()["hints"]:
        if any(w in field for w in h["match"]):
            return h["text"]
    return None


def _line(i: int, field: str, name: str) -> str:
    value = name if name and field.startswith(NAME_FIELDS) else BLANK
    if value == name and "모델명" in field:
        value = f"{name} / 모델명 {BLANK}"
    line = f"{i}. **{field}:** {value}"
    hint = _hint(field)
    return line + (f"\n   ↳ {hint}" if hint else "")


def make_notice(t: Tables, message: str = "", item: str = "", category: str = "") -> str:
    d = table()
    n = d["notice"]
    p = parse(t, message=message or item, item=item, category=category)
    src = f"**📚 근거:** [{n['title']}]({n['url']}) ({n['issued']}, {n['effective']} 시행 · 원문 확인 {n['checked']})"
    tail = f"{RULE}\n\n항목 문구는 고시 원문 그대로 옮겼어요. {BLANK} 칸은 포장·공급처 서류를 보고 직접 적어요.\n\n{_footer(t)}"
    if not p.category:
        cats = ", ".join(c for c in t.categories)
        return (
            "### ❓ 상품정보제공고시: 무엇을 파는지 알려 주세요\n"
            f"물건 이름과 분류를 알려 주면 고시의 품목군과 채울 칸을 보여 드려요. 분류: {cats}\n\n{tail}"
        )
    name = p.name or item
    m = pick(p.category, p.facts, name)
    if m is None:
        return (
            f"### ❔ 상품정보제공고시: {josa(p.category, '은', '는')} 칸을 만들지 않았어요\n"
            "온라인으로 팔 수 없거나 따로 허가가 필요한 물건이라 고시 품목군을 정해 두지 않았어요. "
            "팔 수 있는지 먼저 물어 보세요(예: \"" + (name or "이 물건") + " 팔아도 돼?\").\n\n" + src + f"\n\n{tail}"
        )
    fields = d["groups"][m["group"]]
    title = f"### 📝 상품정보제공고시: {name + ' → ' if name else ''}{m['group']}"
    blocks = [title]
    if m.get("note"):
        blocks.append(f"**품목군 고르기:** {m['note']}(고시 Ⅱ.2)")
    blocks.append(
        f"**품목별 정보** (고시 Ⅲ.1 {m['group']}) — 상품 페이지에 이 순서로 적어요\n"
        + "\n".join(_line(i, f, name) for i, f in enumerate(fields, 1))
    )
    blocks.append(f"**거래조건 정보** (고시 Ⅲ.2, 모든 품목): {d['trade_terms']}")
    e = t.sources["ECOM_13_1"]
    blocks.append(
        f"**판매자 신원정보** ([{e.law} {e.article}]({e.url})) — 광고하는 화면에 함께 적어요: "
        f"상호·대표자 이름 {BLANK} / 주소·전화번호·전자우편 {BLANK} / 통신판매업 신고번호와 신고받은 기관 {BLANK}(면제면 생략). "
        "자체몰·SNS는 직접 적고, 입점한 판매처가 판매자 정보를 대신 보여 주면 그 내용이 맞는지 확인해요"
    )
    blocks.append("**쓰는 법**\n" + "\n".join(f"- {r}" for r in d["rules_text"]))
    blocks.append(src)
    blocks.append(tail)
    text = "\n\n".join(blocks)
    if len(text) > MAX_CHARS:  # 길면 쓰는 법을 먼저 뺀다
        text = "\n\n".join(b for b in blocks if not b.startswith("**쓰는 법**"))
    if len(text) > MAX_CHARS:
        text = text[: MAX_CHARS - 1] + "…"
    return text
