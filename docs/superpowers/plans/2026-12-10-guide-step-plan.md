# 구현 계획: 할 일 하나씩 안내 (`guide_step`, 9번째 도구)

- 근거 설계: `docs/superpowers/specs/2026-12-10-step-guide-design.md`(사용자 승인 2026-12-10). 이 계획은 그 문서의 "구현자가 정한다" 부분을 정한다.
- 범위: 코드·칸 구조·로딩·검사·시험. 반찬 할 일의 `how`·`where` **내용(출처 조사)은 다른 세션이 맡는다** — 이 계획은 칸이 비어도 돌아가게 만들고, 채우는 일은 하지 않는다.
- 시작 전: `git status --short`. `data/steps.yaml`·`data/rules.yaml`·`paradodwae/tables.py`에 항목 O(커밋 전) 변경이 있다. 되돌리지 말고 그 위에서 작업한다. HANDOFF_다음.md 2-1절 질문(③ `E_JUKSEOK`에 `SELF_QUALITY_JUKSEOK`)의 답이 나중에 반영되면 새 시나리오 J* 골든도 함께 다시 쓴다.

## 1. 목표 (확인할 수 있는 끝 상태)

1. MCP 도구 9개. 새 도구 `guide_step(code, item="", action="next", step="")`이 `start`/`next`/`done`/`undo`/`stuck`을 처리한다.
2. 안내 목록의 할 일 ID와 순서가 같은 물건의 `check_sale` "📋 할 일 순서"와 **정확히 같다**(같은 함수에서 나온다).
3. 진행은 가게 DB 새 표 `progress`에 할 일 ID·완료일만 저장된다. 원문·연락처는 저장하지 않는다. 기존 DB 파일(새 표 없음)에서 그대로 동작한다.
4. 사실이 바뀌어도(공유주방 → 영업장) 같은 할 일 ID는 완료로 남는다. `scope: 가게` 할 일은 가게의 모든 물건에서 완료로 보인다.
5. 가게 삭제·30일 정리 시 `progress`도 지워진다. 물건 하나 삭제 시 그 물건 기록만 지워지고 가게 단위 기록은 남는다.
6. `steps.yaml` 새 칸 `how`·`where`·`gives`·`after`·`after_sources`·`alt_facts`·`check`·`scope`가 로딩되고 `tables.check()`가 ID 존재·순환·출처 ID·확인일 모양·근거 없는 숫자를 잡는다. 새 칸이 하나도 없어도 모든 할 일이 안내된다(기존 `detail` + 규칙 문의처).
7. **기존 8개 도구 출력 0글자 변경**: `git status --short tests/golden | grep -v '^??'`에 지금 이미 `M`인 비원래 골든(E13, V1~V4, V7, V8) 외에 새 줄이 없다. 새 골든은 `??`로만 나온다.
8. `uv run pytest -q` 전부 통과(339 + 새 시험), `uv run python scripts/run_scenarios.py` 전부 OK + "해시 시드 0, 1, 42, 9999 → 모두 같음".
9. 결정론: 출력에 오늘 날짜·시각·난수가 없다. 날짜는 저장된 `done_on`만 나온다.

## 2. 결정 (고른 것 / 뺀 것)

| 결정 | 고른 것 | 뺀 것과 이유 |
|---|---|---|
| 모듈 | 새 `paradodwae/guide.py`(계산 + 출력). 저장은 `store.py`, 표는 `tables.py`, 대안 계산은 `engine.py` | `storecheck.py`에 넣기: 이미 434줄, 가게 점검과 책임이 다르다 |
| 할 일 목록 | `storecheck.analyze_stored(t, it)` → `res.outcome.fired` → `formatting._steps(t, fired)` | 목록을 DB에 저장: 규칙표·사실이 바뀌면 틀린 목록이 남는다(설계 6.2) |
| 목록에 넣는 조건 | `res.kind=="decided"`이고 판정이 팔 수 있음·조건부일 때만, `res.maybe`의 할 일은 빼기 | `render()`가 정확히 이 조건으로 할 일을 보인다. 같게 해야 2번 목표가 선다 |
| `after` | 정렬에만 씀("지금 할 수 있는 단계"를 앞에). `done`은 막지 않음. 목록에 없는 선행 단계는 끝난 것으로 침 | 막는 조건: 설계 6.3이 근거 없는 단정이라고 뺌 |
| "서류를 쓰는 단계" | `gives`한 단계를 `after`에 둔 현재 목록의 단계 | 단계별 `needs` 칸 추가: 요청된 칸 목록에 없고 `after`와 중복 |
| 단계 지정 | `step`에 번호(현재 목록 위치) · 할 일 ID · 제목(공백 무시 일치) · 제목 안에 든 유일한 부분 문자열. 못 찾거나 여럿이면 번호 목록과 함께 되묻기 | 설계의 `message` 인자로 자유문 짐작: 비결정적 오인 위험. 에이전트가 `step`을 채운다 |
| `action` 기본값 | `next`. `start`는 `next`와 같다. 모르는 값이면 쓰는 법 안내 | — |
| 안내가 점검일을 바꾸나 | `used_on`만 갱신(새 `store.touch`). `mark_checked`는 부르지 않음 | `mark_checked`를 부르면 다음 `check_store`의 "지난 점검(…) 뒤 바뀐 법" 날짜가 바뀐다(기존 도구 동작 변경) |
| 가게 단위(`scope: 가게`) | `HEALTH_CHECK`, `BIZ_REG`, `BIZ_REG_FARM`, `ESCROW_CERT`, `ECOM_REPORT`. `progress.item=''` | `HYG_EDU`는 **물건 단위로 둔다**: 식품위생교육은 업종별(즉석판매 vs 제조·가공업)이라 한 물건의 완료가 다른 업종 물건에 통한다고 근거 없이 말하게 된다. 설계의 "애매하면 물건 단위" 규칙을 따름(열린 질문 6-1) |
| `stuck` 대안 | `alt_facts`(없으면 분류의 `contrast`)의 다른 값마다 `decide_facts`를 다시 돌려, 판정이 지금보다 무겁지 않은 길을 모두(최대 4개) 보임. 각 줄에 "이 단계 없음/그대로" | `_alternative`처럼 가장 가벼운 하나만: 같은 판정인 "점포를 얻으면"(공유주방이 비쌀 때 정답)이 빠진다 |
| `_alternative` 재사용 | `engine._variants()`로 값 바꾸기 루프를 뽑아 `_alternative`와 `guide.stuck`이 같이 씀 | 루프 복제: 같은 규칙을 두 군데에서 고치게 된다. 동작 보존은 골든 146개가 검증 |
| 근거 없는 값 차단 | 표 검사에서 막는다(`where`/`check`는 출처 ID·확인일 필수, `how`의 숫자+단위는 출처 발췌에 있어야 함). 출력 코드는 표에 있는 것만 씀 | 출력 시 걸러내기: 조용히 빠지면 데이터 실수를 못 본다 |
| 길이 | 최대 3,000자, 넘치면 단계적으로 줄임(5절) | 1,900자: 9단계 + 링크면 넘친다 |

## 3. 파일별 변경

### 3.1 `paradodwae/tables.py`
- 새 dataclass:
  ```python
  @dataclass(frozen=True)
  class Link:
      name: str; url: str; checked: str; source: str   # source = sources.csv의 출처 ID
  ```
- `Step`에 기본값 있는 칸 추가(기존 생성자 호환):
  `how: str = ""`, `how_sources: tuple[str,...] = ()`, `where: tuple[Link,...] = ()`, `gives: tuple[str,...] = ()`,
  `after: tuple[str,...] = ()`, `after_sources: tuple[str,...] = ()`, `alt_facts: tuple[str,...] = ()`,
  `check: tuple[Link,...] = ()`, `scope: str = "물건"`.
- `_load()`의 steps 읽기: `_links(v.get("where"))`, `_links(v.get("check"))`(각 항목 `{name, url, checked, source}`), `scope=v.get("scope", "물건")`, 나머지는 `_tuple`.
- `check()`의 할 일 루프에 더할 검사(오류 문구는 기존 `step {id}: …` 모양):
  - `after`·`gives`(→ `t.docs`)·`alt_facts`(→ `t.facts`)·`after_sources`·`how_sources`·`Link.source`(→ `t.sources`) ID 존재. 자기 자신을 `after`에 두면 오류.
  - `after` 순환: 새 함수 `_after_cycles(steps) -> list[str]`(ID 정렬 순서로 DFS, 순환 경로를 `A→B→A`로 보고).
  - `Link`: `url`이 `https://`/`http://`로 시작, `checked`가 `YYYY-MM-DD`, `name` 비지 않음.
  - `scope`는 `가게`/`물건`만.
  - `after`가 있으면 `after_sources`도 있어야 함(근거 없는 선후관계 금지).
  - `how`에 `\d[\d,.]*\s*(원|만원|시간|분|일|주|개월|년)` 패턴이 있으면, 그 글자(공백 제거)가 `how_sources or sources`의 발췌 중 하나에 있어야 함. 비용·기간을 근거 없이 쓰지 못하게 한다.
  - `storecheck.SELLER_STEPS`는 모두 `scope: 가게` (시험에서 확인, `check()`에는 넣지 않음 — 순환 import 방지).

### 3.2 `paradodwae/store.py`
- `_connect()`에 `CREATE TABLE IF NOT EXISTS progress(key TEXT, item TEXT, step TEXT, done_on TEXT, PRIMARY KEY(key, item, step))`. 기존 표·열은 그대로(기존 DB 호환, 마이그레이션 없음).
- `_purge`: 지우는 가게 키마다 `DELETE FROM progress WHERE key=?` 추가.
- `delete`: 가게 전체면 `progress` 전부, 물건 하나면 지워진 물건의 **저장된 이름 그대로**(`_same`으로 찾은 `StoredItem.name`)로 `DELETE FROM progress WHERE key=? AND item=?`. `item=''`(가게 단위)은 남김.
- `create_store`: 새 키로 `DELETE FROM progress WHERE key=?`(혹시 남은 고아 기록 방어).
- 새 함수(모두 `_connect`/`with con`/`sqlite3.Error → StoreError` 기존 패턴):
  ```python
  def read_progress(key: str) -> dict[tuple[str, str], str]          # (item, step) → done_on
  def mark_done(key: str, item: str, step: str, today: date) -> tuple[bool, str]
      # INSERT OR IGNORE. (새로 적었나, 저장된 done_on). 이미 있으면 첫 날짜 유지 → 같은 입력 같은 글자
  def unmark(key: str, item: str, step: str, today: date) -> bool    # 지운 줄이 있으면 True
  def touch(key: str, today: date) -> None                            # used_on만 갱신
  ```
  `mark_done`·`unmark`도 `used_on`을 갱신한다. 추측 막기는 진입점 `load_store`가 이미 한다.
- 물건 이름 저장: `progress.item`에는 `StoredItem.name`(가게에 저장된 이름)을 쓴다. 비교는 Python에서 `_same`.

### 3.3 `paradodwae/engine.py`
- `_alternative`의 값 바꾸기 루프를 뽑는다:
  ```python
  def _variants(t, category, facts: dict[str, str], fact: str, wording) -> list[tuple[str, Result]]:
      """fact의 다른 값마다 (값, decide_facts 결과). 지금 값은 빼고 domain 순서."""
  ```
  `_alternative`는 `_variants`를 돌며 기존과 같은 규칙(엄격히 더 가벼운 것 중 가장 가벼운 것, 같으면 먼저 나온 값)으로 고른다. 바뀌는 글자가 없어야 하므로 이 단계 직후 골든 전체를 돌린다.

### 3.4 `paradodwae/guide.py` (새 모듈)
순수 계산과 출력, 도구 진입점을 나눈다.
```python
ACTIONS = ("start", "next", "done", "undo", "stuck")
MAX_CHARS = 3000

@dataclass
class Plan:                       # 한 물건의 안내 상태(계산 결과, 저장 안 함)
    item: str                     # 저장된 물건 이름
    res: Result; parsed: Parsed
    steps: list[str]              # 할 일 ID, check_sale 순서
    done: dict[str, str]          # 할 일 ID → done_on (목록에 있는 것만)
    ready: list[str]; later: list[str]   # 안 끝낸 것: after가 다 끝난 것 / 나머지 (둘 다 steps 순서)

def step_ids(t, res) -> list[str]                       # 2절 조건 + formatting._steps
def done_for(t, item, progress) -> dict[str, str]       # scope에 따라 (item, id) 또는 ('', id)
def plan_for(t, it: StoredItem, progress) -> Plan       # analyze_stored → step_ids → done_for → ready/later
def find_step(t, plan, text) -> str | None | list[str]  # 번호·ID·제목·유일 부분 문자열. 여럿이면 후보 목록
def stuck_paths(t, plan, sid) -> list[tuple[str, Outcome, bool]]
    # (phrase, 결과, 이 단계가 빠지나). facts = alt_facts or [contrast], relevant_facts에 있는 것만,
    # engine._variants로 돌려 decided이고 SEVERITY ≤ 지금인 것, alt_facts 순서·domain 순서, 최대 4개
def render_plan(t, plan, code, head: str | None) -> str
def guide_step(t, code="", item="", action="next", step="") -> str   # 도구 진입점
```
- `guide_step` 흐름: `normalize_code` → 없으면 `storecheck.bad_code`. `store.load_store`(Locked → `storecheck.locked`, None → `storecheck.not_found`, StoreError → 고정 문구) → 물건 고르기(`item` 비고 물건 1개면 그것, 아니면 `_same`; 못 찾으면 저장된 이름 목록과 함께 되묻기) → `read_progress` → `plan_for` → action 처리 → `touch`(start/next/stuck) → 출력. 오늘 날짜는 `clock.today()`로만 얻고 `mark_done`에만 넘긴다.
- 판정이 할 일을 못 만드는 경우(설계 6.2):
  - `ask`/`confirm`/`no_item`: `storecheck._item_lines(t, name, p, res, [], code, 0)`를 그대로 써서 질문과 "답은 … 처럼 보내 주세요"를 보이고 "답을 저장하면 안내를 시작해요".
  - `not_implemented`·`판정 불가`: 이유 + 문의처(`formatting._contacts`).
  - `팔 수 없음`: 이유 + `res.alt`가 있으면 기존 문구 `**💡 다르게 하면:** {phrase} → {_outcome_short(alt)}` + `"그 길로 바꾸려면 \"가게 코드 X, 반찬은 공유주방에서 만들어요\"처럼 저장해 주세요"`. 예시 문장은 `t.facts[contrast].phrases`·`example_value`에서 만든다(지어낸 값 없음).
- 할 일 한 개 그리기(`_step_block`): 제목 + (`how` 있으면 `how`, 없으면 `formatting._step_detail(step, parsed)`), `where` 각 `[name](url) (확인 checked)`, `gives` → `"끝나면: {docs 이름} → {n}. {그 서류를 쓰는 단계 제목}"`, `check` → `"스스로 확인: [name](url) (확인 checked)"`. `how`·`where`가 없으면 그 단계를 담은 규칙들(`fired` 중 `sid in r.steps`)의 문의처를 `"문의: 이름(전화)"`로. 출력하는 URL은 `where`/`check`/`sources.csv`의 것뿐이다.

### 3.5 `main.py`
- `@mcp.tool(structured_output=False)` `async def guide_step(code: str, item: str = "", action: str = "next", step: str = "") -> str`, docstring에 언제 부르는지·action 뜻·"완료는 사용자 말로만"을 적는다. 기존 도구 정의·설명은 그대로.

### 3.6 그 밖
- `scripts/run_scenarios.py`: `_call`에 `guide_step` → `guide.guide_step(load(), **args)`, `LIMIT["guide_step"] = 3000`.
- `tests/test_mcp_http.py`: `TOOLS`에 `guide_step`.
- `prompts/agent_prompt.md`: 도구 9개로 고침, [도구 고르기]에 "가게 코드와 이어서·다음·~끝났어요·막혔어요·잘못 눌렀어요 → guide_step"을 1번(삭제)과 2번(저장) 다음에 넣는다. 말 → action 표(설계 6.5), `step`에는 번호나 제목, check_sale 결과가 조건부·할 일 있음·팔 수 없음(대안 있음)이면 끝에 "하나씩 안내해 드릴까요?" 한 줄, 코드가 없으면 저장 동의부터. `test_agent_prompt_names_every_tool`이 이름을 확인한다.
- `data/steps.yaml`: 아래 4절의 구조 칸만(`how`·`where`는 조사 세션이 채움). 파일 첫 줄 주석에 새 칸 설명 추가.
- `README.md`·`HANDOFF_다음.md`: 도구 9개, 새 시험 수.

## 4. `steps.yaml` 칸 모양과 1차 데이터

```yaml
REPORT_JUKSEOK:
  title: …            # 기존 그대로
  detail: …
  sources: […]
  how: 업종 신고서와 구비서류를 들고 구청 위생과에 신고해요.   # 선택. 숫자+단위는 발췌에 있어야 함
  how_sources: [GWANGJIN_JUKSEOK]                            # 선택(없으면 sources로 검사)
  where:                                                     # 선택
    - {name: …, url: https://…, checked: 2026-12-10, source: GWANGJIN_JUKSEOK}
  gives: [DOC_…]                                             # 선택, docs: 의 ID
  after: [HYG_EDU, HEALTH_CHECK, FACILITY_SHARED_OR_SHOP]
  after_sources: [GWANGJIN_JUKSEOK]                          # after가 있으면 필수
  alt_facts: [workplace]
  check: []                                                  # where와 같은 모양
  scope: 물건                                                # 기본값, 가게면 적음
```
1차로 이 계획에서 넣는 것(모두 이미 표에 있는 출처로 읽힘, `how`·`where` 제외):
- `HYG_EDU.gives: [DOC_HYG_CERT]`, `HEALTH_CHECK.gives: [DOC_HEALTH]`, `FACILITY_SHARED_OR_SHOP.gives: [DOC_LEASE]`, `REPORT_JUKSEOK.after: [HYG_EDU, HEALTH_CHECK, FACILITY_SHARED_OR_SHOP]` + `after_sources: [GWANGJIN_JUKSEOK]`(발췌의 구비서류 목록).
- `ECOM_REPORT.after: [BIZ_REG, ESCROW_CERT]` + `after_sources: [ECOM_ENF13]`(신고서 첨부·확인 서류).
- `FACILITY_SHARED_OR_SHOP.alt_facts: [workplace]`.
- `scope: 가게`: `HEALTH_CHECK`, `BIZ_REG`, `BIZ_REG_FARM`, `ESCROW_CERT`, `ECOM_REPORT`.
- `BIZ_REG.after: [REPORT_JUKSEOK]`(신고증 사본이 사업자등록 서류)는 넣지 않는다: 지금 표에 그 근거 발췌가 없다. 조사 세션이 근거를 더하면 그때.

## 5. 출력 모양 (기존 `formatting.py` 스타일: `###` 제목, `**굵은 소제목**`, 번호 목록, `---` 아래 꼬리)

```
### 🧭 반찬 — 할 일 안내 (2/9 끝냄)
⚠️ 조건부 — 만들어서 먹을 사람에게 직접 팔려면 즉석판매제조·가공업 신고가 필요해요

**✅ 끝낸 단계:** 1. 식품위생교육 받기(2026-12-10) · 2. 건강진단(보건증) 받기(2026-12-10, 가게 공통)

**👉 지금 할 수 있는 단계**
3. **만들 곳 마련하기** — {how 또는 detail}
   - 어디서: [이름](url) (확인 2026-12-10)          ← where 있을 때만
   - 끝나면: 임대차계약서(공유주방 이용 계약 포함) → 4. 구청 위생과에 즉석판매제조·가공업 신고
   - 문의: 관할 시·군·구청 위생과                    ← how·where 없을 때
5. **사업자등록** — …

**⏭️ 그다음:** 4. 구청 위생과에 즉석판매제조·가공업 신고 · 6. 통신판매업 신고 · …

끝나면 "가게 코드 K7M2QX, 반찬 3번 끝났어요"처럼 알려 주세요. 막히면 "3번이 막혀요"라고 해 주세요.

---

가게 코드 K7M2QX · 완료는 말씀하신 대로 적어요(서버가 확인하지 않아요) · 규칙표 2026-12-10판 · 법률 자문이 아니에요. 표의 근거까지만 말해요.
```
- 머리줄: `done` → `"✅ 3. 만들 곳 마련하기 — 끝냈다고 적었어요(2026-12-12)"`, 이미 끝난 것 → `"이미 끝낸 단계예요(2026-12-10)"`, `undo` → `"↩️ 3. … 완료를 되돌렸어요"`, 가게 단위면 `(가게 공통)`을 붙인다. 모두 끝나면 `"🎉 할 일 9개를 모두 끝냈다고 적었어요"` + `"법이 바뀌었는지는 \"가게 코드 X 점검해 줘\"로 볼 수 있어요"`.
- `stuck` 블록: `**🚧 3. 만들 곳 마련하기가 막히면 — 다르게 하면:**` + `- 따로 얻은 가게·작업장에서 만들면 → ⚠️ 조건부 — {reason} · 이 단계는 그대로` 줄들 + `바꾸려면 "가게 코드 X, 반찬은 …"처럼 저장해 주세요`. 없으면 `"표에서 이 단계를 피할 길을 찾지 못했어요"` + 그 단계 규칙의 문의처. 지금보다 무거운 판정(집 주방 → 팔 수 없음)은 보이지 않는다.
- 줄이기 순서(넘칠 때): ① "그다음"을 개수만 ② "지금 할 수 있는 단계" 3개까지 ③ `check` 줄 ④ `how` 대신 제목만, 그래도 넘치면 `…`로 자름(`render_check`와 같은 방식).
- 날짜는 `done_on`만. 머리줄에 오늘 날짜를 쓰지 않는다(같은 상태면 다른 날에도 같은 글자).

## 6. 시험

### 6.1 단위 — 새 `tests/test_guide.py` (conftest가 DB·날짜·시드를 고정)
1. `test_step_ids_match_check_sale`: 공유주방 반찬을 저장 → 안내 목록 제목 순서가 `check_sale(S2 문장)`의 "📋 할 일 순서" 제목 순서와 같다.
2. `test_after_sorts_but_never_blocks`: REPORT_JUKSEOK는 선행 미완료면 "그다음"에 있고, `done` 하면 거부 없이 저장된다.
3. `test_after_missing_from_list_counts_as_done`: `dataclasses.replace`로 목록에 없는 ID를 `after`로 준 표에서 ready에 든다.
4. `test_done_idempotent_and_undo`: 같은 단계 `done` 두 번 → 첫 날짜 유지(날짜를 `monkeypatch.setenv("PARADODWAE_TODAY", …)`로 바꿔도). `undo` 뒤 다시 미완료.
5. `test_done_survives_fact_change`: HYG_EDU 완료 → `save_store`로 workplace를 영업장으로 → `next`에서 여전히 완료.
6. `test_store_scope_shared_across_items`: 반찬에서 BIZ_REG 완료 → 같은 가게 김치 안내에서 완료, HYG_EDU는 김치에서 미완료.
7. `test_delete_item_keeps_store_scope` / `test_delete_store_removes_progress` / `test_purge_removes_progress`(30일 뒤, `test_30_day_purge`와 같은 날짜 방식) — DB를 직접 열어 `progress` 줄 확인.
8. `test_old_db_without_progress_table`: 옛 스키마(stores·items만)로 DB를 만들고 행을 넣은 뒤 `guide_step` 동작.
9. `test_empty_fields_fall_back`: `how`·`where` 없는 단계는 `detail`과 문의처가 나온다.
10. `test_output_urls_are_sourced`: 모든 할 일에 대해 출력 속 URL이 `where`/`check`/`sources.csv` URL 집합 안에 있다.
11. `test_stuck_shows_paths` / `test_stuck_no_path_message` / `test_stuck_hides_heavier_verdict`.
12. `test_not_sellable_shows_alternative`(집 주방 반찬) / `test_ask_shows_question`(어디서 만드는지 모르는 고춧가루).
13. `test_step_matching`: 번호·ID·제목·부분 문자열·모호함(후보 목록)·없음.
14. `test_errors`: 코드 모양, 못 찾음, 잠김, 물건 여럿인데 `item` 없음, 모르는 action.
15. `test_no_today_in_output`: 완료 없는 안내 출력에 `PARADODWAE_TODAY` 날짜가 없다.
16. `test_alternative_unchanged`: `_variants` 리팩터 뒤 S1의 `res.alt`가 그대로(골든이 최종 확인).

### 6.2 표 검사 — `tests/test_tables.py`에 추가
- 고장 난 `Step`을 `dataclasses.replace(load(), steps=…)`로 넣어 `check()`가 잡는지: 순환(`A→B→A`), 모르는 `after`/`gives`/`alt_facts`/출처 ID, `checked` 모양, `after` 있는데 `after_sources` 없음, 근거 없는 "3시간"이 든 `how`, 잘못된 `scope`.
- `test_seller_steps_are_store_scope`: `storecheck.SELLER_STEPS`가 모두 `scope == "가게"`.

### 6.3 상태 있는 시나리오 — `tests/scenarios.yaml`에 새 id (J는 비어 있음)
- **J1** 반찬 안내 전 과정: `save_store`(공유주방 반찬 택배, 12-10) → `guide_step start` → `done step "1"` → `done step "건강진단(보건증) 받기"` → `next`(today 2026-12-14, 완료일은 12-10 그대로) → `stuck step "만들 곳 마련하기"` → `save_store code, "반찬 | 조리식품 | 반찬은 따로 얻은 가게에서 만들어요"` → `next`(위생교육 완료 유지, "2/9") → `delete_store` → `guide_step next` → "찾지 못했어요".
- **J2** 집 주방 반찬 저장 → `start` → 팔 수 없음 + 💡 다르게 하면 + 저장 예시.
- **J3** 반찬·김치 저장 → 반찬 `done` 사업자등록 → 김치 `next`(가게 공통 완료) → `undo` → 김치 `next`(미완료).
- 각 단계 `expect`에 핵심 문구. 단계별 3,000자 이하는 `_within`이 본다.

### 6.4 확인 명령 (단계마다)
```
uv run pytest -q
uv run python scripts/run_scenarios.py            # 새 J*는 --update 전까지 "골든 없음"
uv run python scripts/run_scenarios.py --update   # J* 추가 단계에서만
git status --short tests/golden | grep -v '^??'   # E13 V1 V2 V3 V4 V7 V8 외 줄이 있으면 버그
```

## 7. 구현 순서 (각 단계 끝에 6.4를 돌린다)

1. **표 구조**: `tables.py` `Link`·`Step` 칸·로딩·`check()` 검사 + 6.2 시험. 데이터는 안 건드림 → 기존 출력 불변.
2. **저장**: `store.py` `progress` 표·`read_progress`/`mark_done`/`unmark`/`touch`·purge/delete/create 연동 + 6.1의 7·8번.
3. **엔진 리팩터**: `engine._variants` 추출, `_alternative`가 사용 → 골든 146개 불변 확인.
4. **안내 계산**: `guide.py`의 `step_ids`/`done_for`/`plan_for`/`find_step`/`stuck_paths` + 6.1의 1~6·11·13번(출력 문자열 대신 `Plan` 값으로 시험).
5. **안내 출력·도구**: `render_plan`·`guide_step`·`main.py`·`run_scenarios._call`·`test_mcp_http.TOOLS` + 6.1 나머지.
6. **1차 데이터**: 4절의 `gives`·`after`·`after_sources`·`alt_facts`·`scope`. `tables.check()` 통과, 기존 골든 불변(이 칸들은 기존 출력이 읽지 않음).
7. **시나리오**: J1~J3 추가 → `--update` → `git status`로 새 파일만 `??`인지.
8. **프롬프트·문서**: `agent_prompt.md`, README, HANDOFF_다음.md.
9. (다른 세션) `how`·`where` 내용이 오면 넣고 `check()` 통과 → J1 골든만 다시 쓰기, 다른 골든 불변 확인.

## 8. 위험과 열린 질문

1. **(사용자 확인) `HYG_EDU` 범위.** 설계는 가게 단위를 예로 들었지만 위생교육은 업종별이라 물건 단위로 둔다. 같은 업종 물건끼리 두 번 안내되는 불편이 생긴다. 근거(같은 업종이면 다시 안 받아도 된다는 조문)가 오면 `scope: 가게`로 바꾸거나 "같은 업종일 때만" 규칙을 따로 설계한다.
2. **(사용자 확인) 출시 시점.** 1.1.0(12/12 13:00 검수)에 넣을지. 넣으면 빌더에서 9번째 도구를 켜고 프롬프트를 다시 붙인다.
3. **HANDOFF 2-1 ③ 승인 시** `E_JUKSEOK` 할 일이 바뀌어 J1·J3 골든과 "n/9" 숫자가 바뀐다(정상). 진행 기록은 ID라 그대로 맞다.
4. **`scope` 값을 나중에 바꾸면** 이미 저장된 기록이 다른 키(`''` vs 물건 이름)에 있어 안 보인다. 30일 보관이라 영향이 작지만, 바꿀 때 HANDOFF에 적는다.
5. **물건 이름을 바꿔 다시 저장**하면 다른 물건으로 보여 물건 단위 기록이 안 이어진다(기존 `_same` 규칙과 같음).
6. **`stuck` 결과가 빈약할 수 있다**: 조리식품은 판정에 쓰는 사실이 적어 `source` 같은 값은 바꿔도 결과가 같다(`relevant_facts`에 없는 사실은 걸러짐). 분류를 바꾸는 길("받아서 팔면")은 이번 범위 밖.
7. **`how`의 숫자 검사**는 숫자+단위 패턴만 본다. "몇 시간" 같은 말은 못 잡으므로 `how`를 채우는 세션이 사람 눈으로도 확인한다.
8. 서버 재시작 시 DB가 사라지는 한계는 가게 저장과 같다(별도 볼륨 없음).
