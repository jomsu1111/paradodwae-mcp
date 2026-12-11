"""식품 표시사항 초안. 재료에서 알레르기 유발물질을 표로 찾고, 모르는 칸은 비워 둔 채 알려 준다."""

from __future__ import annotations

import re

from .formatting import MAX_CHARS, RULE, _footer, _link, sources_block, understood_block
from .parse import _as_text, find_certs, find_claims, normalize
from .tables import Tables

BLANK = "[직접 적어 주세요]"



# 원산지 순위에서 빼는 원료(원산지법 시행령 제3조제2항 단서: 물·식품첨가물·주정·당류). 이름으로 알 수 있는 것만 뺀다
_ORIGIN_SKIP = ("물", "정제수", "주정", "설탕", "물엿", "올리고당", "포도당", "과당", "백설탕", "흑설탕", "황설탕", "조청")


def _origin(ing_list: list[str], name: str) -> str:
    """원산지 표시 대상: 많이 넣은 순서 3순위까지(물·당류 빼고), 제품명에 쓴 원료는 순위 밖이어도."""
    ranked = [i for i in ing_list if i not in _ORIGIN_SKIP]
    top = ranked[:3]
    named = [i for i in ranked[3:] if name and i in name]
    shown = ", ".join(f"{i}(＿＿)" for i in top + named)
    return (
        f"많이 넣은 순서로 3가지까지 적어요(물·당류·식품첨가물은 순위에서 빼요): {shown}. "
        "한 가지가 98% 이상이면 그 원료만, 두 가지 합이 98% 이상이면 2가지만. "
        "제품명에 쓴 원료도 적고, 김치·절임류는 고춧가루·소금을 따로 적어요"
    )

_SEP = re.compile(r"[,，、·/;|\n]+|\s+(?:와|과|랑|하고|및|그리고)\s+")
_QTY = re.compile(
    r"\d+(?:[./~-]\d+)?\s*(?:kg|g|mg|ml|l|리터|그램|개|알|마리|장|쪽|줌|봉|팩|큰술|작은술|스푼|컵|T|t)?(?![가-힣a-z%.\d])"
    r"|(?:약간|조금|적당량|소량|한줌)$",
    re.I,
)


def _top_level(text: str) -> list[str]:
    """괄호 밖의 구분자로만 나눈다: "카레분말(밀, 우유 함유)"는 재료 하나."""
    parts, buf, depth = [], "", 0
    i = 0
    while i < len(text):
        ch = text[i]
        if ch in "([{（［":
            depth += 1
        elif ch in ")]}）］":
            depth = max(0, depth - 1)
        if depth == 0:
            m = _SEP.match(text, i)
            if m:
                parts.append(buf)
                buf = ""
                i = m.end()
                continue
        buf += ch
        i += 1
    parts.append(buf)
    return parts


def split_ingredients(text: str) -> list[str]:
    out: list[str] = []
    for p in _top_level(text or ""):
        p = re.sub(r"(?:큰술|작은술|스푼|컵|티스푼)\s*\d+(?:\.\d+)?\s*$", "", p.strip())  # "레몬즙 큰술 2"
        p = _QTY.sub("", p)
        p = re.sub(r"^(?:[-•*]|\d{1,2}[.)])\s*", "", p.strip())
        p = re.sub(r"(?<=[^a-zA-Z])\s+|\s+(?=[^a-zA-Z])", "", p.strip())  # 한글 사이 띄어쓰기는 지우고 영어 낱말 사이는 둔다
        p = re.sub(r"\s+", " ", p).strip(".:[]\"' ")
        if p and p not in out:
            out.append(p)
    return out


def _ingredients_from_message(message: str) -> list[str]:
    m = re.search(r"(?:재료|원재료|원료)\s*(?:는|은|:)?\s*(.+)", message or "")
    if not m:
        return []
    tail = re.split(r"(?:이에요|예요|입니다|들어가|넣었|넣어|이고|[.?!])", m.group(1))[0]
    if not re.search(r"[,，、·/;|]", tail):
        tail = ",".join(tail.split())
    return split_ingredients(tail)


def allergens_of(t: Tables, ingredient: str) -> tuple[str, ...]:
    """재료 하나의 알레르기 유발물질. 표의 재료명이 들어 있으면(한 글자 재료는 앞부분 일치) 해당."""
    name = normalize(ingredient)
    low = " " + " ".join((ingredient or "").lower().split()) + " "
    found: list[str] = []
    # "카레분말(밀, 우유 함유)": 괄호 안에 적힌 알레르기 이름은 그대로 표시 대상이다
    for inner in re.findall(r"[(\[（［]([^)\]）］]*)", name):
        for tok in re.split(r"[,，、·/;|]", inner):
            tok = re.sub(r"(함유|포함|들어있음|사용)$", "", tok.strip())
            for a in t.allergens:
                if tok and (tok == a or tok == re.sub(r"\(.*\)", "", a)):
                    found.append(a)
    # 긴 재료명부터 보고, 찾은 자리는 지워 짧은 이름이 다시 걸리지 않게 한다("땅콩가루"는 땅콩이지 콩가루가 아니다)
    for key in sorted(t.ingredient_allergens, key=lambda k: -len(normalize(k))):
        k = normalize(key)
        if k.isascii():  # 영어 재료는 낱말 단위로("eggplant"는 egg가 아니다, "eggs"는 egg다)
            pat = re.compile(rf"(?<![a-z]){re.escape(key.lower())}(?:s|es)?(?![a-z])")
            hit = bool(pat.search(low))
            if hit:
                found.extend(a for a in t.ingredient_allergens[key] if a not in found)
                low = pat.sub("·", low)
            continue
        hit = name.startswith(k) if len(k) == 1 else k in name
        if hit:
            found.extend(a for a in t.ingredient_allergens[key] if a not in found)
            name = name.replace(k, "·") if len(k) > 1 else "·" + name[1:]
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
    raw_ing = _as_text(ingredients).strip().strip("[]")
    toks = raw_ing.split()
    if raw_ing and not re.search(r"[,，、·;|\n]|\s(?:와|과|랑|하고|및|그리고)\s", raw_ing) and (
        len(toks) >= 3 and not re.search(r"[a-zA-Z]{3,}", raw_ing) or re.search(r"\d", raw_ing)
    ):
        if re.search(r"\d", raw_ing):  # "밀가루 1kg 설탕 500g": 수량 뒤에서 끊는다
            raw_ing = re.sub(r"(\d+(?:[./~-]\d+)?\s*[a-zA-Z가-힣]{0,2})\s+(?=[^\d\s])", r"\1,", raw_ing)
        else:  # "밀가루 설탕 계란 버터"처럼 띄어 쓰기로만 나열한 것
            raw_ing = ",".join(raw_ing.split())
    ing_list = split_ingredients(raw_ing) or _ingredients_from_message(message)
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
        ("원산지", _origin(ing_list, name)),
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
    src = [t.sources["FOOD_AD4"], t.sources["ALLERGEN_LIST"], t.sources["ORIGIN_ENF3"]]
    blocks.append(sources_block([_link(s) for s in src]))
    blocks.append(f"{RULE}\n\n{understood_block([f'제품: {name or BLANK}', f'재료: {len(ing_list)}가지'])}\n\n{_footer(t)}")
    text = "\n\n".join(blocks)
    return text if len(text) <= MAX_CHARS else text[: MAX_CHARS - 1] + "…"
