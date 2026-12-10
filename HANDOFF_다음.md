# 인계: 다음 계정 시작점 (2026-12-11 작성)

다른 Claude Code 계정이 이 저장소를 이어 받을 때 **이 파일부터** 읽는다. 자세한 이력은 `HANDOFF_확장.md` 항목 L, 전체 구조는 `HANDOFF.md`, 구현 기준은 `판매준비_단계_기준.md` 10절.

## 1. 지금 상태
- 저장소: https://github.com/jomsu1111/paradodwae-mcp (공개). 12/11 작업까지 커밋·푸시됨. `notes/`(조사 메모)는 일부러 올리지 않았다.
- MCP 도구 8개: `check_sale`, `make_food_label`, `check_listing`, `make_product_notice`, `make_product_label`, `save_store`, `check_store`, `delete_store`.
- 시험: `uv run pytest` 249 통과, `uv run python scripts/run_scenarios.py` 시나리오 75개 골든 일치 + 해시 시드 0/1/42/9999 같음.
- 근거 108개(A 97·B 11), 법령·고시 51종.
- 원래 골든 32개 중 S3·O2·S8만 사용자 승인(12/11)으로 고쳤다. 나머지 29개는 한 글자도 바꾸면 안 된다.

## 2. 일정 (빌더 공지, 바꿀 수 없음)
- 12/11(금)까지 만들기 권장.
- 12/12(토)는 **13:00까지 요청한 검수만** 마감 전 처리 보장.
- 검수가 끝나면 직접 배포하고 운영 엔드포인트를 **15:00까지 제출**.
- 검수는 MCP 서버·에이전트 따로, 한 번에 약 1시간 걸렸다. 에이전트 검수는 MCP 서버 배포 뒤에만 요청할 수 있다.

## 3. 바로 할 일 (빌더, 사용자가 화면에서 직접)
1. 빌더에서 MCP Server `팔아도돼`(slug paradodwae) 1.1.0 릴리즈 → 검수 요청 → 배포.
2. 에이전트 `팔아도돼`(slug paradodwae-agent)의 MCP 도구 노드 버전을 1.1.0으로 바꾸고 **새 도구 6개를 켠다**.
3. 에이전트 프롬프트는 `prompts/agent_prompt.md`(도구 8개 고르는 순서 포함)를 붙여 넣는다.
4. Playground에서 S1(`엄마가 집에서 만든 반찬을 스마트스토어에서 팔고 싶어요`)이 `tests/golden/S1.txt`와 같은지 확인 → 에이전트 검수 요청 → 배포 → 운영 엔드포인트 제출.

## 4. 남은 구현 (검수에 넣은 뒤, 또는 다음 버전)
1. **직접 기른 닭의 달걀**: 축산물위생관리법 시행령 제21조제7호바목 단서 1)·5)와 시행규칙(MST 288709) 별표의 영업자 준수사항(가정용 달걀 선별포장)을 확인해 판정. 지금은 판정 불가.
2. **메추리알**: 법상 "달걀"이 아니라 `meat_kind` 그 외로 분리만 해 둠. 판정 불가.
3. **꿀**: 축산물이 아니라 식품(축산물위생관리법 제2조제2호). 신고 없이 팔 수 있는지 근거를 못 찾아 `L_HONEY`가 판정 불가 + 양봉농가 등록 안내. 식약처 답이나 식품공전 분류로 판정.
4. **기구·용기 표시**(식품표시광고법 제4조①2호): 분류가 없어 `categories.yaml`에 넣을지부터 사용자와 정한다.
5. **네이버 스마트스토어 정책**: 공식 도움말이 자동 접근에 막힘. 사용자가 Chrome에서 열어 본문을 붙여 주면 `data/platforms.csv`·`data/platform_rules.csv`에 넣는다.
6. 쿠팡 남은 것: 성인인증(19금, 전통주 포함 주류), 수입 미신고 식품, 의약외품·의료기기 — 가를 사실이 아직 없다.
7. 파서 과제: "공장에서 만든 소시지를 사입"처럼 '만든'이 있으면 직접 제조로 읽는다.
8. 덜 채운 표: 공급처 서류의 구매대행·직접 수입 경로, 상품정보제공고시 40개 중 나머지 28개 품목군, 자가품질검사 별표 12 주기.

## 5. 규칙 추가 방법 (요약)
- 법 원문 조회: `scripts/law.sh search_law '{"query":"법령명"}'` → `get_law_text '{"mst":"…","jo":"N"}'`. 행정규칙은 `execute_tool '{"tool_name":"get_admin_rule","params":{"id":"…"}}'`.
- 넣는 곳: 근거 `data/sources.csv`(A·B 등급만), 법 `data/laws.csv`(현행 줄 하나), 규칙 `data/rules.yaml`, 할 일 `data/steps.yaml`, 사실 값 `data/facts.yaml`, 품목 `data/items.csv`.
- 시나리오는 `tests/scenarios.yaml`에 **새 id**로 더하고 `run_scenarios.py --update`. id가 기존 것과 겹치면 원래 골든을 덮어쓴다(12/11 사고 1건, 지금은 `test_scenario_ids_are_unique`가 막는다).
- 끝나면 `git status --short tests/golden | grep -v '^??'`가 비어 있어야 한다(원래 골든 불변).

## 6. 사용자 선호
- 답은 쉬운 한국어로 짧게. 핵심 먼저, 표 조각만 늘어놓지도 긴 줄글도 쓰지 않는다.
- 마감·시간 이야기로 범위를 줄이지 않는다. 사용자는 끝까지 할 사람이다. 멈추지 말고 이어서 구현한다.
- 커밋·푸시는 사용자가 말할 때만. 작성자 `jomsu1111 <jomsu1111@users.noreply.github.com>`, 메시지 끝에 `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- 비밀번호·API 키·토큰은 저장소에 넣지 않는다. 출처·대체 문구를 지어내지 않는다. 예시에 "빻아서", "가루로 만들어"를 쓰지 않는다.
