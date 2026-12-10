# 인계: 다음 계정 시작점 (2026-12-10 밤 갱신)

다른 Claude Code 계정이 이 저장소를 이어 받을 때 **이 파일부터** 읽는다. 자세한 이력은 `HANDOFF_확장.md` 항목 M(최신)·L, 전체 구조는 `HANDOFF.md`, 구현 기준은 `판매준비_단계_기준.md` 10절.

> 날짜 주의: 처음 판(커밋 `a71cebc`, 2026-12-10 20:16)에는 제목이 "12/11"로 잘못 적혀 있었다. 인계 문서에 "12/11"로 적힌 작업 날짜는 실제로 12/10이다. 데이터·시험의 `2026-12-11`은 모두 2026-12-10으로 고쳤다(5절 1번). 빌더 일정의 12/11(금)은 진짜 날짜다.

## 0. 이어받을 때 먼저 할 것
1. 작업 폴더: `/Users/minsu/Documents/yonsei/26-2/비마이에이전트/paradodwae-mcp`.
2. **항목 M 작업은 커밋 전이다.** 같은 컴퓨터의 이 폴더에서 이어 하면 그대로 있다. 다른 컴퓨터라면 GitHub에는 `a71cebc`까지만 있으니, 사용자에게 먼저 커밋·푸시를 요청받아야 한다(커밋은 사용자가 말할 때만).
3. 상태 확인 세 줄. 셋 다 아래와 같으면 정상이다.
   - `uv run pytest -q` → 297 passed
   - `uv run python scripts/run_scenarios.py` → 104개 OK, "해시 시드 0, 1, 42, 9999 → 모두 같음"
   - `git status --short tests/golden | grep -v '^??'` → 커밋 전에는 날짜를 고친 골든 75개가 `M`으로 나온다(의도한 변경). 커밋 뒤에는 비어야 한다

## 1. 지금 상태
- 저장소: https://github.com/jomsu1111/paradodwae-mcp (공개). `notes/`(조사 메모)는 일부러 올리지 않았다.
- MCP 도구 8개: `check_sale`, `make_food_label`, `check_listing`, `make_product_notice`, `make_product_label`, `save_store`, `check_store`, `delete_store`.
- 규모: 규칙 128, 근거 124(A 112·B 12), laws.csv 법령 54종, 시나리오 104, 시험 297.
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

## 4. 이번에 끝낸 것 (항목 M, 커밋 전)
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

## 4-1. 이번에 끝낸 것 (항목 N, 2026-12-10 밤, 커밋 전)
| 무엇 | 어디 | 확인 |
|---|---|---|
| 의료기기 판정: 받아 팔기 → 조건부(구청·보건소 판매업 신고 + 정식 업체에서 허가 제품만 사기), 콘돔·휴대폰 결합 혈당측정기 → 팔 수 있음(신고 면제), 직접 제조·직수입 → 조건부(식약처 제조업·수입업 허가), 쓰던 것·직구·구매대행 → 판정 불가 | `restricted` 값 `의료기기`, 새 사실 `meddev_kind`, 규칙 `X_MEDDEV_*` 5개, 근거 `MDA_17`·`MDA_RULE38`·`MDA_26`·`MDA_RULE40`·`MDA_6_15`, 문의처 `GU_HEALTH` | V1~V4·V7, `test_phrasings` |
| 의약외품 판정: 받아 팔기 → 팔 수 있음(판매 자격은 의약품만), 직접 제조·직수입 → 조건부(식약처 제조업·수입업 신고 + 품목허가·신고), 쓰던 것·직구 → 판정 불가 | `restricted` 값 `의약외품`, 규칙 `X_QUASI_*` 4개, 근거 `PHARM_2_7`·`PHARM_31_42` | V5·V6 |
| 품목 10개(체온계·혈압계·보청기·혈당측정기·콘돔·생리대·탐폰·생리컵·보건용 마스크·KF94 마스크) | `items.csv` | |
| 상품정보제공고시: 의료기기 낱말을 판매 제한 품목에서도 (16) 의료기기로, 의약외품은 (40) 기타 재화 | `product_notice.yaml` `map` | V8·V9 |
| 쿠팡 원문(취급 주의 (1)·(2), 구매대행 1)) 3줄, 번개장터 "신고증(허가증) 제출 필요 상품: 의료기기" 1줄. 당근 정책에는 의료기기·의약외품 언급이 없다 | `platform_rules.csv` | L11~L14 |
- 식약처 고시(판매업 신고 면제 의료기기, 시행규칙 제38조3호)는 법령 MCP에서 못 찾았다. 그래서 고시 품목은 '그 밖의 의료기기'로 판정되고, 이유 문장에 "고시로 면제한 품목도 있으니 물어보라"고 적었다.
- 임신·배란 테스트기는 체외진단의료기기법 대상이라 품목에 넣지 않았다(규칙 없음).

## 5. 남은 일
1. ~~확인일 날짜 바로잡기~~ → 사용자 승인(12/10 밤 "수정해줘")으로 끝냄. `data/VERSION`, `sources.csv`·`laws.csv`·`platforms.csv`·`product_notice.yaml`의 확인일, `tests/conftest.py`·`run_scenarios.py`·`scenarios.yaml`의 기준일을 2026-12-10으로. 골든 75개가 바뀌었는데 E7 말고는 날짜 글자만 다르다(검증함). `test_store.py`의 30일 시험 날짜도 하루 당김.
2. **기구·용기 표시**(식품표시광고법 제4조①2호): 분류가 없어 `categories.yaml`에 넣을지부터 사용자와 정한다.
3. **네이버 스마트스토어 정책**: 공식 도움말이 자동 접근에 막힘. 사용자가 Chrome에서 열어 본문을 붙여 주면 `data/platforms.csv`·`data/platform_rules.csv`에 넣는다.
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
