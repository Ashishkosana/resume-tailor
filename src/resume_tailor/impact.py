"""The strength pass: is this bullet worth the six seconds it will get?

The three validate checks are fail-closed and answer one question — *is this
true?* They cannot tell a strong true bullet from a weak true one. "Worked on
the billing service" passes all three and still loses the job, because a
recruiter skimming forty resumes reads it as someone who was nearby while
work happened.

So this is a separate pass with a different contract. It **warns, never
rejects**. A true bullet with no number in it is still true, and there are
bullets that should not carry one. Refusing to render over a missing digit
would push a real number to be invented, which is precisely what the rest of
this tool exists to prevent.

Three things get flagged:

**ownership** — the bullet does not open with a verb that says *I did this*.
Recruiters read the first two words and move on; "Responsible for X" and
"Built X" describe the same work and signal opposite things.

**evidence** — no number anywhere in the bullet. Not every bullet needs one,
but a resume where most bullets have none reads as unverifiable.

**hedge** — "several services", "various improvements". A vague quantity is a
number the writer had and threw away. The fix is to go count it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from .render import ClaimElement, claims

Weakness = Literal["ownership", "evidence", "hedge"]

# Sections whose bullets are claims about what he did. "Skills" is a keyword
# list and "Education" is a credential; neither is improved by a leading verb.
SCORED_SECTIONS: frozenset[str] = frozenset(
    {
        "Experience",
        "Work Experience",
        "Professional Experience",
        "Projects",
        "Open Source",
        "Selected Projects",
    }
)

# Verbs that assert authorship. Deliberately not a thesaurus dump: each one
# claims a decision was his. "Participated" and "Supported" are absent on
# purpose.
_VERBS = (
    "added architected audited authored automated benchmarked broke built "
    "cached consolidated converted created cut debugged decomposed deleted "
    "caught closed delivered deployed designed diagnosed documented doubled "
    "drove eliminated enforced engineered established expanded extended fixed "
    "found generalized handled hardened identified implemented improved "
    "instrumented integrated introduced "
    "landed launched led localized maintained measured merged migrated modeled "
    "modelled negotiated "
    "optimized owned packaged parallelized ported presented prevented profiled "
    "proposed "
    "prototyped provisioned published ran rebuilt reclaimed recovered reduced refactored "
    "released removed replaced resolved rewrote scaled scoped secured shipped "
    "simplified solved specified sped stabilized standardized taught tested "
    "traced trimmed tuned unblocked upstreamed validated verified wired wrote"
)
OWNERSHIP_VERBS: frozenset[str] = frozenset(_VERBS.split())

# Openers that describe proximity to work rather than authorship of it.
WEAK_OPENERS: tuple[tuple[str, str], ...] = (
    (r"^responsible for\b", "'Responsible for' is a job description, not a thing you did"),
    (r"^worked (on|with|in)\b", "'Worked on' does not say what you decided or shipped"),
    (r"^helped\b", "'Helped' hands the credit to someone unnamed"),
    (r"^assisted\b", "'Assisted' reads as secondary on your own work"),
    (r"^participated in\b", "'Participated in' claims attendance, not authorship"),
    (r"^(was )?involved in\b", "'Involved in' is the weakest possible ownership claim"),
    (r"^contributed to\b", "'Contributed to' hides how much of it was yours"),
    (r"^collaborated (on|with)\b", "open with what you built; collaboration can follow"),
    (r"^supported\b", "'Supported' sounds like on-call for someone else's system"),
    (r"^(utilized|leveraged)\b", "you used a tool to do something — lead with the something"),
    (r"^gained (experience|exposure)\b", "this describes learning, not delivering"),
    (r"^(was )?tasked with\b", "'Tasked with' says someone else decided; you executed"),
    (r"^part of (a|the) team\b", "the team's work is not a claim about you"),
)

# Quantity words standing where a real count belongs.
HEDGES: tuple[str, ...] = (
    "several",
    "various",
    "multiple",
    "numerous",
    "a number of",
    "many",
    "a variety of",
    "significantly",
    "substantially",
    "dramatically",
    "greatly",
)

# Spelled-out counts are evidence too: "zero double-charges" is a measurement.
SPELLED_NUMBERS: tuple[str, ...] = (
    "zero",
    "no ",
    "every",
    "exactly once",
    "first",
    "sole",
)

_HEDGE_RE = re.compile(r"\b(" + "|".join(re.escape(h) for h in HEDGES) + r")\b", re.I)
_H2_RE = re.compile(r"<h2[^>]*>(.*?)</h2>", re.S | re.I)
_TAG_RE = re.compile(r"<[^>]+>")


@dataclass(frozen=True)
class Note:
    """One bullet that could carry more weight than it does."""

    kind: Weakness
    detail: str
    line: int
    excerpt: str

    def __str__(self) -> str:
        return f"line {self.line} [{self.kind}] {self.detail}\n    in: {self.excerpt}"


@dataclass(frozen=True)
class Assessment:
    """How hard the document's bullets are working."""

    notes: tuple[Note, ...]
    scored: int
    with_number: int
    with_ownership: int

    @property
    def clean(self) -> bool:
        return not self.notes

    def summary(self) -> str:
        if not self.scored:
            return "IMPACT  no scored bullets found"
        pct = round(100 * self.with_number / self.scored)
        verbs = round(100 * self.with_ownership / self.scored)
        return (
            f"IMPACT  {self.with_number}/{self.scored} bullets carry a number ({pct}%), "
            f"{self.with_ownership}/{self.scored} open with an ownership verb ({verbs}%)"
        )


def sections(html: str) -> list[tuple[int, str]]:
    """Line number and title of each ``<h2>``, in document order."""
    found: list[tuple[int, str]] = []
    for match in _H2_RE.finditer(html):
        line = html.count("\n", 0, match.start()) + 1
        found.append((line, _TAG_RE.sub("", match.group(1)).strip()))
    return found


def _section_at(line: int, headings: list[tuple[int, str]]) -> str | None:
    current = None
    for heading_line, title in headings:
        if heading_line <= line:
            current = title
        else:
            break
    return current


def _is_scored(element: ClaimElement, headings: list[tuple[int, str]]) -> bool:
    # Only list items: a div.role or div.proj is a header line, and the
    # summary paragraph is prose that legitimately opens with "Backend engineer".
    if element.tag != "li" or element.css_class:
        return False
    return _section_at(element.line, headings) in SCORED_SECTIONS


def _has_number(text: str) -> bool:
    if any(char.isdigit() for char in text):
        return True
    lowered = text.lower()
    return any(word in lowered for word in SPELLED_NUMBERS)


def _first_verb(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.split(" ", 1)[0].lower()) if text else ""


def assess(html: str) -> Assessment:
    """Score every experience and project bullet for ownership and evidence."""
    headings = sections(html)
    notes: list[Note] = []
    scored = with_number = with_ownership = 0

    for element in claims(html):
        if not _is_scored(element, headings):
            continue
        scored += 1
        text = element.text.strip()
        lowered = text.lower()

        for pattern, detail in WEAK_OPENERS:
            if re.match(pattern, lowered):
                notes.append(Note("ownership", detail, element.line, element.excerpt))
                break
        else:
            if _first_verb(text) in OWNERSHIP_VERBS:
                with_ownership += 1
            else:
                notes.append(
                    Note(
                        "ownership",
                        f"opens with {text.split(' ', 1)[0]!r}; lead with a verb that "
                        "says you decided and shipped it (Built, Designed, Cut, Shipped)",
                        element.line,
                        element.excerpt,
                    )
                )

        if _has_number(text):
            with_number += 1
        else:
            notes.append(
                Note(
                    "evidence",
                    "no number in this bullet — scale, count, latency, cost or "
                    "test coverage, whichever you can actually defend",
                    element.line,
                    element.excerpt,
                )
            )

        hedge = _HEDGE_RE.search(lowered)
        if hedge:
            notes.append(
                Note(
                    "hedge",
                    f"{hedge.group(0)!r} is a number you already have — go count it",
                    element.line,
                    element.excerpt,
                )
            )

    notes.sort(key=lambda note: (note.line, note.kind))
    return Assessment(
        notes=tuple(notes),
        scored=scored,
        with_number=with_number,
        with_ownership=with_ownership,
    )
