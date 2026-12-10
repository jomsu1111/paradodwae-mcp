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
