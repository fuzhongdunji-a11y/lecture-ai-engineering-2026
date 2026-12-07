"""第5回 宿題（発展）: Hybrid取得のテスト（APIキー不要）。"""

import json

from pydantic_ai.messages import ToolReturnPart
from pydantic_ai.models.test import TestModel

from app import retrieval, tools
from app.agent import HYBRID_INSTRUCTIONS, agent


def _seed(page_id, distance=0.1):
    return {"page_id": page_id, "distance": distance}


def test_query_terms_are_matched_by_name_and_alias():
    pages = {p["page_id"]: p for p in retrieval.load_pages()}
    terms, _, _ = retrieval.load_term_index(set(pages))
    found = retrieval.match_query_terms("LoRAは何を固定し、QLoRAは何を加えますか", terms)
    assert {"term:lora", "term:qlora"} <= found


def test_every_page_has_a_section():
    sections = retrieval.load_page_sections()
    for page in retrieval.load_pages():
        assert page["page_id"] in sections
    assert sections["lec03-main-p040"]["title"] == "Part 6 メモリ"


def test_memory_question_reaches_page_outside_the_seed_section():
    pages = {p["page_id"]: p for p in retrieval.load_pages()}
    question = "コンパクションとセッションをまたぐメモリはどう違いますか"
    candidates, query_terms = retrieval.rank_hybrid_candidates(
        [_seed("lec03-main-p039"), _seed("lec03-main-p040")], question, pages)
    ids = [c["page_id"] for c in candidates]
    assert "メモリ" in query_terms
    assert "lec03-main-p013" in ids  # 別の章（Part 2）のメモリのページ
    assert len(ids) <= retrieval.HYBRID_MAX_CANDIDATES
    assert not {"lec03-main-p039", "lec03-main-p040"} & set(ids)


def test_search_hybrid_returns_full_seeds_and_short_candidates(monkeypatch):
    monkeypatch.setattr(retrieval, "search", lambda _q: [_seed("lec02-main-p052")])
    result = retrieval.search_hybrid("LoRAとQLoRAの違い")
    assert [s["page_id"] for s in result["seeds"]] == ["lec02-main-p052"]
    assert result["seeds"][0]["content"]
    assert result["candidates"] and all("content" not in c for c in result["candidates"])


def test_read_pages_limits_and_reports_unknown_ids():
    ids = [f"lec03-main-p0{n}" for n in range(37, 44)] + ["nope"]
    result = retrieval.read_pages(ids)
    assert len(result["pages"]) == retrieval.HYBRID_READ_LIMIT
    assert "error" in json.loads(tools.read_pages([]))


def test_hybrid_mode_tools_reach_the_model(monkeypatch):
    monkeypatch.setattr(retrieval, "search", lambda _q: [_seed("lec02-main-p052")])
    model = TestModel()
    with agent.override(model=model, instructions=HYBRID_INSTRUCTIONS,
                        tools=[tools.search_hybrid, tools.read_pages]):
        result = agent.run_sync("LoRAとは？")
    returned = {p.tool_name for m in result.all_messages() for p in m.parts if isinstance(p, ToolReturnPart)}
    assert {"search_hybrid", "read_pages"} <= returned
