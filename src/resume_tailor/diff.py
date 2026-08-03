"""What changed, in the units a human actually reviews.

A textual diff of two HTML files answers the wrong question. Before approving a
tailored resume you want to know which claims were cut, which were promoted, and
where the wording moved — not which line the ``<li>`` tag sits on.

Because every claim cites a fact id, that comparison is exact rather than
heuristic: the same fact keeps the same id no matter how far it moved or how
much it was reworded.
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass

from .render import ClaimElement, claims


@dataclass(frozen=True)
class Rephrasing:
    fact_id: str
    before: str
    after: str

    def inline(self) -> str:
        """A word-level view of what actually changed in the sentence."""
        parts: list[str] = []
        matcher = difflib.SequenceMatcher(a=self.before.split(), b=self.after.split())
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            before = " ".join(self.before.split()[i1:i2])
            after = " ".join(self.after.split()[j1:j2])
            if tag == "equal":
                parts.append(before)
            elif tag == "delete":
                parts.append(f"[-{before}-]")
            elif tag == "insert":
                parts.append(f"{{+{after}+}}")
            else:
                parts.append(f"[-{before}-]{{+{after}+}}")
        return " ".join(parts)


@dataclass(frozen=True)
class ClaimDiff:
    """The canonical resume versus the tailored one, claim by claim."""

    dropped: tuple[str, ...]
    added: tuple[str, ...]
    rephrased: tuple[Rephrasing, ...]
    before_order: tuple[str, ...]
    after_order: tuple[str, ...]

    @property
    def reordered(self) -> tuple[tuple[str, int, int], ...]:
        """``(fact id, old rank, new rank)`` for facts that moved, biggest move first.

        Ranks are counted among the facts *both* documents kept, so cutting one
        bullet does not report every bullet below it as having moved.
        """
        kept_before = [f for f in self.before_order if f in set(self.after_order)]
        kept_after = [f for f in self.after_order if f in set(self.before_order)]
        positions = {fact_id: index for index, fact_id in enumerate(kept_after)}
        moves = [
            (fact_id, old + 1, positions[fact_id] + 1)
            for old, fact_id in enumerate(kept_before)
            if positions[fact_id] != old
        ]
        moves.sort(key=lambda move: (-(abs(move[1] - move[2])), move[2]))
        return tuple(moves)

    def render(self) -> str:
        lines: list[str] = []
        if self.dropped:
            lines.append("Cut for space / relevance:")
            lines.extend(f"  - {fact_id}" for fact_id in self.dropped)
        if self.added:
            lines.append("Brought in from the bank:")
            lines.extend(f"  + {fact_id}" for fact_id in self.added)
        if self.reordered:
            lines.append("Moved:")
            lines.extend(
                f"  ~ {fact_id}  (#{old} -> #{new})" for fact_id, old, new in self.reordered
            )
        if self.rephrased:
            lines.append("Rephrased:")
            for item in self.rephrased:
                lines.append(f"  {item.fact_id}")
                lines.append(f"      {item.inline()}")
        if not lines:
            lines.append("No claim-level changes.")
        return "\n".join(lines)


def _index(elements: list[ClaimElement]) -> dict[str, str]:
    """Map each cited fact to the text of the claim citing it.

    An element citing several facts contributes its text under each id; that is
    the right granularity here, since the reviewer wants to know "what happened
    to this fact", not "what happened to this tag".
    """
    out: dict[str, str] = {}
    for element in elements:
        for fact_id in element.fact_ids:
            out.setdefault(fact_id, element.text)
    return out


def _order(elements: list[ClaimElement]) -> tuple[str, ...]:
    seen: list[str] = []
    for element in elements:
        for fact_id in element.fact_ids:
            if fact_id not in seen:
                seen.append(fact_id)
    return tuple(seen)


def compare(canonical_html: str, tailored_html: str) -> ClaimDiff:
    """Diff two annotated resumes at the level of the facts they cite."""
    before_claims = claims(canonical_html)
    after_claims = claims(tailored_html)
    before = _index(before_claims)
    after = _index(after_claims)

    rephrased = tuple(
        Rephrasing(fact_id=fact_id, before=before[fact_id], after=after[fact_id])
        for fact_id in before
        if fact_id in after and before[fact_id] != after[fact_id]
    )

    return ClaimDiff(
        dropped=tuple(fact_id for fact_id in _order(before_claims) if fact_id not in after),
        added=tuple(fact_id for fact_id in _order(after_claims) if fact_id not in before),
        rephrased=rephrased,
        before_order=_order(before_claims),
        after_order=_order(after_claims),
    )
