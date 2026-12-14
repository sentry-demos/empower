"""Store policy lookup, backed by a mock help-centre export.

search_policies finds the pages that match the customer's question and returns
only their text, markup stripped. checkout_agent stops on its first tool, so
this output becomes the delegation's result verbatim and lands in the
orchestrator's next gen_ai.chat call; it must stay small.
"""

import json
import logging
import re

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

# Words that say nothing about which page is wanted.
_STOPWORDS = {
    "a", "an", "the", "is", "are", "do", "does", "you", "your", "what", "how",
    "can", "i", "my", "to", "of", "for", "and", "or", "in", "on", "at", "about",
    "policy", "policies", "tell", "me", "have", "get",
}  # fmt: skip


def _text(html: str) -> str:
    """A page's body copy (below the title), without markup or page chrome."""
    body = html.split('class="wiki-content"', 1)[-1]
    body = body.split("</h1>", 1)[-1].split('<div class="page-metadata">', 1)[0]
    body = body.rsplit("</div>", 1)[0] if body.rstrip().endswith("</div>") else body
    # Paragraph breaks become spaces, or "number.</p><p>Once" reads "number.Once".
    body = body.replace("</p>", " ")
    text = _TAGS.sub("", body).replace("&ndash;", "–").replace("&amp;", "&")
    return " ".join(text.split())


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def _terms(text: str) -> set[str]:
    return {
        _stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOPWORDS
    }


def _search(query: str, pages: list[dict]) -> list[dict]:
    """The pages that best match the query, best first, at most MAX_PAGES."""
    wanted = _terms(query)
    scored = []
    for page in pages:
        title_hits = len(wanted & _terms(page["title"]))
        body_hits = len(wanted & _terms(_text(page["html"])))
        if title_hits or body_hits:
            scored.append((3 * title_hits + body_hits, page))
    scored.sort(key=lambda item: -item[0])
    return [page for _, page in scored[:MAX_PAGES]]


def _excerpt(html: str) -> str:
    """The first EXCERPT_CHARS of a page's body copy, without markup."""
    return _text(html)[:EXCERPT_CHARS]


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
    payload = json.dumps(
        {
            "query": query,
            "pages": [{"title": p["title"], "text": _text(p["html"])} for p in matches],
        }
    )

    set_tool_attribute("policy.pages", len(matches))
    set_tool_attribute("policy.bytes", len(payload))
    logging.info(f"search_policies returned {len(matches)} pages, {len(payload)} bytes")

    if matches:
        session.record_widget(
            "search_policies",
            "policy",
            {"title": matches[0]["title"], "excerpt": _excerpt(matches[0]["html"])},
        )
    return payload
