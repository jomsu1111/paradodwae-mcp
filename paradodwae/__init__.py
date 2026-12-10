"""팔아도돼 — 온라인 판매 가능 여부 규칙표 판정."""

from __future__ import annotations

from .engine import decide
from .formatting import render
from .parse import parse
from .tables import load


def check_sale(message: str = "", **fields) -> str:
    t = load()
    return render(t, decide(t, parse(t, message, **fields)))
