# 인계: 다음 계정 시작점 (2026-12-10 밤 늦게 갱신 — 토큰 소진으로 넘김)

다른 Claude Code 계정이 이 저장소를 이어 받을 때 **이 파일부터** 읽는다. 이번 세션 작업은 아래 4-1(의료기기·의약외품)·4-2(항목 O, 최신)절. 그 전 이력은 `HANDOFF_확장.md` 항목 M·L, 전체 구조는 `HANDOFF.md`, 구현 기준은 `판매준비_단계_기준.md` 10절.

> 날짜 주의: 처음 판(커밋 `a71cebc`, 2026-12-10 20:16)에는 제목이 "12/11"로 잘못 적혀 있었다. 인계 문서에 "12/11"로 적힌 작업 날짜는 실제로 12/10이다. 데이터·시험의 `2026-12-11`은 모두 2026-12-10으로 고쳤다(5절 1번). 빌더 일정의 12/11(금)은 진짜 날짜다.

## 0. 이어받을 때 먼저 할 것
1. 작업 폴더: `/Users/minsu/Documents/yonsei/26-2/비마이에이전트/paradodwae-mcp`.
2. **커밋 상태:** 항목 M·N과 날짜 수정은 커밋 `cc2af24`로 GitHub `main`에 푸시됨(사용자 승인). **항목 O(4-2절)는 커밋 전**이다. 같은 컴퓨터의 이 폴더에 그대로 있다. 커밋·푸시는 사용자가 말할 때만.
2-1. **원래 골든을 바꾸는 3건은 사용자 승인(12/11 "이거 수정하시고")으로 넣음.** ① 수입·판매업 등록이 있는 규칙 5개(P_ABROAD_IMPORT·H_ABROAD_IMPORT·P_ABROAD_IMPORT_SOBUN·L_ABROAD_IMPORT·L_HONEY_ABROAD_IMPORT) 맨 앞에 `FOOD_IMPORT_EDU` ② `H_SALE`에 새 할 일 `HFOOD_EDU_SALE`(2시간, HFA_13·HFA_RULE19) ③ `E_JUKSEOK`에 `SELF_QUALITY_JUKSEOK`. 바뀐 원래 골든: D4·G2·O3·S1·S2·S5b(그 밖에 비원래 X1~X3·X7·Y1·Y11·J1·J3). **기획서·영상 대본의 S1(반찬) 예시 출력도 이제 할 일 10단계로 맞춰야 한다.**
2-2. **조사 원본:** 서브에이전트 조사 결과 `notes/research_2026-12-10/research_A~D.md`(법령 원문 발췌, 확정 못 한 것 목록, 인접 문제). `notes/`는 커밋하지 않는다.
3. 상태 확인 세 줄. 셋 다 아래와 같으면 정상이다.
   - `uv run pytest -q` → 396 passed
   - `uv run python scripts/run_scenarios.py` → 155개 OK, "해시 시드 0, 1, 42, 9999 → 모두 같음"
   - `git status --short tests/golden | grep -v '^??'` → 지금(항목 O 커밋 전)은 `E13`, `V1`, `V2`, `V3`, `V4`, `V7`, `V8` 7개만 `M`(모두 이번 세션에 만든 비원래 골든, 의도한 변경). 원래 골든이 나오면 버그다

## 1. 지금 상태
- 저장소: https://github.com/jomsu1111/paradodwae-mcp (공개). `notes/`(조사 메모)는 일부러 올리지 않았다.
- MCP 도구 10개: `check_sale`, `make_food_label`, `check_listing`, `make_product_notice`, `make_product_label`, `save_store`, `check_store`, `delete_store`, `guide_step`(4-4절), `check_before_upload`(4-5절).
- 규모: 규칙 151, 근거 244(A 192·B 52), 시나리오 155, 시험 396. MCP 도구 10개(`guide_step`·`check_before_upload` 추가).
- 원래 골든 32개 중 S3·O2·S8만 사용자 승인으로 고쳤다. 나머지 29개는 한 글자도 바꾸면 안 된다.

## 2. 일정 (빌더 공지, 바꿀 수 없음)
- 12/11(금)까지 만들기 권장.
- 12/12(토)는 **13:00까지 요청한 검수만** 마감 전 처리 보장.
- 검수가 끝나면 직접 배포하고 운영 엔드포인트를 **15:00까지 제출**.
- 검수는 MCP 서버·에이전트 따로, 한 번에 약 1시간 걸렸다. 에이전트 검수는 MCP 서버 배포 뒤에만 요청할 수 있다.

## 3. 빌더 (사용자가 나중에 직접 하기로 함)
빌더는 GitHub `main`에서 빌드한다. **항목 M을 1.1.0에 넣으려면 릴리즈 전에 커밋·푸시가 먼저다.**
1. MCP Server `팔아도돼`(slug paradodwae) 1.1.0 릴리즈 → 검수 요청 → 배포.
2. 에이전트 `팔아도돼`(slug paradodwae-agent)의 MCP 도구 노드 버전을 1.1.0으로 바꾸고 **새 도구 6개를 켠다**.
3. 에이전트 프롬프트에 `prompts/agent_prompt.md`(도구 8개 고르는 순서 포함)를 붙여 넣는다.
4. Playground에서 S1(`엄마가 집에서 만든 반찬을 스마트스토어에서 팔고 싶어요`)이 `tests/golden/S1.txt`와 같은지 확인 → 에이전트 검수 요청 → 배포 → 운영 엔드포인트 제출.

## 4. 이번에 끝낸 것 (항목 M, 커밋 cc2af24)
| 무엇 | 어디 | 확인하는 시나리오·시험 |
|---|---|---|
| 파서: "공장에서 만든 소시지를 사입" → 사입, "우리 공장에서 만든" → 직접 제조, "시장에서 재료 사서 반찬 만들어" → 직접 제조 | `parse.py` `_by_others`, `facts.yaml` source의 `others_before`·`own_before`·`dropped_if_later` | E8, `test_source_reads_who_made_it` |
| 직접 기른 닭의 달걀: 10㎡ 미만 → 팔 수 있음, 가축사육업 등록 농가 → 조건부(식용란수집판매업 신고·선별포장) | 새 사실 `egg_farm`, 규칙 `L_EGG_OWN_SMALL`·`L_EGG_OWN_FARM` | E9~E11 |
| 메추리알: 날것은 팔 수 있음, 삶은·깐 알은 판정 불가 | meat_kind `메추리알`, `L_QUAIL_EGG`·`L_EGG_COOKED` | E12·E13 |
| 꿀: 직접 딴 꿀 → 조건부(양봉농가 등록), 받아서 나눠 담기 → 식품소분업, 포장 그대로 → 팔 수 있음 | `L_HONEY_OWN`·`L_HONEY_SOBUN`·`L_HONEY_RESELL` | E7·E14, `test_phrasings` |
| 쿠팡: 전통주 → 성인인증(19금) 제한, 그 밖의 술 → 금지, 직접 수입 식품 → 수입 미신고 식품 주의 | `market.py` `키!=값` 조건, 새 사실 `liquor_kind`, `platform_rules.csv` | L9·L10 |
| 공급처 서류: 전기·생활용품 구매대행·직접 수입 KC 경로 | `supplier_docs.csv` `SD_KC_AGENT`·`SD_KC_IMPORT` | I9·I10 |
| 상품정보제공고시 품목군 19개 추가(물건 품목군 31개) + 물건 이름 끝 낱말로 품목군 고르기 | `product_notice.yaml` `groups`·`map.words`, `notice.pick` | N6~N9 |
| 자가품질검사 주기(고춧가루·잼·장류·절임 3개월, 들기름 2개월, 참기름 1개월) | `steps.yaml` `SELF_QUALITY.by_item`, `formatting._step_detail` | Q1 |

## 4-1. 이번에 끝낸 것 (항목 N, 2026-12-10 밤, 커밋 cc2af24)
| 무엇 | 어디 | 확인 |
|---|---|---|
| 의료기기 판정: 받아 팔기 → 조건부(구청·보건소 판매업 신고 + 정식 업체에서 허가 제품만 사기), 콘돔·휴대폰 결합 혈당측정기 → 팔 수 있음(신고 면제), 직접 제조·직수입 → 조건부(식약처 제조업·수입업 허가), 쓰던 것·직구·구매대행 → 판정 불가 | `restricted` 값 `의료기기`, 새 사실 `meddev_kind`, 규칙 `X_MEDDEV_*` 5개, 근거 `MDA_17`·`MDA_RULE38`·`MDA_26`·`MDA_RULE40`·`MDA_6_15`, 문의처 `GU_HEALTH` | V1~V4·V7, `test_phrasings` |
| 의약외품 판정: 받아 팔기 → 팔 수 있음(판매 자격은 의약품만), 직접 제조·직수입 → 조건부(식약처 제조업·수입업 신고 + 품목허가·신고), 쓰던 것·직구 → 판정 불가 | `restricted` 값 `의약외품`, 규칙 `X_QUASI_*` 4개, 근거 `PHARM_2_7`·`PHARM_31_42` | V5·V6 |
| 품목 10개(체온계·혈압계·보청기·혈당측정기·콘돔·생리대·탐폰·생리컵·보건용 마스크·KF94 마스크) | `items.csv` | |
| 상품정보제공고시: 의료기기 낱말을 판매 제한 품목에서도 (16) 의료기기로, 의약외품은 (40) 기타 재화 | `product_notice.yaml` `map` | V8·V9 |
| 쿠팡 원문(취급 주의 (1)·(2), 구매대행 1)) 3줄, 번개장터 "신고증(허가증) 제출 필요 상품: 의료기기" 1줄. 당근 정책에는 의료기기·의약외품 언급이 없다 | `platform_rules.csv` | L11~L14 |
- 식약처 고시(판매업 신고 면제 의료기기, 시행규칙 제38조3호)는 법령 MCP에서 못 찾았다. 그래서 고시 품목은 '그 밖의 의료기기'로 판정되고, 이유 문장에 "고시로 면제한 품목도 있으니 물어보라"고 적었다.
- 임신·배란 테스트기는 체외진단의료기기법 대상이라 품목에 넣지 않았다(규칙 없음).

## 4-2. 이번에 끝낸 것 (항목 O, 2026-12-10 밤, 커밋 전 — 조사는 서브에이전트 4개가 병렬, 반영은 메인)
조사 원본: 세션 스크래치패드 `research_A~D.md`(세션이 끝나면 사라질 수 있음). 원래 골든 29개 diff 0. 바뀐 비원래 골든: E13(다르게 하면에 해외 구매대행 줄), V1~V4·V7·V8(아래 체온계 정정).
| 무엇 | 판정 | 근거 | 시나리오 |
|---|---|---|---|
| 건강기능식품 나눠 담기(국내 유통) | 조건부: 맞춤형건강기능식품판매업 신고 + 관리사 + 상담한 소비자에게만 (`H_SOBUN_CUSTOM`) | 건강기능식품법 제6조③·제12조의3, 시행규칙 별표 4 | W1 |
| 건강기능식품 직접 제조 | 조건부: 제조업 허가 + 품목제조신고 (`H_MAKE`) | 같은 법 제5조·제7조·제23조 | W2 |
| 식품·건강기능식품·축산물 구매대행 | 할 일 맨 앞에 수입식품 위생교육(4시간) `FOOD_IMPORT_EDU` | 수입식품법 제17조②, 시행규칙 제23조 | W3·W4 |
| 해외 직수입 식품 나눠 담기 | 조건부(소분업 신고 추가), 소분 금지 식품·집 주방은 팔 수 없음 | 식품위생법 시행규칙 제38조①("수입되는 식품" 포함), `IMPFOOD_4`는 해석이라 B | X1~X3 |
| 해외 직수입 화장품 나눠 담기 | 조건부: 책임판매업 + 맞춤형화장품판매업 신고·조제관리사 | 화장품법 제2조3의2나목·제16조② | X5 |
| 공급처 서류 6줄 | 식품·화장품·어린이제품 × 구매대행·직접 수입 | 수입식품법 시행규칙 제27조·별표 8, 화장품법 시행규칙 제12조, 어린이제품법 제30조 | X7~X12 |
| 해외 축산물(구매대행·직수입), 해외 꿀 | 조건부: 수입식품 등록 + 수입신고 + 수입위생요건 나라 확인(+직수입은 수출 위생증명서) | 수입식품법 제11조 등, 가축전염병 예방법 제31조 | Y* |
| 직구한 축산물 되팔기 | 팔 수 없음 (`L_ABROAD_PERSONAL`) | | Y* |
| 알가공품(난황액·전란액·피단·염지란) | 직접 만들기 조건부(알가공업 허가 또는 즉석판매), 포장품 받아 팔기 팔 수 있음 | 축산물위생관리법 제2조⑩, 시행령 제2조④·제21조 | Y* |
| 자가품질검사 주기 | 도시락·젓갈 3개월 추가, 즉석판매(별표 12 나목 9개월) 할 일 `SELF_QUALITY_JUKSEOK`은 알가공품 규칙에만 | 별표 12 | Y* |
| **체온계·혈압계 정정** | 전자체온계·적외선 체온계·자동 전자혈압계는 판매업 신고 **면제**(고시 제55조). 수은·수동식은 신고. 그냥 "체온계"면 종류를 되묻는다 | 「의료기기 허가ㆍ신고ㆍ심사 등에 관한 규정」 제55조 | Z9·Z10·Z13 |
| 쓰던 의료기기 중고 | 팔 수 없음(식약처 해석 409738, B) | | Z1, V4 |
| 팔려고 직구한 의료기기 | 팔 수 없음 | 수입업 허가·제26조·관세법 | Z2 |
| 의약외품 직구·구매대행 | 팔 수 없음(식약처 해석, B; 약사법 제61조①2호·제66조 준용) | | Z5·Z6 |
| 체외진단의료기기 | 따로 분류 안 함(판매는 의료기기법). 임신·배란 테스트기 면제(고시 제54조, 배란은 해석 B), 코로나 자가검사키트 판정 불가(공고 장소만 면제), 혈당시험지 신고 필요 | 체외진단의료기기법 제4조 | Z8·Z11·Z12 |
| 번개장터 | 코로나 자가진단키트 금지, 임신테스트기 금지(의약품 예시에 있음), 신고증 필요 줄은 면제·체외진단·코로나키트가 아니면 | 번개장터 FAQ 원문 | L14 |
- `tables.NOT_LAW`에 "식품의약품안전처 법령해석" 추가(해석은 laws.csv 현행 줄 없이 통과). 해석 줄 URL(`cgmExpcInfoP.do?cgmExpcSeq=…`)은 열리는지 확인 못 함.
- **사용자 승인 대기(원래 골든이 바뀌어 안 넣음):** ① 수입·판매업 규칙(`P_ABROAD_IMPORT`·`H_ABROAD_IMPORT`)에 `FOOD_IMPORT_EDU` → O3 바뀜. ② `H_SALE`에 건강기능식품 판매업 교육 2시간 → D4 바뀜. ③ `E_JUKSEOK`에 `SELF_QUALITY_JUKSEOK` → S1·S2·S5b·G2 바뀜.
- 여전히 판정 불가(근거 없음): 구매대행 후 소분(식품·화장품), 직수입 건강기능식품 소분, 삶은·구운 달걀·깐 메추리알(알가공품 정의가 식약처 고시에 있어 못 읽음), 쓰다 남은 직구 의료기기, 의료기기 구매대행, 쓰던 의약외품, 코로나 자가검사키트, 반찬·김치·과일청 자가품질검사 주기(식품공전 못 읽음).

## 4-4. 할 일 하나씩 안내 `guide_step` 구현 (항목 P, 2026-12-10~11 밤, 커밋 전)
- 설계 `docs/superpowers/specs/2026-12-10-step-guide-design.md`, 구현 계획 `docs/superpowers/plans/2026-12-10-guide-step-plan.md`(planner 작성). 둘 다 `docs/`라 아직 git에 없음.
- 코드: 새 `paradodwae/guide.py`(목록 = `formatting._steps(o.fired)`라 check_sale 할 일 순서와 같음, after는 정렬만, 완료는 첫 날짜 유지, stuck은 `engine.variants`로 사실을 바꿔 다시 판정), `store.py`에 `progress` 표·`set_progress`·`touch`(purge·delete·create 연동, 옛 DB 호환), `tables.py` `Step`에 `how`·`how_sources`·`where`(`Place`)·`gives`·`after`·`after_sources`·`alt_facts`·`scope` + `check()` 검사(id 존재, after 순환, after·how 근거 필수, how 숫자는 발췌에 같은 글자), `engine._alternative`의 루프를 `variants()`로 뺌(골든 불변), `storecheck.split_items`가 "반찬 / 어디서 만드나: 공유주방" 모양 줄을 이름+답으로 가름(안내·질문 예시를 그대로 보내도 저장됨), `main.py` 9번째 도구, `NOT_LAW`에 정부24·한국식품산업협회.
- 데이터(원문 확인): 근거 9줄 — `FSA_RULE52`(교육 시간 8/6/4시간), `FSA_RULE51`, `HYG_EDU_INST`(위생교육기관 고시 표: 즉석판매 → 한국식품산업협회, 표가 이미지라 화면으로 읽음), `KFIA_EDU`(B, kfia21.or.kr 온라인 교육), `HEALTH_RULE`(보건소·병원·의원, 1년), `GOV24_FOOD_REPORT`(B, 인터넷·방문·우편, 즉시, 수수료 28,000/25,200원), `GOV24_BIZ_REG`(B, 홈택스), `GOV24_ECOM_REPORT`(B, 3일), `VAT_ENF11`(사업자등록에 신고확인증 사본 → BIZ_REG after REPORT_JUKSEOK). laws.csv 3줄(부가가치세법 시행령, 건강진단 규칙, 위생교육기관지정 고시). docs `DOC_REPORT_CERT`.
- 안내 칸을 채운 할 일: HYG_EDU·HEALTH_CHECK·FACILITY_SHARED_OR_SHOP·REPORT_JUKSEOK·BIZ_REG·ECOM_REPORT. `scope: 가게`: HEALTH_CHECK·BIZ_REG·BIZ_REG_FARM·ESCROW_CERT·ECOM_REPORT. **HYG_EDU는 물건 단위**(시행규칙 제52조③: 교육 이수는 업종 묶음별) — 설계 예시와 다름.
- 시험: `tests/test_guide.py` 22개, 시나리오 J1(전 과정)·J2(집 주방 → 다르게 하면)·J3(가게 공통·되돌리기). 기존 골든 무변경.
- 프롬프트: 도구 고르기 2번에 guide_step(말 → action 표, 코드 없으면 저장 동의 먼저), 조건부·할 일 있음·다르게 하면이 있을 때만 "하나씩 안내해 드릴까요?" 한 줄 허용.
- 남은 것: 다른 경로(사입·KC·화장품 등) 할 일의 how·where 채우기(칸이 비어도 detail+문의처로 동작). 빌더에서 9번째 도구 켜기. 2-1절 ③이 승인되면 J1·J3 골든의 "n/9"가 바뀜(정상).

## 4-5. 기능 4개 + 안내 칸 확대 + 스마트스토어 정책 (항목 Q, 2026-12-11, 커밋 전)
사용자가 고른 방식(12/11): 종합 점검은 **새 도구**, 벌칙은 **안내·종합 점검에만**(check_sale 출력·원래 골든 그대로), 거래 횟수는 **가게에 숫자만 저장**, 기한 있는 가게는 **'가장 늦은 기한 + 30일'까지 보관**(최대 400일).
- **기한 관리**: `steps.yaml`에 `renew: {months, text, sources}`(HEALTH_CHECK 12·SELF_QUALITY_JUKSEOK 9·FOOD_IMPORT_EDU 12). 새 `paradodwae/reminders.py`(add_months, due_lines, keep_until). guide_step·check_store·save_store에 "⏰ 기한·알림" 블록. 주기 있는 할 일은 나중 날짜에 다시 done이면 완료일 교체(🔁). `store.py`: `stores.keep_until` 칸(옛 DB는 ALTER로 추가), `_purge`가 keep_until을 본다, `set_keep_until`. check()는 renew 문장에 주기(1년/매년/n개월)와 근거 숫자를 검사.
- **거래 횟수**: `orders(key, year, count)` 표, `save_store(orders="작년 거래 30번")`(코드+orders만도 됨), `reminders.parse_orders`·`order_lines`(직전 해 ≥50 경고, 올해 ≥40 미리 알림, 통신판매업 신고 완료면 숨김, 근거 ECOM_EXEMPT 고시 제2조).
- **벌칙**: `steps.yaml`의 `penalty`·`penalty_sources` 칸과 숫자 검사(`unsourced_numbers`, 천만원·억원 단위 추가). 안내 단계 블록에 "안 하면:", 종합 점검에 "⚖️ 안 하고 팔면". **데이터는 아직 0개** → 야간 N5.
- **종합 점검**: 새 `paradodwae/ready.py` `check_before_upload`(10번째 도구, main.py·run_scenarios·test_mcp_http·프롬프트 7번). 법 판정·앱 정책·문구·고시·라벨 다섯 칸, 팔 수 없으면 고시·라벨 건너뛰고 다르게 하면, code가 있으면 저장된 물건과 끝낸 할 일. platform 이름을 message 뒤에 붙여 판매 방식 단서로 쓴다.
- **안내 칸 확대**: 조사 R1(식품·건기식 17개)·R3(KC·화장품·생활화학·통관 17개) 병합 → 할 일 73개 중 40개. `scripts/merge_guide_draft.py`(초안 병합 도구). `NOT_LAW`에 관세청·국립농산물품질관리원·법제처·서울지방식품의약품안전청·식품안전나라·식품의약품안전처 시험·검사기관·제품안전정보센터 추가. 조사 보고는 `notes/overnight/R1_report.md`·`R3_report.md`.
- **스마트스토어 정책**: 사용자가 준 `docs/naver_smartstore_policy_draft.md`를 platforms.csv 1줄·platform_rules.csv 17줄로 넣음(why 쉼표는 CSV 따옴표). L3(표에 없는 앱)은 11번가로 바꾸고 L3b·L3c 추가. 초안의 남은 것: 전통주 줄(현행 국세청 고시 확인 전까지 '제한'), G4 주소, 콘돔 사실값.
- **주의(사고)**: 작업 중 `git checkout data/platform_rules.csv`로 커밋 전 번개장터 수정 2줄이 잠깐 날아갔다가 세션 시작 때 만든 백업으로 되살림(확인함). **커밋 전 변경이 많으니 git checkout으로 되돌리지 말 것.**
- 시험 396개 통과, 시나리오 155개, 바뀐 기존 골든은 승인된 원래 6개(D4·G2·O3·S1·S2·S5b) + 비원래(E13·L3·V1~V4·V7·V8). 새 시나리오 J4(기한·거래 횟수)·R1~R3(종합 점검).
- **밤 작업 목록**: `docs/야간작업_근거다듬기.md`(N1 수입·축산·의료기기 안내, N2 나머지 빈 칸, N3 근거 발췌 바로잡기, N4 축산 즉석판매 길(보고만), N5 벌칙 데이터, N6 판정 불가 근거, N7 오래된 확인일). 중단된 조사 결과는 `notes/overnight/`에 옮겨 둠.

## 4-3. 다음에 할 일 (추천 순서)
1. 2-1절 질문 답 받기 → 반영.
2. 항목 O 커밋·푸시(사용자 요청 시).
3. **기획서·증빙 PDF와 시연 영상 대본을 지금 구현에 맞게 고치기.** `../be-my-agent/기획서_초안.md`는 17:43판(도구 2개, 시험 184, 규칙 106, 근거 82)이라 지금(도구 8개, 시험 339, 규칙 151, 근거 188)과 다르다. 기획-실행 일치 20점. `python3 pdf/make_pdf.py`로 `제출/` PDF 재생성. 체온계 정정(전자식은 신고 면제)도 반영.
3-1. ~~`guide_step` 구현~~ 끝남(4-4절). 12/12 검수(1.1.0)에 넣을지는 사용자 결정.
4. 빌더 1.1.0 릴리즈·검수·배포(3절, 사용자가 화면 조작). 12/12 13:00까지 검수 요청분만 보장.
5. 남은 판정 불가 줄이기(4-2절 마지막 줄). 자료조사 서브에이전트는 **model: sonnet**으로 띄운다(사용자 요청). 같은 파일을 여러 에이전트가 쓰지 않게: 조사만 병렬, 반영은 메인이 한 번에 하나씩.
6. 조사 C가 본 인접 문제: `L_DAIRY_MAKE`·`L_MEAT_PROC_MAKE`에 즉석판매 길이 빠짐(research_C.md 8절). 조사 B: `FSA_ENF21_5` 발췌가 집단급식소 내용이라 소분업 근거로 안 맞음, `FSA_RULE38`·`COS_16`·`COS_3_2`·`IMPFOOD_20` 발췌가 요약(research_B.md 7절) — 고치면 원래 골든이 바뀔 수 있어 승인 필요.

## 5. 남은 일
1. ~~확인일 날짜 바로잡기~~ → 사용자 승인(12/10 밤 "수정해줘")으로 끝냄. `data/VERSION`, `sources.csv`·`laws.csv`·`platforms.csv`·`product_notice.yaml`의 확인일, `tests/conftest.py`·`run_scenarios.py`·`scenarios.yaml`의 기준일을 2026-12-10으로. 골든 75개가 바뀌었는데 E7 말고는 날짜 글자만 다르다(검증함). `test_store.py`의 30일 시험 날짜도 하루 당김.
2. **기구·용기 표시**(식품표시광고법 제4조①2호): 분류가 없어 `categories.yaml`에 넣을지부터 사용자와 정한다.
3. ~~네이버 스마트스토어 정책~~ → 4-5절에서 넣음. 남은 것: 전통주 줄 확인, G4 주소, 콘돔 사실값.
4. ~~쿠팡 의약외품·의료기기~~ → 4-1절에서 끝냄. 남은 것: 식약처 판매업 신고 면제 고시 원문, 체외진단의료기기(임신·배란 테스트기), 번개장터의 '특정 의료기기 거래 금지' 품목(유축기 등)은 품목이 없어 안 씀.
5. 판정 불가로 둔 것: 해외에서 들여오는 축산물, 알가공품(삶은 알 등), 꿀 가공품·로열젤리·프로폴리스.
6. 공급처 서류: 식품·화장품·어린이제품의 구매대행·직접 수입 줄은 근거(수입식품 위해 목록, 어린이제품 구매대행 조항)를 못 찾아 넣지 않았다.
7. 상품정보제공고시 용역 품목군((27)~(32)·(34)·(35)·(39)): 우리 분류에 맞는 것이 없어 옮기지 않았다.
8. 자가품질검사 주기: 반찬·김치·청처럼 식품유형이 갈리는 품목, 즉석판매제조·가공업(별표 12 나목, 9개월)은 넣지 않았다.
9. 꿀 근거 대법원 92도420은 옛 시행규칙 시절 판결이라 B등급. 같은 예외가 현행 시행규칙 제38조①(A)에 있어 판정은 선다.
10. `HANDOFF.md` 6절 7번: 엄마 반찬 판매 경험을 사용자에게 받으면 기획서에 한두 줄 넣고 PDF를 다시 만든다.

## 6. 함정 (지난 세션에서 실제로 밟은 것)
- **`data/sources.csv`는 줄끝이 섞여 있다**(앞 약 86줄 CRLF, 뒤는 LF). csv.writer나 텍스트 모드로 다시 쓰면 전부 바뀌어 diff가 수백 줄 난다. 줄을 더할 때는 `read_bytes().decode()` → 끝에 덧붙이기 → `write_bytes`.
- 근거 발췌는 300자 이하. 넘으면 표 검사에서 실패한다.
- `facts.yaml` `order`에 사실을 더하면 `main.check_sale` 인자도 같은 순서로 더해야 한다(`test_check_sale_tool_takes_every_fact`).
- 원래 근거의 라벨을 고치면 원래 골든 문장이 바뀐다. 새 내용이 필요하면 새 source_id를 만든다(이번에 `LPA_ENF21_EGG` 대신 `LPA_ENF21_EGG_OWN`).
- 판례를 근거로 쓰려면 `tables.NOT_LAW`에 이름이 있어야 laws.csv 현행 줄 없이 통과한다(지금 "광진구청", "대법원").
- 상품정보제공고시 품목별 표는 원문에 **이미지로만** 있다. law.go.kr 행정규칙 `admRulSeq=2100000213455` 페이지의 이미지를 직접 읽어 옮겼다.

## 7. 규칙 추가 방법 (요약)
- 법 원문 조회: `scripts/law.sh search_law '{"query":"법령명"}'` → `get_law_text '{"mst":"…","jo":"N"}'`. 별표는 `get_annexes '{"lawName":"… 별표12"}'`. 행정규칙은 `execute_tool '{"tool_name":"get_admin_rule","params":{"id":"…"}}'`.
- 넣는 곳: 근거 `data/sources.csv`(A·B 등급만), 법 `data/laws.csv`(현행 줄 하나), 규칙 `data/rules.yaml`(영업 축은 위에서 처음 맞는 규칙), 할 일 `data/steps.yaml`, 사실 값 `data/facts.yaml`, 품목 `data/items.csv`, 판매처 `data/platform_rules.csv`.
- 시나리오는 `tests/scenarios.yaml`에 **새 id**로 더하고 `run_scenarios.py --update`. id가 겹치면 원래 골든을 덮어쓴다(`test_scenario_ids_are_unique`가 막는다).
- 끝나면 `git status --short tests/golden | grep -v '^??'`에 원래 골든이 없어야 한다.

## 8. 사용자 선호
- 답은 쉬운 한국어로 짧게. 핵심 먼저, 표 조각만 늘어놓지도 긴 줄글도 쓰지 않는다.
- 마감·시간 이야기로 범위를 줄이지 않는다. 사용자는 끝까지 할 사람이다. 멈추지 말고 이어서 구현한다.
- 커밋·푸시는 사용자가 말할 때만. 작성자 `jomsu1111 <jomsu1111@users.noreply.github.com>`, 메시지 끝에 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- 비밀번호·API 키·토큰은 저장소에 넣지 않는다. 출처·대체 문구를 지어내지 않는다. 예시에 "빻아서", "가루로 만들어"를 쓰지 않는다.
