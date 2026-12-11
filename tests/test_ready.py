"""올리기 전 종합 점검(check_before_upload): 다섯 칸 체크리스트, 결론, 팔 수 없으면 건너뛰기와 다르게 하면,
가게 코드로 끝낸 할 일 반영, 벌칙 줄, 기존 도구와 같은 판정."""

import dataclasses
import re

from paradodwae import check_sale
from paradodwae import guide as g
from paradodwae import ready
from paradodwae import storecheck as sc
from paradodwae.tables import load

BANCHAN = "반찬 | 조리식품 | 공유주방에서 만든 반찬을 스마트스토어로 택배 판매"


def _c(**kw) -> str:
    return ready.check_before_upload(load(), **kw)


def test_full_checklist():
    out = _c(message="공유주방에서 만든 반찬을 택배로 팔래요", item="반찬", category="조리식품",
             platform="스마트스토어", copy="면역력에 좋은 반찬")
    assert out.startswith("### 🧾 올리기 전 종합 점검 — 반찬\n**⚠️ 올리기 전에 할 것 5가지**")
    for title in ("법으로 팔 수 있나", "앱 정책", "상품 페이지 문구", "상품정보제공고시", "표시(라벨)"):
        assert f"**{title}**" in out
    assert '고칠 표현 1개: "면역력"' in out
    assert "→ make_food_label" in out and "→ make_product_notice" in out
    assert "**📋 남은 할 일:** 식품위생교육 받기 →" in out


def test_same_verdict_as_check_sale():
    msg = "공유주방에서 만든 반찬을 스마트스토어로 택배 판매"
    sale = check_sale(msg, item="반찬", category="조리식품")
    reason = re.search(r"^### .+?판정: (.+)$", sale, re.M)
    out = _c(message=msg, item="반찬", category="조리식품")
    assert "조건부 — 만들어서 먹을 사람에게 직접 팔려면 즉석판매제조·가공업 신고가 필요해요" in out
    assert reason is None or "조건부" in reason.group(1)


def test_cannot_sell_skips_and_shows_alternative():
    out = _c(message="엄마가 집에서 만든 반찬", item="반찬", platform="당근")
    assert "**❌ 이대로는 올리면 안 돼요**" in out
    assert out.count("법으로 팔 수 없어 건너뛰었어요") == 2
    assert "**💡 이렇게 하면 팔 수 있어요:** 공유주방에서 만들면 ⚠️ 조건부" in out


def test_platform_ban_is_stop():
    out = _c(message="안 쓴 컬러렌즈 팔래요", item="컬러렌즈", platform="스마트스토어")
    assert "❌ **앱 정책** — 스마트스토어 금지" in out
    assert "**❌ 이대로는 올리면 안 돼요**" in out


def test_unknown_platform_and_empty():
    assert "11번가의 판매 정책은 규칙표에 없어요" in _c(message="수제 비누", item="수제 비누", platform="11번가")
    assert "무엇을 올리는지 알려 주세요" in _c()


def test_code_uses_stored_item_and_progress():
    t = load()
    code = re.search(r"가게 코드 \*\*([A-Z2-9]{6})\*\*", sc.save_store(t, BANCHAN)).group(1)
    g.guide_step(t, code, "반찬", "done", "1")
    g.guide_step(t, code, "반찬", "done", "사업자등록")
    out = ready.check_before_upload(t, code=code, platform="스마트스토어")
    assert "(할 일 12개 중 2개 끝냄)" in out
    assert "식품위생교육 받기 →" not in out
    assert f'가게 코드 {code}로 "하나씩 안내해 줘"' in out
    assert "가게에 '김치'이(가) 없어" in ready.check_before_upload(t, code=code, item="김치", message="김치")


def test_penalty_lines_for_left_steps():
    t = load()
    step = dataclasses.replace(t.steps["REPORT_JUKSEOK"], penalty="신고 없이 팔면 벌칙을 받아요(시험용)", penalty_sources=("FSA_RULE52",))
    bare = {k: dataclasses.replace(v, penalty="", penalty_sources=()) for k, v in t.steps.items()}  # 실제 벌칙이 앞 칸을 채우지 않게
    t2 = dataclasses.replace(t, steps={**bare, "REPORT_JUKSEOK": step})
    out = ready.check_before_upload(t2, message="공유주방에서 만든 반찬을 스마트스토어로 택배 판매", item="반찬", category="조리식품")
    assert "**⚖️ 안 하고 팔면**\n- 구청 위생과에 즉석판매제조·가공업 신고: 신고 없이 팔면 벌칙을 받아요(시험용)" in out


def test_platform_wording_in_listing_and_ready(monkeypatch):
    from paradodwae import market
    from paradodwae.listing import check_listing
    w = market.PlatformWording("스마트스토어", "a급", "A급", "지식재산권침해상품(시험)", "판매금지될 수 있어요(시험)", "https://example.test/p", "2026-12-10")
    monkeypatch.setattr(market, "wordings", lambda: (w,))
    out = check_listing(load(), platform="스마트스토어", copy="명품 A급 가방", item="가방", category="전기·생활용품")
    assert "### 🚫 스마트스토어 정책상 쓰면 안 되는 표현 1개" in out
    assert "**\"A급\"** — 지식재산권침해상품(시험)" in out
    assert "정책상 쓰면 안 되는 표현" not in check_listing(load(), platform="당근", copy="명품 A급 가방")
    r = _c(message="가방 팔래요", item="가방", category="전기·생활용품", platform="스마트스토어", copy="명품 A급 가방")
    assert '"A급"(스마트스토어 정책)' in r


def test_platform_wording_longest_and_category(monkeypatch):
    from paradodwae import market
    mk = lambda ph, disp, cats=(): market.PlatformWording("스마트스토어", ph, disp, "p", "w", "https://example.test/p", "2026-12-10", cats)
    monkeypatch.setattr(market, "wordings", lambda: (mk("a급", "A급", ("전기·생활용품",)), mk("특a급", "특A급", ("전기·생활용품",))))
    assert [w.display for w in market.wording_hits("스마트스토어", "특A급 가방", "전기·생활용품")] == ["특A급"]
    assert market.wording_hits("스마트스토어", "A급 감귤", "농산물") == []


def test_real_platform_wording_rows():
    from paradodwae import market
    from paradodwae.listing import check_listing
    out = check_listing(load(), platform="스마트스토어", copy="건선에도 순한 비누", item="수제 비누", category="화장품")
    assert "🚫 스마트스토어 정책상 쓰면 안 되는 표현 1개" in out and "\"건선\"" in out
    assert "정책상 쓰면 안 되는 표현" not in check_listing(load(), platform="스마트스토어", copy="건선", item="반찬", category="조리식품")


def test_platform_wording_negation_and_messenger():
    from paradodwae import market
    assert market.wording_hits("당근", "정품이에요 가품 아님") == []
    assert [w.display for w in market.wording_hits("당근", "가품이지만 상태 좋아요")] == ["가품"]
    assert [w.display for w in market.wording_hits("번개장터", "문의는 카톡으로 주세요")] == ["카톡"]


def test_real_penalties_show_before_upload():
    out = ready.check_before_upload(load(), message="공유주방에서 만든 반찬을 스마트스토어로 택배 판매", item="반찬", category="조리식품")
    block = out.split("**⚖️ 안 하고 팔면**")[1]
    assert "과태료" in block or "벌금" in block


def _platform_line(**kw) -> str:
    return next(x for x in _c(**kw).splitlines() if "**앱 정책**" in x)


def test_platform_docs_shown_in_platform_line():
    ss = _platform_line(message="건강기능식품 비타민 팔래요", item="비타민", category="건강기능식품", platform="스마트스토어")
    assert "앱에 낼 서류: 건강기능식품 판매업 신고증(" in ss and "faqId=3377" in ss
    bj = _platform_line(message="건강기능식품 비타민 팔래요", item="비타민", category="건강기능식품", platform="번개장터")
    assert "건강기능식품 영업신고증, 통신판매업신고증, 사업자등록증" in bj and "help.bunjang.co.kr" in bj
    meddev = _platform_line(message="수은체온계 팔래요", item="수은체온계", platform="스마트스토어")
    assert "의료기기 판매업 신고증(" in meddev


def test_platform_docs_without_policy_hit_is_fix_and_stop_skips_docs():
    out = _platform_line(message="화장품을 구매대행으로 팔래요", item="화장품", category="화장품", platform="스마트스토어")
    assert out.startswith("2. ⚠️ ") and "화장품 책임판매업 등록필증" in out
    banned = _platform_line(message="전통주 팔래요", item="전통주", platform="당근")  # 당근은 서류 표가 없고, 금지면 서류를 따지지 않는다
    assert banned.startswith("2. ❌ ") and "낼 서류" not in banned


def test_platform_docs_table_checked(monkeypatch):
    from paradodwae import market
    t = load()
    assert market.check_docs(t) == [] and {d.platform for d in market.docs()} == {"스마트스토어", "번개장터", "쿠팡"}
    bad = market.PlatformDoc("없는앱", {"category": ("없는분류",)}, {}, "", "http://x", "x", "t")
    monkeypatch.setattr(market, "docs", lambda: (bad,))
    errs = market.check_docs(t)
    assert any("모르는 앱" in e for e in errs) and any("없는분류" in e for e in errs) and any("주소" in e for e in errs)
