"""The golden case: a resume variant that was tailored by hand before this tool.

Somewhere in a private workspace there is a resume someone wrote by hand,
carefully, for a real job. If the rules encoded here are right, that resume
passes them — and if it does not, the rules are wrong, not the resume. It is the
only test in the suite whose answer key was not produced by the code under test.

The expectations live in the private workspace too (`expected/golden.json`), so
this file asserts the *shape* of the guarantee without publishing anyone's
resume. Everything is skipped when no private workspace is present, which is the
case in CI and for anyone who clones the repository.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from resume_tailor import build
from resume_tailor.agent import replay
from resume_tailor.config import Workspace
from resume_tailor.factbank import load
from resume_tailor.pipeline import tailor
from resume_tailor.render import claims
from resume_tailor.validate import validate

pytestmark = pytest.mark.requires_private

PRIVATE = Path(__file__).resolve().parents[1] / "private"
SPEC = PRIVATE / "expected" / "golden.json"


@pytest.fixture
def spec() -> dict[str, Any]:
    if not SPEC.exists() or not (PRIVATE / "fact-bank.md").exists():
        pytest.skip("no private workspace with a golden case")
    loaded: dict[str, Any] = json.loads(SPEC.read_text(encoding="utf-8"))
    return loaded


@pytest.fixture
def workspace(spec: dict[str, Any]) -> Workspace:
    return Workspace(root=PRIVATE)


@pytest.fixture
def golden(spec: dict[str, Any]) -> Path:
    return PRIVATE / "expected" / str(spec["html"])


def run(workspace: Workspace, spec: dict[str, Any], golden: Path):  # type: ignore[no-untyped-def]
    return tailor(
        company=spec["company"],
        job_description=(PRIVATE / "jd" / spec["jd"]).read_text(encoding="utf-8"),
        workspace=workspace,
        agent=replay(golden),
        allow_vendor_names=spec["allow_vendor_names"],
        render_pdf=False,
    )


def test_the_canonical_resume_validates_against_its_own_bank(workspace: Workspace) -> None:
    """Everything downstream is meaningless if the starting point is unsound."""
    bank = load(workspace.fact_bank)
    report = validate(workspace.canonical.read_text(encoding="utf-8"), bank)
    assert report.ok, report.summary()


def test_the_hand_tailored_variant_passes(
    workspace: Workspace, spec: dict[str, Any], golden: Path
) -> None:
    bank = load(workspace.fact_bank)
    report = validate(
        golden.read_text(encoding="utf-8"), bank, allow_vendor_names=spec["allow_vendor_names"]
    )
    assert report.ok, "\n".join(str(finding) for finding in report.findings)


def test_the_naming_toggle_is_load_bearing(
    workspace: Workspace, spec: dict[str, Any], golden: Path
) -> None:
    """This job is the documented exception; under the default it must be refused."""
    if not spec["allow_vendor_names"]:
        pytest.skip("this golden case is not a vendor-named one")

    bank = load(workspace.fact_bank)
    report = validate(golden.read_text(encoding="utf-8"), bank)
    assert not report.ok
    assert any("vendor" in finding.detail for finding in report.findings)


def test_the_pipeline_reproduces_the_hand_tailored_variant(
    workspace: Workspace, spec: dict[str, Any], golden: Path
) -> None:
    result = run(workspace, spec, golden)
    assert result.slug == spec["slug"]
    assert result.report.ok, result.report.summary()


def test_the_diff_matches_the_notes_written_by_hand(
    workspace: Workspace, spec: dict[str, Any], golden: Path
) -> None:
    """The hand-written notes said what changed. The tool must find the same."""
    result = run(workspace, spec, golden)
    assert result.diff is not None
    assert set(spec["dropped"]) <= set(result.diff.dropped)
    assert set(spec["added"]) <= set(result.diff.added)


def test_the_hand_written_defensibility_flags_are_in_the_bank(
    workspace: Workspace, spec: dict[str, Any]
) -> None:
    """Flags that used to live in a notes file are now data the tool enforces."""
    bank = load(workspace.fact_bank)
    for fact_id, needle in spec["yellow"].items():
        fact = bank.get(fact_id)
        assert fact is not None, fact_id
        assert fact.defensibility == "yellow"
        assert fact.defend and needle in fact.defend


@pytest.mark.requires_chrome
def test_the_rendered_pdf_matches_the_one_built_by_hand(
    workspace: Workspace, spec: dict[str, Any], golden: Path, tmp_path: Path
) -> None:
    """Not "close enough" — the same text layer, from the same layout, on one page."""
    reference = PRIVATE / "expected" / spec["reference_pdf"]
    if not reference.exists():
        pytest.skip("no reference PDF for the golden case")
    try:
        build.find_chrome()
    except build.BuildError:
        pytest.skip("no Chrome/Chromium on this machine")

    # Render beside the stylesheet, the way the pipeline does. Rendering the
    # golden file where it sits produces an unstyled two-page document — which
    # the builder does catch, but that is a different test.
    staged = tmp_path / golden.name
    staged.write_text(golden.read_text(encoding="utf-8"), encoding="utf-8")
    shutil.copy(workspace.html_dir / "_style.css", tmp_path / "_style.css")

    bank = load(workspace.fact_bank)
    out = tmp_path / "golden.pdf"
    cited = {fid for claim in claims(staged.read_text(encoding="utf-8")) for fid in claim.fact_ids}
    result = build.build(staged, out, required_patterns=bank.required_patterns(cited))

    assert result.ok, result.problems
    assert build.extract_text(out) == build.extract_text(reference)
