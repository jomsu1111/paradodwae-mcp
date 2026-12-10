"""기한·알림: 다시 해야 하는 할 일의 기한(완료일 + 근거 있는 주기), 기한 있는 가게의 보관 연장,
통신판매 거래 횟수 저장과 면제(직전 해 50회 미만) 알림."""

import re
import sqlite3
from datetime import date

import pytest

from paradodwae import guide as g
from paradodwae import reminders as rm
from paradodwae import store as st
from paradodwae import storecheck as sc
from paradodwae.tables import load

BANCHAN = "반찬 | 조리식품 | 공유주방에서 만든 반찬을 스마트스토어로 택배 판매"


def _code(out: str) -> str:
    return re.search(r"가게 코드 \*\*([A-Z2-9]{6})\*\*", out).group(1)


def _save(items: str = BANCHAN) -> str:
    return _code(sc.save_store(load(), items))


def _at(monkeypatch, day: str) -> None:
    monkeypatch.setenv("PARADODWAE_TODAY", day)


def test_add_months_clamps_day():
    assert rm.add_months(date(2026, 12, 10), 12) == date(2027, 12, 10)
    assert rm.add_months(date(2026, 5, 31), 9) == date(2027, 2, 28)


def test_renew_steps_have_sourced_period():
    t = load()
    renew = {k: s for k, s in t.steps.items() if s.renew_months}
    assert {"HEALTH_CHECK", "SELF_QUALITY_JUKSEOK", "FOOD_IMPORT_EDU"} <= set(renew)
    for s in renew.values():
        assert s.renew_sources and s.renew


def test_due_shown_and_marked_soon(monkeypatch):
    t = load()
    code = _save()
    g.guide_step(t, code, "반찬", "done", "건강진단(보건증) 받기")
    out = g.guide_step(t, code, "반찬", "next")
    assert "📅 건강진단(보건증) 받기(가게 공통) — 2027-12-10까지 다시 해요" in out
    _at(monkeypatch, "2027-11-20")
    g.guide_step(t, code, "반찬", "next")  # 30일 안에 들르지 않아도 기한 있는 가게는 남는다
    out = g.guide_step(t, code, "반찬", "next")
    assert "⚠️ 곧 건강진단(보건증) 받기" in out
    _at(monkeypatch, "2027-12-15")
    assert "⏰ 지났어요 건강진단(보건증) 받기" in sc.check_store(t, code)


def test_redo_renewable_step_moves_due(monkeypatch):
    t = load()
    code = _save()
    g.guide_step(t, code, "반찬", "done", "2")
    assert "이미 끝낸 단계예요" in g.guide_step(t, code, "반찬", "done", "2")  # 같은 날 두 번은 그대로
    _at(monkeypatch, "2027-12-01")
    out = g.guide_step(t, code, "반찬", "done", "2")
    assert "🔁 2. 건강진단(보건증) 받기 — 다시 했다고 적었어요(2027-12-01) (가게 공통) · 다음 기한 2028-12-01" in out
    # 한 번으로 끝나는 할 일은 다시 적지 않는다
    g.guide_step(t, code, "반찬", "done", "3")
    _at(monkeypatch, "2027-12-02")
    assert "이미 끝낸 단계예요: 3. 만들 곳 마련하기(2027-12-01)" in g.guide_step(t, code, "반찬", "done", "3")


def test_store_without_due_is_purged_after_30_days(monkeypatch):
    t = load()
    kept, gone = _save(), _save("김치 | 조리식품 | 공유주방에서 만든 김치")
    g.guide_step(t, kept, "반찬", "done", "2")
    _at(monkeypatch, "2027-03-01")
    assert st.load_store(gone, date(2027, 3, 1)) is None
    assert st.load_store(kept, date(2027, 3, 1)) is not None
    _at(monkeypatch, "2028-01-10")  # 기한(2027-12-10) + 30일이 지나고 30일 넘게 안 씀
    assert st.load_store(kept, date(2028, 1, 10)) is None


def test_undo_releases_keep(monkeypatch):
    t = load()
    code = _save()
    g.guide_step(t, code, "반찬", "done", "2")
    g.guide_step(t, code, "반찬", "undo", "2")
    assert st.load_store(code, date(2027, 3, 1)) is None


def test_old_db_gets_keep_column(tmp_path, monkeypatch):
    db = tmp_path / "old.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE stores(key TEXT PRIMARY KEY, created TEXT, baseline TEXT, checked_on TEXT, used_on TEXT)")
    con.commit()
    con.close()
    monkeypatch.setenv("PARADODWAE_DB", str(db))
    assert "가게 코드 **" in sc.save_store(load(), BANCHAN)


@pytest.mark.parametrize("text,want", [
    ("작년 거래 30번", (2025, 30)), ("올해 45건", (2026, 45)), ("2024년 1,200회", (2024, 1200)),
    ("12", (2026, 12)), ("지난해 60번 팔았어요", (2025, 60)), ("많이 팔았어요", None), ("", None),
])
def test_parse_orders(text, want):
    assert rm.parse_orders(text, date(2026, 12, 10)) == want


def test_orders_only_save_and_alerts():
    t = load()
    code = _save()
    out = sc.save_store(t, code=code, orders="작년 거래 60번")
    assert out.startswith(f"### 🏪 가게 {code}에 2025년 거래 횟수 60회를 적었어요")
    assert "작년(2025년) 거래가 60회라 '직전 해 거래 50회 미만' 면제에 들지 않아요" in out
    out = sc.save_store(t, code=code, orders="올해 42번")
    assert "📈 올해(2026년) 거래가 42회예요" in out
    assert "통신판매업 신고 면제 기준에 대한 고시(공정거래위원회) 제2조" in out
    assert st.load_store(code, date(2026, 12, 10)).orders == {2025: 60, 2026: 42}
    # 안내에서도 통신판매업 신고가 있는 물건이면 보인다
    assert "📈 올해(2026년) 거래가 42회예요" in g.guide_step(t, code, "반찬", "next")
    # 신고를 끝냈다고 적으면 알리지 않는다
    g.guide_step(t, code, "반찬", "done", "통신판매업 신고")
    assert "거래가 42회" not in sc.check_store(t, code)


def test_orders_bad_text_is_noted():
    t = load()
    code = _save()
    out = sc.save_store(t, BANCHAN, code=code, orders="많이요")
    assert "거래 횟수를 알아듣지 못했어요" in out


def test_orders_deleted_with_store():
    t = load()
    code = _save()
    sc.save_store(t, code=code, orders="올해 10번")
    sc.delete_store(t, code)
    con = sqlite3.connect(st._db_path())
    assert con.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0


# ---- 매년 돌아오는 신고 기한(calendar.yaml) ----

def _fake_yearly(monkeypatch):
    ys = (rm.Yearly("T1", "BIZ_REG", 1, 25, "시험 1월 기한", "시험 문장", ("ECOM_EXEMPT",)),
          rm.Yearly("T2", "BIZ_REG", 7, 25, "시험 7월 기한", "시험 문장", ("ECOM_EXEMPT",)))
    monkeypatch.setattr(rm, "yearly", lambda: ys)
    monkeypatch.setattr(rm, "calendar_note", lambda: ("시험 공통 안내", ("ECOM_EXEMPT",)))


def test_yearly_only_after_step_done(monkeypatch):
    _fake_yearly(monkeypatch)
    t = load()
    code = _save()
    assert "시험 1월 기한" not in sc.check_store(t, code)  # 사업자등록 전
    g.guide_step(t, code, "반찬", "done", "사업자등록")
    out = sc.check_store(t, code)
    assert "⚠️ 곧 시험 1월 기한 — 2027-01-25까지" not in out  # 46일 뒤라 '곧'이 아니다
    assert "📅 시험 1월 기한 — 2027-01-25까지. 시험 문장" in out
    assert "시험 7월 기한" not in out  # 30일 밖은 가장 가까운 하나만
    assert "- 시험 공통 안내" in out


def test_yearly_soon_and_rollover(monkeypatch):
    _fake_yearly(monkeypatch)
    t = load()
    code = _save()
    g.guide_step(t, code, "반찬", "done", "사업자등록")
    _at(monkeypatch, "2027-02-01")  # 매년 기한이 있는 가게는 다음 기한 + 30일까지 남는다(들를 때마다 다시 잡음)
    sc.check_store(t, code)
    _at(monkeypatch, "2027-07-01")
    assert "⚠️ 곧 시험 7월 기한 — 2027-07-26까지(7월 25일이 주말이라 미뤄짐)" in sc.check_store(t, code)  # 2027-07-25는 일요일
    _at(monkeypatch, "2027-07-26")
    assert "📅 시험 1월 기한 — 2028-01-25까지" in sc.check_store(t, code)


def test_calendar_check_catches_unsourced_day(monkeypatch):
    t = load()
    monkeypatch.setattr(rm, "yearly", lambda: (rm.Yearly("T", "BIZ_REG", 5, 31, "5월 31일 기한", "", ("ECOM_EXEMPT",)),))
    monkeypatch.setattr(rm, "calendar_note", lambda: ("", ()))
    errs = rm.check(t)
    assert any("31일" in e for e in errs)


def test_real_calendar_has_site_report_and_confirmed_income_deadlines(monkeypatch):
    """매년 기한: 면제사업자 사업장 현황신고(2월 10일, 소득세법 제78조), 성실신고확인대상자 종합소득세(6월 30일, 제70조의2)."""
    t = load()
    ys = {y.did: y for y in rm.yearly()}
    assert (ys["BIZ_SITE_REPORT"].month, ys["BIZ_SITE_REPORT"].day) == (2, 10)
    assert (ys["INCOME_TAX_FINAL_CONFIRMED"].month, ys["INCOME_TAX_FINAL_CONFIRMED"].day) == (6, 30)
    assert rm.check(t) == []
    code = _save()
    g.guide_step(t, code, "반찬", "done", "사업자등록")
    _at(monkeypatch, "2027-01-26")  # 1월 25일(부가가치세) 지난 뒤, 2월 10일이 15일 남음
    assert "⚠️ 곧 사업장 현황신고(면세사업자) — 2027-02-10까지" in sc.check_store(t, code)
    _at(monkeypatch, "2027-06-10")  # 5월 31일 지난 뒤, 6월 30일이 20일 남음
    assert "⚠️ 곧 종합소득세 확정신고·납부(성실신고확인대상사업자) — 2027-06-30까지" in sc.check_store(t, code)
