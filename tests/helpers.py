"""마크다운 출력에서 시험할 부분을 꺼낸다."""


def verdict_line(out: str) -> str:
    """제목 줄 "### ❌ 판정: 팔 수 없음"에서 "판정: 팔 수 없음" 부분."""
    line = next(l for l in out.splitlines() if "판정:" in l and l.startswith("###"))
    return line[line.index("판정:"):]


def claims_block(out: str) -> str:
    """"쓰면 안 되는 표현" 문단(없으면 빈 문자열)."""
    for block in out.split("\n\n"):
        if "쓰면 안 되는 표현" in block:
            return block
    return ""
