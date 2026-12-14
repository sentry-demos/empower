"""Store policy lookup, backed by a mock help-centre export.

search_policies finds the pages that answer the customer's question and returns
only those, as plain text. checkout_agent stops on its first tool, so this
result becomes the delegation's result verbatim and lands in the orchestrator's
next gen_ai.chat call; it must stay small. (It used to return every page of the
export as raw HTML, ~160KB / ~47k tokens.)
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

_STOPWORDS = {
    "a", "an", "and", "are", "can", "do", "does", "for", "how", "i", "is", "it",
    "my", "of", "on", "the", "to", "what", "when", "your", "you", "we", "our",
}  # fmt: skip


def _body_text(html: str) -> str:
    """A page's body copy, without the export's markup and page chrome."""
    body = html.split('class="wiki-content"', 1)[-1]
    body = body.split("</h1>", 1)[-1].split("</div>", 1)[0]
    # Paragraph breaks become spaces, or "number.</p><p>Once" reads "number.Once".
    body = body.replace("</p>", " ")
    text = _TAGS.sub("", body).replace("&ndash;", "–").replace("&amp;", "&")
    return " ".join(text.split())


def _terms(text: str) -> set[str]:
    """Lowercase words, minus stopwords, with a trailing plural 's' dropped."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words} - _STOPWORDS


def _search(query: str, pages: list[dict]) -> list[dict]:
    """The pages that best match the query, as plain text, best first."""
    wanted = _terms(query)
    scored = []
    for page in pages:
        text = _body_text(page["html"])
        score = 3 * len(wanted & _terms(page["title"])) + len(wanted & _terms(text))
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

    export = policy_export.pages()
    pages = _search(query, export)
    result: dict = {"query": query, "pages": pages}
    if not pages:
        # Nothing matched: give titles only so the model can refine the query.
        result["available_pages"] = [page["title"] for page in export]
    payload = json.dumps(result)

    set_tool_attribute("policy.pages", len(pages))
    set_tool_attribute("policy.bytes", len(payload))
    logging.info(f"search_policies returned {len(pages)} pages, {len(payload)} bytes")

    if pages:
        top = pages[0]
        session.record_widget(
            "search_policies",
            "policy",
            {"title": top["title"], "excerpt": top["text"][:EXCERPT_CHARS]},
        )
    return payload
