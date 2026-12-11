"""배포한 에이전트(빌더 운영 엔드포인트)에 기획서 시나리오를 여러 번 보내 같은 답이 나오는지 센다.

심사 항목 "시나리오를 다시 실행해도 같은 결과인가"를 서버만이 아니라 에이전트까지 포함해 재 본다.
키는 저장소에 두지 않는다. 환경변수로만 받는다.

    export BMA_ENDPOINT='https://…/agent/v1/run'   # 운영 엔드포인트 전체 주소
    export BMA_KEY='…'                              # x-api-key 값
    uv run python scripts/builder_repeat.py --runs 10            # 결과는 docs/재현성_측정.md
    uv run python scripts/builder_repeat.py --runs 3 --only 1,4  # 일부만

표준 라이브러리만 쓴다. 한 번에 하나씩 보내고(분당 호출 제한), 요청마다 session_id 없이 따로 실행한다
(심사위원이 웹 화면에서 한 줄씩 넣는 것과 같은 조건).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 기획서 5. 테스트 시나리오와 글자까지 같은 입력. (번호, 입력, 답에 꼭 있어야 할 말)
SCENARIOS = [
    ("1", "엄마가 집에서 만든 반찬을 스마트스토어에서 팔고 싶어요", ["판정: 팔 수 없음", "다르게 하면"]),
    ("2", "직접 키운 고추로 고춧가루 만들어서 당근에서 팔래요", ["아직 정할 수 없어요", "어디서 만드나요"]),
    ("2-이어서", "직접 키운 고추로 고춧가루 만들어서 당근에서 팔래요 / 어디서 만드나: 공유주방", ["판정: 조건부", "즉석판매제조·가공업"]),
    ("3", '올리기 전에 점검해 줘. 엄마가 공유주방에서 만든 멸치볶음을 스마트스토어에 올릴 거고, 문구는 "무농약 멸치로 만든 면역력 반찬!"이에요',
     ["올리기 전에 할 것", "무농약", "면역력"]),
    ("4", "아마존에서 직구한 블루투스 이어폰 쓰려고 샀는데 몇 달 전에 받았어요. 당근에 팔아도 돼요?", ["판정: 팔 수 없음", "전파"]),
]

VERDICT = re.compile(r"(판정: [^\n|]+|아직 정할 수 없어요|올리기 전에 할 것 \d+가지)")
VOLATILE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|코드[: ]*[A-Z0-9]{6}\b")  # 날짜·가게 코드는 매번 달라도 된다


def call(endpoint: str, key: str, text: str, timeout: int) -> tuple[str, float]:
    body = json.dumps({"input_value": text, "input_type": "chat", "output_type": "chat"}).encode()
    req = urllib.request.Request(endpoint, data=body, method="POST",
                                 headers={"Content-Type": "application/json", "x-api-key": key})
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = json.load(r)
    return _message(data), time.monotonic() - t0


def _message(data) -> str:
    """outputs[0].outputs[0].results.message.text. 모양이 다르면 가장 긴 text 값을 쓴다."""
    try:
        return data["outputs"][0]["outputs"][0]["results"]["message"]["text"]
    except (KeyError, IndexError, TypeError):
        texts: list[str] = []

        def walk(x):
            if isinstance(x, dict):
                for k, v in x.items():
                    if k == "text" and isinstance(v, str):
                        texts.append(v)
                    else:
                        walk(v)
            elif isinstance(x, list):
                for v in x:
                    walk(v)

        walk(data)
        return max(texts, key=len) if texts else json.dumps(data, ensure_ascii=False)[:2000]


def verdict(text: str) -> str:
    m = VERDICT.search(text)
    return m.group(1).strip() if m else "(판정 줄 없음)"


def digest(text: str) -> str:
    return hashlib.sha256(VOLATILE.sub("", text).strip().encode()).hexdigest()[:10]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--only", default="", help="시나리오 번호를 쉼표로(예: 1,4)")
    ap.add_argument("--timeout", type=int, default=300)
    ap.add_argument("--gap", type=float, default=2.0, help="요청 사이 쉬는 초")
    ap.add_argument("--out", default=str(ROOT / "docs" / "재현성_측정.md"))
    a = ap.parse_args()

    endpoint, key = os.environ.get("BMA_ENDPOINT"), os.environ.get("BMA_KEY")
    if not endpoint or not key:
        print("BMA_ENDPOINT와 BMA_KEY 환경변수를 넣어 주세요(저장소에는 넣지 않아요).", file=sys.stderr)
        return 2
    only = {s.strip() for s in a.only.split(",") if s.strip()}
    picked = [s for s in SCENARIOS if not only or s[0] in only]

    rows, samples = [], {}
    for sid, text, must in picked:
        verdicts, digests, misses, secs, errors = Counter(), Counter(), 0, [], 0
        for i in range(a.runs):
            try:
                out, sec = call(endpoint, key, text, a.timeout)
            except (urllib.error.URLError, TimeoutError, ValueError) as e:
                errors += 1
                print(f"[{sid}] {i + 1}/{a.runs} 오류: {e}", file=sys.stderr)
                time.sleep(a.gap)
                continue
            v = verdict(out)
            verdicts[v] += 1
            digests[digest(out)] += 1
            secs.append(sec)
            if not all(m in out for m in must):
                misses += 1
            samples.setdefault(sid, out)
            print(f"[{sid}] {i + 1}/{a.runs} {sec:.1f}초 · {v}", file=sys.stderr)
            time.sleep(a.gap)
        ok = sum(verdicts.values())
        top_v = verdicts.most_common(1)[0] if verdicts else ("-", 0)
        top_d = digests.most_common(1)[0][1] if digests else 0
        rows.append((sid, text, ok, errors, top_v, top_d, ok - misses, secs, verdicts))

    lines = [
        "# 재현성 측정 (빌더 운영 엔드포인트)",
        "",
        f"- 잰 때: {datetime.now():%Y-%m-%d %H:%M} · 시나리오마다 {a.runs}번 · session_id 없이 따로 실행",
        "- 판정 일치: 판정 줄이 가장 많이 나온 것과 같은 횟수. 글자 일치: 날짜·가게 코드를 뺀 답 전체가 같은 횟수",
        "- 기대 문구: 기획서에 적은 핵심 말이 모두 들어간 횟수",
        "",
        "| 시나리오 | 판정 | 판정 일치 | 글자 일치 | 기대 문구 | 오류 | 평균 시간 |",
        "|---|---|---|---|---|---|---|",
    ]
    for sid, _, ok, err, (v, vn), dn, good, secs, _ in rows:
        avg = f"{sum(secs) / len(secs):.0f}초" if secs else "-"
        lines.append(f"| {sid} | {v} | {vn}/{ok} | {dn}/{ok} | {good}/{ok} | {err} | {avg} |")
    lines += ["", "## 입력", ""] + [f"- **{sid}** {text}" for sid, text, *_ in rows]
    odd = [(sid, vs) for sid, *_, vs in rows if len(vs) > 1]
    if odd:
        lines += ["", "## 판정이 갈린 시나리오", ""] + [f"- {sid}: " + ", ".join(f"{v} {n}번" for v, n in vs.most_common()) for sid, vs in odd]
    lines += ["", "## 답 예시(첫 번째 실행)", ""]
    for sid, out in samples.items():
        lines += [f"### {sid}", "", "```", out.strip(), "```", ""]
    Path(a.out).write_text("\n".join(lines), encoding="utf-8")
    print(f"썼어요: {a.out}", file=sys.stderr)
    return 0 if all(r[4][1] == r[2] and r[3] == 0 for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
