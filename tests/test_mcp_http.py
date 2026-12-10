"""MCP 통신 끝단 시험: 실제 uvicorn 서버를 띄우고 공식 클라이언트로 도구를 부른다."""

import asyncio
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

import main

TOOLS = ["check_sale", "make_food_label", "check_listing", "make_product_notice", "make_product_label", "save_store", "check_store", "delete_store", "guide_step", "check_before_upload"]
S1 = {"message": "엄마가 집에서 만든 반찬을 스마트스토어에서 팔고 싶어요"}


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def base_url():
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    assert server.started
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(5)


async def _session_run(url: str, calls: list[tuple[str, dict]]):
    async with streamable_http_client(url + "/mcp") as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            results = [await session.call_tool(name, args) for name, args in calls]
            return listed.tools, results


def _text(result) -> str:
    assert not getattr(result, "is_error", getattr(result, "isError", False))
    assert len(result.content) == 1
    return result.content[0].text


def test_health(base_url):
    r = httpx.get(base_url + "/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_tools_listed_without_output_schema(base_url):
    tools, _ = asyncio.run(_session_run(base_url, []))
    assert sorted(t.name for t in tools) == sorted(TOOLS)
    for t in tools:
        assert not (getattr(t, "output_schema", None) or getattr(t, "outputSchema", None))


def test_check_sale_over_http_is_stable(base_url):
    _, results = asyncio.run(_session_run(base_url, [("check_sale", S1)] * 2))
    first, second = _text(results[0]), _text(results[1])
    assert first == second
    assert "판정: 팔 수 없음" in first and len(first) <= 1900


def test_plain_json_client_with_foreign_host(base_url):
    """빌더 쪽 클라이언트가 Accept에 JSON만 넣고 initialize 없이, 다른 Host 이름으로 불러도 답한다."""
    r = httpx.post(
        base_url + "/mcp",
        headers={"Host": "paradodwae.builder.example", "Accept": "application/json"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "check_sale", "arguments": S1}},
    )
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/json")
    assert "판정: 팔 수 없음" in r.json()["result"]["content"][0]["text"]


def test_save_then_check_over_http(base_url):
    items = "반찬 | 조리식품 | 공유주방에서 만든 반찬을 스마트스토어로 택배 판매"
    _, results = asyncio.run(_session_run(base_url, [("save_store", {"items": items})]))
    saved = _text(results[0])
    import re

    code = re.search(r"가게 코드 \*\*([A-Z2-9]{6})\*\*", saved).group(1)
    _, results = asyncio.run(_session_run(base_url, [("check_store", {"code": code}), ("delete_store", {"code": code})]))
    assert "가게 점검 — 물건 1개" in _text(results[0])
    assert "지웠어요" in _text(results[1])
