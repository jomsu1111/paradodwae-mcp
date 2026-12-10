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
    # QA3: 국내산≠내 산, 남의 산은 산 채취, 정품 아님·정품인지 모름, 해외직구, 짠 우유로 만든 치즈
    ("국내산 고사리 산에서 직접 캐서 말려서 팔아요", "고사리", "농산물", ["산에서 채취"], ["허락 받음"]),
    ("남의 산에서 도라지 캐서 팔아요 / 얼마나 손댔나: 그대로", "도라지", "농산물", ["허락 없음"], []),
    ("산리오 키링 도매로 사입해서 팔아요 정품 아니에요", "키링", "굿즈·디지털 창작물", ["허락 없음"], ["정품·허락"]),
    ("캐릭터 키링 도매 사이트에서 사입해서 팔아요 정품인지는 몰라요", "키링", "굿즈·디지털 창작물", [], ["정품·허락"]),
    ("해외직구 섬유유연제 되팔기 하려는데요", "섬유유연제", "생활화학제품", ["직구한 물건"], []),
    ("목장에서 짠 우유로 수제 치즈 만들어 팔아요", "치즈", "축산물", ["치즈"], ["원유"]),
    # 위탁 제조(OEM): 공장에 맡겨 내 상표로. "공장"은 영업장이 아니고 "업체에"는 납품이 아니다
    ("공장에 맡겨서 만든 쿠키를 우리 브랜드로 스마트스토어에서 팔래요", "쿠키", "수제가공식품", ["위탁 제조(OEM)"], ["영업장", "업체 납품", "직접 제조"]),
    ("업체에 맡겨서 제조한 비누를 내 브랜드로 팔래요", "비누", "화장품", ["위탁 제조(OEM)"], ["업체 납품", "직접 제조"]),
    ("OEM 공장에서 만든 쿠키 우리브랜드 쿠팡", "쿠키", "수제가공식품", ["위탁 제조(OEM)"], ["영업장", "직접 제조"]),
    ("직접 디자인해서 공장에 맡겨 만든 파우치 팔아요", "파우치", "전기·생활용품", ["위탁 제조(OEM)"], ["직접 제조"]),
    ("임가공으로 만든 고춧가루 내 상표로 팔아요", "고춧가루", "가공식품 유통", ["위탁 제조(OEM)"], ["분쇄"]),
    # 위탁 제조가 아닌 것: 상표 말만 있거나(직접 만듦·집 주방·사입), 다른 뜻의 "맡겨"·"위탁"
    ("우리 브랜드 쿠키를 집에서 구워서 스마트스토어에 팔아요", "쿠키", "수제가공식품", ["집 주방"], ["위탁 제조(OEM)"]),
    ("직접 만든 비누를 우리 브랜드로 팔아요", "비누", "화장품", ["직접 제조"], ["위탁 제조(OEM)"]),
    ("도매로 떼와서 우리 브랜드 스티커 붙여 팔아요", "과자", "가공식품 유통", ["사입"], ["위탁 제조(OEM)"]),
    ("택배업체에 맡겨서 배송해요 도매로 사입한 과자", "과자", "가공식품 유통", ["사입"], ["위탁 제조(OEM)"]),
    ("공장에서 만든 소시지를 사입해서 팔아요", "소시지", "축산물", ["사입"], ["위탁 제조(OEM)", "직접 제조"]),
    ("우리 공장에서 만든 과자 식당에 납품할래요", "과자", "수제가공식품", ["직접 제조", "영업장", "업체 납품"], ["위탁 제조(OEM)"]),
    # "도매매에서 … 위탁판매로"는 위탁판매다(위탁 제조 말의 부정 목록이 도매매를 지우지 않게)
    ("도매매에서 보조배터리 위탁판매로 스마트스토어에 올리려고요", "보조배터리", "전기·생활용품", ["위탁판매"], ["사입", "위탁 제조(OEM)"]),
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


@pytest.mark.parametrize("msg,item", [("공유주방에서 소고기 육포를 만들어 스마트스토어에서 팔아요", "육포"), ("돼지고기 소시지 직접 만들어 팔아요", "소시지")])
def test_meat_product_beats_raw_meat_word(msg, item):
    out = check_sale(msg, item=item, category="축산물")
    assert "육가공품" in understood(out), understood(out)


@pytest.mark.parametrize("msg,item,cat,want", [
    ("도매로 사입한 텀블러를 쿠팡에서 팔아요 / 식품용 표시: 없음", "텀블러", "식품용 기구·용기", "판정: 팔 수 없음"),
    ("아마존에서 직구한 이어폰 당근에 팔아요 / 직구 목적: 쓰려다 남은 것", "이어폰", "전기·생활용품", "직구한 물건"),
])
def test_labeled_answer_is_read_within_its_fact(msg, item, cat, want):
    assert want in check_sale(msg, item=item, category=cat)


def test_every_labeled_value_round_trips():
    from paradodwae.parse import parse
    from paradodwae.tables import load
    t = load()
    for f in t.facts.values():
        for v in f.values:
            assert parse(t, message=f"물건 팔래요 / {f.label}: {v}").facts.get(f.name) == v, (f.name, v)


OEM_CASES = [
    # (원문, 칸, 판정 줄, 꼭 있어야 할 말, 없어야 할 말)
    ("공장에 맡겨서 만든 수제 쿠키를 우리 브랜드로 스마트스토어에서 팔래요", {"item": "쿠키", "category": "수제가공식품"}, "판정: 조건부", "식품유통전문판매업 신고", ["건강진단", "공유주방", "표시를 생략할 수 없어요", "고시 기준에 맞춰"]),
    ("음료 공장에 OEM으로 만들게 해서 우리 브랜드 음료를 쿠팡에서 팔아요", {"item": "음료", "category": "가공식품 유통"}, "판정: 조건부", "식품유통전문판매업 신고", ["건강진단", "300㎡"]),
    ("공장에 맡겨서 우리 브랜드 크림 만들어 쿠팡에서 팔래요", {"item": "크림", "category": "화장품"}, "판정: 조건부", "화장품책임판매업 등록", ["화장품제조업 등록 — ", "맞춤형화장품"]),
    ("건강기능식품 전문 공장에 맡겨서 만든 홍삼 스틱을 우리 브랜드로 팔아요", {"item": "홍삼 스틱", "category": "건강기능식품"}, "판정: 조건부", "건강기능식품유통전문판매업 신고", ["2시간"]),
    ("소시지 공장에 위탁생산 맡겨서 우리 브랜드로 쿠팡에서 팔아요", {"item": "소시지", "category": "축산물"}, "판정: 조건부", "축산물유통전문판매업 신고", ["식육판매업 신고"]),
    ("공장에 맡겨 만든 선풍기를 우리 상표로 팔아요", {"item": "선풍기", "category": "전기·생활용품"}, "판정: 판정 불가", "내가 해야 하는지 만든 업체가 하는지", ["KC 표시 있음"]),
]


@pytest.mark.parametrize("msg,kw,head,must,must_not", OEM_CASES, ids=[c[0][:14] for c in OEM_CASES])
def test_oem_verdict(msg, kw, head, must, must_not):
    out = check_sale(msg, **kw)
    assert head in out.splitlines()[0], out[:200]
    assert must in out, out
    for w in must_not:
        assert w not in out, (w, out)
    assert len(out) <= 2500


def test_oem_not_asked_when_source_unstated():
    """말하지 않은 보통 문장은 위탁 제조를 되묻지 않는다(조리식품·수제가공식품은 출처가 판정을 가르지 않는다)."""
    out = check_sale("공유주방에서 만든 쿠키를 스마트스토어에서 팔래요", item="쿠키", category="수제가공식품")
    assert "위탁 제조" not in out and "즉석판매제조·가공업 신고" in out


def test_oem_source_question_lists_oem_case():
    out = check_sale("화장품 팔래요", item="크림", category="화장품")
    assert "위탁 제조(OEM)" in out and "화장품책임판매업 등록" in out


def test_labeled_answer_everyday_words():
    """되물음에 '있어요'·'직구'처럼 답해도 그 칸 값으로 읽는다. 겹치는 말('위탁')은 고르지 않는다."""
    from paradodwae.parse import labeled_answers
    from paradodwae.tables import load
    t = load()
    assert labeled_answers(t, "KC 표시: 있어요")[0] == {"kc": "있음"}
    assert labeled_answers(t, "KC 표시: 없어요")[0] == {"kc": "없음"}
    assert labeled_answers(t, "어디서 얻나: 직구")[0] == {"source": "직구한 물건"}
    assert labeled_answers(t, "어디서 얻나: 위탁")[0] == {}


def test_processed_farm_goods_use_processed_food_notice():
    """육포·치즈·고춧가루처럼 가공한 것은 상품정보제공고시 (21) 가공식품(QA2 #8)."""
    from paradodwae.notice import pick
    assert pick("축산물", {"meat_kind": "육가공품"}, "육포")["group"].startswith("(21)")
    assert pick("축산물", {"meat_kind": "소·돼지 등 고기"}, "한우")["group"].startswith("(20)")
    assert pick("농산물", {"processing": "분쇄"}, "고춧가루")["group"].startswith("(21)")


QA4 = [  # (문장, 물건, 분류, 판정 첫 줄에 있어야 할 것, 이해 줄에 없어야 할 것)
    ("고사리 산에서 캔 거예요 / 산 주인 허락: 못 받았어요 / 얼마나 손댔나: 그대로", "고사리", "농산물", "❌", "허락 받음"),
    ("도매업체에 위탁해서 파는 위탁판매 셀러예요 무선 이어폰", "무선 이어폰", "전기·생활용품", "", "OEM"),
    ("중국 OEM 공장 제품을 도매로 사입해서 팔아요", "수건", "전기·생활용품", "", "OEM"),
    ("Good Mood 에코백 도매로 사입", "에코백", "전기·생활용품", "", "OEM"),
    ("OEM 안 맡기고 제가 만들어요", "쿠키", "수제가공식품", "", "OEM"),
    ("우리 브랜드 쿠키 공장은 아니고 집에서 구워요 인스타", "쿠키", "수제가공식품", "❌", "OEM"),
    ("미국직구 대행 사업 하려고요 영양제", "영양제", "건강기능식품", "⚠️", "직구한 물건"),
    ("선풍기 사입해서 팔아요 / KC 표시: 예전 제품이라 모르겠어요", "선풍기", "전기·생활용품", "❓", "KC 표시 있음"),
    ("제가 써보고 너무 좋아서 도매로 사입해서 팔아요 크림", "크림", "화장품", "✅", "쓰던"),
    ("정품 아니면 안 팔아요 나이키 키링 사입", "키링", "굿즈·디지털 창작물", "", "허락 없음"),
    ("국유림이 아니라 우리 밭에서 키운 고사리", "고사리", "농산물", "", "허락 없음"),
    ("공방에서 비누 만들고 있어요 팔고 싶어요", "비누", "화장품", "⚠️", ""),
    ("샘플 사이즈로 소분해서 팔아요 향수", "향수", "화장품", "", "견본품"),
    ("국내산에서 수확한 사과 팔아요", "사과", "농산물", "", "허락 받음"),
]


@pytest.mark.parametrize("msg,item,cat,head,not_in", QA4)
def test_qa4_regressions(msg, item, cat, head, not_in):
    out = check_sale(msg, item=item, category=cat)
    understood = next(l for l in out.splitlines() if "이해했어요" in l)
    assert head in out.splitlines()[0]
    if not_in:
        assert not_in not in understood
