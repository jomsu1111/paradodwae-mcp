"""12/11 실사용 문장 점검(QA1)에서 잘못 읽던 말. '이렇게 이해했어요' 줄로 지킨다."""

import pytest

from paradodwae import check_sale


def understood(out: str) -> str:
    return next(l for l in out.splitlines() if l.startswith("이렇게 이해했어요"))


CASES = [
    # 부정: "~거 아니고", "~게 아니라"
    ("집에서 만든거 아니고 업체에 맡겨서 만든 쿠키 팔아요 스마트스토어", "쿠키", "수제가공식품", [], ["집 주방", "직접 제조"]),
    ("직접 만든건 아니고 도매로 떼와서 쿠키 팔아요 스마트스토어", "쿠키", "가공식품 유통", ["사입"], ["직접 제조"]),
    # 별칭 글자를 품은 다른 말
    ("당근에서 직접 만나서 거래하려는데 안 쓰는 선풍기 팔아도 되나요", "선풍기", "전기·생활용품", ["내가 쓰던 물건"], ["직접 제조"]),
    ("아이 키운 집이라 장난감 많아요 당근에 팔래요", "장난감", "어린이제품", [], ["직접 생산"]),
    ("나이키 운동화 새거 도매로 떼와서 당근에서 팔아도 되나요", "운동화", "전기·생활용품", ["사입"], ["직접 생산"]),
    # 약·술 이름
    ("피임약 남은거 당근에서 팔아도 돼요", "피임약", "판매 제한 품목", ["의약품"], []),
    ("매실주 담근거 팔래요", "매실주", "판매 제한 품목", ["술"], []),
    ("팬아트 엽서 만들어서 인스타에서 팔고싶어요", "엽서", "굿즈·디지털 창작물", ["허락 없음"], []),
    # 사서 파는 고춧가루의 "빻기"는 남이 한 일: 어디서 만드는지 묻지 않는다
    ("중국산 고춧가루 싸게 사입해서 쿠팡에 팔래요", "고춧가루", "가공식품 유통", ["사입", "그대로"], ["분쇄"]),
    # 품목: 캔들워머는 향초가 아니다
    ("수제 캔들 워머 전기 제품 직접 만들어서", "캔들워머", "전기·생활용품", ["전기·생활용품"], ["생활화학제품"]),
]


@pytest.mark.parametrize("msg,item,cat,has,hasnt", CASES, ids=[c[0][:14] for c in CASES])
def test_understood_line(msg, item, cat, has, hasnt):
    line = understood(check_sale(msg, item=item, category=cat))
    for w in has:
        assert w in line, line
    for w in hasnt:
        assert w not in line, line


def test_drug_names_are_refused_without_questions():
    out = check_sale("비아그라 직구해서 번개장터에서 팔래요", item="비아그라", category="판매 제한 품목")
    assert "판정: 팔 수 없음" in out.splitlines()[0]


def test_denied_phrase_in_message_is_not_flagged():
    out = check_sale("가습기 살균제 아니고 일반 가습기 도매 사입 쿠팡", item="가습기", category="전기·생활용품")
    assert "\"살균\"" not in out
