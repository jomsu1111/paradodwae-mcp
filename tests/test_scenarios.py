"""시나리오의 필수 문구와 골든 출력이 그대로인지 본다."""

from pathlib import Path

import pytest
import yaml

from scripts.run_scenarios import _expects, _within, run_one

ROOT = Path(__file__).resolve().parent
SCENARIOS = yaml.safe_load((ROOT / "scenarios.yaml").read_text(encoding="utf-8"))["scenarios"]


@pytest.mark.parametrize("sc", SCENARIOS, ids=[s["id"] for s in SCENARIOS])
def test_scenario(sc):
    out = run_one(sc)
    for e in _expects(sc):
        assert e in out, f"{sc['id']}: {e!r} 없음\n{out}"
    assert _within(sc, out)
    golden = ROOT / "golden" / f"{sc['id']}.txt"
    assert golden.exists(), f"골든 없음: scripts/run_scenarios.py --update"
    assert out == golden.read_text(encoding="utf-8")


def test_scenario_ids_are_unique():
    """id가 겹치면 --update가 다른 시나리오의 골든을 덮어쓴다(12/11에 기존 P1~P7을 덮을 뻔함)."""
    import yaml
    from pathlib import Path

    ids = [s["id"] for s in yaml.safe_load((Path(__file__).parent / "scenarios.yaml").read_text(encoding="utf-8"))["scenarios"]]
    assert len(ids) == len(set(ids))


MAX_ONE_ANSWER = 2500  # 한 번 부른 도구의 답 글자 수 상한(카카오톡 화면에서 읽을 수 있게). 넘으면 줄일 곳을 먼저 찾는다


def test_single_answers_stay_short():
    long = []
    for sc in SCENARIOS:
        if "steps" in sc:
            continue
        n = len((ROOT / "golden" / f"{sc['id']}.txt").read_text(encoding="utf-8"))
        if n > MAX_ONE_ANSWER:
            long.append((sc["id"], n))
    assert not long, f"답이 너무 길어요: {long}"
