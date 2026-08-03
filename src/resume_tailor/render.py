"""Read a resume's HTML as a list of claims.

A resume is not prose, it is a set of assertions laid out on a page. The
validator needs them one at a time — with the fact ids each one cites — so this
module reduces the document to *claim elements*: the innermost block elements
that actually say something.

Provenance rides along in ``data-fact`` attributes::

    <li data-fact="exp.northwind.ci">Automated the release …</li>

A data attribute is invisible to the renderer, so citations cost the PDF
nothing: same pixels, same text layer, same byte count. Machine-checkable
provenance for free is the whole reason the design puts it here rather than in
a sidecar file that could drift out of sync with the HTML.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

# Block elements that can carry a claim. Headings are excluded: "SUMMARY" and
# "EXPERIENCE" are structure, not assertions about you.
CLAIM_TAGS: frozenset[str] = frozenset({"p", "li", "div"})

# Inline elements whose text belongs to the enclosing claim.
_VOID = frozenset({"br", "hr", "img", "meta", "link", "input"})

# Tags HTML permits you to leave unclosed; a following sibling closes them.
_SELF_CLOSING = frozenset({"li", "p"})

_FACT_SPLIT = re.compile(r"[,\s]+")


@dataclass(frozen=True)
class ClaimElement:
    """One assertion in the document, with whatever it cites."""

    tag: str
    text: str
    fact_ids: tuple[str, ...]
    line: int
    css_class: str | None = None

    @property
    def excerpt(self) -> str:
        """A short form for error messages."""
        return self.text if len(self.text) <= 72 else self.text[:69].rstrip() + "…"


class _ClaimParser(HTMLParser):
    """Collect the innermost claim-bearing elements.

    Only innermost ones: a ``<div class="proj">`` wrapping spans is a claim, but
    a wrapper containing ``<li>`` children is not — otherwise every token would
    be checked twice and every citation would have to be repeated up the tree.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.claims: list[ClaimElement] = []
        self._stack: list[_Frame] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _VOID:
            self._append_text(" ")
            return
        if tag not in CLAIM_TAGS:
            return

        # HTML lets you leave <li> and <p> unclosed, and hand-edited resumes do.
        # Without this the open frame would never be emitted, and a claim that
        # is never collected is a claim that is never checked.
        while self._stack and self._stack[-1].tag == tag and tag in _SELF_CLOSING:
            self._close_top()

        attr = dict(attrs)
        self._stack.append(
            _Frame(
                tag=tag,
                line=self.getpos()[0],
                fact_ids=_parse_facts(attr.get("data-fact")),
                css_class=attr.get("class"),
            )
        )

    def handle_endtag(self, tag: str) -> None:
        if tag not in CLAIM_TAGS or not any(frame.tag == tag for frame in self._stack):
            return
        # Unwind to the matching frame, closing anything left open inside it.
        while self._stack:
            closed = self._stack[-1].tag
            self._close_top()
            if closed == tag:
                return

    def close(self) -> None:
        super().close()
        while self._stack:  # a document that ends mid-element still gets read
            self._close_top()

    def _close_top(self) -> None:
        frame = self._stack.pop()
        text = _collapse(frame.text)
        if text and not frame.has_claim_child:
            self.claims.append(
                ClaimElement(
                    tag=frame.tag,
                    text=text,
                    fact_ids=frame.fact_ids,
                    line=frame.line,
                    css_class=frame.css_class,
                )
            )
        for parent in self._stack:
            parent.has_claim_child = True
        if self._stack:
            self._stack[-1].text += " " + text

    def handle_data(self, data: str) -> None:
        self._append_text(data)

    def _append_text(self, data: str) -> None:
        if self._stack:
            self._stack[-1].text += data


@dataclass
class _Frame:
    tag: str
    line: int
    fact_ids: tuple[str, ...]
    css_class: str | None
    text: str = ""
    has_claim_child: bool = False


def _parse_facts(value: str | None) -> tuple[str, ...]:
    if not value:
        return ()
    return tuple(part for part in _FACT_SPLIT.split(value.strip()) if part)


def _collapse(text: str) -> str:
    """Collapse whitespace, including the non-breaking spaces the layout uses."""
    return " ".join(text.replace("\xa0", " ").split())


def claims(html: str) -> list[ClaimElement]:
    """Every claim element in ``html``, in document order."""
    parser = _ClaimParser()
    parser.feed(html)
    parser.close()
    return parser.claims


def claims_from(path: Path) -> list[ClaimElement]:
    return claims(path.read_text(encoding="utf-8"))


def document_text(html: str) -> str:
    """All claim text joined — what the document says, ignoring layout."""
    return "\n".join(claim.text for claim in claims(html))
