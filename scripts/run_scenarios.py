"""시나리오를 돌려 골든 출력과 비교하고, 해시 시드를 바꾼 새 프로세스에서도 같은지 본다.

  uv run python scripts/run_scenarios.py            # 비교 + 재실행 일관성(해시 시드 0, 1, 42, 9999)
  uv run python scripts/run_scenarios.py --update   # 골든 다시 쓰기
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SCENARIOS = ROOT / "tests" / "scenarios.yaml"
GOLDEN = ROOT / "tests" / "golden"
SEEDS = ("0", "1", "42", "9999")


def run_one(sc: dict) -> str:
    from paradodwae import check_sale
    from paradodwae.label import make_label
    from paradodwae.tables import load

    if sc["tool"] == "check_sale":
        return check_sale(**sc["args"])
    if sc["tool"] == "make_food_label":
        return make_label(load(), **sc["args"])
    raise ValueError(sc["tool"])


def _all() -> list[dict]:
    return yaml.safe_load(SCENARIOS.read_text(encoding="utf-8"))["scenarios"]


def _digests() -> dict[str, str]:
    return {sc["id"]: hashlib.sha256(run_one(sc).encode()).hexdigest() for sc in _all()}


def main() -> int:
    if "--digests" in sys.argv:
        print(json.dumps(_digests(), sort_keys=True))
        return 0
    if "--update" in sys.argv:
        GOLDEN.mkdir(parents=True, exist_ok=True)
        for sc in _all():
            (GOLDEN / f"{sc['id']}.txt").write_text(run_one(sc), encoding="utf-8")
        print(f"골든 {len(_all())}개를 썼어요")
        return 0

    bad = 0
    for sc in _all():
        out = run_one(sc)
        missing = [e for e in sc["expect"] if e not in out]
        golden = GOLDEN / f"{sc['id']}.txt"
        same = golden.exists() and golden.read_text(encoding="utf-8") == out
        ok = not missing and same and len(out) <= 1900
        bad += not ok
        print(f"{'OK ' if ok else 'BAD'} {sc['id']} {sc['title']} ({len(out)}자)"
              + (f" 빠진 문구 {missing}" if missing else "") + ("" if same else " 골든과 다름"))

    runs = []
    for seed in SEEDS:
        env = dict(os.environ, PYTHONHASHSEED=seed)
        out = subprocess.run([sys.executable, __file__, "--digests"], env=env, cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout
        runs.append(out)
    stable = len(set(runs)) == 1
    print(f"재실행 일관성: 해시 시드 {', '.join(SEEDS)} → {'모두 같음' if stable else '다름!'}")
    return 0 if bad == 0 and stable else 1


if __name__ == "__main__":
    raise SystemExit(main())
