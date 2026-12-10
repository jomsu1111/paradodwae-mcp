"""오늘 날짜(한국 시각). 시험에서는 PARADODWAE_TODAY로 고정한다.

slim 이미지에 tzdata가 없을 수 있어 zoneinfo 대신 고정 오프셋(+9)을 쓴다."""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))


def today() -> date:
    fixed = os.environ.get("PARADODWAE_TODAY", "").strip()
    if fixed:
        return date.fromisoformat(fixed)
    return datetime.now(KST).date()
