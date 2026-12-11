"""포장 표시(화장품·KC 대상 공산품·안전기준준수 생활용품·어린이제품). data/product_labels.yaml.

받는 경로(직접 만듦·직접 수입·받아 팜)에 따라 누가 표시하는지와, 포장에 있어야 할 항목을 법령 문구로 보여 준다.
품목마다 다른 KC 세부 표시사항은 지어내지 않고 국가기술표준원 문의로 보낸다. 식품은 make_food_label이 맡는다."""

from __future__ import annotations

from functools import lru_cache

import yaml

from .formatting import MAX_CHARS, RULE, _contacts, _footer, _link, josa, sources_block
from .parse import parse
from .tables import DATA_DIR, Tables

BLANK = "＿＿"
CHECK = "☐ 포장에 있는지 확인"
FOOD = ("조리식품", "수제가공식품", "농산물", "수산물", "축산물", "가공식품 유통")  # 건강기능식품은 표시 항목이 달라 이 도구가 맡는다


@lru_cache(maxsize=1)
def table() -> dict:
    with open(DATA_DIR / "product_labels.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)["kinds"]


def check(t: Tables) -> list[str]:
    errors: list[str] = []
    src = t.facts["source"]
    keys = set(src.values) | set(src.groups)
    for name, k in table().items():
        for c in k["categories"]:
            if c not in t.categories:
                errors.append(f"label {name}: 분류 {c}")
        for f, vs in (k.get("when") or {}).items():
            if f not in t.facts or any(v not in t.facts[f].values for v in vs):
                errors.append(f"label {name}: 조건 {f}")
        for r in k["who"]:
            if r not in keys:
                errors.append(f"label {name}: 경로 {r}")
        for s in k["sources"]:
            if s not in t.sources:
                errors.append(f"label {name}: 근거 {s}")
            elif t.sources[s].grade not in ("A", "B"):
                errors.append(f"label {name}: 근거 {s} 확신도")
        for c in k["contacts"]:
            if c not in t.contacts:
                errors.append(f"label {name}: 문의처 {c}")
        for fd in k["fields"]:
            if set(fd) - {"text", "fill", "cert", "ask"}:
                errors.append(f"label {name}: 항목 칸 {sorted(set(fd))} (쉼표가 든 문구는 따옴표로)")
            if fd.get("cert") and fd["cert"] not in t.certs:
                errors.append(f"label {name}: 인증 {fd['cert']}")
    return errors


def _kind(category: str, facts: dict[str, str]) -> dict | None:
    for k in table().values():
        if category in k["categories"] and all(facts.get(f) in vs for f, vs in (k.get("when") or {}).items()):
            return k
    return None


def _who(t: Tables, k: dict, source: str | None) -> str:
    if source:
        if source in k["who"]:
            return k["who"][source]
        for g, members in t.facts["source"].groups.items():
            if source in members and g in k["who"]:
                return k["who"][g]
    return "직접 만드는지, 수입하는지, 받아서 파는지에 따라 표시할 사람이 달라요. 알려 주면 누가 표시하는지도 알려 드려요."


def _field(i: int, fd: dict, name: str, certs: tuple[str, ...], ask_line: str, resale: bool) -> str:
    if resale and not fd.get("ask"):
        value = CHECK  # 받아 파는 사람은 표시를 만들지 않고 붙어 있는지 확인한다
    elif fd.get("fill") == "name" and name:
        value = name
    elif fd.get("ask"):
        value = ask_line
    else:
        value = BLANK
    line = f"{i}. **{fd['text']}:** {value}"
    if fd.get("cert") and fd["cert"] in certs:
        line += f" ← {fd['cert']}이라고 하셨어요. 꼭 적어요"
    return line


def _tail(t: Tables) -> str:
    return f"{RULE}\n\n항목은 법령 문구에서 옮겼어요. {BLANK} 칸은 직접 적고, ☐ 칸은 받은 제품의 포장에서 확인해요.\n\n{_footer(t)}"


def make_product_label(
    t: Tables, message: str = "", item: str = "", category: str = "", certs: str = "", **fields: str
) -> str:
    p = parse(t, message=message or item, item=item, category=category, certs=certs, **fields)
    name = p.name or item
    if not p.category:
        return (
            "### ❓ 포장 표시: 무엇을 파는지 알려 주세요\n"
            "화장품, 전기·생활용품, 어린이제품의 포장에 적을 것을 알려 드려요. 물건 이름과 분류를 보내 주세요.\n\n" + _tail(t)
        )
    if p.category in FOOD:
        return (
            f"### 🏷️ 포장 표시: {josa(p.category, '은', '는')} 식품 라벨 도구로 만들어요\n"
            "직접 만든 식품의 표시사항은 make_food_label로 재료를 넣어 초안을 만들어요. "
            f'예: "{name or "반찬"} 라벨 만들어 줘. 재료는 ..."\n\n' + _tail(t)
        )
    facts = {**p.assumed, **p.facts}
    k = _kind(p.category, facts)
    if k is None:
        if p.category == "전기·생활용품":
            if facts.get("kc_target") == "대상 아님" and facts.get("std_item") == "해당 없음":
                return (
                    f"### 🏷️ 포장 표시: {name or '이 제품'} — 법으로 정한 KC 표시는 없어요\n"
                    "KC 대상도 안전기준준수 품목도 아니면 KC 도안이나 안전기준 표시를 하지 않아도 돼요. "
                    "다른 법(전파법·원산지 등)에 걸리는지는 판정에서 확인하세요.\n\n"
                    + _contacts(t, ["KATS"]) + "\n\n" + _tail(t)
                )
            qs = [t.facts[f].question for f in ("kc_target", "std_item") if f not in facts]
            return (
                "### ❓ 포장 표시: KC 대상인지에 따라 달라요\n**질문**\n"
                + "\n".join(f"{i}. {q}" for i, q in enumerate(qs, 1))
                + f'\n\n**다시 물을 때:** 원래 문장에 답을 붙여 주세요. 예: "{(message or name).strip()} / '
                + " / ".join(f"{t.facts[f].label}: {t.facts[f].example_value}" for f in ("kc_target", "std_item") if f not in facts)
                + '"\n\n'
                + _contacts(t, ["KATS"]) + "\n\n" + _tail(t)
            )
        return (
            f"### ❔ 포장 표시: {josa(p.category, '은', '는')} 표시 항목을 규칙표에 넣지 않았어요\n"
            "포장 표시는 화장품, 전기·생활용품, 어린이제품, 식품(make_food_label)만 다뤄요.\n\n" + f"{RULE}\n\n{_footer(t)}"
        )

    contacts = _contacts(t, k["contacts"])
    src = facts.get("source")
    resale = bool(src) and src in t.facts["source"].groups.get("국내 유통", ())
    ask_line = f"{contacts.replace('**📞 문의:** ', '')}에 품목 기준을 물어 확인"
    blocks = [
        f"### 🏷️ {k['title']}: {name or p.category}",
        f"**누가 표시하나:** {_who(t, k, src)}",
        ("**받은 제품의 포장에 있어야 할 것**\n" if resale else "**포장에 있어야 할 것**\n")
        + "\n".join(_field(i, fd, name, p.certs, ask_line, resale) for i, fd in enumerate(k["fields"], 1)),
    ]
    if k.get("extra"):
        blocks.append(f"**{k['extra_title']}**\n" + "\n".join(f"- {e}" for e in k["extra"]))
    for key, label in (("small", "작은 포장"), ("inner", "안쪽 용기")):
        if k.get(key):
            blocks.append(f"**{label}:** {k[key]}")
    blocks.append(f"**쓰는 법:** {k['how']}")
    blocks.append(sources_block([_link(t.sources[s]) for s in k["sources"][:3]]))
    blocks.append(contacts)
    blocks.append(_tail(t))
    text = "\n\n".join(blocks)
    for drop in ("**안쪽 용기", "**작은 포장"):  # 길면 덜 중요한 것부터 뺀다
        if len(text) <= MAX_CHARS:
            break
        blocks = [b for b in blocks if not b.startswith(drop)]
        text = "\n\n".join(blocks)
    if len(text) > MAX_CHARS:
        text = text[: MAX_CHARS - 1] + "…"
    return text
