"""The claim-level diff a human reads before approving."""

from __future__ import annotations

from resume_tailor.diff import compare


def page(*items: str) -> str:
    return "<html><body><ul>" + "".join(items) + "</ul></body></html>"


BEFORE = page(
    '<li data-fact="a.one">Alpha claim as originally written.</li>',
    '<li data-fact="b.two">Beta claim.</li>',
    '<li data-fact="c.three">Gamma claim.</li>',
)


def test_a_cut_fact_is_reported() -> None:
    after = page(
        '<li data-fact="a.one">Alpha claim as originally written.</li>',
        '<li data-fact="b.two">Beta claim.</li>',
    )
    assert compare(BEFORE, after).dropped == ("c.three",)


def test_a_newly_selected_fact_is_reported() -> None:
    after = BEFORE.replace("</ul>", '<li data-fact="d.four">Delta claim.</li></ul>')
    assert compare(BEFORE, after).added == ("d.four",)


def test_a_move_reports_where_it_went() -> None:
    after = page(
        '<li data-fact="c.three">Gamma claim.</li>',
        '<li data-fact="a.one">Alpha claim as originally written.</li>',
        '<li data-fact="b.two">Beta claim.</li>',
    )
    moves = dict((fact, (old, new)) for fact, old, new in compare(BEFORE, after).reordered)
    assert moves["c.three"] == (3, 1)


def test_cutting_one_fact_does_not_report_the_rest_as_moved() -> None:
    """Ranks are counted among kept facts, so a cut does not cascade."""
    after = page(
        '<li data-fact="a.one">Alpha claim as originally written.</li>',
        '<li data-fact="c.three">Gamma claim.</li>',
    )
    assert compare(BEFORE, after).reordered == ()


def test_a_rephrase_is_shown_word_by_word() -> None:
    after = BEFORE.replace(
        "Alpha claim as originally written.", "Alpha claim, rewritten for this job."
    )
    (rephrasing,) = compare(BEFORE, after).rephrased
    assert rephrasing.fact_id == "a.one"
    assert "[-claim as originally written.-]" in rephrasing.inline()
    assert "{+claim, rewritten for this job.+}" in rephrasing.inline()


def test_an_untouched_document_says_so() -> None:
    assert compare(BEFORE, BEFORE).render() == "No claim-level changes."
