"""The pipeline: seed, draft, validate, build, report — then stop.

Deliberately semi-automatic. The last step writes a draft PDF with ``DRAFT`` in
its filename and a diff for you to read; promoting it to the real filename is a
separate command you run after reading that diff. Nothing here submits anything
anywhere.

The order is load-bearing. Validation runs *before* the PDF is rendered, so a
fabricated claim never reaches a file that looks attachable. Rendering is the
slow step and the one that produces something a tired person could email at
11pm; it should not happen until the content has been proven.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from . import build as build_pdf
from .agent import Agent, AgentResult, CliAgent
from .config import APPROVED_MARKER, DRAFT_SUFFIX, RUN_RECORD, Workspace, kebab, snake_title
from .diff import ClaimDiff, compare
from .factbank import FactBank, load
from .notes import build_notes
from .prompt import build_prompt
from .render import claims
from .validate import Report, validate


class PipelineError(RuntimeError):
    """The run stopped before producing anything."""


@dataclass(frozen=True)
class TailorResult:
    """Everything one run produced, whether or not it passed."""

    slug: str
    company: str
    source: Path
    output_dir: Path
    report: Report
    diff: ClaimDiff | None = None
    pdf: Path | None = None
    build_problems: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return self.report.ok and not self.build_problems and self.pdf is not None


def pdf_filename(bank: FactBank, *, draft: bool) -> str:
    """``Ashish_Kosana_Resume.pdf``, taken from the bank rather than hardcoded."""
    name_fact = bank.get("identity.name")
    stem = snake_title(name_fact.text) if name_fact else "Resume"
    suffix = DRAFT_SUFFIX if draft else ".pdf"
    return f"{stem}_Resume{suffix}" if name_fact else f"Resume{suffix}"


def tailor(
    *,
    company: str,
    job_description: str,
    workspace: Workspace,
    agent: Agent | None = None,
    allow_vendor_names: bool = False,
    render_pdf: bool = True,
) -> TailorResult:
    """Run one tailoring job end to end and leave a reviewable draft behind."""
    if not workspace.exists():
        raise PipelineError(f"workspace is incomplete — missing {workspace.describe_missing()}")

    bank = load(workspace.fact_bank)
    slug = kebab(company)
    source = workspace.source_for(slug)
    out_dir = workspace.output_dir(slug)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Seed a per-company variant from the canonical resume.
    canonical_html = workspace.canonical.read_text(encoding="utf-8")
    source.write_text(canonical_html, encoding="utf-8")
    (out_dir / "JD.md").write_text(job_description.strip() + "\n", encoding="utf-8")

    # 2. Draft. The agent only ever sees facts that are in scope for this run.
    facts = bank.selectable(allow_vendor_names=allow_vendor_names)
    prompt = build_prompt(
        facts=facts,
        job_description=job_description,
        company=company,
        html_filename=source.name,
        allow_vendor_names=allow_vendor_names,
    )
    runner: Agent = agent or CliAgent()
    agent_result: AgentResult = runner.draft(prompt, workspace.html_dir, source)

    # 3. Validate before anything that looks like a finished document exists.
    tailored_html = source.read_text(encoding="utf-8")
    report = validate(tailored_html, bank, allow_vendor_names=allow_vendor_names)
    diff = compare(canonical_html, tailored_html)

    result = TailorResult(
        slug=slug,
        company=company,
        source=source,
        output_dir=out_dir,
        report=report,
        diff=diff,
    )

    _write_reports(
        out_dir=out_dir,
        company=company,
        slug=slug,
        bank=bank,
        diff=diff,
        report=report,
        job_description=job_description,
        allow_vendor_names=allow_vendor_names,
        agent_notes=agent_result.notes,
    )

    if not report.ok or not render_pdf:
        return result

    # 4. Render, with the fail-closed checks the bank itself supplies.
    built = build_pdf.build(
        source,
        out_dir / pdf_filename(bank, draft=True),
        required_patterns=bank.required_patterns(
            {fid for claim in claims(tailored_html) for fid in claim.fact_ids}
        ),
    )
    return TailorResult(
        slug=slug,
        company=company,
        source=source,
        output_dir=out_dir,
        report=report,
        diff=diff,
        pdf=built.path,
        build_problems=built.problems,
    )


def _write_reports(
    *,
    out_dir: Path,
    company: str,
    slug: str,
    bank: FactBank,
    diff: ClaimDiff,
    report: Report,
    job_description: str,
    allow_vendor_names: bool,
    agent_notes: str,
) -> None:
    (out_dir / "DIFF.txt").write_text(diff.render() + "\n", encoding="utf-8")
    # A machine-readable record of how the run was configured. `approve` reads
    # this back rather than re-deriving the settings, so the resume is approved
    # under exactly the rules it was drafted under.
    (out_dir / RUN_RECORD).write_text(
        json.dumps(
            {
                "company": company,
                "slug": slug,
                "allow_vendor_names": allow_vendor_names,
                "facts_cited": sorted(report.cited),
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    notes = build_notes(
        company=company,
        slug=slug,
        bank=bank,
        diff=diff,
        report=report,
        job_description=job_description,
        allow_vendor_names=allow_vendor_names,
        agent_notes=agent_notes,
    )
    (out_dir / "NOTES.md").write_text(str(notes) + "\n", encoding="utf-8")


def approve(slug: str, workspace: Workspace) -> Path:
    """Promote a reviewed draft to its real filename.

    Revalidates first. The draft on disk is a file you could have hand-edited
    between review and approval, and the guarantee is meant to hold for the
    artifact that actually ships, not for the one that was checked earlier.
    """
    out_dir = workspace.output_dir(slug)
    bank = load(workspace.fact_bank)
    source = workspace.source_for(slug)

    if not source.exists():
        raise PipelineError(f"no tailored resume for {slug!r} — run `tailor` first")

    draft = out_dir / pdf_filename(bank, draft=True)
    if not draft.exists():
        raise PipelineError(f"no draft PDF at {draft} — the last run did not get that far")

    marker = out_dir / APPROVED_MARKER
    record_path = out_dir / RUN_RECORD
    if not record_path.exists():
        raise PipelineError(f"no run record at {record_path} — re-run `tailor` for {slug!r}")
    record = json.loads(record_path.read_text(encoding="utf-8"))
    allow_vendor_names = bool(record.get("allow_vendor_names", False))

    report = validate(
        source.read_text(encoding="utf-8"), bank, allow_vendor_names=allow_vendor_names
    )
    if not report.ok:
        raise PipelineError(
            f"the tailored resume no longer validates — {report.summary()}\n"
            "approval is refused; re-run `validate` to see the findings"
        )

    final = out_dir / pdf_filename(bank, draft=False)
    shutil.move(str(draft), str(final))
    stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    marker.write_text(f"approved {stamp}\n{report.summary()}\n", encoding="utf-8")
    return final
