"""12/11 밤 엣지 케이스 점검(qa-1211/REPORT.md)에서 틀리던 입력. 판정 줄과 이해한 칸으로 지킨다."""

import pytest

from paradodwae import check_sale

GO = "직접 키운 고추로 고춧가루 만들어서 당근에서 팔래요"

CASES = [
    # C1 소비기한·유통기한 지난 식품은 ✅가 아니다
    ("유통기한 지난 과자 싸게 팔래요 도매로 떼온 거", "과자", "가공식품 유통", "판정: 판정 불가", ["팔지 마세요", "기한: 지남"], ["✅ 팔 수 있음"]),
    ("소비기한 지난 라면 남은 거 당근에 팔아도 돼요? 가게에서 떼온 거예요", "라면", "가공식품 유통", "판정: 판정 불가", ["팔지 마세요"], ["✅ 팔 수 있음"]),
    ("유통기한 남은 과자 도매로 떼서 팔래요", "과자", "가공식품 유통", "판정: 팔 수 있음", [], ["팔지 마세요"]),
    # M1 맘카페·네이버 카페·식당에서 일하는 사람은 업체 납품이 아니다
    ("지역 맘카페에서 공유주방에서 만든 반찬 팔래요", "반찬", "조리식품", "판정: 조건부", ["즉석판매제조·가공업"], ["업체 납품", "식품제조·가공업 등록"]),
    ("네이버 카페에 올려서 수제 쿠키 팔래요 공유주방에서 만들어요", "수제 쿠키", "수제가공식품", "판정: 조건부", ["즉석판매제조·가공업"], ["업체 납품"]),
    ("식당에서 일하는데 공유주방에서 만든 쿠키 인스타로 팔래요", "쿠키", "수제가공식품", "판정: 조건부", ["어디서 파나: SNS"], ["업체 납품"]),
    ("직접 키운 감자 쪄서 팔래요 마트에 납품 말고 소비자한테", "찐 감자", "조리식품", "판정:", [], ["업체 납품"]),
    # M2 "지역에서"·"친구들이"가 판매처를 덮지 않는다
    ("우리 지역에서 공유주방에서 만든 반찬 스마트스토어에서 팔래요", "반찬", "조리식품", "판정: 조건부", ["어디서 파나: 온라인몰", "통신판매업"], ["공연장·역 현장"]),
    ("친구들이 맛있다고 해서 공유주방에서 만든 반찬 스마트스토어에서 팔래요", "반찬", "조리식품", "판정: 조건부", ["어디서 파나: 온라인몰", "통신판매업"], ["어디서 파나: 지인"]),
    ("집에서 만든 반찬 지인한테 한두 번 팔래요", "반찬", "조리식품", "판정: 판정 불가", ["어디서 파나: 지인"], []),
    # M3 부정·번복
    ("집에서 안 만들고 공유주방에서 만든 반찬 팔래요", "반찬", "조리식품", "판정: 조건부", ["어디서 만드나: 공유주방"], ["집 주방"]),
    ("집 주방은 안 쓰고 공유주방에서 만든 반찬 스마트스토어에서 팔래요", "반찬", "조리식품", "판정: 조건부", ["어디서 만드나: 공유주방"], []),
    ("예전엔 집에서 만들었는데 이제 공유주방에서 만들어 팔아요 반찬이요", "반찬", "조리식품", "판정: 조건부", ["어디서 만드나: 공유주방"], []),
    (GO + " / 집 주방이요 / 아 아니다 공유주방이요", "고춧가루", "농산물", "판정: 조건부", ["어디서 만드나: 공유주방"], []),
    # M5 짧은 답
    (GO + " / 집이요", "고춧가루", "농산물", "판정: 팔 수 없음", ["어디서 만드나: 집 주방"], []),
    (GO + " / 집", "고춧가루", "농산물", "판정: 팔 수 없음", ["어디서 만드나: 집 주방"], []),
    (GO + " / 공유키친에서요", "고춧가루", "농산물", "판정: 조건부", ["어디서 만드나: 공유주방"], []),
    (GO + " / 어디서 만드나: 가게", "고춧가루", "농산물", "판정:", ["어디서 만드나: 영업장"], []),
    # M4 함정 품목이 꾸미는 말이면 에이전트 분류를 따른다
    ("콘택트렌즈 케이스 도매로 떼서 스마트스토어에서 팔래요", "콘택트렌즈 케이스", "전기·생활용품", "판정:", ["꾸미는 말"], ["의료기사", "❌"]),
    ("담배 케이스 도매로 떼서 스마트스토어에서 팔래요", "담배 케이스", "전기·생활용품", "판정:", ["꾸미는 말"], ["담배사업법"]),
    ("일회용 콘택트렌즈 도매로 떼서 스마트스토어에서 팔래요", "일회용 콘택트렌즈", "전기·생활용품", "판정: 팔 수 없음", ["의료기사"], []),
]


@pytest.mark.parametrize("message,item,category,head,must,must_not", CASES)
def test_qa1212(message, item, category, head, must, must_not):
    out = check_sale(message=message, item=item, category=category)
    first = next(l for l in out.splitlines() if "판정:" in l)
    assert head in first, first
    for m in must:
        assert m in out, (m, out[:600])
    for m in must_not:
        assert m not in out, (m, out[:600])


def test_short_value_in_param():
    out = check_sale(message=GO, item="고춧가루", category="농산물", workplace="집")
    assert "판정: 팔 수 없음" in out and "알아듣지 못해" not in out


# 라운드 1(qa-1211/round1_sale.md·round1_tools.md): 부정·모름을 있다고 읽지 않고, 수입·가공·나눔을 ✅로 두지 않는다
ROUND1 = [
    ("아기가 쓰던 카시트 중고로 팔래요 KC마크는 모르겠어요", "카시트", "어린이제품", "판정: 아직", [], ["- KC 표시: 있음"]),
    ("헤어드라이어 사입했는데 KC 마크가 안 붙어있어요", "헤어드라이어", "전기·생활용품", "판정:", [], ["- KC 표시: 있음", "✅ 판정"]),
    ("새 어린이 장난감 사입. KC 인증 받았는지는 모르겠어요", "장난감", "어린이제품", "판정: 아직", [], ["- KC 표시: 있음"]),
    ("방향제 사입했어요 안전확인 신고번호는 안 받았어요", "방향제", "생활화학제품", "판정:", [], ["- 생활화학제품 신고번호: 있음", "✅ 판정"]),
    ("밀폐용기 사입 식품용 표시는 모르겠어요", "밀폐용기", "식품용 기구·용기", "판정: 아직", [], ["- 식품용 표시: 있음"]),
    ("키링 사입했는데 허락받았는지는 모르겠어요", "키링", "굿즈", "판정: 아직", [], ["- 브랜드·캐릭터: 정품·허락"]),
    ("KC 마크 있어요 새 장난감 사입했어요", "장난감", "어린이제품", "판정:", ["- KC 표시: 있음"], []),
    ("사입한 소비기한 하루 지난 요거트 팔아요", "요거트", "축산물", "판정: 판정 불가", ["기한: 지남"], []),
    ("유통기한 3개월 지난 과자 사입한거 팔아요", "과자", "가공식품 유통", "판정: 판정 불가", ["기한: 지남"], ["1년 안 됨"]),
    ("직접 키운 양파 가루 내서 팔래요", "양파", "농산물", "판정:", ["얼마나 손댔나: 분쇄"], ["✅ 판정"]),
    ("농사지은 배로 배즙 만들어 팔아요", "배", "농산물", "판정:", ["얼마나 손댔나: 착즙"], ["✅ 판정"]),
    ("중국에서 수입한 마늘 팔고싶어요 스마트스토어", "마늘", "농산물", "판정: 조건부", ["수입신고"], []),
    ("베트남에서 들여온 건망고 소분해서 팔게요", "건망고", "농산물", "판정: 조건부", ["어디서 얻나: 해외 직접 수입"], []),
    ("중국에서 과자 대량으로 사와서 쿠팡에 팔려구요", "과자", "가공식품 유통", "판정: 조건부", ["어디서 얻나: 해외 직접 수입"], []),
    ("돈 안 받고 나눔하는 건데 집에서 만든 반찬 나눔해도 되나요", "반찬", "조리식품", "판정: 판정 불가", ["판매가 아니라서"], []),
    ("마트에서 장봐온 재료로 집에서 만든 반찬 팔아요", "반찬", "조리식품", "판정: 팔 수 없음", [], ["업체 납품"]),
    ("쿠팡에서 산 아기 장난감 안 써서 새거로 당근에 팔게요 KC 있어요", "장난감", "어린이제품", "판정:", ["어디서 파나: 중고거래 앱"], ["온라인몰"]),
    ("무알콜 맥주 사입해서 쿠팡에 팔래요", "무알콜 맥주", "가공식품 유통", "판정: 팔 수 있음", [], ["제한 품목 종류: 술"]),
    ("샘플 아닌 정품 화장품 사입해서 팔아요", "화장품", "화장품", "판정: 팔 수 있음", [], ["견본품: 견본품"]),
]


@pytest.mark.parametrize("message,item,category,head,must,must_not", ROUND1)
def test_round1_sale(message, item, category, head, must, must_not):
    test_qa1212(message, item, category, head, must, must_not)


@pytest.mark.parametrize(
    "ingredients,want,not_want",
    [
        ("카레분말(밀, 우유 함유), 감자", ["밀", "우유"], ["밀함유)"]),
        ("국산콩, 서리태, 소금", ["대두"], []),
        ("땅콩가루, 쌀국수", ["땅콩"], ["대두", "밀"]),
        ("flour, butter, egg", ["밀", "우유", "알류"], []),
    ],
)
def test_round1_allergens(ingredients, want, not_want):
    from paradodwae.label import allergens_of, split_ingredients
    from paradodwae.tables import load

    t = load()
    parts = split_ingredients(ingredients)
    found = {a for p in parts for a in allergens_of(t, p)}
    for w in want:
        assert any(w in a for a in found), (w, found, parts)
    for n in not_want:
        assert all(n != a for a in found) and n not in parts, (n, found, parts)


@pytest.mark.parametrize(
    "text,want",
    [("직전 해 49번", (2025, 49)), ("작년 50회 미만", None), ("작년 49번, 올해 12번", None), ("작년 거래 30번", (2025, 30))],
)
def test_round1_orders(text, want):
    from datetime import date

    from paradodwae import reminders as rm

    assert rm.parse_orders(text, date(2026, 12, 11)) == want


# 라운드 2(qa-1211/round2_sale.md)
ROUND2 = [
    ("유통기한 지났어요 사입한 과자 팔래요", "과자", "가공식품 유통", "판정: 판정 불가", ["기한: 지남"], []),
    ("어제가 유통기한이었어요 사입 과자", "과자", "가공식품 유통", "판정: 판정 불가", ["기한: 지남"], []),
    ("유통기한 지나기 전에 싸게 팔래요 도매로 떼온 과자", "과자", "가공식품 유통", "판정: 팔 수 있음", ["기한: 안 지남"], []),
    ("새 장난감 사입했는데 KC 마크 미부착이에요", "장난감", "어린이제품", "판정: 아직", [], ["- KC 표시: 있음"]),
    ("KC 인증서 분실했어요 헤어드라이어 사입", "헤어드라이어", "전기·생활용품", "판정:", [], ["- KC 표시: 있음"]),
    ("정품 맞나 모르겠어요 운동화 사입", "운동화", "패션", "판정:", [], ["- 브랜드·캐릭터: 정품·허락"]),
    ("원룸에서 살아서 공유주방에서 만든 반찬 팔아요", "반찬", "조리식품", "판정: 조건부", ["어디서 만드나: 공유주방"], []),
    ("배송비 공짜로 해드려요 집에서 만든 쿠키 5천원에 팔아요", "쿠키", "수제가공식품", "판정: 팔 수 없음", [], ["무료 나눔"]),
    ("노르웨이에서 연어 들여와서 팔래요", "연어", "수산물", "판정: 조건부", ["해외 직접 수입"], []),
    ("중국산 마늘 도매시장에서 떼와서 팔게요", "마늘", "농산물", "판정: 팔 수 있음", [], ["해외 직접 수입"]),
    ("의류 건조기 사입했는데 KC 없어요", "의류 건조기", "", "판정: 팔 수 없음", [], []),
    ("KC 인증 신청해서 받았어요 장난감 사입", "장난감", "어린이제품", "판정: 팔 수 있음", ["- KC 표시: 있음"], []),
    ("소비기한 한 달 넘게 남았어요 사입 과자 팔아요", "과자", "가공식품 유통", "판정: 팔 수 있음", [], []),
    ("사은품 무상으로 드려요 공유주방 쿠키 팔아요", "쿠키", "수제가공식품", "판정: 조건부", [], ["무료 나눔"]),
    ("미국산 소고기 정육점에서 사서 장조림 만들어 공유주방에서 팔아요", "장조림", "조리식품", "판정: 조건부", [], ["해외 직접 수입"]),
]


@pytest.mark.parametrize("message,item,category,head,must,must_not", ROUND2)
def test_round2_sale(message, item, category, head, must, must_not):
    test_qa1212(message, item, category, head, must, must_not)


# 빠진 품목 영역(qa-1211/law_missing_areas.md, A 근거만): 호신용품·옷·이불·유아동
LAW_AREAS = [
    ("가스분사기 당근에 팔래요", "가스분사기", "", "판정: 팔 수 없음", ["총포·도검류"], []),
    ("쓰던 전자충격기 지인한테 팔래요", "전자충격기", "", "판정: 팔 수 없음", [], []),
    ("티셔츠 중국에서 직수입해서 팔래요", "티셔츠", "", "판정: 조건부", ["안전기준"], []),
    ("유모차 쓰던 거 당근에 팔래요", "유모차", "", "판정:", ["물건: 유모차 · 어린이제품"], []),
    ("젖병 사입해서 팔아요", "젖병", "", "판정:", ["물건: 젖병 · 식품용 기구·용기"], ["물건: 젖병 · 어린이제품"]),
]


@pytest.mark.parametrize("message,item,category,head,must,must_not", LAW_AREAS)
def test_law_areas(message, item, category, head, must, must_not):
    test_qa1212(message, item, category, head, must, must_not)


def test_round1_tools_inputs():
    from paradodwae.storecheck import split_items

    assert split_items("1. 반찬 | 조리식품 | 공유주방\n2) 고춧가루 | 농산물 |")[0][0][0] == "반찬"
    assert [n for n, _, _ in split_items('["반찬", "고춧가루"]')[0]] == ["반찬", "고춧가루"]
    from paradodwae.label import split_ingredients

    assert split_ingredients("박력분 200g, 레몬즙 큰술 2") == ["박력분", "레몬즙"]
    out = check_sale(message="친환경 인증 신청 중인 무농약 사과 팔아요", item="사과", category="농산물")
    assert "이미 받은 것: 친환경" not in out


# 라운드 3(qa-1211/round3.md): 부정·모름 어미가 광고 문구를 지우던 회귀, 긍정 문장, 웃돈·나눔, 국산 산지
ROUND3 = [
    ("항암 확실한 도라지청 공유주방에서 만들어요", "도라지청", "수제가공식품", "판정:", ["항암"], []),
    ("KC 마크 있는지 확인했어요 있어요 장난감 사입", "장난감", "어린이제품", "판정: 팔 수 있음", ["- KC 표시: 있음"], []),
    ("KC 인증 진행 중이에요 장난감 사입", "장난감", "어린이제품", "판정: 아직", [], ["- KC 표시: 있음"]),
    ("유통기한 지난 건지 확실하지 않아요 사입 과자", "과자", "가공식품 유통", "판정: 판정 불가", [], []),
    ("정가에 샀는데 웃돈 5만원 붙여서 팔게요 콘서트 티켓", "콘서트 티켓", "입장권·승차권", "판정:", ["파는 값: 웃돈"], ["✅ 판정"]),
    ("배송비 무료로 드릴게요 집에서 만든 쿠키 팔아요", "쿠키", "수제가공식품", "판정: 팔 수 없음", [], ["무료 나눔"]),
    ("제주산 귤 떼와서 팔아요", "귤", "농산물", "판정:", [], ["해외 직접 수입"]),
    ("전기 이불 사입했는데 KC 없어요", "전기 이불", "", "판정: 팔 수 없음", [], []),
]


@pytest.mark.parametrize("message,item,category,head,must,must_not", ROUND3)
def test_round3_sale(message, item, category, head, must, must_not):
    test_qa1212(message, item, category, head, must, must_not)


@pytest.mark.parametrize("copy", ["면역력 확실히 높아져요", "혈당 떨어뜨려요", "무농약 확실해요"])
def test_round3_claims_not_erased(copy):
    from paradodwae.listing import check_listing
    from paradodwae.tables import load

    out = check_listing(load(), platform="스마트스토어", copy=copy, item="도라지청", category="수제가공식품")
    assert "🚫 문구 검사" in out


# 라운드 5(qa-1211/round5.md): 4차 수정이 되돌린 것들. 맨 앞 글자로 판정만 본다
ROUND5 = [
    ("유통기한 한 달 넘게 지났어요 사입 과자", "과자", "가공식품 유통", "❔"),
    ("기한 지난 건 안 팔려서 싸게 팔아요 사입 과자", "과자", "가공식품 유통", "❔"),
    ("유통기한 지난 지 한 달 넘게 남아 있던 과자 사입", "과자", "가공식품 유통", "❔"),
    ("유통기한 지난 건 안 팔아요 사입 과자", "과자", "가공식품 유통", "✅"),
    ("KC 마크 가짜일 수 있어요 장난감 사입", "장난감", "어린이제품", "❓"),
    ("KC 마크 떨어졌어요 박스엔 있어요 장난감 사입", "장난감", "어린이제품", "❓"),
    ("KC 마크 확인 안 했는데 있어요 장난감 사입", "장난감", "어린이제품", "❓"),
    ("KC 인증 받지 않았어요 장난감 사입", "장난감", "어린이제품", "❓"),
    ("KC 마크 있나 봤더니 있었어요 장난감 사입", "장난감", "어린이제품", "✅"),
    ("사은품 공짜로 드려요 집에서 만든 쿠키 팔아요", "쿠키", "수제가공식품", "❌"),
    ("중국 업체에서 마늘 떼와서 팔아요", "마늘", "농산물", "⚠️"),
]


@pytest.mark.parametrize("message,item,category,icon", ROUND5)
def test_round5_sale(message, item, category, icon):
    out = check_sale(message=message, item=item, category=category)
    first = next(l for l in out.splitlines() if "판정:" in l)
    assert first.startswith("### " + icon), first


@pytest.mark.parametrize(
    "ingredients,want,not_want",
    [
        ("wheat flour, sugar, whole milk, egg white", ["밀", "우유", "알류"], []),
        ("eggs, peanuts, soybean", ["알류", "땅콩", "대두"], []),
        ("rice flour, coconut milk, eggplant", [], ["밀", "우유", "알류(가금류)"]),
    ],
)
def test_round5_english(ingredients, want, not_want):
    test_round1_allergens(ingredients, want, not_want)


def test_round5_percent_kept():
    from paradodwae.label import split_ingredients

    assert split_ingredients("밀가루(50%), 설탕(30%)") == ["밀가루(50%)", "설탕(30%)"]


# 라운드 6(qa-1211/round6.md)
ROUND6 = [
    ("유통기한 지난 건 안 팔아요 근데 이거 유통기한 지났어요 사입 과자", "과자", "가공식품 유통", "❔"),
    ("유통기한 한참 넘게 남았어요 사입 과자", "과자", "가공식품 유통", "✅"),
    ("KC 인증 아직 안 받았어요 장난감 사입", "장난감", "어린이제품", "❓"),
    ("KC 마크 달려 있지 않아요 장난감 사입", "장난감", "어린이제품", "❓"),
]


@pytest.mark.parametrize("message,item,category,icon", ROUND6)
def test_round6_sale(message, item, category, icon):
    test_round5_sale(message, item, category, icon)


def test_round6_store_sentence_not_split():
    from paradodwae.storecheck import split_items

    assert len(split_items("공유주방에서 만든 반찬, 쿠키를 스마트스토어로 팔래요")[0]) == 1
    assert len(split_items("마요, 케첩, 머스타드")[0]) == 3


# 라운드 7(qa-1211/round7.md): '아직'은 부정이 이어질 때만, 기한 지시어·숫자 낱말
ROUND7 = [
    ("KC 마크 아직 선명해요 장난감 사입", "장난감", "어린이제품", "✅"),
    ("KC 마크 없이 아직 팔고 있어요 장난감 사입", "장난감", "어린이제품", "❌"),
    ("KC 인증 받지도 않았어요 장난감 사입", "장난감", "어린이제품", "❓"),
    ("유통기한 지난 건 안 팔아요 이건 하루 지났어요 사입 과자", "과자", "가공식품 유통", "❔"),
    ("유통기한 열흘 지났어요 사입 과자", "과자", "가공식품 유통", "❔"),
]


@pytest.mark.parametrize("message,item,category,icon", ROUND7)
def test_round7_sale(message, item, category, icon):
    test_round5_sale(message, item, category, icon)


def test_round7_english_dairy():
    test_round1_allergens("soy milk, casein, ghee, yogurt, walnut", ["우유", "대두", "호두"], [])


# 라운드 8(qa-1211/round8.md)
ROUND8 = [
    ("유통기한 지난 건 폐기해요 이건 이미 지났어요 사입 과자", "과자", "가공식품 유통", "❔"),
    ("이건 만료까지 한 달 남았어요 사입 과자", "과자", "가공식품 유통", "✅"),
    ("KC 없이 가리지 않고 팔아요 장난감 사입", "장난감", "어린이제품", "❌"),
    ("KC 마크 잊지 않고 받았어요 장난감 사입", "장난감", "어린이제품", "✅"),
]


@pytest.mark.parametrize("message,item,category,icon", ROUND8)
def test_round8_sale(message, item, category, icon):
    test_round5_sale(message, item, category, icon)


@pytest.mark.parametrize(
    "message,icon",
    [
        ("유통기한 오래전에 지났어요 사입 과자", "❔"),
        ("유통기한 어제까지였어요 사입 과자", "❔"),
        ("유통기한 넘었어요 사입 과자", "❔"),
        ("유통기한 지나기 전에 다 팔아요 사입 과자", "✅"),
    ],
)
def test_round8_expiry_words(message, icon):
    test_round5_sale(message, "과자", "가공식품 유통", icon)


# 라운드 9(qa-1211/round9.md): 부정 꼬리는 넓게, 긍정 꼬리만 예외
ROUND9 = [
    ("KC 마크 가지고 있지 않아요 장난감 사입", "장난감", "어린이제품", "❓"),
    ("KC 인증 취득한 적이 없어요 장난감 사입", "장난감", "어린이제품", "❓"),
    ("KC 마크 변하지 않았어요 장난감 사입", "장난감", "어린이제품", "✅"),
    ("기한 지나서 버리기 전에 할인해요 사입 과자", "과자", "가공식품 유통", "❔"),  # 뜻이 갈려 판정 불가(10차)
    ("유통기한 지난 건 폐기해요 이건 안 지났어요 사입 과자", "과자", "가공식품 유통", "✅"),
    ("유통기한 오래전에 지난 건 폐기했어요 이건 넉넉해요 사입 과자", "과자", "가공식품 유통", "✅"),
    ("이건 한 달 전에 지났어요 사입 과자", "과자", "가공식품 유통", "❔"),
    ("유통기한이 어제까지였어요 사입 과자", "과자", "가공식품 유통", "❔"),
]


@pytest.mark.parametrize("message,item,category,icon", ROUND9)
def test_round9_sale(message, item, category, icon):
    test_round5_sale(message, item, category, icon)


# 라운드 10(qa-1211/round10.md): 긍정 꼬리 예외는 앞에 부정이 없을 때만, 부정 꼬리는 문장 경계를 넘지 않는다
ROUND10 = [
    ("KC 인증 안 받았지만 문제된 적 없어요 장난감 사입", "장난감", "어린이제품", "❌"),
    ("KC 마크 안 붙였어요 문제된 적 없어요 장난감 사입", "장난감", "어린이제품", "❓"),
    ("KC 마크 있어요 속지 않으셔도 돼요 장난감 사입", "장난감", "어린이제품", "✅"),
    ("KC 인증 받은 적도 없어요 장난감 사입", "장난감", "어린이제품", "❓"),
    ("짝퉁 키링 따지지 않고 팔아요 사입", "키링", "굿즈·디지털 창작물", "❌"),
    ("기한 지나서 버리기 전에 싸게 팔아요 사입 과자", "과자", "가공식품 유통", "❔"),
]


@pytest.mark.parametrize("message,item,category,icon", ROUND10)
def test_round10_sale(message, item, category, icon):
    test_round5_sale(message, item, category, icon)


# 라운드 11(qa-1211/round11.md): 부정 꼬리의 문장 경계는 '요·다' 글자가 아니라 어미로
@pytest.mark.parametrize(
    "message,icon",
    [
        ("KC 인증 필요한데 받지 않았다 장난감 사입", "❓"),
        ("KC 인증 다 받지 않았습니다 장난감 사입", "❓"),
        ("KC 인증 받지 않았습니다 장난감 사입", "❓"),
        ("KC 마크 있어요 속지 않으셔도 돼요 장난감 사입", "✅"),
    ],
)
def test_round11_da_endings(message, icon):
    test_round5_sale(message, "장난감", "어린이제품", icon)
