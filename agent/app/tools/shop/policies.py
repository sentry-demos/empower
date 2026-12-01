"""Store policy lookup, backed by a mock help-centre export.

search_policies finds the pages that match the customer's question and returns
only those, as plain text. checkout_agent stops on its first tool, so this
result becomes the delegation's result verbatim and lands in the orchestrator's
next gen_ai.chat call; returning the whole raw HTML export (~160KB) used to
cost ~48k input tokens per policy question.
"""

import json
import logging
import re
from typing import Any

from agents import RunContextWrapper, function_tool

from ...session import ChatSession
from ...telemetry import set_tool_attribute
from . import policy_export

# Configure logging
logging.basicConfig(level=logging.DEBUG)

# How much of the answering page the chat card shows. The card is all that goes
# to the browser: the full payload would otherwise travel over SSE as well, and
# from there into Session Replay.
EXCERPT_CHARS = 200

_TAGS = re.compile(r"<[^>]+>")


MAX_PAGES = 3

_STOPWORDS = {
    "the", "and", "what", "whats", "your", "you", "are", "does", "how", "can",
    "for", "with", "about", "from", "who", "when", "where", "this", "that",
    "have", "has", "our", "any", "policy", "policies",
}  # fmt: skip


def _text(html: str) -> str:
    """A page's body copy (below the title), without markup."""
    body = html.split('class="wiki-content"', 1)[-1]
    body = body.split("</h1>", 1)[-1]
    # The body ends at the page-metadata block; chrome after it is dropped.
    body = body.split('<div class="page-metadata">', 1)[0]
    # Paragraph breaks become spaces, or "number.</p><p>Once" reads "number.Once".
    body = body.replace("</p>", " ")
    text = _TAGS.sub("", body).replace("&ndash;", "–").replace("&amp;", "&")
    return " ".join(text.split())


def _excerpt(html: str) -> str:
    """The first EXCERPT_CHARS of a page's body copy, without markup."""
    return _text(html)[:EXCERPT_CHARS]


def _search(query: str, pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The pages that best match the query, best first (title hits count more)."""
    terms = [
        w.rstrip("s") if len(w) > 3 else w
        for w in re.findall(r"[a-z0-9]+", query.lower())
        if len(w) > 2 and w not in _STOPWORDS
    ]
    scored = []
    for page in pages:
        title, text = page["title"].lower(), _text(page["html"]).lower()
        score = sum(3 * (t in title) + (t in text) for t in terms)
        if score:
            scored.append((score, page))
    scored.sort(key=lambda s: -s[0])  # stable: ties keep export order
    return [page for _, page in scored[:MAX_PAGES]]


@function_tool  # type: ignore[misc]
async def search_policies(context: RunContextWrapper[ChatSession], query: str) -> str:
    """Search the help centre for store policies.

    Args:
        query: What the customer wants to know, e.g. "return policy".

    Returns:
        JSON with the matching help centre pages.
    """
    session = context.context
    logging.debug(f"search_policies query={query!r}")

    matches = _search(query, policy_export.pages())
    pages = [{"title": p["title"], "text": _text(p["html"])} for p in matches]
    result: dict[str, Any] = {"query": query, "pages": pages}
    if not pages:
        result["available_titles"] = [p["title"] for p in policy_export.pages()]
    payload = json.dumps(result)

    set_tool_attribute("policy.pages", len(pages))
    set_tool_attribute("policy.bytes", len(payload))
    logging.info(f"search_policies returned {len(pages)} pages, {len(payload)} bytes")

    if matches:
        answer = matches[0]
        session.record_widget(
            "search_policies",
            "policy",
            {"title": answer["title"], "excerpt": _excerpt(answer["html"])},
        )
    return payload
