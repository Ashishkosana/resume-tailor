"""Reading the document the way the validator needs to see it."""

from __future__ import annotations

from resume_tailor.render import claims, document_text

NESTED = """
<!doctype html><html><body>
<h2>Experience</h2>
<div class="role" data-fact="exp.acme"><span class="role-title">Engineer</span> | Acme</div>
<ul>
  <li data-fact="exp.acme.one">First claim.</li>
  <li data-fact="exp.acme.two exp.acme.three">Second claim.</li>
  <li>Uncited claim.</li>
</ul>
<div class="proj" data-fact="proj.thing">
<span class="proj-title">thing | a tool</span>
<span class="proj-meta">| Python</span><br>
<span class="repo">github.com/example/thing</span>
</div>
</body></html>
"""


def test_only_innermost_claims_are_collected() -> None:
    """A wrapper around <li> children is layout; the <li>s are the claims."""
    texts = [c.text for c in claims(NESTED)]
    assert "First claim." in texts
    assert not any(text.startswith("First claim. Second claim.") for text in texts)


def test_inline_spans_belong_to_their_parent_claim() -> None:
    """A div of spans is one assertion, not three fragments."""
    (proj,) = [c for c in claims(NESTED) if c.fact_ids == ("proj.thing",)]
    assert proj.text == "thing | a tool | Python github.com/example/thing"


def test_multiple_citations_are_split() -> None:
    (multi,) = [c for c in claims(NESTED) if c.text == "Second claim."]
    assert multi.fact_ids == ("exp.acme.two", "exp.acme.three")


def test_an_uncited_claim_is_still_collected() -> None:
    """It has to be collected to be reported as missing a citation."""
    (bare,) = [c for c in claims(NESTED) if c.text == "Uncited claim."]
    assert bare.fact_ids == ()


def test_headings_are_not_claims() -> None:
    assert "Experience" not in document_text(NESTED)


def test_line_numbers_survive_for_error_messages() -> None:
    first = next(c for c in claims(NESTED) if c.text == "First claim.")
    assert first.line == 6


def test_non_breaking_spaces_collapse() -> None:
    (claim,) = claims('<p data-fact="a.b">Denver,&nbsp;CO&nbsp;&nbsp;|&nbsp; 555</p>')
    assert claim.text == "Denver, CO | 555"


def test_a_missing_close_tag_does_not_lose_the_rest() -> None:
    """Hand-edited HTML is a normal input; the reader must not silently drop claims."""
    html = '<ul><li data-fact="a.b">One<li data-fact="c.d">Two</li></ul>'
    assert len(claims(html)) == 2
