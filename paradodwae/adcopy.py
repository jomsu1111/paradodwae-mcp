"""상세페이지·광고 문구 검사. check_sale 안의 금지 표현 검사(wording.csv)를 문구만 따로 떼어 쓴다.

문구를 문장으로 나눠, 표에 있는 금지 표현이 어느 문장에 나왔는지와 근거 조문·고칠 방법을 보인다.
바꿔 쓸 말을 지어내지 않는다: 인증이 있으면 쓸 수 있는 표현은 그 인증을, 나머지는 "빼세요"만 말한다."""

from __future__ import annotations

import re

from .formatting import RULE, _contacts, _footer, josa
from .parse import _as_text, find_certs, find_claims, find_item, normalize, resolve_category
from .tables import Tables, Wording

MAX_CHARS = 1900
MAX_SHOWN = 8
_SPLIT = re.compile(r"(?<=[.!?。])\s+|\n+")


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in _SPLIT.split(text or "") if s.strip()]


def _where(sentences: list[str], w: Wording) -> str:
    for s in sentences:
        if w.phrase in normalize(s):
            return s if len(s) <= 60 else s[:59] + "…"
    return ""


def _category(t: Tables, category: str, item: str) -> tuple[str | None, str]:
    """(분류, 참고 문장). 분류 칸이 없으면 물건 이름으로 품목표를 본다."""
    if category:
        cat = resolve_category(t, category)
        if cat:
            return cat, ""
        return None, josa(f"분류 '{category}'", "은", "는") + " 없는 분류라 뺐어요"
    it = find_item(t, item) if item else None
    if it:
        return it.category, ""
    return None, "분류를 몰라 표현마다 표의 첫 근거(주로 식품)로 봤어요. 분류를 알려 주면 그 분류의 법으로 봐요"


def check_ad_copy(t: Tables, copy: str = "", category: str = "", item: str = "", certs: str = "") -> str:
    copy = _as_text(copy)
    if not copy.strip():
        return (
            "### ❓ 문구 검사: 검사할 문구가 없어요\n"
            "상품 페이지·광고에 쓰려는 문구를 그대로 붙여 보내 주세요. 예: \"면역력에 좋은 수제 청, 무농약 레몬으로 만들었어요\"\n\n"
            f"{RULE}\n\n{_footer(t)}"
        )
    cat, note = _category(t, category, item)
    cert_list = find_certs(t, _as_text(certs) + "\n" + copy)
    cert_list += [c.strip() for c in _as_text(certs).split(",") if c.strip() in t.certs and c.strip() not in cert_list]
    cert_tuple = tuple(c for c in t.certs if c in cert_list)
    hits = find_claims(t, copy, cert_tuple, cat)
    sentences = _sentences(copy)
    checked = len({w.phrase for w in t.wording if cat is None or cat in w.categories})

    blocks: list[str] = []
    if hits:
        blocks.append(f"### 🚫 문구 검사: 고칠 표현 {len(hits)}개")
    else:
        blocks.append("### ✅ 문구 검사: 규칙표의 금지 표현이 없어요")
    about = [f"분류: {cat or '모름'}", "가진 인증: " + ("·".join(cert_tuple) if cert_tuple else "없음")]
    if item:
        about.insert(0, f"물건: {item.strip()}")
    blocks.append(" · ".join(about))

    lines = []
    for i, w in enumerate(hits[:MAX_SHOWN], 1):
        s = t.sources[w.source_id]
        if w.unless_cert:
            fix = f"{josa(w.unless_cert, '이', '가')} 없으면 빼세요"
        elif "때만" in w.reason:  # 사실이면 써도 되는 표현(한정판매·타사 대비 등): 조건을 다시 짚는다
            fix = "위 조건에 맞을 때만 쓰고, 아니면 빼세요"
        else:
            fix = "이 표현을 빼세요"
        where = _where(sentences, w)
        line = f"{i}. **\"{w.display}\"** — {w.reason}"
        if where:
            line += f"\n   - 문장: \"{where}\""
        line += f"\n   - 고치기: {fix}\n   - 근거: [{s.law} {s.article}]({s.url})"
        lines.append(line)
    if lines:
        blocks.append("\n".join(lines))
    if len(hits) > MAX_SHOWN:
        rest = ", ".join(f'"{w.display}"' for w in hits[MAX_SHOWN:])
        blocks.append(f"**그 밖에:** {rest}")
    if hits:
        contacts: list[str] = []
        for w in hits:
            if w.contact_id not in contacts:
                contacts.append(w.contact_id)
        blocks.append(_contacts(t, contacts))
    if note:
        blocks.append(f"**참고:** {note}")
    blocks.append(
        f"{RULE}\n\n규칙표에 있는 금지 표현 {checked}개만 찾아봐요. 여기 없다고 꼭 써도 된다는 뜻은 아니에요.\n\n"
        + _footer(t)
    )
    text = "\n\n".join(blocks)
    return text if len(text) <= MAX_CHARS else text[: MAX_CHARS - 1] + "…"
