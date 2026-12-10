"""시나리오의 필수 문구와 골든 출력이 그대로인지 본다."""

from pathlib import Path

import pytest
import yaml

from scripts.run_scenarios import run_one

ROOT = Path(__file__).resolve().parent
SCENARIOS = yaml.safe_load((ROOT / "scenarios.yaml").read_text(encoding="utf-8"))["scenarios"]


@pytest.mark.parametrize("sc", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_scenario(sc):
    out = run_one(sc)
    for e in sc["expect"]:
        assert e in out, f"{sc['id']}: {e!r} 없음\n{out}"
    assert len(out) <= 1900
    golden = ROOT / "golden" / f"{sc['id']}.txt"
    assert golden.exists(), f"골든 없음: scripts/run_scenarios.py --update"
    assert out == golden.read_text(encoding="utf-8")
