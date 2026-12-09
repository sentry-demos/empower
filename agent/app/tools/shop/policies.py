"""Store policy lookup, backed by a mock help-centre export.

search_policies returns only the few pages that match the query, as plain text
without the export's markup. checkout_agent stops on its first tool, so this
result becomes the delegation's result verbatim and lands in the orchestrator's
next gen_ai.chat call; it must stay small. policy.pages and policy.bytes on the
tool span record what was returned.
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
_STOPWORDS = {"a", "an", "the", "to", "is", "are", "of", "do", "you", "your", "what", "for", "and", "can", "i", "my"}


def _excerpt(html: str, limit: int | None = EXCERPT_CHARS) -> str:
    """The first `limit` chars of a page's body copy, without markup."""
    body = html.split('class="wiki-content"', 1)[-1]
    body = body.split("</h1>", 1)[-1].split("</div>", 1)[0]
    # Paragraph breaks become spaces, or "number.</p><p>Once" reads "number.Once".
    body = body.replace("</p>", " ")
    text = _TAGS.sub("", body).replace("&ndash;", "–").replace("&amp;", "&")
    return " ".join(text.split())[:limit]


def _page_text(html: str) -> str:
    """A page's body copy as plain text, without the export's chrome."""
    return _excerpt(html, limit=None)


def _terms(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w[:-1] if w.endswith("s") else w for w in words if w not in _STOPWORDS}


def _search(query: str) -> list[dict[str, str]]:
    """The MAX_PAGES pages that best match the query, as plain text."""
    wanted = _terms(query)
    scored = []
    for page in policy_export.pages():
        text = _page_text(page["html"])
        title_terms, body_terms = _terms(page["title"]), _terms(text)
        score = 3 * len(wanted & title_terms) + len(wanted & body_terms)
        if score:
            scored.append((score, {"title": page["title"], "text": text}))
    scored.sort(key=lambda s: -s[0])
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

    matches = _search(query)
    payload = json.dumps(
        {
            "query": query,
            "pages": [{"title": p["title"], "text": p["text"]} for p in matches],
        }
    )

    set_tool_attribute("policy.pages", len(matches))
    set_tool_attribute("policy.bytes", len(payload))
    logging.info(f"search_policies returned {len(matches)} pages, {len(payload)} bytes")

    if matches:
        answer = matches[0]
        session.record_widget(
            "search_policies",
            "policy",
            {"title": answer["title"], "excerpt": answer["text"][:EXCERPT_CHARS]},
        )
    return payload
