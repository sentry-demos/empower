"""search_policies returns the pages that answer the question, as plain text.

It used to ignore the query and return the whole help-centre export as raw HTML
(~160KB, ~47k input tokens on the next turn). These tests pin the fixed
behaviour: a few relevant pages, no markup, a small chat card, and a next turn
whose history doesn't carry the result.
"""

import json

import pytest
from test_tool_errors import _run_in_tool_span

from app.session import OMITTED_TOOL_RESULT, ChatSession, trim_tool_outputs
from app.tools.shop import search_policies
from app.tools.shop.policies import MAX_PAGES
from app.tools.shop.policy_export import RETURNS_PAGE_TITLE


@pytest.mark.asyncio
async def test_return_question_gets_the_returns_page():
    payload, _ = await _run_in_tool_span(
        search_policies, {"query": "return policy"}, ChatSession("p1")
    )

    assert payload["pages"][0]["title"] == RETURNS_PAGE_TITLE
    assert "30 days" in payload["pages"][0]["text"]


@pytest.mark.asyncio
async def test_other_questions_get_their_own_pages():
    payload, _ = await _run_in_tool_span(
        search_policies, {"query": "shipping to Canada"}, ChatSession("p1b")
    )

    assert payload["pages"][0]["title"] in (
        "International shipping",
        "Shipping times and carriers",
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query", ["return policy", "What is your return policy?", "shipping to Canada", ""]
)
async def test_payload_is_small_plain_text(query):
    payload, span = await _run_in_tool_span(
        search_policies, {"query": query}, ChatSession("p2")
    )

    size = len(json.dumps(payload))
    assert len(payload["pages"]) <= MAX_PAGES
    assert size < 5_000
    assert all("<" not in page["text"] for page in payload["pages"])
    assert span["data"]["policy.pages"] == len(payload["pages"])
    assert span["data"]["policy.bytes"] == pytest.approx(size, rel=0.01)
    assert span.get("status") != "internal_error"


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
async def test_no_match_shows_no_card():
    session = ChatSession("p3b")
    payload, _ = await _run_in_tool_span(search_policies, {"query": "zzzz"}, session)

    assert payload["pages"] == []
    assert session.drain_widgets() == []


@pytest.mark.asyncio
async def test_previous_results_are_collapsed_in_history():
    """A tool result is collapsed before the next turn, though it is the latest."""
    blob = {"pages": [{"title": "x", "text": "y" * 20_000}]}
    session = ChatSession("p5")
    session.remember(
        [
            {"role": "user", "content": "What is your return policy?"},
            {"type": "function_call", "call_id": "c1", "name": "ask_checkout_agent"},
            {
                "type": "function_call_output",
                "call_id": "c1",
                "output": json.dumps(blob),
            },
            {"role": "assistant", "content": "Returns are accepted within 30 days."},
        ]
    )

    assert session.history[2]["output"] == OMITTED_TOOL_RESULT.format(
        tool="ask_checkout_agent"
    )
    assert len(json.dumps(session.history)) < 2_000


def test_ordinary_latest_result_is_still_kept():
    products = json.dumps({"products": [{"id": 1, "title": "Plant Mood"}] * 10})
    history = [
        {"type": "function_call", "call_id": "c1", "name": "ask_products_agent"},
        {"type": "function_call_output", "call_id": "c1", "output": products},
    ]

    assert trim_tool_outputs(history)[1]["output"] == products
