"""Store policy lookup, backed by a mock help-centre export.

search_policies ranks the export's pages against the customer's question and
returns the best few as plain text (no export markup). checkout_agent stops on
its first tool, so this result becomes the delegation's result verbatim and
lands in the orchestrator's next gen_ai.chat call; it has to stay small.
policy.pages and policy.bytes on the tool span record what was returned.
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

# Pages returned to the model per question: enough to cover a question that
# spans topics, few enough to keep the answer to a normal turn's size.
MAX_PAGES = 3

_STOPWORDS = frozenset(
    "a an and are about can do does for how i in is it me my of on or our the to"
    " what when where which who why you your".split()
)


def _page_text(html: str) -> str:
    """A page's body copy as plain text: no export chrome, styles or scripts."""
    body = html.split('class="wiki-content"', 1)[-1]
    body = body.split("</h1>", 1)[-1].split('<div class="page-metadata">', 1)[0]
    # Paragraph breaks become spaces, or "number.</p><p>Once" reads "number.Once".
    body = body.replace("</p>", " ")
    text = _TAGS.sub(" ", body).replace("&ndash;", "–").replace("&amp;", "&")
    return " ".join(text.split())


def _terms(text: str) -> list[str]:
    """Lower-cased search terms, crudely stemmed (plural 's' dropped)."""
    words = re.findall(r"[a-z0-9]+", text.lower())
    return [w[:-1] if len(w) > 3 and w.endswith("s") else w for w in words if w not in _STOPWORDS]


def _score(terms: list[str], title: str, text: str) -> int:
    """Title hits count triple; a term hits a word it is a prefix of."""
    title_words = re.findall(r"[a-z0-9]+", title.lower())
    text_words = re.findall(r"[a-z0-9]+", text.lower())
    score = 0
    for term in terms:
        score += 3 * sum(w.startswith(term) for w in title_words)
        score += sum(w.startswith(term) for w in text_words)
    return score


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

    terms = _terms(query)
    scored = []
    for page in policy_export.pages():
        text = _page_text(page["html"])
        score = _score(terms, page["title"], text)
        if score:
            scored.append((score, page, text))
    # Best match first; sorted() is stable so ties keep export order.
    scored.sort(key=lambda item: -item[0])
    top = scored[:MAX_PAGES]

    pages = [{"title": page["title"], "text": text} for _, page, text in top]
    payload = json.dumps({"query": query, "pages": pages})

    set_tool_attribute("policy.pages", len(pages))
    set_tool_attribute("policy.bytes", len(payload))
    logging.info(f"search_policies returned {len(pages)} pages, {len(payload)} bytes")

    if top:
        _, answer, text = top[0]
        session.record_widget(
            "search_policies",
            "policy",
            {"title": answer["title"], "excerpt": text[:EXCERPT_CHARS]},
        )
    return payload
