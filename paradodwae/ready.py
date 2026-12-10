"""올리기 전 종합 점검(check_before_upload): 물건 하나를 올리기 전에 볼 것을 한 번에 체크리스트로 묶는다.

새 판정은 없다. check_sale(법 판정), check_listing(앱 정책·문구), make_product_notice(상품정보제공고시),
make_food_label·make_product_label(표시)이 쓰는 함수를 그대로 불러 결과만 요약하고, 자세한 것은 그 도구로 보낸다.
가게 코드를 주면 저장된 물건과 할 일 안내(guide_step)에서 끝냈다고 적은 단계를 쓴다.
"""

from __future__ import annotations

from . import market, notice, pkglabel
from . import store as st
from .adcopy import _category
from .clock import today as _today
from .engine import Result, decide
from .formatting import ICON, RULE, _footer, _steps
from .parse import Parsed, _as_text, find_certs, find_claims, parse
from .storecheck import analyze_stored
from .tables import Tables

MAX_CHARS = 3000
SHOW_PENALTIES = 3
FOOD_LABEL_STEPS = ("LABEL_FOOD", "LABEL_SOBUN", "HFOOD_CUSTOM_LABEL")

OK, FIX, STOP, SKIP = "✅", "⚠️", "❌", "➖"


def _stored(code: str, item: str) -> tuple[st.Store | None, st.StoredItem | None, str]:
    """(가게, 물건, 문제 문장). 코드가 없으면 (None, None, "")."""
    if not code.strip():
        return None, None, ""
    norm = st.normalize_code(code)
    if not norm:
        return None, None, f"가게 코드 '{code.strip()}'는 코드 모양이 아니라 쓰지 않았어요"
    try:
        shop = st.load_store(norm, _today())
    except (st.Locked, st.StoreError):
        return None, None, "가게를 읽지 못해 말씀하신 내용으로만 봤어요"
    if shop is None:
        return None, None, f"가게 코드 {norm}를 찾지 못해 말씀하신 내용으로만 봤어요"
    if not item.strip() and len(shop.items) == 1:
        return shop, shop.items[0], ""
    it = next((i for i in shop.items if st._same(i.name, item)), None) if item.strip() else None
    if it is None:
        return shop, None, f"가게에 '{item.strip() or '?'}'이(가) 없어 말씀하신 내용으로만 봤어요"
    return shop, it, ""


def _law(t: Tables, res: Result, done: set[str]) -> tuple[str, str, list[str]]:
    """(표시, 한 줄, 남은 할 일 id)."""
    o = res.outcome
    if res.kind == "ask":
        qs = " / ".join(t.facts[f].question for f in res.asks)
        return FIX, f"답이 더 필요해요: {qs}", []
    if res.kind != "decided" or o is None:
        return FIX, "무슨 물건인지 알아야 판정해요. 물건 이름과 분류를 알려 주세요", []
    head = f"{o.verdict} — {o.deciding.reason}"
    if o.verdict == "팔 수 없음":
        return STOP, head, []
    if o.verdict == "판정 불가":
        return FIX, head + " (기관에 확인해야 해요)", []
    ids = _steps(t, o.fired)
    left = [s for s in ids if s not in done]
    if not ids:
        return OK, head, []
    tail = f"할 일 {len(ids)}개 중 {len(ids) - len(left)}개 끝냄" if done else f"할 일 {len(ids)}개"
    return (OK if not left else FIX), f"{head} ({tail})", left


def _platform(p: Parsed, platform: str) -> tuple[str, str]:
    if not platform.strip():
        return SKIP, "올릴 앱을 알려 주면 그 앱의 판매 금지·제한 품목을 봐요"
    name, said = market.find_platform(platform)
    if name is None:
        return SKIP, f"{said}의 판매 정책은 규칙표에 없어요. 그 앱 고객센터에서 확인해 주세요"
    hits = market.matches(p, name)
    worst = "금지" if any(r.verdict == "금지" for r in hits) else "제한"
    needed = [] if worst == "금지" and hits else market.doc_matches(p, name)  # 못 파는 물건이면 서류는 따지지 않는다
    paper = " · 앱에 낼 서류: " + " / ".join(f"{d.docs} ([안내]({d.url}), 확인 {d.checked})" for d in needed) if needed else ""
    if not hits:
        return (FIX if needed else OK), f"{name} 판매 금지·제한 품목에 걸리지 않아요" + paper
    return (STOP if worst == "금지" else FIX), f"{name} {worst}: " + " / ".join(r.policy for r in hits) + paper


def _copy(t: Tables, copy: str, category: str, item: str, certs: str, platform: str = "") -> tuple[str, str]:
    copy = _as_text(copy)
    if not copy.strip():
        return SKIP, "상품 페이지 문구를 보내 주면 법으로 못 쓰는 표현을 찾아요"
    cat, _ = _category(t, category, item)
    found = find_certs(t, _as_text(certs) + "\n" + copy)
    cert_tuple = tuple(c for c in t.certs if c in found)
    words = [f'"{w.display}"' for w in find_claims(t, copy, cert_tuple, cat)]
    name, _ = market.find_platform(platform) if platform.strip() else (None, "")
    app = [f'"{w.display}"({name} 정책)' for w in market.wording_hits(name, copy, cat)] if name else []
    if not words and not app:
        return OK, "규칙표의 금지 표현이 없어요"
    return FIX, f"고칠 표현 {len(words) + len(app)}개: " + ", ".join((words + app)[:6])


def _notice(p: Parsed, name: str) -> tuple[str, str]:
    if not p.category:
        return SKIP, "분류를 알면 상품 페이지에 꼭 적을 품목별 정보 칸을 알려 드려요"
    m = notice.pick(p.category, p.facts, name)
    if m is None:
        return SKIP, "이 물건은 고시 품목군을 정해 두지 않았어요"
    n = len(notice.table()["groups"][m["group"]])
    return FIX, f"품목군 {m['group']} — 칸 {n}개와 거래조건을 상품 페이지에 적어요 → make_product_notice"


def _label(t: Tables, p: Parsed, res: Result) -> tuple[str, str]:
    o = res.outcome
    ids = _steps(t, o.fired) if (res.kind == "decided" and o) else []
    if any(s in ids for s in FOOD_LABEL_STEPS):
        return FIX, "제품마다 식품 표시사항(라벨)을 붙여요 → make_food_label"
    if p.category and pkglabel._kind(p.category, p.facts):
        return FIX, "포장·제품에 있어야 할 표시를 확인해요 → make_product_label"
    return SKIP, "따로 만들 표시가 규칙표에 없어요"


def check_before_upload(t: Tables, message: str = "", item: str = "", category: str = "", platform: str = "",
                        copy: str = "", certs: str = "", code: str = "") -> str:
    message, item = _as_text(message), _as_text(item)
    shop, stored, note = _stored(code, item)
    if stored is not None:
        p, res = analyze_stored(t, stored)
        done = {s for (owner, s) in shop.progress if owner in ("", stored.name)}
    else:
        if not (message.strip() or item.strip()):
            return (f"### ❓ 올리기 전 종합 점검: 무엇을 올리는지 알려 주세요\n"
                    '물건 설명과 올릴 앱, 상품 페이지 문구를 함께 보내 주세요. 예: "공유주방에서 만든 반찬, 스마트스토어, 문구: 면역력에 좋은 반찬"'
                    f"\n\n{RULE}\n\n{_footer(t)}")
        # 올릴 앱 이름도 판매 방식 단서다("스마트스토어" → 온라인 판매)
        said = " ".join(x for x in (message or item, platform.strip()) if x)
        p = parse(t, message=said, item=item, category=category, certs=certs)
        res = decide(t, p)
        done = set()
    name = (stored.name if stored else "") or p.name or item.strip() or "이 물건"

    law_mark, law_line, left = _law(t, res, done)
    blocked = (SKIP, "법으로 팔 수 없어 건너뛰었어요")
    rows = [
        ("법으로 팔 수 있나", law_mark, law_line),
        ("앱 정책", *_platform(p, platform)),
        ("상품 페이지 문구", *_copy(t, copy, p.category or category, item or name, certs, platform)),
        ("상품정보제공고시", *(blocked if law_mark == STOP else _notice(p, name))),
        ("표시(라벨)", *(blocked if law_mark == STOP else _label(t, p, res))),
    ]
    marks = [m for _, m, _ in rows]
    if STOP in marks:
        verdict = "❌ 이대로는 올리면 안 돼요"
    elif FIX in marks:
        verdict = f"⚠️ 올리기 전에 할 것 {marks.count(FIX)}가지"
    else:
        verdict = "✅ 표에서 걸리는 것이 없어요"

    def build(level: int) -> str:
        blocks = [f"### 🧾 올리기 전 종합 점검 — {name}\n**{verdict}**"]
        blocks.append("\n".join(f"{i}. {m} **{title}** — {line}" for i, (title, m, line) in enumerate(rows, 1)))
        if law_mark == STOP and res.alt:
            phrase, alt = res.alt
            blocks.append(f"**💡 다르게 하면:** {phrase} → {ICON[alt.verdict]} {alt.verdict} — {alt.deciding.reason}")
        if left:
            names = " → ".join(t.steps[s].title for s in left) if level < 1 else f"{len(left)}개"
            blocks.append(f"**📋 남은 할 일:** {names}")
            # 무거운 벌칙(징역)부터: 과태료만 셋 보이고 무신고 영업이 가려지지 않게. 같은 무게면 할 일 순서
            pens = sorted((t.steps[s] for s in left if t.steps[s].penalty), key=lambda x: "징역" not in x.penalty)[:SHOW_PENALTIES]
            if pens and level < 2:
                blocks.append("**⚖️ 안 하고 팔면**\n" + "\n".join(f"- {s.title}: {s.penalty}" for s in pens))
            hint = f'가게 코드 {stored and st.normalize_code(code)}로 "하나씩 안내해 줘"' if stored else '"가게에 저장해 줘" 다음 "하나씩 안내해 줘"'
            blocks.append(f"할 일은 {hint}라고 하면 하나씩 안내해요.")
        if note:
            blocks.append("**참고:** " + note)
        blocks.append(f"{RULE}\n\n자세한 근거는 줄 끝의 도구로 하나씩 물어 보세요. 앱 정책은 바뀔 수 있어요.\n\n{_footer(t)}")
        return "\n\n".join(blocks)

    text = build(0)
    for level in (1, 2):
        if len(text) <= MAX_CHARS:
            break
        text = build(level)
    return text if len(text) <= MAX_CHARS else text[: MAX_CHARS - 1] + "…"
