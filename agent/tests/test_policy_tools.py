"""search_policies returns only the pages that answer the question, as plain text.

Regression tests for the context snowball: the tool used to ignore the query and
return the whole help-centre export as raw HTML (~160KB, ~47k tokens).
"""

import json

import pytest
from test_tool_errors import _run_in_tool_span

from app.session import ChatSession, trim_tool_outputs
from app.tools.shop import search_policies
from app.tools.shop.policies import MAX_PAGES
from app.tools.shop.policy_export import PAGE_COUNT, RETURNS_PAGE_TITLE


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query", ["return policy", "What is your return policy?", "shipping to Canada", ""]
)
async def test_only_matching_pages_are_returned_as_text(query):
    payload, span = await _run_in_tool_span(
        search_policies, {"query": query}, ChatSession("p1")
    )

    assert len(payload["pages"]) <= MAX_PAGES < PAGE_COUNT
    for page in payload["pages"]:
        assert set(page) == {"title", "text"}
        assert "<" not in page["text"]
    size = len(json.dumps(payload))
    assert size < 5_000
    assert span["data"]["policy.pages"] == len(payload["pages"])
    assert span["data"]["policy.bytes"] == pytest.approx(size, rel=0.01)
    assert span.get("status") != "internal_error"


@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["return policy", "What is your return policy?"])
async def test_return_question_gets_the_returns_page_first(query):
    payload, _ = await _run_in_tool_span(
        search_policies, {"query": query}, ChatSession("p1b")
    )

    assert payload["pages"][0]["title"] == RETURNS_PAGE_TITLE
    assert "30 days" in payload["pages"][0]["text"]


@pytest.mark.asyncio
async def test_unrelated_question_returns_no_pages():
    payload, _ = await _run_in_tool_span(
        search_policies, {"query": "xyzzy"}, ChatSession("p1c")
    )

    assert payload["pages"] == []


@pytest.mark.asyncio
async def test_card_carries_the_answer_not_the_export():
    session = ChatSession("p3")
    await _run_in_tool_span(search_policies, {"query": "return policy"}, session)

    (widget,) = session.drain_widgets()
    assert widget["type"] == "policy"
    assert widget["data"]["title"] == RETURNS_PAGE_TITLE
    assert "30 days" in widget["data"]["excerpt"]
    assert "<" not in widget["data"]["excerpt"]
    assert len(json.dumps(widget)) < 1024
    assert session.last_tool == "search_policies"


@pytest.mark.asyncio
async def test_policy_result_is_small_enough_to_keep_in_history():
    """The compact policy result is an ordinary latest tool result, kept as is."""
    result, _ = await _run_in_tool_span(
        search_policies, {"query": "return policy"}, ChatSession("p4")
    )
    output = json.dumps(result)
    history = [
        {"role": "user", "content": "What is your return policy?"},
        {"type": "function_call", "call_id": "c1", "name": "ask_checkout_agent"},
        {"type": "function_call_output", "call_id": "c1", "output": output},
    ]

    assert trim_tool_outputs(history)[2]["output"] == output
    assert len(output) < 5_000


def test_ordinary_latest_result_is_still_kept():
    products = json.dumps({"products": [{"id": 1, "title": "Plant Mood"}] * 10})
    history = [
        {"type": "function_call", "call_id": "c1", "name": "ask_products_agent"},
        {"type": "function_call_output", "call_id": "c1", "output": products},
    ]

    assert trim_tool_outputs(history)[1]["output"] == products
