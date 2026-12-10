from paradodwae.tables import check, load


def test_tables_load_without_errors():
    t = load()
    assert check(t) == []


def test_every_implemented_category_has_axes_and_contacts():
    t = load()
    for name, c in t.categories.items():
        assert c.get("contacts"), name
        if c.get("implemented"):
            assert c.get("axes"), name


def test_sources_have_url_and_checked_date():
    for s in load().sources.values():
        assert s.url.startswith("https://"), s.source_id
        assert len(s.checked) == 10, s.source_id


def test_check_sale_tool_takes_every_fact():
    """facts.yaml에 사실을 더하면 MCP 도구 인자도 같이 더해야 한다(빠지면 에이전트가 그 칸을 못 채운다)."""
    import inspect

    import main

    params = list(inspect.signature(main.check_sale).parameters)
    t = load()
    assert params == ["message", "item", "category", *t.fact_order, "claims", "certs"]


def test_agent_prompt_lists_exactly_the_categories():
    """빌더 프롬프트의 분류 목록이 규칙표 분류와 글자까지 같아야 한다(다르면 에이전트가 없는 분류를 고른다)."""
    from pathlib import Path

    text = (Path(__file__).resolve().parent.parent / "prompts" / "agent_prompt.md").read_text(encoding="utf-8")
    line = next(l for l in text.splitlines() if l.strip().startswith("조리식품 /"))
    listed = [c.strip() for c in line.split("/")]
    assert listed == list(load().categories)
    t = load()
    for fact, value in (("kc", "있음"), ("chem_no", "있음"), ("for_children", "13세 이하용")):
        assert f'{fact}에 "{value}"' in text and value in t.facts[fact].values


def test_agent_prompt_names_every_tool():
    """프롬프트의 도구 고르기 순서에 등록된 도구가 모두 있어야 한다(빠지면 에이전트가 그 도구를 안 부른다)."""
    import asyncio
    from pathlib import Path

    import main

    text = (Path(__file__).resolve().parent.parent / "prompts" / "agent_prompt.md").read_text(encoding="utf-8")
    for tool in asyncio.run(main.mcp.list_tools()):
        assert tool.name in text, tool.name


def test_laws_table_covers_every_cited_law():
    from paradodwae.tables import NOT_LAW

    t = load()
    current = {d.law for d in t.laws if d.status == "현행"}
    for s in t.sources.values():
        assert s.law in current or s.law.startswith(NOT_LAW), s.law


def test_supplier_docs_rows_are_valid_and_unused_by_rules():
    from paradodwae import supplier

    t = load()
    assert supplier.check(t) == []
    assert all(t.sources[s].grade in ("A", "B") for d in supplier.table() for s in d.sources)


def test_processing_said_value_beats_impossible_implied_value():
    """가공식품 유통에서 "장조림"(조리)이 말한 "그대로"를 덮지 않는다."""
    from paradodwae.parse import parse

    t = load()
    p = parse(t, "공장 장조림을 사입해서 그대로 팔래요", category="가공식품 유통")
    assert p.facts["processing"] == "그대로"
    p = parse(t, "고추 말려서 빻아 팔래요", category="농산물")
    assert p.facts["processing"] == "분쇄"  # 제조 분류가 아니면 예전처럼 가장 많이 손댄 값


def test_origin_ranks_top3_skips_water_sugar_and_keeps_named_ingredient():
    """원산지법 시행령 제3조②③: 물·당류는 순위에서 빼고 3순위까지, 제품명에 쓴 원료는 순위 밖이어도."""
    from paradodwae.label import _origin

    line = _origin(["물", "배추", "물엿", "무", "양파", "마늘"], "마늘 동치미")
    assert "배추(＿＿), 무(＿＿), 양파(＿＿), 마늘(＿＿)" in line
    assert "물(" not in line and "물엿(" not in line
