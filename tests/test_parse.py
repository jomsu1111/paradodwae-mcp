import pytest

from paradodwae.parse import find_item, parse
from paradodwae.tables import load

T = load()


@pytest.mark.parametrize(
    "text,item",
    [
        ("고춧가루 팔래요", "고춧가루"),
        ("직접 키운 고추로 고춧가루 만들어서", "고춧가루"),
        ("고춧가루 말고 건고추 팔래요", "건고추"),
        ("고추장 담가서 팔래요", "장류"),
        ("고추장아찌 팔래요", "장아찌"),
        ("매실청이에요", "매실청"),
        ("반찬을 팔아요", "반찬"),
        ("수제 잼이랑 쿠키", "잼"),
    ],
)
def test_find_item(text, item):
    it = find_item(T, text)
    assert it is not None and it.name == item


@pytest.mark.parametrize(
    "text",
    ["오이소박이 팔래요", "반찬가게 하려고요", "김치찌개 팔래요", "꿀사과 팔아요", "비누받침 팔아요", "택배로 보낼게요"],
)
def test_alias_inside_another_word_is_not_that_item(text):
    """한국어 합성어는 뒤가 머리라서, 별칭 뒤에 다른 글자가 붙으면 다른 물건이다."""
    assert find_item(T, text) is None


def test_negated_processing_is_ignored():
    p = parse(T, "고추를 안 빻고 말려서 팔아요", category="농산물")
    assert p.facts["processing"] == "건조"
    p = parse(T, "고추 빻지 않고 그대로 팔아요", category="농산물")
    assert p.facts["processing"] == "그대로"


def test_item_implies_processing_and_max_wins():
    assert parse(T, "고춧가루 팔래요").facts["processing"] == "분쇄"
    assert parse(T, "건고추 그대로 팔래요").facts["processing"] == "건조"


def test_message_wins_over_fields():
    p = parse(T, "공유주방에서 만든 반찬", workplace="집 주방")
    assert p.facts["workplace"] == "공유주방"
    p = parse(T, "반찬 팔래요", workplace="공유주방", channel="스마트스토어")
    assert p.facts["workplace"] == "공유주방" and p.facts["channel"] == "온라인몰"


def test_unknown_field_value_is_reported():
    p = parse(T, "반찬 팔래요", workplace="우주정거장")
    assert "workplace" not in p.facts and p.notes


def test_cert_suppresses_eco_wording():
    assert [w.display for w in parse(T, "무농약 고추 팔아요").claims] == ["무농약"]
    assert parse(T, "무농약 인증 받은 고추 팔아요").claims == ()
    assert parse(T, "고추 팔아요", certs="친환경 인증", claims="무농약").claims == ()


class TestCategory:
    def test_agent_category_used_when_no_item(self):
        p = parse(T, "오이소박이 팔래요", item="오이소박이", category="수제가공식품")
        assert p.category == "수제가공식품" and p.name == "오이소박이"

    def test_agent_wins_over_plain_hint(self):
        assert parse(T, "반찬 팔래요", category="수제가공식품").category == "수제가공식품"

    def test_fixed_trap_wins_with_note(self):
        p = parse(T, "수제 비누 팔래요", category="전기·생활용품")
        assert p.category == "화장품" and any("화장품법" in n for n in p.notes)

    def test_confirm_trap_asks_on_conflict(self):
        p = parse(T, "홍삼청 만들어 팔래요", category="수제가공식품")
        assert p.category is None and p.confirm == ("건강기능식품", "수제가공식품")

    def test_category_spelling_is_lenient(self):
        assert parse(T, "x", category="전기 생활용품").category == "전기·생활용품"

    def test_bad_category_is_reported(self):
        p = parse(T, "뭔가 팔래요", category="우주식품")
        assert p.category is None and p.notes


@pytest.mark.parametrize(
    "text,source",
    [
        # 남이 만든 것을 꾸미는 '만든'은 직접 제조가 아니다
        ("공장에서 만든 소시지를 사입해서 팔래요", "사입"),
        ("업체가 만든 김치를 떼와서 팔아요", "사입"),
        ("다른 사람이 만든 잼을 위탁판매로 올려요", "위탁판매"),
        # 자기 쪽 말이 앞에 오면 그대로 직접 제조
        ("우리 공장에서 만든 소시지 팔래요", "직접 제조"),
        ("목장에서 직접 만든 치즈 팔래요", "직접 제조"),
        # 재료를 사 와서 만들면 산 것은 재료다
        ("시장에서 재료 사서 반찬 만들어 팔래요", "직접 제조"),
        ("마트에서 딸기 사다가 잼 만들어서 팔아요", "직접 제조"),
        # 사 온 그대로 파는 것은 사입
        ("향수 대용량 사서 소분해 팔래요", "사입"),
    ],
)
def test_source_reads_who_made_it(text, source):
    assert parse(T, text).facts.get("source") == source


def test_made_by_others_without_trade_word_is_asked():
    """'공장에서 만든 소시지'만으로는 어디서 얻는지 모른다 → 되묻는다."""
    assert "source" not in parse(T, "공장에서 만든 소시지 팔래요").facts
