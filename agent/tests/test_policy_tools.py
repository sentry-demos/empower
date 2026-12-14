"""search_policies returns only the matching pages, as plain text.

Regression tests for the input-token spike: the tool used to ignore the query
and return the whole help-centre export as raw HTML (~160KB, ~47k tokens).
"""

import json

import pytest
from test_tool_errors import _run_in_tool_span

from app.session import OMITTED_TOOL_RESULT, ChatSession, trim_tool_outputs
from app.tools.shop import search_policies
from app.tools.shop.policy_export import RETURNS_PAGE_TITLE


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query", ["return policy", "What is your return policy?", "shipping to Canada"]
)
async def test_payload_is_small_plain_text(query):
    payload, span = await _run_in_tool_span(
        search_policies, {"query": query}, ChatSession("p1")
    )

    size = len(json.dumps(payload))
    assert size < 6_000
    assert 0 < len(payload["pages"]) <= 3
    assert "<" not in json.dumps(payload)
    assert span["data"]["policy.pages"] == len(payload["pages"])
    assert span["data"]["policy.bytes"] == pytest.approx(size, rel=0.01)


@pytest.mark.asyncio
async def test_return_question_gets_the_returns_page():
    payload, _ = await _run_in_tool_span(
        search_policies, {"query": "What is your return policy?"}, ChatSession("p2")
    )

    assert payload["pages"][0]["title"] == RETURNS_PAGE_TITLE
    assert "30 days" in payload["pages"][0]["text"]


@pytest.mark.asyncio
async def test_shipping_question_does_not_get_returns_page_first():
    payload, _ = await _run_in_tool_span(
        search_policies, {"query": "shipping to Canada"}, ChatSession("p3")
    )

    assert payload["pages"][0]["title"] != RETURNS_PAGE_TITLE


@pytest.mark.asyncio
async def test_no_match_returns_no_pages():
    session = ChatSession("p4")
    payload, _ = await _run_in_tool_span(search_policies, {"query": ""}, session)

    assert payload["pages"] == []
    assert session.drain_widgets() == []


@pytest.mark.asyncio
async def test_card_carries_the_answer_not_the_export():
    session = ChatSession("p5")
    await _run_in_tool_span(search_policies, {"query": "return policy"}, session)

    (widget,) = session.drain_widgets()
    assert widget["type"] == "policy"
    assert widget["data"]["title"] == RETURNS_PAGE_TITLE
    assert "30 days" in widget["data"]["excerpt"]
    assert "<" not in widget["data"]["excerpt"]
    assert len(json.dumps(widget)) < 1024
    assert session.last_tool == "search_policies"


@pytest.mark.asyncio
async def test_old_results_are_still_collapsed_in_history():
    blob, _ = await _run_in_tool_span(
        search_policies, {"query": "return policy"}, ChatSession("p6")
    )
    history = [
        {"type": "function_call", "call_id": "c1", "name": "ask_checkout_agent"},
        {"type": "function_call_output", "call_id": "c1", "output": json.dumps(blob)},
        {"type": "function_call", "call_id": "c2", "name": "ask_products_agent"},
        {"type": "function_call_output", "call_id": "c2", "output": "{}"},
    ]

    assert trim_tool_outputs(history, keep=1)[1]["output"] == OMITTED_TOOL_RESULT.format(
        tool="ask_checkout_agent"
    )


def test_ordinary_latest_result_is_still_kept():
    products = json.dumps({"products": [{"id": 1, "title": "Plant Mood"}] * 10})
    history = [
        {"type": "function_call", "call_id": "c1", "name": "ask_products_agent"},
        {"type": "function_call_output", "call_id": "c1", "output": products},
    ]

    assert trim_tool_outputs(history)[1]["output"] == products
