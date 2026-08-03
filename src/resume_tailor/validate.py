"""The guardrail: prove the tailored resume invented nothing.

Three checks run over every claim in the document. They are separate because
they fail on different things, and any one of them alone leaves a hole a
plausible-sounding rewrite walks straight through.

**C1 · provenance** — every claim cites a fact id that exists, is defendable,
and was in scope for this run. Catches fluent sentences built entirely from
ordinary words: *"Led a team of four engineers"* contains no unknown technology
and no unknown number, so lexical checks see nothing wrong with it. Only a
missing citation catches that.

**C2 · vocabulary** — every technology-shaped token is licensed by the bank.
Catches the classic keyword stuff: the job description says Kubernetes, so
Kubernetes appears. This is checked bank-wide, because a summary line may
legitimately name technologies that an experience bullet further down evidences.

**C3 · numeric grounding** — every number must be grounded *in a fact the claim
itself cites*. Deliberately narrower than C2. The realistic failure is not an
invented number, it is a true number that drifts: 42 tests becoming 47, or one
project's benchmark reappearing under another project's heading. Bank-wide
number checking would wave both of those through, because the digits really do
exist somewhere in the bank. Scoping to the cited fact is what makes the check
mean something.

Any finding rejects the build. There is no allowlist flag: if a token is
genuinely yours, the fix is to add it to the fact bank, which is exactly the act
of asserting you can defend it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from .factbank import Fact, FactBank
from .render import ClaimElement, claims
from .tokens import is_licensed, numeric_claims, tech_tokens_raw

Check = Literal["provenance", "vocabulary", "numbers"]


@dataclass(frozen=True)
class Finding:
    """One reason the document must not ship."""

    check: Check
    detail: str
    line: int
    excerpt: str

    def __str__(self) -> str:
        return f"line {self.line} [{self.check}] {self.detail}\n    in: {self.excerpt}"


@dataclass(frozen=True)
class Report:
    """The verdict, plus what the document drew on."""

    findings: tuple[Finding, ...]
    cited: frozenset[str]
    claim_count: int

    @property
    def ok(self) -> bool:
        return not self.findings

    def by_check(self, check: Check) -> tuple[Finding, ...]:
        return tuple(f for f in self.findings if f.check == check)

    def summary(self) -> str:
        if self.ok:
            return (
                f"PASS  {self.claim_count} claims, all cited; "
                f"{len(self.cited)} facts used; no unlicensed tokens or numbers"
            )
        counts = ", ".join(
            f"{len(self.by_check(check))} {check}"
            for check in ("provenance", "vocabulary", "numbers")
            if self.by_check(check)
        )
        return f"FAIL  {len(self.findings)} finding(s): {counts}"


def validate(
    html: str,
    bank: FactBank,
    *,
    allow_vendor_names: bool = False,
) -> Report:
    """Check a tailored document against the bank. Empty findings means shippable."""
    elements = claims(html)
    in_scope = {fact.id: fact for fact in bank.selectable(allow_vendor_names=allow_vendor_names)}
    vocabulary = bank.vocabulary(in_scope.keys())

    findings: list[Finding] = []
    cited: set[str] = set()

    for element in elements:
        grounded = _check_provenance(element, bank, in_scope, findings)
        cited.update(fact.id for fact in grounded)
        _check_vocabulary(element, vocabulary, findings)
        _check_numbers(element, grounded, findings)

    return Report(
        findings=tuple(findings),
        cited=frozenset(cited),
        claim_count=len(elements),
    )


# --------------------------------------------------------------------------
# C1 · provenance
# --------------------------------------------------------------------------


def _check_provenance(
    element: ClaimElement,
    bank: FactBank,
    in_scope: dict[str, Fact],
    findings: list[Finding],
) -> list[Fact]:
    """Resolve the element's citations; report anything that does not resolve."""
    if not element.fact_ids:
        findings.append(
            Finding(
                check="provenance",
                detail=(
                    'claim cites no fact — add data-fact="<id>" naming the bank '
                    "entry this line comes from"
                ),
                line=element.line,
                excerpt=element.excerpt,
            )
        )
        return []

    grounded: list[Fact] = []
    for fact_id in element.fact_ids:
        fact = bank.get(fact_id)
        if fact is None:
            findings.append(
                Finding(
                    check="provenance",
                    detail=f"cites {fact_id!r}, which is not in the fact bank",
                    line=element.line,
                    excerpt=element.excerpt,
                )
            )
        elif fact_id not in in_scope:
            reason = (
                "is flagged defensibility: red"
                if not fact.selectable
                else "names a vendor and this run is vendor-neutral "
                "(pass --allow-vendor-names if the job asked for it)"
            )
            findings.append(
                Finding(
                    check="provenance",
                    detail=f"cites {fact_id!r}, which {reason}",
                    line=element.line,
                    excerpt=element.excerpt,
                )
            )
        else:
            grounded.append(fact)
    return grounded


# --------------------------------------------------------------------------
# C2 · vocabulary
# --------------------------------------------------------------------------


def _check_vocabulary(
    element: ClaimElement,
    vocabulary: frozenset[str],
    findings: list[Finding],
) -> None:
    for key, spelling in sorted(tech_tokens_raw(element.text)):
        if not is_licensed(key, vocabulary):
            findings.append(
                Finding(
                    check="vocabulary",
                    detail=(
                        f"{spelling!r} is not in the fact bank — either it is invented, "
                        f"or it is real and belongs in the bank"
                    ),
                    line=element.line,
                    excerpt=element.excerpt,
                )
            )


# --------------------------------------------------------------------------
# C3 · numeric grounding
# --------------------------------------------------------------------------


def _check_numbers(
    element: ClaimElement,
    grounded: list[Fact],
    findings: list[Finding],
) -> None:
    available = [claim for fact in grounded for claim in fact.numbers]

    for claim in numeric_claims(element.text):
        if any(claim.matches(known) for known in available):
            continue

        elsewhere = [known for known in available if known.value == claim.value]
        if elsewhere:
            detail = (
                f"{claim.raw!r} appears in the cited fact(s) but means something else "
                f"there — the number is real, this use of it is not"
            )
        elif grounded:
            cites = ", ".join(fact.id for fact in grounded)
            detail = f"{claim.raw!r} is not grounded by the fact(s) it cites ({cites})"
        else:
            detail = f"{claim.raw!r} has no citation to be grounded by"

        findings.append(
            Finding(
                check="numbers",
                detail=detail,
                line=element.line,
                excerpt=element.excerpt,
            )
        )
