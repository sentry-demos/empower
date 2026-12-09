"""search_policies returns only the pages that match the question, as plain text.

Regression tests for the context snowball (one policy question costing ~48k
input tokens because every raw HTML page was returned), plus the two things
that keep a turn small: the chat card stays small, and the next turn's history
doesn't carry the tool result.
"""

import json

import pytest
from test_tool_errors import _run_in_tool_span

from app.session import OMITTED_TOOL_RESULT, ChatSession, trim_tool_outputs
from app.tools.shop import search_policies
from app.tools.shop.policies import MAX_PAGES
from app.tools.shop.policy_export import PAGE_COUNT, RETURNS_PAGE_TITLE


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query", ["return policy", "What is your return policy?", "shipping to Canada", ""]
)
async def test_only_matching_pages_are_returned_as_text(query):
    payload, _ = await _run_in_tool_span(
        search_policies, {"query": query}, ChatSession("p1")
    )

    assert PAGE_COUNT == 50
    assert len(payload["pages"]) <= MAX_PAGES
    assert "html" not in json.dumps(payload["pages"])
    assert not any("<" in page["text"] for page in payload["pages"])


@pytest.mark.asyncio
@pytest.mark.parametrize("query", ["return policy", "What is your return policy?"])
async def test_return_question_gets_the_returns_page(query):
    payload, span = await _run_in_tool_span(
        search_policies, {"query": query}, ChatSession("p2")
    )

    assert payload["pages"][0]["title"] == RETURNS_PAGE_TITLE
    assert "30 days" in payload["pages"][0]["text"]
    assert len(json.dumps(payload)) < 5_000
    assert span["data"]["policy.pages"] == len(payload["pages"])
    assert span.get("status") != "internal_error"


@pytest.mark.asyncio
async def test_other_questions_get_their_own_page():
    payload, _ = await _run_in_tool_span(
        search_policies, {"query": "shipping to Canada"}, ChatSession("p6")
    )

    titles = [page["title"] for page in payload["pages"]]
    assert "International shipping" in titles
    assert len(json.dumps(payload)) < 5_000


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
async def test_spike_is_one_turn_wide():
    """The policy result is small, so it is kept as-is and history stays small.

    This used to assert the ~160KB blob was collapsed to a placeholder; that
    asserted the bug's containment, not correct behaviour.
    """
    blob, _ = await _run_in_tool_span(
        search_policies, {"query": "return policy"}, ChatSession("p4")
    )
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

    assert session.history[2]["output"] != OMITTED_TOOL_RESULT.format(
        tool="ask_checkout_agent"
    )
    assert "30 days" in session.history[2]["output"]
    assert len(json.dumps(session.history)) < 5_000


def test_ordinary_latest_result_is_still_kept():
    products = json.dumps({"products": [{"id": 1, "title": "Plant Mood"}] * 10})
    history = [
        {"type": "function_call", "call_id": "c1", "name": "ask_products_agent"},
        {"type": "function_call_output", "call_id": "c1", "output": products},
    ]

    assert trim_tool_outputs(history)[1]["output"] == products
