"""올리기 전 점검: 이 물건을 이 앱에 이 문구로 올려도 되는지(앱 자체 정책 + 광고 문구).

법으로 팔 수 있는지는 check_sale이 한다. 여기서는 판정을 바꾸지 않고, 앱 정책과 문구만 본다."""

from __future__ import annotations

from . import market
from .adcopy import check_ad_copy
from .formatting import RULE, _footer
from .parse import parse, resolve_category
from .tables import Tables


def check_listing(t: Tables, platform: str = "", copy: str = "", message: str = "", item: str = "",
                  category: str = "", certs: str = "") -> str:
    platform, copy = (platform or "").strip(), (copy or "").strip()
    if not platform and not copy:
        return (
            "### ❓ 올리기 전 점검: 어디에 무엇을 올리는지 알려 주세요\n"
            "올릴 앱(예: 당근, 쿠팡)과 상품 페이지 문구 중 하나 이상을 보내 주세요. "
            '예: "수제 비누 당근에 올려도 돼요? 문구: 아토피에도 순한 비누"\n\n'
            f"{RULE}\n\n{_footer(t)}"
        )
    parts = []
    if platform:
        p = parse(t, message=message or item, item=item, category=category, certs=certs)
        parts.append(market.render(p, platform))
    if copy:
        app_words = market.render_wording(platform, copy, resolve_category(t, category) if category else None) if platform else ""
        if app_words:
            parts.append(app_words)
        parts.append(check_ad_copy(t, copy=copy, category=category, item=item, certs=certs))
    else:
        parts.append(f"{RULE}\n\n법으로 팔 수 있는지는 따로 물어 보세요(예: \"{item or '이 물건'} 팔아도 돼?\"). 앱 정책은 바뀔 수 있어요.\n\n{_footer(t)}")
    return "\n\n".join(parts)
