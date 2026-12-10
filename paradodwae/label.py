"""식품 표시사항 초안. 재료에서 알레르기 유발물질을 표로 찾고, 모르는 칸은 비워 둔 채 알려 준다."""

from __future__ import annotations

import re

from .formatting import MAX_CHARS, RULE, _footer, _link
from .parse import _as_text, find_certs, find_claims, normalize
from .tables import Tables

BLANK = "[직접 적어 주세요]"


def split_ingredients(text: str) -> list[str]:
    parts = re.split(r"[,，、·/\n]+|\s+(?:와|과|랑|하고|및)\s+", text or "")
    out: list[str] = []
    for p in parts:
        p = re.sub(r"\s+", "", p).strip(".")
        if p and p not in out:
            out.append(p)
    return out


def _ingredients_from_message(message: str) -> list[str]:
    m = re.search(r"(?:재료|원재료|원료)\s*(?:는|은|:)?\s*(.+)", message or "")
    if not m:
        return []
    tail = re.split(r"(?:이에요|예요|입니다|들어가|넣었|넣어|이고|[.?!])", m.group(1))[0]
    if "," not in tail and "·" not in tail:
        tail = ",".join(tail.split())
    return split_ingredients(tail)


def allergens_of(t: Tables, ingredient: str) -> tuple[str, ...]:
    """재료 하나의 알레르기 유발물질. 표의 재료명이 들어 있으면(한 글자 재료는 앞부분 일치) 해당."""
    name = normalize(ingredient)
    found: list[str] = []
    for key, als in t.ingredient_allergens.items():
        k = normalize(key)
        hit = name.startswith(k) if len(k) == 1 else k in name
        if hit:
            found.extend(a for a in als if a not in found)
    return tuple(a for a in t.allergens if a in found)


def make_label(
    t: Tables,
    message: str = "",
    product_name: str = "",
    ingredients=None,
    weight: str = "",
    storage: str = "",
    business_type: str = "",
    claims=None,
) -> str:
    ing_list = split_ingredients(_as_text(ingredients)) or _ingredients_from_message(message)
    name = (product_name or "").strip()
    if not name:
        from .parse import find_item

        it = find_item(t, message)
        name = it.name if it else ""

    if not ing_list:
        lines = [
            f"이렇게 이해했어요: {name or '(제품명 없음)'}",
            "판정: 표시사항을 만들려면 재료가 필요해요",
            '질문: 들어간 재료를 많이 넣은 순서대로 알려 주세요. 예: "멸치, 간장, 물엿, 땅콩, 깨"',
            _footer(t),
        ]
        return "\n".join(lines)

    allergens: list[str] = []
    unknown: list[str] = []
    for ing in ing_list:
        als = allergens_of(t, ing)
        allergens.extend(a for a in als if a not in allergens)
    allergens = [a for a in t.allergens if a in allergens]
    for ing in ing_list:
        if not allergens_of(t, ing):
            unknown.append(ing)

    certs = tuple(find_certs(t, message))
    hits = find_claims(t, message + "\n" + _as_text(claims), certs, "수제가공식품")

    is_jukseok = "즉석" in (business_type or "")
    rows = [
        ("제품명", name or BLANK),
        ("식품유형", f"{BLANK} (영업신고증·품목제조보고의 유형)"),
        ("영업소 명칭 및 소재지", BLANK),
        ("내용량", weight.strip() or BLANK),
        ("원재료명", f"{', '.join(ing_list)} (많이 넣은 순서)"),
        ("원산지", f"원재료마다 적어요. 예: {ing_list[0]}(국산)"),
        ("소비기한", f"{BLANK} (제조일 기준으로 직접 정해요)"),
        ("보관방법", storage.strip() or BLANK),
        ("알레르기 유발물질", ", ".join(allergens) + " 함유" if allergens else "표에 걸리는 재료 없음"),
    ]
    blocks = ["### 🏷️ 표시사항 초안", "\n".join(f"- **{k}:** {v}" for k, v in rows)]
    if unknown:
        blocks.append(
            "**🔎 확인할 재료:** " + ", ".join(unknown) + " — 가공품이면 그 포장의 알레르기 표시를 옮겨 적어요"
        )
    if hits:
        blocks.append("**🚫 쓰면 안 되는 표현**\n" + "\n".join(f'- "{w.display}" — {w.reason}' for w in hits))
    if is_jukseok:
        blocks.append("**📦 택배:** 즉석판매 식품도 택배로 보내면 제품마다 표시를 붙여야 해요")
    src = [t.sources["FOOD_AD4"], t.sources["ALLERGEN_LIST"]]
    blocks.append("**📚 근거:** " + " · ".join(_link(s) for s in src))
    blocks.append(f"{RULE}\n\n이렇게 이해했어요: {name or BLANK} · 재료 {len(ing_list)}가지 — 다르면 고쳐서 다시 물어 주세요\n\n{_footer(t)}")
    text = "\n\n".join(blocks)
    return text if len(text) <= MAX_CHARS else text[: MAX_CHARS - 1] + "…"
