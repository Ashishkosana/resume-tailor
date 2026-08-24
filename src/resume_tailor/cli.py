"""Command line entry point.

Exit codes are meaningful, because this is meant to run in a script and in CI:
``0`` the thing you asked for succeeded, ``1`` a check failed and nothing shipped,
``2`` the command itself was wrong.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from . import build as build_pdf
from .agent import AgentError, replay
from .config import Workspace, resolve
from .factbank import FactBankError, load
from .impact import assess
from .pipeline import PipelineError, approve, pdf_filename, tailor
from .render import claims
from .validate import validate

OK, FAILED, MISUSE = 0, 1, 2


def _add_workspace_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--workspace",
        type=Path,
        default=None,
        help="directory holding fact-bank.md and html/ (default: private/, else example/)",
    )
    parser.add_argument(
        "--canonical",
        default="canonical",
        help="name of the untailored resume variant in html/ (default: canonical)",
    )


def _workspace(args: argparse.Namespace) -> Workspace:
    return resolve(args.workspace, canonical=args.canonical)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="resume-tailor",
        description="Tailor a resume by selecting, reordering and rephrasing facts you own.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_tailor = sub.add_parser("tailor", help="draft a tailored resume for one job")
    p_tailor.add_argument("company")
    p_tailor.add_argument("jd", type=Path, help="file containing the job description")
    p_tailor.add_argument(
        "--allow-vendor-names",
        action="store_true",
        help="permit facts that name specific vendors or products (off by default)",
    )
    p_tailor.add_argument("--no-pdf", action="store_true", help="skip rendering; validate only")
    p_tailor.add_argument(
        "--replay",
        type=Path,
        default=None,
        help="use a prepared draft instead of calling an LLM (for demos and tests)",
    )
    _add_workspace_flags(p_tailor)

    p_validate = sub.add_parser("validate", help="check a resume against the fact bank")
    p_validate.add_argument("target", help="a slug, or a path to an HTML file")
    p_validate.add_argument("--allow-vendor-names", action="store_true")
    p_validate.add_argument(
        "--quiet-impact",
        action="store_true",
        help="skip the ownership/number strength pass",
    )
    _add_workspace_flags(p_validate)

    p_impact = sub.add_parser(
        "impact",
        help="score bullets for ownership verbs and hard numbers (advisory)",
    )
    p_impact.add_argument("target", help="a slug, or a path to an HTML file")
    p_impact.add_argument(
        "--strict",
        action="store_true",
        help="exit 1 if any bullet is weak (for CI)",
    )
    _add_workspace_flags(p_impact)

    p_build = sub.add_parser("build", help="re-render a tailored resume to PDF")
    p_build.add_argument("slug")
    p_build.add_argument("--allow-vendor-names", action="store_true")
    _add_workspace_flags(p_build)

    p_approve = sub.add_parser("approve", help="promote a reviewed draft to its real filename")
    p_approve.add_argument("slug")
    _add_workspace_flags(p_approve)

    p_facts = sub.add_parser("facts", help="parse the fact bank and summarise it")
    p_facts.add_argument("--tag", default=None, help="only facts carrying this tag")
    _add_workspace_flags(p_facts)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        handler = {
            "tailor": _cmd_tailor,
            "validate": _cmd_validate,
            "impact": _cmd_impact,
            "build": _cmd_build,
            "approve": _cmd_approve,
            "facts": _cmd_facts,
        }[args.command]
        return handler(args)
    except (FactBankError, PipelineError, AgentError, build_pdf.BuildError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return FAILED


# --------------------------------------------------------------------------


def _cmd_tailor(args: argparse.Namespace) -> int:
    workspace = _workspace(args)
    if not args.jd.exists():
        print(f"error: no job description at {args.jd}", file=sys.stderr)
        return MISUSE

    result = tailor(
        company=args.company,
        job_description=args.jd.read_text(encoding="utf-8"),
        workspace=workspace,
        agent=replay(args.replay) if args.replay else None,
        allow_vendor_names=args.allow_vendor_names,
        render_pdf=not args.no_pdf,
    )

    print(f"\n{args.company}  ->  {result.output_dir}/")
    print(f"  {result.report.summary()}")

    if not result.report.ok:
        for finding in result.report.findings:
            print(f"  {finding}")
        print("\n  nothing was rendered. Fix the draft, or add the fact to the bank.")
        return FAILED

    if result.build_problems:
        print("\n  BUILD FAILED — no PDF was written:")
        for problem in result.build_problems:
            print(f"    - {problem}")
        return FAILED

    if result.diff is not None:
        print("\n" + _indent(result.diff.render()))

    if result.pdf is not None:
        print(f"\n  draft PDF: {result.pdf}")
        print(f"  review {result.output_dir}/DIFF.txt and NOTES.md, then:")
        print(f"      resume-tailor approve {result.slug}")
    return OK


def _cmd_validate(args: argparse.Namespace) -> int:
    workspace = _workspace(args)
    bank = load(workspace.fact_bank)

    target = Path(args.target)
    if not target.exists():
        target = workspace.source_for(args.target)
    if not target.exists():
        print(f"error: no such resume {args.target!r}", file=sys.stderr)
        return MISUSE

    html = target.read_text(encoding="utf-8")
    report = validate(html, bank, allow_vendor_names=args.allow_vendor_names)
    print(f"{target}: {report.summary()}")
    for finding in report.findings:
        print(f"  {finding}")

    # Advisory, and printed even on a failed validate: a weak bullet and an
    # ungrounded one are different problems and he will want to fix both in
    # the same editing pass.
    if not args.quiet_impact:
        strength = assess(html)
        print(f"{target}: {strength.summary()}")
        for note in strength.notes:
            print(f"  {note}")

    return OK if report.ok else FAILED


def _cmd_impact(args: argparse.Namespace) -> int:
    workspace = _workspace(args)
    target = Path(args.target)
    if not target.exists():
        target = workspace.source_for(args.target)
    if not target.exists():
        print(f"error: no such resume {args.target!r}", file=sys.stderr)
        return MISUSE

    strength = assess(target.read_text(encoding="utf-8"))
    print(f"{target}: {strength.summary()}")
    for note in strength.notes:
        print(f"  {note}")
    return FAILED if args.strict and not strength.clean else OK


def _cmd_build(args: argparse.Namespace) -> int:
    workspace = _workspace(args)
    bank = load(workspace.fact_bank)
    source = workspace.source_for(args.slug)
    if not source.exists():
        print(f"error: no tailored resume for {args.slug!r}", file=sys.stderr)
        return MISUSE

    report = validate(
        source.read_text(encoding="utf-8"), bank, allow_vendor_names=args.allow_vendor_names
    )
    if not report.ok:
        print(f"{report.summary()} — refusing to render", file=sys.stderr)
        for finding in report.findings:
            print(f"  {finding}", file=sys.stderr)
        return FAILED

    out = workspace.output_dir(args.slug) / pdf_filename(bank, draft=True)
    cited = {fid for claim in claims(source.read_text(encoding="utf-8")) for fid in claim.fact_ids}
    result = build_pdf.build(source, out, required_patterns=bank.required_patterns(cited))
    if not result.ok:
        print("BUILD FAILED — nothing was written:", file=sys.stderr)
        for problem in result.problems:
            print(f"  - {problem}", file=sys.stderr)
        return FAILED
    print(f"OK  {out}  {result.size:,} bytes  (1 page, font embedded, text layer checked)")
    return OK


def _cmd_approve(args: argparse.Namespace) -> int:
    final = approve(args.slug, _workspace(args))
    print(f"approved: {final}")
    return OK


def _cmd_facts(args: argparse.Namespace) -> int:
    workspace = _workspace(args)
    bank = load(workspace.fact_bank)
    facts = [f for f in bank if args.tag is None or args.tag in f.tags]

    for fact in facts:
        flags = []
        if fact.vendor_named:
            flags.append("vendor-named")
        if fact.defensibility != "green":
            flags.append(fact.defensibility)
        marker = f"  [{', '.join(flags)}]" if flags else ""
        print(f"{fact.id}  ({fact.kind}){marker}")
        print(f"    {fact.text[:100]}{'…' if len(fact.text) > 100 else ''}")

    print(f"\n{len(facts)} fact(s); {len(bank.selectable())} selectable by default")
    return OK


def _indent(text: str, prefix: str = "  ") -> str:
    return "\n".join(prefix + line for line in text.splitlines())


if __name__ == "__main__":
    sys.exit(main())
