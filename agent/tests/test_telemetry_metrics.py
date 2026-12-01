"""The flow metrics are emitted with the right names and values."""

import json

import pytest
import sentry_sdk
from test_tool_errors import _run_in_tool_span

from app.api import chat_stream
from app.session import ChatSession
from app.tools.shop import search_policies


@pytest.fixture
def distributions(monkeypatch):
    calls = []

    def fake(name, value, **kwargs):
        calls.append((name, value, kwargs.get("attributes")))

    monkeypatch.setattr(sentry_sdk.metrics, "distribution", fake)
    return calls


@pytest.mark.asyncio
async def test_policy_documents_metric_matches_pages_sent(distributions):
    payload, _ = await _run_in_tool_span(
        search_policies, {"query": "return policy"}, ChatSession("m1")
    )

    assert (
        "agent.policy.documents",
        len(payload["pages"]),
        {"tool": "search_policies"},
    ) in distributions


def test_turn_tool_calls_metric(distributions):
    chat_stream.record_turn_tool_calls(3)

    assert distributions == [("agent.turn.tool_calls", 3, {"agent": "manager"})]
