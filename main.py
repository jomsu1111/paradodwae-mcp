"""팔아도돼 MCP 서버 (Streamable HTTP, /mcp)."""

from __future__ import annotations

import os

import uvicorn
from mcp.server.mcpserver import MCPServer
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from paradodwae import check_sale as _check_sale
from paradodwae.label import make_label
from paradodwae.tables import load

mcp = MCPServer(
    name="paradodwae",
    title="팔아도돼",
    instructions=(
        "온라인으로 물건을 팔려는 사람에게, 그 물건을 팔아도 되는지와 팔려면 무엇을 해야 하는지 "
        "법령 근거가 붙은 규칙표로 판정한다. 사용자가 한 말을 message에 그대로 넣고, 사진 등에서 "
        "알게 된 사실만 다른 칸에 채운다. 결과 문장의 판정·근거·할 일을 바꾸거나 덧붙이지 않는다."
    ),
)


def _check_sale_description() -> str:
    t = load()
    cats = "\n".join(f"    - {name}: {c['desc']}" for name, c in t.categories.items())
    # 칸 이름과 값은 facts.yaml에서 그대로 만든다(값을 바꾸면 설명도 따라 바뀐다)
    facts = "\n".join(
        f"{name}({t.facts[name].label}): {' | '.join(t.facts[name].values)}" for name in t.fact_order
    )
    return f"""이 물건을 온라인에서 팔아도 되는지, 팔려면 무엇을 해야 하는지 규칙표로 판정한다.

message: 사용자가 한 말 그대로(고쳐 쓰지 말 것). 예: "엄마가 집에서 만든 반찬을 스마트스토어에서 팔고 싶어요"
item: 파는 물건 이름. 예: "오이소박이"
category: 물건의 분류. 대화와 사진을 보고 아래 중 하나를 그대로 적는다. 모르겠으면 비운다.
{cats}
{facts}
claims: 상품 페이지에 쓰려는 문구. 예: "무농약, 면역력에 좋아요"
certs: 이미 가진 인증·신고. 예: "친환경 인증, 영업신고"
사용자가 말하지 않은 칸은 짐작해서 채우지 말고 비운다. 판정에 필요하면 도구가 되묻는다."""


@mcp.tool(structured_output=False, description=_check_sale_description())
async def check_sale(
    message: str,
    item: str = "",
    category: str = "",
    meat_kind: str = "",
    source: str = "",
    bought_for: str = "",
    fisher: str = "",
    wild: str = "",
    permit: str = "",
    opened: str = "",
    processing: str = "",
    workplace: str = "",
    buyer: str = "",
    price: str = "",
    repeat: str = "",
    channel: str = "",
    sobun_ban: str = "",
    kc: str = "",
    kc_target: str = "",
    std_item: str = "",
    agency_ok: str = "",
    chem_no: str = "",
    restricted: str = "",
    pet_kind: str = "",
    pet_origin: str = "",
    ticket_kind: str = "",
    macro: str = "",
    sample: str = "",
    rights: str = "",
    for_children: str = "",
    power: str = "",
    wireless: str = "",
    held_1y: str = "",
    claims: str = "",
    certs: str = "",
) -> str:
    fields = {k: v for k, v in locals().items() if k != "message"}
    return _check_sale(message, **fields)


@mcp.tool(structured_output=False)
async def make_food_label(
    message: str,
    product_name: str = "",
    ingredients: str = "",
    weight: str = "",
    storage: str = "",
    business_type: str = "",
    claims: str = "",
) -> str:
    """직접 만든 식품의 표시사항(라벨) 초안을 만든다. 알레르기 유발물질은 재료표로 찾는다.

    message: 사용자가 한 말 그대로
    product_name: 제품명. 예: "멸치볶음"
    ingredients: 재료를 많이 넣은 순서로, 쉼표로 구분. 예: "멸치, 간장, 물엿, 땅콩, 깨"
    weight: 내용량. 예: "200g"
    storage: 보관방법. 예: "냉장 보관(0~10℃)"
    business_type: 영업 종류. 예: "즉석판매제조가공업"
    claims: 라벨·상품 페이지에 쓰려는 문구
    """
    return make_label(
        load(),
        message=message,
        product_name=product_name,
        ingredients=ingredients,
        weight=weight,
        storage=storage,
        business_type=business_type,
        claims=claims,
    )


async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "rules_version": load().version})


def create_app():
    load()  # 규칙표 오류가 있으면 서버가 뜨기 전에 실패한다
    app = mcp.streamable_http_app(
        streamable_http_path="/mcp", stateless_http=True, json_response=True, host="0.0.0.0"
    )
    app.routes.insert(0, Route("/health", health, methods=["GET"]))
    return app


app = create_app()

if __name__ == "__main__":
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8000")),
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
