"""가게 저장소: 코드 모양, 원문 미저장, 합치기, 한도, 30일 삭제, 추측 막기, 같은 날 재점검."""

import os
import sqlite3
from datetime import date

import pytest

from paradodwae import store as st
from paradodwae import storecheck as sc
from paradodwae.tables import load

D = date(2026, 12, 11)
ITEMS = "반찬 | 조리식품 | 공유주방에서 만든 반찬을 스마트스토어로 택배 판매\n고춧가루 | 농산물 | 직접 키운 고추로 만든 고춧가루 당근에서 팔래요"


def _code(out: str) -> str:
    import re

    return re.search(r"가게 코드 \*\*([A-Z2-9]{6})\*\*", out).group(1)


def _db_text() -> str:
    con = sqlite3.connect(os.environ["PARADODWAE_DB"])
    rows = con.execute("SELECT * FROM stores").fetchall() + con.execute("SELECT * FROM items").fetchall()
    con.close()
    return "\n".join(str(r) for r in rows)


def test_code_normalize_and_find():
    assert st.normalize_code("abc-234") == "ABC234"
    assert st.normalize_code("ABC23") is None
    assert st.normalize_code("ABC0I1") is None  # 헷갈리는 글자는 글자판에 없다
    assert st.find_code("내 가게 코드 k7m-2qx 점검해 줘") == "K7M2QX"
    assert st.find_code("버터 쿠키 팔래요 coffee") is None  # 소문자 영어 낱말은 코드가 아니다


def test_db_has_no_code_or_sentence():
    t = load()
    out = sc.save_store(t, "반찬 | 조리식품 | 우리 엄마 김순자가 공유주방에서 만든 반찬을 스마트스토어로 택배 판매")
    code = _code(out)
    text = _db_text()
    assert code not in text
    assert "김순자" not in text and "우리 엄마" not in text
    assert st.key_of(code) in text


def test_name_with_phone_number_is_replaced():
    t = load()
    sc.save_store(t, "010-1234-5678 반찬 | 조리식품 | 공유주방에서 만든 반찬 스마트스토어 택배")
    text = _db_text()
    assert "1234" not in text and "반찬" in text


def test_merge_adds_answer_to_saved_item():
    t = load()
    code = _code(sc.save_store(t, ITEMS))
    out = sc.save_store(t, "고춧가루 | 농산물 | 고춧가루는 공유주방에서 만들어요", code=code)
    assert "❓ 답이 더 필요 0" in out and "물건 2개" in out


def test_item_limit():
    items = [st.StoredItem(f"물건{i}", "농산물") for i in range(12)]
    merged, over = st.merge([], items)
    assert len(merged) == st.MAX_ITEMS and over == ["물건10", "물건11"]


def test_30_day_purge(monkeypatch):
    t = load()
    code = _code(sc.save_store(t, ITEMS))
    monkeypatch.setenv("PARADODWAE_TODAY", "2027-01-09")
    assert "가게 점검" in sc.check_store(t, code=code)  # 30일째: 아직 있음, 사용일 갱신
    monkeypatch.setenv("PARADODWAE_TODAY", "2027-02-09")
    assert "찾지 못했어요" in sc.check_store(t, code=code)


def test_same_day_recheck_is_identical(monkeypatch):
    t = load()
    code = _code(sc.save_store(t, ITEMS))
    monkeypatch.setenv("PARADODWAE_TODAY", "2026-12-20")
    first = sc.check_store(t, code=code)
    second = sc.check_store(t, code=code)
    assert first == second and "지난 점검(2026-12-10)" in first


def test_store_full(monkeypatch):
    monkeypatch.setattr(st, "MAX_STORES", 1)
    t = load()
    sc.save_store(t, ITEMS)
    out = sc.save_store(t, ITEMS)
    assert "새 가게를 저장할 수 없어요" in out and "가게 코드 **" not in out


def test_guess_lock(monkeypatch):
    t = load()
    for _ in range(st.MISS_LIMIT + 1):
        sc.check_store(t, code="ZZZZZZ")
    assert "잠시 뒤에" in sc.check_store(t, code="ZZZZZZ")


def test_delete_one_item():
    t = load()
    code = _code(sc.save_store(t, ITEMS))
    assert "지웠어요" in sc.delete_store(t, code=code, item="고춧가루")
    out = sc.check_store(t, code=code)
    assert "물건 1개" in out and "고춧가루" not in out.split("---")[0]
    assert "이미 없어요" in sc.delete_store(t, code=code, item="고춧가루")


def test_items_without_code_does_not_touch_db():
    t = load()
    out = sc.check_store(t, items=ITEMS)
    assert "저장하려면" in out
    assert not os.path.exists(os.environ["PARADODWAE_DB"]) or _db_text() == ""


def test_store_error_falls_back(monkeypatch):
    def boom(*a, **k):
        raise st.StoreError()

    monkeypatch.setattr(st, "create_store", boom)
    out = sc.save_store(load(), ITEMS)
    assert "저장하지 못했어요" in out and "가게 점검" in out


@pytest.mark.parametrize("bad", ["12", "ABCDEFG", "가나다라마바"])
def test_bad_code_shape(bad):
    assert "모양이 달라요" in sc.check_store(load(), code=bad)


def test_falls_back_when_db_path_not_writable(tmp_path, monkeypatch):
    """설정한 DB 경로에 쓸 수 없으면(읽기 전용 파일시스템) 다른 곳에 저장해 가게 코드가 나온다."""
    import os
    import stat

    from paradodwae import store as st

    ro = tmp_path / "ro"
    ro.mkdir()
    os.chmod(ro, stat.S_IREAD | stat.S_IEXEC)
    monkeypatch.setenv("PARADODWAE_DB", str(ro / "sub" / "store.db"))
    monkeypatch.setattr("tempfile.gettempdir", lambda: str(tmp_path / "tmp"))
    try:
        code, _ = st.create_store([st.StoredItem("반찬", "조리식품", {}, (), ())], date(2026, 12, 11))
        assert code and st.load_store(code, date(2026, 12, 11)).items[0].name == "반찬"
    finally:
        os.chmod(ro, stat.S_IRWXU)
