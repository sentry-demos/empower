"""Store policy lookup, backed by a mock help-centre export.

search_policies returns only the few pages that match the query, as plain text
without the export's markup. checkout_agent stops on its first tool, so this
result becomes the delegation's result verbatim and lands in the orchestrator's
next gen_ai.chat call; it must stay small. policy.pages and policy.bytes on the
tool span record the size.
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

_WORDS = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "what", "your", "the", "and", "for", "how", "can", "does", "are", "you",
    "policy", "policies", "about", "with", "this", "that", "have", "any",
}  # fmt: skip


def _body_text(html: str) -> str:
    """A page's body copy, without the export's chrome or markup."""
    body = html.split('class="wiki-content"', 1)[-1]
    body = body.split("</h1>", 1)[-1].split("</div>", 1)[0]
    # Paragraph breaks become spaces, or "number.</p><p>Once" reads "number.Once".
    body = body.replace("</p>", " ")
    text = _TAGS.sub("", body).replace("&ndash;", "–").replace("&amp;", "&")
    return " ".join(text.split())


def _excerpt(html: str) -> str:
    """The first EXCERPT_CHARS of a page's body copy, without markup."""
    return _body_text(html)[:EXCERPT_CHARS]


def _stem(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def _terms(text: str) -> list[str]:
    return [_stem(w) for w in _WORDS.findall(text.lower()) if len(w) > 2]


def _rank(query: str, pages: list[dict]) -> list[tuple[dict, str]]:
    """The pages that match the query, best first, each with its body text."""
    wanted = {t for t in _terms(query) if t not in _STOPWORDS}
    scored = []
    for page in pages:
        text = _body_text(page["html"])
        title_terms, body_terms = _terms(page["title"]), _terms(text)
        score = sum(3 * title_terms.count(t) + body_terms.count(t) for t in wanted)
        if score:
            scored.append((score, page, text))
    scored.sort(key=lambda s: -s[0])
    return [(page, text) for _, page, text in scored[:MAX_PAGES]]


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

    matches = _rank(query, policy_export.pages())
    payload = json.dumps(
        {
            "query": query,
            "pages": [{"title": p["title"], "text": text} for p, text in matches],
        }
    )

    set_tool_attribute("policy.pages", len(matches))
    set_tool_attribute("policy.bytes", len(payload))
    logging.info(f"search_policies returned {len(matches)} pages, {len(payload)} bytes")

    if matches:
        answer, _ = matches[0]
        session.record_widget(
            "search_policies",
            "policy",
            {"title": answer["title"], "excerpt": _excerpt(answer["html"])},
        )
    return payload
