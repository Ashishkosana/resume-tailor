"""The interview-prep file that ships next to every tailored resume.

The resume is the artifact a recruiter sees. NOTES.md is the artifact *you* need
three weeks later, when a company you barely remember applying to calls and asks
you to walk through the third bullet.

It answers three questions: what did this version change, which of its claims
would you have to revise before defending out loud, and what did the job ask for
that you own but left off the page.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .diff import ClaimDiff
from .factbank import Fact, FactBank
from .tokens import is_licensed, tech_tokens
from .validate import Report

_FLAG = {"green": "🟢", "yellow": "🟡", "red": "🔴"}


@dataclass(frozen=True)
class Notes:
    company: str
    slug: str
    body: str

    def __str__(self) -> str:
        return self.body


def _defensibility(bank: FactBank, cited: Sequence[str]) -> list[str]:
    lines: list[str] = []
    needs_work = []
    for fact_id in sorted(cited):
        fact = bank.get(fact_id)
        if fact is None or fact.defensibility == "green":
            continue
        needs_work.append(fact)

    if not needs_work:
        lines.append("🟢 Every claim on this page is one you have already audited.")
    else:
        lines.append("Review these before the call — they are on the page:")
        for fact in needs_work:
            lines.append(f"- {_FLAG[fact.defensibility]} **{fact.id}** — {fact.defend}")
            if fact.evidence:
                lines.append(f"      evidence: {fact.evidence}")
    return lines


def _worth_mentioning(bank: FactBank, cited: frozenset[str], job_description: str) -> list[str]:
    """Facts the job seems to want that did not fit on one page.

    Not a failure of the tailoring — a one-page resume cuts real things. These
    are the ones to raise in the cover letter or the first call instead.
    """
    wanted = tech_tokens(job_description)
    if not wanted:
        return []

    matches: list[tuple[int, Fact]] = []
    for fact in bank.selectable():
        if fact.id in cited:
            continue
        overlap = sum(1 for key in fact.vocabulary if is_licensed(key, wanted))
        if overlap:
            matches.append((overlap, fact))

    matches.sort(key=lambda pair: (-pair[0], pair[1].id))
    return [f"- **{fact.id}** — {fact.text[:110]}…" for _, fact in matches[:5]]


def build_notes(
    *,
    company: str,
    slug: str,
    bank: FactBank,
    diff: ClaimDiff,
    report: Report,
    job_description: str,
    allow_vendor_names: bool,
    agent_notes: str = "",
) -> Notes:
    naming = (
        "named tools allowed (this job asked for it)" if allow_vendor_names else "vendor-neutral"
    )
    sections: list[str] = [
        f"# {company} — tailored resume",
        "",
        "- **Applied:** (fill in on submit)",
        f"- **Slug:** `{slug}`",
        f"- **Naming:** {naming}",
        f"- **Validation:** {report.summary()}",
        f"- **Facts used:** {len(report.cited)} of {len(bank)} in the bank",
        f"- **Rebuild:** `resume-tailor build {slug}`",
        "",
        "## What changed vs the canonical resume",
        "",
        "```",
        diff.render(),
        "```",
        "",
        "## Defensibility",
        "",
        *_defensibility(bank, sorted(report.cited)),
        "",
    ]

    extras = _worth_mentioning(bank, report.cited, job_description)
    if extras:
        sections += [
            "## Owned, but did not fit on one page",
            "",
            "Raise these in the cover letter or the first call:",
            "",
            *extras,
            "",
        ]

    if agent_notes:
        sections += [
            "## The drafting agent's own account",
            "",
            "```",
            agent_notes.strip(),
            "```",
            "",
        ]

    return Notes(company=company, slug=slug, body="\n".join(sections))
