"""data/laws.csv 초안을 만든다(개발용, 운영 서버는 이 파일을 부르지 않는다).

sources.csv의 법령마다 scripts/law.sh search_law로 현행 공포일·시행일과 '개정 시행예정' 줄을 모은다.
고시·안내처럼 법령 검색에 안 나오는 근거는 건너뛰고 KEEP에 적은 값을 쓴다(행정규칙 조회로 따로 확인한 값).
touches(우리가 인용한 조문이 바뀌는지)는 기존 laws.csv에 적어 둔 값을 지키고, 새 줄은 '미확인'으로 둔다.

  uv run python scripts/collect_laws.py            # data/laws.csv 다시 쓰기
"""

from __future__ import annotations

import csv
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAW_SH = ROOT / "scripts" / "law.sh"
OUT = ROOT / "data" / "laws.csv"
FIELDS = ["law", "status", "promulgated", "effective", "ref", "touches", "note", "checked"]

# 법령 검색에 안 나오는 행정규칙(고시). notes/lawdates_20261210.csv에서 행정규칙 조회로 확인한 값.
KEEP = [
    {"law": "통신판매업 신고 면제 기준에 대한 고시(공정거래위원회)", "status": "현행", "promulgated": "2022-04-05", "effective": "2022-04-05", "ref": ""},
    {"law": "식품등의 표시기준(식품의약품안전처 고시)", "status": "현행", "promulgated": "2025-08-29", "effective": "2025-08-29", "ref": "2100000263558"},
    {"law": "식품등의 표시기준(식품의약품안전처 고시)", "status": "예정", "promulgated": "2026-05-12", "effective": "2028-01-01", "ref": ""},
    {"law": "전자상거래 등에서의 상품 등의 정보제공에 관한 고시(공정거래위원회)", "status": "현행", "promulgated": "2022-08-03", "effective": "2023-01-01", "ref": ""},
    {"law": "주류의 통신판매에 관한 명령위임 고시(국세청)", "status": "현행", "promulgated": "2025-01-01", "effective": "2025-01-01", "ref": ""},
    {"law": "안전확인대상생활화학제품 지정 및 안전·표시기준(기후에너지환경부 고시)", "status": "현행", "promulgated": "2026-09-01", "effective": "2026-09-01", "ref": ""},
]
NOT_LAW = ("광진구청",)  # 지자체 안내 페이지: 법령이 아니라 날짜를 따지지 않는다


def _d(s: str) -> str:
    s = re.sub(r"\D", "", s)
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}"


def search(law: str) -> list[dict]:
    out = subprocess.run([str(LAW_SH), "search_law", f'{{"query":"{law}"}}'], capture_output=True, text=True, timeout=120).stdout
    rows: list[dict] = []
    m = re.search(
        r"\d+\. " + re.escape(law) + r" \[현행\]\s*\n\s*- 법령ID: \S+\s*\n\s*- MST: (\d+)\s*\n\s*- 공포일: (\d{8}) / 시행일: (\d{8})",
        out,
    )
    if not m:
        raise RuntimeError(f"현행을 못 찾음: {law}\n{out[:400]}")
    rows.append({"law": law, "status": "현행", "promulgated": _d(m[2]), "effective": _d(m[3]), "ref": m[1]})
    for p, e, mst in re.findall(
        r"🔜 「" + re.escape(law) + r"」 개정 시행예정 \([^,]+, (\d{4}-\d{2}-\d{2}) 공포[^,]*, 시행 (\d{4}-\d{2}-\d{2})\) — 시행예정본 조문: get_law_text\(mst=\"(\d+)\"",
        out,
    ):
        rows.append({"law": law, "status": "예정", "promulgated": p, "effective": e, "ref": mst})
    return rows


def main() -> int:
    with open(ROOT / "data" / "sources.csv", encoding="utf-8", newline="") as f:
        laws = list(dict.fromkeys(r["law"] for r in csv.DictReader(f)))
    keep_names = {k["law"] for k in KEEP}
    targets = [l for l in laws if l not in keep_names and not l.startswith(NOT_LAW)]
    old = {}
    if OUT.exists():
        with open(OUT, encoding="utf-8", newline="") as f:
            old = {(r["law"], r["status"], r["effective"]): r for r in csv.DictReader(f)}
    with ThreadPoolExecutor(6) as ex:
        found = list(ex.map(search, targets))
    today = date.today().isoformat()
    rows = []
    for r in [x for group in found for x in group] + KEEP:
        prev = old.get((r["law"], r["status"], r["effective"]), {})
        rows.append({
            **r,
            "touches": prev.get("touches") or ("" if r["status"] == "현행" else "미확인"),
            "note": prev.get("note", ""),
            "checked": prev.get("checked") or today,
        })
    order = {l: i for i, l in enumerate(laws)}
    rows.sort(key=lambda r: (order.get(r["law"], 999), r["status"] != "현행", r["effective"]))
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)}줄 ({sum(r['status'] == '예정' for r in rows)}줄 예정) → {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
