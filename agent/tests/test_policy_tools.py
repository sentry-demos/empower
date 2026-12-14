"""search_policies returns only the matching pages, as plain text.

It used to ignore the query and return the whole help-centre export as raw HTML
(~47k input tokens on the next turn). These tests pin the small, relevant
payload, and the things that keep the rest contained: the chat card stays small
and the next turn's history doesn't carry large tool results.
"""

import json

import pytest
from test_tool_errors import _run_in_tool_span

from app.session import OMITTED_TOOL_RESULT, ChatSession, trim_tool_outputs
from app.tools.shop import search_policies
from app.tools.shop.policy_export import PAGE_COUNT, RETURNS_PAGE_TITLE


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "query", ["return policy", "What is your return policy?", "refund returns"]
)
async def test_return_question_gets_only_the_returns_answer(query):
    payload, span = await _run_in_tool_span(
        search_policies, {"query": query}, ChatSession("p1")
    )

    assert PAGE_COUNT == 50
    assert 1 <= len(payload["pages"]) <= 3
    assert payload["pages"][0]["title"] == RETURNS_PAGE_TITLE
    assert "30 days" in payload["pages"][0]["text"]
    # Plain text, not export HTML.
    assert "<" not in json.dumps(payload["pages"])
    assert len(json.dumps(payload)) < 5_000
    assert span["data"]["policy.pages"] == len(payload["pages"])


@pytest.mark.asyncio
async def test_other_questions_get_their_own_pages():
    payload, _ = await _run_in_tool_span(
        search_policies, {"query": "shipping to Canada"}, ChatSession("p2")
    )

    titles = [page["title"] for page in payload["pages"]]
    assert "International shipping" in titles
    assert "shipping" in titles[0].lower()
    assert len(titles) <= 3


@pytest.mark.asyncio
async def test_no_match_returns_titles_only():
    payload, _ = await _run_in_tool_span(
        search_policies, {"query": "zzzz"}, ChatSession("p3")
    )

    assert payload["pages"] == []
    assert len(payload["available_pages"]) == PAGE_COUNT
    assert len(json.dumps(payload)) < 5_000


@pytest.mark.asyncio
async def test_card_carries_the_answer_not_the_export():
    session = ChatSession("p4")
    await _run_in_tool_span(search_policies, {"query": "return policy"}, session)

    (widget,) = session.drain_widgets()
    assert widget["type"] == "policy"
    assert widget["data"]["title"] == RETURNS_PAGE_TITLE
    assert "30 days" in widget["data"]["excerpt"]
    assert "<" not in widget["data"]["excerpt"]
    assert len(json.dumps(widget)) < 1024
    assert session.last_tool == "search_policies"


@pytest.mark.asyncio
async def test_large_tool_result_is_collapsed_in_history():
    session = ChatSession("p5")
    session.remember(
        [
            {"role": "user", "content": "What is your return policy?"},
            {"type": "function_call", "call_id": "c1", "name": "ask_checkout_agent"},
            {
                "type": "function_call_output",
                "call_id": "c1",
                "output": json.dumps({"blob": "x" * 150_000}),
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
