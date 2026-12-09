"""Store policy lookup, backed by a mock help-centre export.

search_policies finds the pages that answer the customer's question and returns
them as plain text. checkout_agent stops on its first tool, so this result
becomes the delegation's result verbatim and lands in the orchestrator's next
gen_ai.chat call; it must therefore stay small (query-matched, markup-free).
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


def _body_text(html: str) -> str:
    """A page's body copy, without the export's markup and page chrome."""
    body = html.split('class="wiki-content"', 1)[-1]
    body = body.split("</h1>", 1)[-1]
    # The macro boxes nest a <div>, so stop at the page-metadata block instead.
    body = body.split('<div class="page-metadata">', 1)[0]
    # Paragraph breaks become spaces, or "number.</p><p>Once" reads "number.Once".
    body = body.replace("</p>", " ")
    text = _TAGS.sub("", body).replace("&ndash;", "–").replace("&amp;", "&")
    return " ".join(text.split())


# Words in a question that say nothing about which page answers it.
_STOPWORDS = frozenset(
    "a an and are can do does for how i is it me my of on or the to what when "
    "where which with you your policy policies".split()
)
MAX_PAGES = 3


def _terms(text: str) -> set[str]:
    """Lower-cased words, with a trailing plural 's' dropped so returns ~ return."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words}


def _search(query: str) -> list[dict]:
    """The pages that best match the query, best first, as plain text."""
    wanted = _terms(query) - _STOPWORDS
    scored = []
    for page in policy_export.pages():
        text = _body_text(page["html"])
        title_terms = _terms(page["title"])
        body_terms = _terms(text)
        score = 3 * len(wanted & title_terms) + len(wanted & body_terms)
        if score:
            scored.append((score, {"id": page["id"], "title": page["title"], "text": text}))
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

    pages = _search(query)
    payload = json.dumps({"query": query, "pages": pages})

    set_tool_attribute("policy.pages", len(pages))
    set_tool_attribute("policy.bytes", len(payload))
    logging.info(f"search_policies returned {len(pages)} pages, {len(payload)} bytes")

    if pages:
        best = pages[0]
        session.record_widget(
            "search_policies",
            "policy",
            {"title": best["title"], "excerpt": best["text"][:EXCERPT_CHARS]},
        )
    return payload
