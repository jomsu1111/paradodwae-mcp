"""할 일 하나씩 안내(guide_step): check_sale과 같은 목록, 완료 저장·되돌리기, 사실이 바뀌어도 완료 유지,
가게 단위 할 일, 삭제·30일 정리, 옛 DB, 빈 칸 대체, 근거 있는 링크만, 막힘, 단계 찾기, 오류."""

import dataclasses
import os
import re
import sqlite3

from paradodwae import check_sale
from paradodwae import guide as g
from paradodwae import store as st
from paradodwae import storecheck as sc
from paradodwae.tables import check, load

BANCHAN = "반찬 | 조리식품 | 공유주방에서 만든 반찬을 스마트스토어로 택배 판매"
KIMCHI = "김치 | 조리식품 | 공유주방에서 만든 김치를 스마트스토어로 택배 판매"


def _code(out: str) -> str:
    return re.search(r"가게 코드 \*\*([A-Z2-9]{6})\*\*", out).group(1)


def _save(items: str = BANCHAN) -> str:
    return _code(sc.save_store(load(), items))


def _plan(code: str, item: str = "반찬") -> g.Plan:
    t = load()
    shop = st.load_store(code, st.date(2026, 12, 10))
    it = next(i for i in shop.items if i.name == item)
    return g.plan_for(t, it, shop.progress)


def _progress_rows() -> list[tuple]:
    con = sqlite3.connect(os.environ["PARADODWAE_DB"])
    rows = con.execute("SELECT item, step, done_on FROM progress ORDER BY item, step").fetchall()
    con.close()
    return rows


def test_step_ids_match_check_sale():
    t = load()
    code = _save()
    plan = _plan(code)
    out = check_sale("공유주방에서 만든 반찬을 스마트스토어로 택배 판매", item="반찬", category="조리식품")
    titles = re.findall(r"^\d+\. \*\*(.+?)\*\* — ", out.split("**📋 할 일 순서**")[1], re.M)
    assert [t.steps[s].title for s in plan.steps] == titles
    assert len(plan.steps) == 12


def test_after_sorts_but_never_blocks():
    t = load()
    code = _save()
    plan = _plan(code)
    assert "REPORT_JUKSEOK" in plan.later and "HYG_EDU" in plan.ready
    out = g.guide_step(t, code, "반찬", "done", "4")
    assert "끝냈다고 적었어요" in out
    assert ("반찬", "REPORT_JUKSEOK", "2026-12-10") in _progress_rows()


def test_after_missing_from_list_counts_as_done():
    t = load()
    steps = dict(t.steps)
    steps["HYG_EDU"] = dataclasses.replace(steps["HYG_EDU"], after=("REGISTER_MANUF",), after_sources=("FSA_ENF21",))
    t2 = dataclasses.replace(t, steps=steps)
    code = _save()
    shop = st.load_store(code, st.date(2026, 12, 10))
    plan = g.plan_for(t2, shop.items[0], shop.progress)
    assert "HYG_EDU" in plan.ready  # REGISTER_MANUF는 이 물건 목록에 없다


def test_done_keeps_first_date_and_undo(monkeypatch):
    t = load()
    code = _save()
    g.guide_step(t, code, "반찬", "done", "3")
    monkeypatch.setenv("PARADODWAE_TODAY", "2026-12-15")
    out = g.guide_step(t, code, "반찬", "done", "만들 곳 마련하기")
    assert "이미 끝낸 단계예요" in out and "2026-12-10" in out
    out = g.guide_step(t, code, "반찬", "undo", "3")
    assert "완료를 되돌렸어요" in out
    assert _progress_rows() == []
    assert "FACILITY_SHARED_OR_SHOP" in _plan(code).ready


def test_done_survives_fact_change():
    t = load()
    code = _save()
    g.guide_step(t, code, "반찬", "done", "1")
    sc.save_store(t, "반찬 | 조리식품 | 반찬은 따로 얻은 가게에서 만들어요", code=code)
    plan = _plan(code)
    assert plan.res.facts["workplace"] == "영업장"
    assert "HYG_EDU" in plan.done


def test_store_scope_shared_across_items():
    t = load()
    code = _save(BANCHAN + "\n" + KIMCHI)
    g.guide_step(t, code, "반찬", "done", "사업자등록")
    g.guide_step(t, code, "반찬", "done", "1")
    plan = _plan(code, "김치")
    assert "BIZ_REG" in plan.done  # 가게 단위
    assert "HYG_EDU" in plan.done  # 위생교육은 같은 영업(즉석판매제조·가공업)을 하는 물건끼리 함께
    assert "가게 공통" in g.guide_step(t, code, "김치", "next")


def test_seller_steps_are_store_scope():
    t = load()
    assert all(t.steps[s].scope == "가게" for s in sc.SELLER_STEPS)
    assert t.steps["HEALTH_CHECK"].scope == "가게" and t.steps["HYG_EDU"].scope == "업종"


def test_delete_item_keeps_store_scope_and_delete_store_removes_all():
    t = load()
    code = _save(BANCHAN + "\n" + KIMCHI)
    g.guide_step(t, code, "반찬", "done", "1")
    g.guide_step(t, code, "반찬", "done", "사업자등록")
    sc.delete_store(t, code, "반찬")
    assert _progress_rows() == [("", "BIZ_REG", "2026-12-10"), ("김치", "HYG_EDU", "2026-12-10")]  # 김치에 함께 적은 것은 남는다
    sc.delete_store(t, code)
    assert _progress_rows() == []


def test_purge_removes_progress(monkeypatch):
    t = load()
    code = _save()
    g.guide_step(t, code, "반찬", "done", "3")
    monkeypatch.setenv("PARADODWAE_TODAY", "2027-01-11")
    assert "찾지 못했어요" in g.guide_step(t, code, "반찬", "next")
    assert _progress_rows() == []


def test_old_db_without_progress_table():
    path = os.environ["PARADODWAE_DB"]
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE stores(key TEXT PRIMARY KEY, created TEXT, baseline TEXT, checked_on TEXT, used_on TEXT)")
    con.execute("CREATE TABLE items(key TEXT, pos INTEGER, name TEXT, category TEXT, facts TEXT, certs TEXT, claims TEXT, PRIMARY KEY(key, name))")
    key = st.key_of("K7M2QX")
    con.execute("INSERT INTO stores VALUES (?, '2026-12-10', '2026-12-10', '2026-12-10', '2026-12-10')", (key,))
    con.execute("INSERT INTO items VALUES (?, 0, '반찬', '조리식품', ?, '[]', '[]')", (key, '{"workplace": "공유주방"}'))
    con.commit()
    con.close()
    out = g.guide_step(load(), "K7M2QX", "", "done", "1")
    assert "끝냈다고 적었어요" in out and "(1/" in out


def test_empty_fields_fall_back_to_detail_and_contact():
    t = load()
    code = _save()
    step = t.steps["DELIVERY_RULE"]  # 안내 칸(how·where)이 빈 할 일
    assert not step.how and not step.where
    outs = [g.guide_step(t, code, "반찬", "done", str(n)) for n in range(1, 13)]
    out = next(o for o in outs if step.detail in o)
    assert "문의:" in out


def test_output_urls_are_sourced():
    t = load()
    allowed = {s.url for s in t.sources.values()} | {w.url for s in t.steps.values() for w in s.where}
    code = _save()
    outs = [g.guide_step(t, code, "반찬", "start")]
    for n in range(1, 13):
        outs.append(g.guide_step(t, code, "반찬", "done", str(n)))
    for out in outs:
        for url in re.findall(r"\]\((https?://[^)]+)\)", out):
            assert url in allowed


def test_all_done_message():
    t = load()
    code = _save()
    for n in range(1, 13):
        out = g.guide_step(t, code, "반찬", "done", str(n))
    assert "모두 끝냈다고 적었어요" in out and "(12/12 끝냄)" in out


def test_stuck_shows_other_way_and_hides_heavier():
    t = load()
    code = _save()
    out = g.guide_step(t, code, "반찬", "stuck", "만들 곳 마련하기")
    assert "막히면 이런 길이 있어요" in out and "따로 얻은 가게·작업장에서 만들면" in out
    assert "집 주방" not in out.split("**✅")[0].split("이런 길이 있어요")[1]  # 더 무거운 판정(팔 수 없음)은 안 보인다


def test_stuck_no_path():
    t = load()
    code = _save()
    out = g.guide_step(t, code, "반찬", "stuck", "통신판매업 신고")
    assert "건너뛸 방법이 없어요" in out


def test_not_sellable_shows_alternative():
    t = load()
    code = _save("반찬 | 조리식품 | 집에서 만든 반찬을 스마트스토어로 택배 판매")
    out = g.guide_step(t, code, "반찬", "start")
    assert "아직 안내를 시작할 수 없어요" in out and "❌ 팔 수 없음" in out
    assert "💡 이렇게 하면 팔 수 있어요:" in out and f"가게 코드 {code}, 반찬 / 어디서 만드나:" in out


def test_ask_shows_question():
    t = load()
    code = _save("고춧가루 | 농산물 | 직접 키운 고추로 만든 고춧가루 당근에서 팔래요")
    out = g.guide_step(t, code, "", "start")
    assert "아직 안내를 시작할 수 없어요" in out and "답은" in out and "답을 저장하면" in out


def test_step_matching():
    t = load()
    code = _save()
    plan = _plan(code)
    assert g.find_step(t, plan, "3") == "FACILITY_SHARED_OR_SHOP"
    assert g.find_step(t, plan, "3번") == "FACILITY_SHARED_OR_SHOP"
    assert g.find_step(t, plan, "hyg_edu") == "HYG_EDU"
    assert g.find_step(t, plan, "건강진단(보건증) 받기") == "HEALTH_CHECK"
    assert g.find_step(t, plan, "보건증") == "HEALTH_CHECK"
    assert isinstance(g.find_step(t, plan, "신고"), list)  # 영업신고·통신판매업 신고
    assert g.find_step(t, plan, "13") is None and g.find_step(t, plan, "없는 단계") is None
    assert "어느 단계인지 모르겠어요" in g.guide_step(t, code, "반찬", "done", "신고")


def test_errors():
    t = load()
    assert "가게 코드 모양이 달라요" in g.guide_step(t, "12", "반찬")
    assert "먼저 가게에 저장해 주세요" in g.guide_step(t, "", "반찬")
    assert "찾지 못했어요" in g.guide_step(t, "K7M2QX", "반찬")
    code = _save(BANCHAN + "\n" + KIMCHI)
    assert "어느 물건을 안내할까요" in g.guide_step(t, code, "")
    assert "이 가게에 없어요" in g.guide_step(t, code, "쿠키")
    assert "쓰는 법" in g.guide_step(t, code, "반찬", "jump")


def test_no_today_in_output(monkeypatch):
    t = load()
    code = _save()
    monkeypatch.setenv("PARADODWAE_TODAY", "2026-12-14")
    out = g.guide_step(t, code, "반찬", "next")
    assert "2026-12-14" not in out


def test_check_catches_bad_guide_fields():
    t = load()

    def broken(**kw):
        steps = dict(t.steps)
        steps["HYG_EDU"] = dataclasses.replace(steps["HYG_EDU"], **kw)
        return check(dataclasses.replace(t, steps=steps))

    assert any("after가 돌아요" in e for e in broken(after=("REPORT_JUKSEOK",), after_sources=("FSA_ENF21",)))
    assert any("after에 근거가 없음" in e for e in broken(after=("BIZ_REG",)))
    assert any("모르는 서류" in e for e in broken(gives=("DOC_NOPE",)))
    assert any("모르는 사실" in e for e in broken(alt_facts=("nope",)))
    assert any("근거 발췌에 없음" in e for e in broken(how="3시간 걸려요", how_sources=("FSA_RULE52",)))
    assert any("scope" in e for e in broken(scope="동네"))
    assert check(t) == []


def test_answer_example_line_is_saved_as_is():
    """안내가 보여 준 예시("반찬 / 어디서 만드나: 공유주방")를 items 줄로 그대로 보내도 그 물건에 이어 붙는다."""
    t = load()
    code = _save("반찬 | 조리식품 | 엄마가 집에서 만든 반찬")
    assert "❌" in g.guide_step(t, code, "반찬", "start")
    sc.save_store(t, "반찬 / 어디서 만드나: 공유주방", code=code)
    assert "할 일 안내" in g.guide_step(t, code, "반찬", "next")
    assert [i.name for i in st.load_store(code, st.date(2026, 12, 10)).items] == ["반찬"]


def test_penalty_and_renew_lines_show_in_step_block():
    """벌칙(penalty)·주기(renew) 칸이 있으면 '지금 할 수 있는 단계'에 한 줄씩 붙는다. 칸 검사는 숫자가 발췌에 있어야 통과."""
    t = load()
    code = _save()
    shop = st.load_store(code, st.date(2026, 12, 10))
    plan = g.plan_for(t, shop.items[0], shop.progress)
    hyg = dataclasses.replace(t.steps["HYG_EDU"], penalty="교육을 안 받으면 과태료를 내요(시험용 문장)", penalty_sources=("FSA_RULE52",))
    t2 = dataclasses.replace(t, steps={**t.steps, "HYG_EDU": hyg})
    out = g._step_block(t2, plan, "HYG_EDU", short=False)
    assert "   - 안 하면: 교육을 안 받으면 과태료를 내요(시험용 문장)" in out
    assert "   - 다시: 보건증(건강진단)은 유효기간이 1년이라 1년마다 다시 받아요" in g._step_block(t, plan, "HEALTH_CHECK", short=False)
    bad = dataclasses.replace(hyg, penalty="300만원 이하 과태료")  # 발췌에 없는 숫자
    errs = check(dataclasses.replace(t, steps={**t.steps, "HYG_EDU": bad}))
    assert any("penalty의 '300만원'" in e for e in errs)


def test_renew_line_hidden_when_item_is_not_subject():
    """김치는 즉석판매 자가품질검사 대상이 아니라 '9개월마다 다시' 안내를 붙이지 않는다. 도시락은 붙인다."""
    from types import SimpleNamespace as NS
    from paradodwae.tables import load
    step = load().steps["SELF_QUALITY_JUKSEOK"]
    assert step.renew
    assert g._not_for_item(step, NS(item=NS(item_id="KIMCHI")))
    assert not g._not_for_item(step, NS(item=NS(item_id="LUNCHBOX")))
    assert not g._not_for_item(step, NS(item=None))


def test_check_store_shows_progress_from_guide():
    """하나씩 안내에서 끝낸 할 일은 가게 점검에서 다시 할 일로 나오지 않는다(QA2 #4)."""
    t = load()
    code = _save()
    n = len(_plan(code).steps)
    for i in range(1, n + 1):
        g.guide_step(t, code, "반찬", "done", str(i))
    out = sc.check_store(t, code)
    assert "모두 끝냈다고 적었어요" in out or "개 끝냄" in out
    assert "1. ✅ **" in out  # 사업자등록(가게 공통)도 끝냄 표시


def test_item_found_by_part_of_name():
    t = load()
    code = _code(sc.save_store(t, "수제 비누 | 화장품 | 집에서 만든 수제 비누를 스마트스토어에서 팔아요"))
    assert "이 가게에 없어요" not in g.guide_step(t, code, "비누", "next")


def test_done_several_steps_at_once():
    """'1~3번 끝났어요'는 세 단계를 한꺼번에 적는다(QA2 #6)."""
    t = load()
    code = _save()
    out = g.guide_step(t, code, "반찬", "done", "1~3")
    assert out.count("끝냈다고 적었어요") == 3
    out = g.guide_step(t, code, "반찬", "done", "1~3")
    assert "끝냈다고 적었어요" not in out or out.count("끝냈다고 적었어요") < 3


def test_save_store_shows_progress_too():
    """가게에 더 저장하거나 거래 횟수를 적을 때 나오는 점검에도 끝낸 일이 보인다."""
    t = load()
    code = _save()
    g.guide_step(t, code, "반찬", "done", "사업자등록")
    out = sc.save_store(t, "", code=code, orders="올해 10번")
    assert "1. ✅ **사업자등록**" in out


def test_same_business_steps_shared_between_items():
    """반찬·김치를 같은 즉석판매제조·가공업으로 팔면 신고·위생교육은 한 번 끝내면 둘 다 끝난다. 표시사항 같은 물건별 일은 따로."""
    t = load()
    code = _save(BANCHAN + "\n" + KIMCHI)
    out = g.guide_step(t, code, "반찬", "done", "식품위생교육 받기")
    assert "김치에도 적었어요" in out
    kimchi = _plan(code, "김치")
    assert "HYG_EDU" in kimchi.done
    g.guide_step(t, code, "반찬", "done", "제품마다 표시사항 붙이기")
    assert "LABEL_FOOD" not in _plan(code, "김치").done or "LABEL_FOOD" not in _plan(code, "김치").steps
    g.guide_step(t, code, "반찬", "undo", "식품위생교육 받기")
    assert "HYG_EDU" not in _plan(code, "김치").done


def test_different_business_not_shared():
    """다른 영업(반찬=즉석판매, 수입 과자 소분=소분업 등)이면 위생교육을 함께 적지 않는다."""
    t = load()
    code = _save(BANCHAN + "\n" + "수제 비누 | 화장품 | 집에서 만든 비누를 스마트스토어에서")
    out = g.guide_step(t, code, "반찬", "done", "식품위생교육 받기")
    assert "에도 적었어요" not in out


def test_done_asks_to_keep_document():
    """끝냈다고 하면 그 단계에서 받는 서류를 갖고 있는지 확인하게 한다(서버는 서류를 확인하지 못한다)."""
    t = load()
    code = _save()
    out = g.guide_step(t, code, "반찬", "done", "식품위생교육 받기")
    assert "받은 서류(위생교육 수료증)를 갖고 있는지" in out and '"1번 취소"' in out


def test_new_item_inherits_same_business_progress():
    """반찬에서 신고·위생교육을 끝낸 뒤 김치를 새로 저장하면, 김치도 그 일을 끝낸 것으로 이어받는다(끝낸 날 그대로)."""
    t = load()
    code = _save()
    g.guide_step(t, code, "반찬", "done", "식품위생교육 받기")
    g.guide_step(t, code, "반찬", "done", "제품마다 표시사항 붙이기")
    out = sc.save_store(t, KIMCHI, code=code)
    assert "이어받았어요: 김치: 식품위생교육 받기" in out
    plan = _plan(code, "김치")
    assert plan.done.get("HYG_EDU") == "2026-12-10"
    assert "LABEL_FOOD" not in plan.done  # 물건별 일은 이어받지 않는다


def test_after_deleting_last_item():
    """마지막 물건을 지우면 남은 물건이 없다고 알리고, 점검·안내도 빈 가게라고 답한다."""
    t = load()
    code = _save()
    out = sc.delete_store(t, code, "반찬")
    assert "반찬을 지웠어요" in out and "남은 물건이 없어요" in out
    assert "저장된 물건이 없어요" in sc.check_store(t, code)
    assert "저장된 물건이 없어요" in g.guide_step(t, code)
