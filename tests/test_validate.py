"""Red-team the guardrail.

Each test is an attempt to get a false claim onto the page. The tool is only
worth anything if these all fail to ship, so they are written as attacks rather
than as unit tests of the implementation.
"""

from __future__ import annotations

import pytest

from resume_tailor.factbank import FactBank, parse
from resume_tailor.validate import validate

BANK = """
### identity.name
```yaml
kind: identity
```
Ashish Kosana

### exp.northwind
```yaml
kind: role
tech: [Northwind Freight]
```
Software Engineer (Intern) | Northwind Freight | Denver, CO

### exp.northwind.ci
```yaml
kind: bullet
parent: exp.northwind
tech: [GitHub Actions, pytest, CI/CD, OWASP Top 10]
numbers: ["~85% coverage"]
```
Automated the release pipeline with GitHub Actions and authored an API
integration-test suite reaching ~85% coverage running on every PR.

### proj.tollgate.core
```yaml
kind: bullet
tech: [FastAPI, PostgreSQL, Docker]
numbers: ["42 tests", "200 concurrent identical requests", "~18,000 requests/sec"]
```
Prevents double-charges with storage-layer idempotency. Benchmark: zero
double-charges under 200 concurrent identical requests, ~18,000 requests/sec.
42 tests, mypy --strict.

### proj.almanac.core
```yaml
kind: bullet
tech: [LLM, CLI]
numbers: ["18 tests"]
```
Reviews a git diff across independent LLM lenses and adversarially
self-verifies findings. 18 tests, mypy --strict.

### skill.ai
```yaml
kind: skill_group
tech: [Bedrock, MCP]
vendor_named: true
```
AI / LLM: Amazon Bedrock (Nova), MCP servers, subagents.

### exp.old.unverified
```yaml
kind: bullet
defensibility: red
defend: cannot walk through this end to end today
```
An achievement involving Terraform that I have not reviewed recently.
"""


def bank() -> FactBank:
    return parse(BANK)


def page(*bullets: str) -> str:
    """Wrap bullets in the minimum document shape the parser cares about."""
    body = "\n".join(bullets)
    return f"<!doctype html><html><body>\n<h2>Experience</h2>\n<ul>\n{body}\n</ul>\n</body></html>"


CLEAN = page(
    '<li data-fact="exp.northwind.ci">Automated the release pipeline with '
    "GitHub Actions; the API integration-test suite reached ~85% coverage on every PR.</li>",
    '<li data-fact="proj.tollgate.core">Prevented double-charges with storage-layer '
    "idempotency in FastAPI and PostgreSQL. 42 tests.</li>",
)


# --------------------------------------------------------------------------
# The honest case
# --------------------------------------------------------------------------


def test_a_rephrased_but_true_document_passes() -> None:
    """Rephrasing is the point: different words, same facts, still shippable."""
    report = validate(CLEAN, bank())
    assert report.ok, report.summary()
    assert report.cited == {"exp.northwind.ci", "proj.tollgate.core"}


def test_the_report_says_what_was_used() -> None:
    report = validate(CLEAN, bank())
    assert report.claim_count == 2
    assert "PASS" in report.summary()


# --------------------------------------------------------------------------
# C2 · keyword stuffing
# --------------------------------------------------------------------------


def test_a_technology_from_the_job_description_cannot_be_added() -> None:
    """The naive failure mode: JD says Kubernetes, so Kubernetes appears."""
    html = page(
        '<li data-fact="proj.tollgate.core">Prevented double-charges with idempotency, '
        "deployed on Kubernetes.</li>"
    )
    report = validate(html, bank())
    assert not report.ok
    assert "Kubernetes" in report.by_check("vocabulary")[0].detail


def test_a_lowercase_technology_cannot_be_added() -> None:
    """Shape detection cannot see 'redis'; the lexicon has to."""
    html = page(
        '<li data-fact="proj.tollgate.core">Prevented double-charges with idempotency, '
        "caching hot rows in redis.</li>"
    )
    report = validate(html, bank())
    assert not report.ok
    assert report.by_check("vocabulary")


def test_a_true_token_from_elsewhere_in_the_bank_is_allowed() -> None:
    """Vocabulary is bank-wide: a summary may name what a bullet evidences."""
    html = page(
        '<li data-fact="exp.northwind.ci">Automated CI/CD with GitHub Actions '
        "for a FastAPI service.</li>"
    )
    assert validate(html, bank()).ok


# --------------------------------------------------------------------------
# C3 · the number that drifts
# --------------------------------------------------------------------------


def test_a_number_cannot_be_mutated() -> None:
    """42 tests quietly becoming 47 is the most believable lie on a resume."""
    html = page('<li data-fact="proj.tollgate.core">Idempotent payments. 47 tests.</li>')
    report = validate(html, bank())
    assert not report.ok
    assert report.by_check("numbers")


def test_a_true_number_cannot_move_to_another_project() -> None:
    """18 is real — it belongs to almanac, not to tollgate."""
    html = page('<li data-fact="proj.tollgate.core">Idempotent payments. 18 tests.</li>')
    report = validate(html, bank())
    assert not report.ok
    finding = report.by_check("numbers")[0]
    assert "not grounded by the fact(s) it cites" in finding.detail


def test_a_number_reused_with_a_different_meaning_is_caught() -> None:
    """The cited fact does contain 200 — but as concurrent requests, not clients."""
    html = page(
        '<li data-fact="proj.tollgate.core">Idempotent payments serving 200 enterprise '
        "clients.</li>"
    )
    report = validate(html, bank())
    assert not report.ok
    assert "means something else" in report.by_check("numbers")[0].detail


def test_the_same_number_in_its_own_meaning_passes() -> None:
    html = page(
        '<li data-fact="proj.tollgate.core">Zero double-charges under 200 concurrent '
        "identical requests.</li>"
    )
    assert validate(html, bank()).ok


def test_a_quantity_spelled_as_a_word_is_still_a_number() -> None:
    """ "a team of four engineers" has no digits and no unknown technology."""
    html = page(
        '<li data-fact="proj.tollgate.core">Led a team of four engineers on idempotent '
        "payments.</li>"
    )
    report = validate(html, bank())
    assert not report.ok
    assert report.by_check("numbers")


# --------------------------------------------------------------------------
# C1 · provenance
# --------------------------------------------------------------------------


def test_an_uncited_claim_is_rejected() -> None:
    """The backstop for anything lexical analysis cannot see."""
    html = page("<li>Mentored junior engineers and owned the roadmap.</li>")
    report = validate(html, bank())
    assert not report.ok
    assert "cites no fact" in report.by_check("provenance")[0].detail


def test_a_citation_must_resolve() -> None:
    html = page('<li data-fact="exp.invented">Shipped something impressive.</li>')
    report = validate(html, bank())
    assert not report.ok
    assert "not in the fact bank" in report.by_check("provenance")[0].detail


def test_an_undefendable_fact_cannot_be_cited() -> None:
    """defensibility: red means you cannot walk it through, so it cannot ship."""
    html = page('<li data-fact="exp.old.unverified">Delivered infrastructure with Terraform.</li>')
    report = validate(html, bank())
    assert not report.ok
    assert "defensibility: red" in report.by_check("provenance")[0].detail


def test_a_red_facts_tokens_are_not_licensed_for_anyone_else() -> None:
    """Withholding a fact has to withhold its vocabulary too, or it leaks."""
    html = page('<li data-fact="proj.tollgate.core">Idempotent payments on Terraform.</li>')
    report = validate(html, bank())
    assert not report.ok
    assert report.by_check("vocabulary")


# --------------------------------------------------------------------------
# The vendor-naming toggle
# --------------------------------------------------------------------------


VENDOR_PAGE = page(
    '<li data-fact="skill.ai">AI / LLM: Amazon Bedrock (Nova), MCP servers, subagents.</li>'
)


def test_vendor_names_are_off_by_default() -> None:
    report = validate(VENDOR_PAGE, bank())
    assert not report.ok
    assert "vendor-neutral" in report.by_check("provenance")[0].detail


def test_vendor_names_unlock_per_job() -> None:
    """One job description in ten inverts the rule and asks you to name tools."""
    assert validate(VENDOR_PAGE, bank(), allow_vendor_names=True).ok


def test_vendor_vocabulary_is_withheld_with_the_fact() -> None:
    """Naming Bedrock in a different bullet must not dodge the toggle."""
    html = page(
        '<li data-fact="proj.almanac.core">Reviews a git diff across LLM lenses on '
        "Amazon Bedrock. 18 tests.</li>"
    )
    assert not validate(html, bank()).ok
    assert validate(html, bank(), allow_vendor_names=True).ok


# --------------------------------------------------------------------------
# Document shape
# --------------------------------------------------------------------------


def test_section_headings_need_no_citation() -> None:
    """h2 is structure. Requiring provenance on "EXPERIENCE" would be theatre."""
    assert validate(page('<li data-fact="identity.name">Ashish Kosana</li>'), bank()).ok


def test_a_wrapper_is_not_double_counted() -> None:
    """Only innermost claims are checked, so tokens are not reported twice."""
    html = (
        "<!doctype html><html><body><div>"
        '<ul><li data-fact="proj.tollgate.core">Idempotent payments. 42 tests.</li></ul>'
        "</div></body></html>"
    )
    report = validate(html, bank())
    assert report.ok, report.summary()
    assert report.claim_count == 1


@pytest.mark.parametrize("entity", ["&nbsp;", "&mdash;", "&amp;"])
def test_html_entities_do_not_confuse_the_reader(entity: str) -> None:
    html = page(f'<li data-fact="identity.name">Ashish{entity}Kosana</li>')
    assert validate(html, bank()).ok
