"""팔아도돼 MCP 서버 (Streamable HTTP, /mcp)."""

from __future__ import annotations

import functools
import os

import uvicorn
from mcp.server.mcpserver import MCPServer
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from paradodwae import check_sale as _check_sale
from paradodwae.listing import check_listing as _check_listing
from paradodwae.notice import make_notice as _make_notice
from paradodwae.pkglabel import make_product_label as _make_product_label
from paradodwae import storecheck
from paradodwae.ready import check_before_upload as _check_before_upload
from paradodwae.label import make_label
from paradodwae.safe import clean, clean_name, guard
from paradodwae.tables import load

mcp = MCPServer(
    name="paradodwae",
    title="팔아도돼",
    instructions=(
        "온라인으로 물건을 팔려는 사람에게, 그 물건을 팔아도 되는지와 팔려면 무엇을 해야 하는지 "
        "법령 근거가 붙은 규칙표로 판정하는 도구 모음. message는 사용자 말 원문, 다른 칸은 확인된 사실."
    ),
)


_NAME_FIELDS = {"item", "category", "product_name", "platform"}


def _safe(fn):
    """들어온 글은 정제하고(clean), 나가는 결과는 한 번 더 거른다(guard). 사용자 글이 지시처럼 읽히지 않게."""

    @functools.wraps(fn)
    async def wrapper(*args, **kwargs):
        args = tuple(clean(a) if isinstance(a, str) else a for a in args)
        kwargs = {
            k: (clean_name(v) if k in _NAME_FIELDS else clean(v)) if isinstance(v, str) else v for k, v in kwargs.items()
        }
        return guard(await fn(*args, **kwargs))

    return wrapper


def _check_sale_description() -> str:
    t = load()
    cats = "\n".join(f"    - {name}: {c['desc']}" for name, c in t.categories.items())
    # 칸 이름과 값은 facts.yaml에서 그대로 만든다(값을 바꾸면 설명도 따라 바뀐다)
    facts = "\n".join(
        f"{name}({t.facts[name].label}): {' | '.join(t.facts[name].values)}" for name in t.fact_order
    )
    return f"""이 물건을 온라인에서 팔아도 되는지, 팔려면 무엇을 해야 하는지 규칙표로 판정한다.

message: 사용자가 한 말 원문. 예: "엄마가 집에서 만든 반찬을 스마트스토어에서 팔고 싶어요"
item: 파는 물건 이름. 예: "오이소박이"
category: 물건의 분류. 아래 이름 중 하나. 모르면 빈 값.
{cats}
{facts}
claims: 상품 페이지에 쓰려는 문구. 예: "무농약, 면역력에 좋아요"
certs: 이미 가진 인증·신고. 예: "친환경 인증, 영업신고"
칸은 모두 선택이다. 빈 칸 중 판정에 필요한 것은 결과에 질문으로 나온다.
supplier_docs: 위탁판매·사입 물건의 공급처 서류(인증서·신고증 등)를 받았는지(받음 | 못 받음 | 모름). 값이 있으면 받을 서류·확인할 곳·상세페이지에 적을 것이 판정 아래 나온다. 판정 자체는 바꾸지 않는다."""


@mcp.tool(structured_output=False, description=_check_sale_description())
@_safe
async def check_sale(
    message: str,
    item: str = "",
    category: str = "",
    meat_kind: str = "",
    source: str = "",
    gigu_kind: str = "",
    food_mark: str = "",
    egg_farm: str = "",
    bought_for: str = "",
    fisher: str = "",
    wild: str = "",
    permit: str = "",
    opened: str = "",
    expired: str = "",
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
    chem_kind: str = "",
    chem_no: str = "",
    restricted: str = "",
    liquor_kind: str = "",
    meddev_kind: str = "",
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
    supplier_docs: str = "",
    claims: str = "",
    certs: str = "",
) -> str:
    fields = {k: v for k, v in locals().items() if k != "message"}
    return _check_sale(message, **fields)


@mcp.tool(structured_output=False)
@_safe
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

    message: 사용자가 한 말 원문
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


@mcp.tool(structured_output=False)
@_safe
async def check_listing(
    platform: str = "", copy: str = "", message: str = "", item: str = "", category: str = "", certs: str = ""
) -> str:
    """올리기 전 점검: 이 물건을 이 앱(당근·쿠팡 등)에 올려도 앱 자체 정책에 걸리지 않는지, 상품 페이지·광고 문구에 법으로 못 쓰는 표현이 없는지 본다.
    법으로 팔 수 있는지는 판정하지 않는다(check_sale의 기능).

    platform: 올릴 앱 이름. 예: "당근", "쿠팡", "스마트스토어"
    copy: 검사할 상품 페이지·광고 문구 원문. 예: "면역력에 좋은 수제 레몬청, 무농약 레몬으로 만들었어요"
    message: 물건에 대해 사용자가 한 말 원문(어디서 얻었나, 계속 파나 등). 예: "도매로 떼온 무선 이어폰"
    item: 파는 물건 이름. 예: "수제 비누"
    category: 물건 분류(check_sale의 분류 목록 중 하나). 같은 "치료"도 식품·화장품의 법이 다르다. 모르면 빈 값.
    certs: 이미 받은 인증. 예: "친환경 인증, 기능성화장품"
    """
    return _check_listing(load(), platform=platform, copy=copy, message=message, item=item, category=category, certs=certs)


@mcp.tool(structured_output=False)
@_safe
async def make_product_notice(message: str = "", item: str = "", category: str = "") -> str:
    """상품정보제공고시 채울 칸: 스마트스토어·쿠팡 등 온라인으로 팔 때 상품 페이지에 꼭 적어야 하는 품목별 정보 항목을
    공정위 고시 그대로 보여 준다(품목군 고르기, 항목, 쓰는 법, 거래조건 정보). 값 칸은 빈칸으로 나온다.

    message: 물건에 대해 사용자가 한 말 원문. 예: "위탁판매로 무선 이어폰 팔래요"
    item: 파는 물건 이름. 예: "무선 이어폰"
    category: 물건 분류(check_sale의 분류 목록 중 하나). 모르면 빈 값.
    """
    return _make_notice(load(), message=message, item=item, category=category)


@mcp.tool(structured_output=False)
@_safe
async def make_product_label(
    message: str = "",
    item: str = "",
    category: str = "",
    source: str = "",
    kc_target: str = "",
    std_item: str = "",
    certs: str = "",
) -> str:
    """식품이 아닌 물건(화장품, 전기·생활용품, 어린이제품)의 포장·제품에 꼭 있어야 하는 표시를 법령 문구로 보여 준다.
    직접 만들거나 수입하면 만들 표시를, 위탁·사입으로 받아 팔면 포장에 있는지 확인할 목록을 준다. 식품 표시는 make_food_label의 기능.

    message: 물건에 대해 사용자가 한 말 원문. 예: "공방에서 직접 만든 수제 비누 팔래요"
    item: 파는 물건 이름. 예: "수제 비누"
    category: 물건 분류(check_sale의 분류 목록 중 하나)
    source, kc_target, std_item: check_sale과 같은 칸(확인된 사실)
    certs: 이미 받은 인증. 예: "기능성화장품"
    """
    return _make_product_label(
        load(), message=message, item=item, category=category, certs=certs,
        source=source, kc_target=kc_target, std_item=std_item,
    )


_ITEMS_HELP = """items: 물건마다 한 줄, "물건 이름 | 분류 | 그 물건에 대해 사용자가 한 말 원문 부분".
       분류는 check_sale의 분류 목록 중 하나(모르면 빈 값). 여러 물건에 같이 걸리는 말("다 당근에서 팔아요")은 줄마다 들어간다.
       예: "반찬 | 조리식품 | 공유주방에서 만든 반찬을 스마트스토어로 택배 판매"
code: 가게 코드(영문 대문자·숫자 6자). save_store가 만든 코드."""


@mcp.tool(structured_output=False, description=f"""파는 물건들을 가게에 저장하고(또는 저장된 가게에 더하거나 고치고) 바로 점검한다.
가게 저장을 원하는 요청용. 코드가 없으면 새 가게와 6자 가게 코드를 만든다.
코드와 함께 이미 저장된 물건에 대한 답("고춧가루는 공유주방에서 만들어요")이 오면 그 물건에 이어서 저장된다.
저장하는 것은 물건 이름·분류·판매 방식 사실뿐이고 원래 문장·이름·연락처는 저장하지 않는다. 30일 안 쓰면 지워진다.
{_ITEMS_HELP}
orders: 사용자가 말한 통신판매 거래 횟수(예: "작년 거래 30번", "올해 45건"). 통신판매업 신고 면제(직전 해 50회 미만) 알림에 쓴다.
        연도와 횟수 숫자만 저장한다. 코드와 orders만 있어도 된다(items는 빈 값).""")
@_safe
async def save_store(items: str = "", code: str = "", orders: str = "") -> str:
    return storecheck.save_store(load(), items=items, code=code, orders=orders)


@mcp.tool(structured_output=False, description=f"""물건 여러 개(또는 저장된 가게 전체)를 한꺼번에 판정해, 못 파는 것 → 할 일이 있는 것 → 답이 더 필요한 것 → 바로 팔 수 있는 것 순서로 묶어 보인다.
모든 물건 공통 할 일, 판정에 쓰는 법이 지난 점검 뒤 바뀌었는지·곧 바뀌는지도 함께 보인다.
code만: 저장된 가게 점검. items만: 저장하지 않고 점검. 둘 다: 저장된 물건 + items(저장은 안 함).
{_ITEMS_HELP}""")
@_safe
async def check_store(code: str = "", items: str = "") -> str:
    return storecheck.check_store(load(), code=code, items=items)


@mcp.tool(structured_output=False)
@_safe
async def delete_store(code: str, item: str = "") -> str:
    """저장된 가게(또는 그 안의 물건 하나)를 지운다. 삭제 요청용.

    code: 가게 코드(영문 대문자·숫자 6자)
    item: 물건 하나만 지울 때 그 이름. 빈 값이면 가게 전체를 지운다.
    """
    return storecheck.delete_store(load(), code=code, item=item)


@mcp.tool(structured_output=False)
@_safe
async def check_before_upload(
    message: str = "", item: str = "", category: str = "", platform: str = "", copy: str = "", certs: str = "", code: str = ""
) -> str:
    """올리기 전 종합 점검: 물건 하나를 올리기 직전에 법 판정·앱 정책·상품 페이지 문구·상품정보제공고시·표시(라벨)를
    한 번에 체크리스트(✅ 됨 / ⚠️ 할 것 / ❌ 안 됨)로 보여 주고, 남은 할 일과 안 하고 팔 때의 벌칙도 함께 보인다.
    자세한 내용은 줄 끝에 적힌 도구(check_sale, make_product_notice 등)가 맡는다.
    "올리기 전에 한 번에 점검", "이대로 올려도 돼?"처럼 여러 가지를 한꺼번에 묻는 요청용.
    message: 물건에 대해 사용자가 한 말 원문. 예: "공유주방에서 만든 반찬을 택배로 팔래요"
    item: 파는 물건 이름. category: 물건 분류(check_sale의 분류 목록 중 하나, 모르면 빈 값)
    platform: 올릴 앱 이름. 예: "스마트스토어", "당근"
    copy: 상품 페이지·광고 문구 원문
    certs: 이미 받은 인증·신고. code: 가게 코드(있으면 저장된 물건과 끝낸 할 일을 반영)
    """
    return _check_before_upload(load(), message=message, item=item, category=category, platform=platform,
                                copy=copy, certs=certs, code=code)


@mcp.tool(structured_output=False)
@_safe
async def guide_step(code: str, item: str = "", action: str = "next", step: str = "") -> str:
    """가게에 저장한 물건의 할 일을 하나씩 안내한다: 무엇을·어디서(공식 링크)·끝나면 받는 서류, 끝낸 단계 기록, 막힌 단계의 다른 길.
    진행은 가게 코드에 저장돼 며칠 뒤 새 대화에서도 이어진다. 가게 코드가 필요하다(save_store가 만든다).

    code: 가게 코드(영문 대문자·숫자 6자)
    item: 안내할 물건 이름(저장된 이름). 가게에 물건이 하나면 비워도 된다.
    action: start(안내 시작) | next(이어서·다음) | done(끝낸 단계 기록, "~ 끝났어요·받았어요") | undo(기록 되돌리기, "잘못 말했어요·취소") | stuck(막힌 단계의 다른 길, "못 하겠어요·비싸요·안 돼요")
    step: done·undo·stuck 대상 단계 번호("3", done은 여러 개 "1~3"도) 또는 제목("식품위생교육 받기")
    """
    from paradodwae.guide import guide_step as _guide_step

    return _guide_step(load(), code=code, item=item, action=action, step=step)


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
