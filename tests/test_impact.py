"""The strength pass has to warn without ever blocking a true statement.

Two failure modes matter and they pull in opposite directions. Miss a weak
bullet and the resume ships reading like a job description. Flag too eagerly
and the pressure is to invent a number, which is the exact thing the rest of
this tool exists to stop. So the tests below check both: that the obvious
weak forms are caught, and that legitimate lines are left alone.
"""

from __future__ import annotations

from resume_tailor.impact import assess

DOC = """
<h2>Summary</h2>
<p>Backend engineer who cares about the unhappy paths.</p>

<h2>Skills</h2>
<ul><li>Languages: Python, SQL, Bash</li></ul>

<h2>Experience</h2>
<div class="role"><span class="role-title">Software Engineer</span> | Acme</div>
<ul>
<li>Built 6 services handling 100 requests per second.</li>
<li>Responsible for the billing pipeline.</li>
<li>Worked on several improvements to the API.</li>
<li>Shipped a geofenced clock-in feature end to end.</li>
</ul>

<h2>Education</h2>
<div class="role"><span class="role-title">B.S. Computer Science</span> | Somewhere</div>
<p class="edu-note">GPA 3.51/4.00</p>
"""


def _kinds(html: str) -> list[tuple[str, str]]:
    return [(note.kind, note.excerpt) for note in assess(html).notes]


def test_only_experience_and_project_bullets_are_scored() -> None:
    """A skills line and an education note are not claims about what he did."""
    result = assess(DOC)
    assert result.scored == 4  # the four <li> under Experience, nothing else


def test_strong_bullet_passes_clean() -> None:
    notes = [n for n in assess(DOC).notes if "Built 6 services" in n.excerpt]
    assert notes == []


def test_job_description_phrasing_is_flagged() -> None:
    flagged = [e for k, e in _kinds(DOC) if k == "ownership"]
    assert any("Responsible for" in e for e in flagged)
    assert any("Worked on" in e for e in flagged)


def test_hedge_is_flagged_as_a_number_he_already_has() -> None:
    hedges = [e for k, e in _kinds(DOC) if k == "hedge"]
    assert any("several improvements" in e for e in hedges)


def test_bullet_without_a_number_is_flagged_but_keeps_its_verb_credit() -> None:
    """'Shipped ... end to end' owns the work; it just cannot be verified."""
    result = assess(DOC)
    shipped = [n for n in result.notes if "Shipped a geofenced" in n.excerpt]
    assert [n.kind for n in shipped] == ["evidence"]
    assert result.with_ownership == 2  # "Built" and "Shipped"


def test_spelled_out_measurements_count_as_evidence() -> None:
    """'zero double-charges' is a measurement, not prose."""
    html = """
    <h2>Projects</h2>
    <ul><li>Built an idempotency layer with zero double-charges under load.</li></ul>
    """
    assert assess(html).with_number == 1


def test_present_tense_system_description_is_flagged() -> None:
    """Describing the software is not the same as claiming you wrote it."""
    html = """
    <h2>Projects</h2>
    <ul><li>Prevents double-charges on retries across 200 concurrent requests.</li></ul>
    """
    notes = assess(html).notes
    assert [n.kind for n in notes] == ["ownership"]


def test_project_header_divs_are_not_bullets() -> None:
    """div.proj is a title line; requiring a verb there would be noise."""
    html = """
    <h2>Projects</h2>
    <div class="proj"><span class="proj-title">ledgerline: payments service</span></div>
    <ul><li>Built it with 27 tests.</li></ul>
    """
    assert assess(html).scored == 1


def test_summary_is_not_scored() -> None:
    """A summary legitimately opens with a noun phrase."""
    html = "<h2>Summary</h2><p>Backend engineer focused on correctness.</p>"
    assert assess(html).scored == 0
    assert assess(html).summary().startswith("IMPACT  no scored bullets")


def test_assessment_reports_density() -> None:
    summary = assess(DOC).summary()
    assert "1/4 bullets carry a number (25%)" in summary
    assert "2/4 open with an ownership verb (50%)" in summary
