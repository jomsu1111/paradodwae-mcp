"""시나리오를 돌려 골든 출력과 비교하고, 해시 시드를 바꾼 새 프로세스에서도 같은지 본다.

  uv run python scripts/run_scenarios.py            # 비교 + 재실행 일관성(해시 시드 0, 1, 42, 9999)
  uv run python scripts/run_scenarios.py --update   # 골든 다시 쓰기
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
SCENARIOS = ROOT / "tests" / "scenarios.yaml"
GOLDEN = ROOT / "tests" / "golden"
SEEDS = ("0", "1", "42", "9999")


LIMIT = {"check_store": 4000, "save_store": 4000, "guide_step": 3000, "check_before_upload": 3000}
CODE = re.compile(r"가게 코드 \*\*([A-Z2-9]{6})\*\*")


def limit(sc: dict) -> int:
    tools = [s["tool"] for s in sc.get("steps", [sc])]
    return max(LIMIT.get(tool, 1900) for tool in tools)


def _call(tool: str, args: dict) -> str:
    from paradodwae import check_sale, storecheck
    from paradodwae.listing import check_listing
    from paradodwae.label import make_label
    from paradodwae.tables import load

    if tool == "check_sale":
        return check_sale(**args)
    if tool == "make_food_label":
        return make_label(load(), **args)
    if tool == "check_listing":
        return check_listing(load(), **args)
    if tool == "make_product_notice":
        from paradodwae.notice import make_notice

        return make_notice(load(), **args)
    if tool == "make_product_label":
        from paradodwae.pkglabel import make_product_label

        return make_product_label(load(), **args)
    if tool in ("save_store", "check_store", "delete_store"):
        return getattr(storecheck, tool)(load(), **args)
    if tool == "check_before_upload":
        from paradodwae.ready import check_before_upload

        return check_before_upload(load(), **args)
    if tool == "guide_step":
        from paradodwae.guide import guide_step

        return guide_step(load(), **args)
    raise ValueError(tool)


def run_one(sc: dict) -> str:
    """steps가 있으면 새 DB에서 단계를 차례로 부르고, 앞 단계가 준 가게 코드를 {code}에 넣는다.
    단계 출력은 '<<< 단계 N: 도구 >>>'로 이어 한 글로 만든다."""
    from paradodwae import store

    keys = ("PARADODWAE_DB", "PARADODWAE_TODAY", "PARADODWAE_CODE_SEED")
    saved = {k: os.environ.get(k) for k in keys}
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["PARADODWAE_DB"] = str(Path(tmp) / "store.db")
        os.environ["PARADODWAE_CODE_SEED"] = "7"
        store.reset_guard()
        try:
            if "steps" not in sc:
                os.environ["PARADODWAE_TODAY"] = str(sc.get("today", "2026-12-10"))
                return _call(sc["tool"], sc["args"])
            outs, code = [], ""
            for i, step in enumerate(sc["steps"], 1):
                os.environ["PARADODWAE_TODAY"] = str(step.get("today", "2026-12-10"))
                args = {k: str(v).replace("{code}", code) for k, v in step["args"].items()}
                out = _call(step["tool"], args)
                m = CODE.search(out)
                code = m.group(1) if m and not code else code
                outs.append(f"<<< 단계 {i}: {step['tool']} >>>\n\n{out}")
            return "\n\n".join(outs)
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


def _expects(sc: dict) -> list[str]:
    if "steps" in sc:
        return [e for step in sc["steps"] for e in step.get("expect", [])]
    return sc["expect"]


def _within(sc: dict, out: str) -> bool:
    """단계마다 도구 한도 이하."""
    if "steps" not in sc:
        return len(out) <= limit(sc)
    parts = re.split(r"<<< 단계 \d+: \w+ >>>\n\n", out)[1:]
    return all(len(p.rstrip("\n")) <= LIMIT.get(s["tool"], 1900) for p, s in zip(parts, sc["steps"]))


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
        missing = [e for e in _expects(sc) if e not in out]
        golden = GOLDEN / f"{sc['id']}.txt"
        same = golden.exists() and golden.read_text(encoding="utf-8") == out
        ok = not missing and same and _within(sc, out)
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
