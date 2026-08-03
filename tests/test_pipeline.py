"""End to end, on the example workspace, with no network and no browser.

The drafting agent is faked. That is not a compromise: the agent is the one part
of this pipeline whose behaviour the tool does not control, and everything the
tool *does* control — what the agent is shown, what happens to what it returns,
and what is allowed to reach a PDF — is exactly what these tests cover.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from resume_tailor.agent import FakeAgent, replay
from resume_tailor.config import Workspace
from resume_tailor.pipeline import PipelineError, approve, tailor

EXAMPLE = Path(__file__).resolve().parents[1] / "example"


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    """A throwaway copy of the example workspace."""
    root = tmp_path / "workspace"
    shutil.copytree(EXAMPLE, root)
    return Workspace(root=root)


def jd(workspace: Workspace) -> str:
    return (workspace.root / "jd" / "acme-freight.md").read_text(encoding="utf-8")


def run(workspace: Workspace, agent: FakeAgent, *, allow_vendor_names: bool = False):  # type: ignore[no-untyped-def]
    return tailor(
        company="Acme Freight",
        job_description=jd(workspace),
        workspace=workspace,
        agent=agent,
        allow_vendor_names=allow_vendor_names,
        render_pdf=False,  # rendering needs a browser; covered by test_build.py
    )


# --------------------------------------------------------------------------
# The happy path
# --------------------------------------------------------------------------


def test_a_good_draft_produces_a_reviewable_bundle(workspace: Workspace) -> None:
    result = run(workspace, replay(workspace.root / "expected" / "acme-freight.html"))

    assert result.report.ok, result.report.summary()
    out = result.output_dir
    assert (out / "JD.md").exists()
    assert (out / "DIFF.txt").exists()
    assert (out / "NOTES.md").exists()
    assert (out / "run.json").exists()


def test_the_diff_names_what_was_cut_and_moved(workspace: Workspace) -> None:
    result = run(workspace, replay(workspace.root / "expected" / "acme-freight.html"))
    assert result.diff is not None
    assert "skill.workflow" in result.diff.dropped
    assert result.diff.reordered


def test_notes_flag_the_claims_you_would_have_to_revise(workspace: Workspace) -> None:
    """The yellow fact is on the page, so it must appear in the prep notes."""
    result = run(workspace, replay(workspace.root / "expected" / "acme-freight.html"))
    notes = (result.output_dir / "NOTES.md").read_text(encoding="utf-8")
    assert "exp.northwind.oncall" in notes
    assert "postmortems" in notes


# --------------------------------------------------------------------------
# What the agent is allowed to see
# --------------------------------------------------------------------------


def test_undefendable_facts_never_reach_the_agent(workspace: Workspace) -> None:
    """The strongest guarantee in the tool: it cannot use what it never saw."""
    agent = replay(workspace.root / "expected" / "acme-freight.html")
    run(workspace, agent)

    (prompt,) = agent.prompts
    assert "exp.northwind.legacy" not in prompt
    assert "Perl" not in prompt


def test_vendor_named_facts_are_withheld_unless_the_job_asks(workspace: Workspace) -> None:
    neutral = replay(workspace.root / "expected" / "acme-freight.html")
    run(workspace, neutral)
    assert "skill.ai" not in neutral.prompts[0]

    named = replay(workspace.root / "expected" / "acme-freight.html")
    run(workspace, named, allow_vendor_names=True)
    assert "skill.ai" in named.prompts[0]


def test_the_run_records_how_it_was_configured(workspace: Workspace) -> None:
    result = run(
        workspace,
        replay(workspace.root / "expected" / "acme-freight.html"),
        allow_vendor_names=True,
    )
    record = json.loads((result.output_dir / "run.json").read_text(encoding="utf-8"))
    assert record["allow_vendor_names"] is True
    assert record["company"] == "Acme Freight"


# --------------------------------------------------------------------------
# What happens when the agent misbehaves
# --------------------------------------------------------------------------


def fabricate(html: Path) -> None:
    """Stand in for a model that stuffed a keyword and inflated a number."""
    text = html.read_text(encoding="utf-8")
    text = text.replace(
        "12,000 shipments per day at 99.95% availability",
        "40,000 shipments per day at 99.99% availability on Kubernetes",
    )
    html.write_text(text, encoding="utf-8")


def test_a_fabricated_draft_produces_no_pdf(workspace: Workspace) -> None:
    result = run(workspace, FakeAgent(apply=fabricate))
    assert not result.report.ok
    assert result.pdf is None
    checks = {finding.check for finding in result.report.findings}
    assert checks == {"vocabulary", "numbers"}


def test_a_fabricated_draft_is_still_reported_on(workspace: Workspace) -> None:
    """You need to see *why* it failed, so the notes are written either way."""
    result = run(workspace, FakeAgent(apply=fabricate))
    assert (result.output_dir / "NOTES.md").exists()
    assert "FAIL" in (result.output_dir / "NOTES.md").read_text(encoding="utf-8")


def test_approval_is_refused_for_a_resume_that_stopped_validating(
    workspace: Workspace,
) -> None:
    """Guard against a hand-edit made between reviewing the diff and approving."""
    result = run(workspace, replay(workspace.root / "expected" / "acme-freight.html"))
    (result.output_dir / "Jordan_Rivera_Resume.DRAFT.pdf").write_bytes(b"%PDF-1.4 pretend")

    fabricate(result.source)

    with pytest.raises(PipelineError, match="no longer validates"):
        approve("acme-freight", workspace)


def test_approval_needs_a_draft_to_promote(workspace: Workspace) -> None:
    run(workspace, replay(workspace.root / "expected" / "acme-freight.html"))
    with pytest.raises(PipelineError, match="no draft PDF"):
        approve("acme-freight", workspace)


def test_an_incomplete_workspace_stops_before_calling_the_agent(tmp_path: Path) -> None:
    empty = Workspace(root=tmp_path / "nothing-here")
    with pytest.raises(PipelineError, match="workspace is incomplete"):
        tailor(
            company="Acme",
            job_description="anything",
            workspace=empty,
            agent=FakeAgent(apply=lambda _: None),
        )
