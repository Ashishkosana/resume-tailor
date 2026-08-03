"""The fact bank holds together, or it refuses to load.

A bank the tool half-understands is worse than no bank: it would quietly
under-constrain the output. Every test here is a way that could happen.
"""

from __future__ import annotations

import pytest

from resume_tailor.factbank import FactBank, FactBankError, parse

BANK = """
# Fact bank

### exp.northwind
```yaml
kind: role
tech: [Northwind Freight]
numbers: ["Jun 2023"]
```
Software Engineer (Intern) | Northwind Freight | Denver, CO | Jun 2023 - Present

### exp.northwind.ci
```yaml
kind: bullet
parent: exp.northwind
tech: [GitHub Actions, pytest, CI/CD, OWASP Top 10]
numbers: ["~85% coverage"]
tags: [testing, ci, backend]
defensibility: green
evidence: "shipment-api PR #1"
```
Automated the release pipeline with GitHub Actions (typed tests, lint, deploy
gates) and authored an API integration-test suite reaching ~85% coverage
running on every PR; ran OWASP Top 10 reviews.

### proj.almanac.core
```yaml
kind: bullet
parent: exp.northwind
tech: [LLM, CLI, GitHub Action]
numbers: ["18 tests"]
tags: [llm, testing]
defensibility: yellow
defend: re-read the eval harness scoring code before interviewing
```
Reviews a git diff across independent LLM lenses, then adversarially
self-verifies findings. 18 tests, mypy --strict.

### skill.ai
```yaml
kind: skill_group
tech: [Bedrock, MCP, structured output]
vendor_named: true
```
AI / LLM: structured output and tool-use, Amazon Bedrock (Nova), MCP servers.

### exp.old.unverified
```yaml
kind: bullet
parent: exp.northwind
defensibility: red
defend: cannot currently walk through this end to end
```
Something I have not reviewed recently enough to defend.
"""


def bank() -> FactBank:
    return parse(BANK)


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------


def test_prose_lives_outside_the_yaml() -> None:
    """Colons, em-dashes and ~ in a bullet must not be parsed as YAML syntax."""
    fact = bank().facts["exp.northwind.ci"]
    assert fact.text.startswith("Automated the release pipeline")
    assert "~85% coverage" in fact.text
    assert "; ran OWASP Top 10 reviews." in fact.text


def test_hard_wraps_do_not_change_the_text() -> None:
    """The bullet is wrapped across three lines in the source; it is one claim."""
    assert "\n" not in bank().facts["exp.northwind.ci"].text


def test_metadata_is_typed() -> None:
    fact = bank().facts["exp.northwind.ci"]
    assert fact.kind == "bullet"
    assert fact.parent == "exp.northwind"
    assert fact.tags == {"testing", "ci", "backend"}
    assert fact.evidence == "shipment-api PR #1"


# --------------------------------------------------------------------------
# Derived indexes
# --------------------------------------------------------------------------


def test_prose_tokens_are_licensed_without_being_listed_twice() -> None:
    """The bank text is the truth, so its own tokens count as declared."""
    vocab = bank().facts["exp.northwind.ci"].vocabulary
    assert {"githubactions", "owasp", "pytest", "cicd", "api"} <= vocab
    assert "mypy" not in vocab  # that token belongs to a different fact


def test_numbers_are_scoped_to_the_fact_that_owns_them() -> None:
    """ "18 tests" is grounded by almanac and by nothing else."""
    b = bank()
    almanac = {c.value for c in b.numbers_for(["proj.almanac.core"])}
    northwind = {c.value for c in b.numbers_for(["exp.northwind.ci"])}
    assert "18" in almanac
    assert "18" not in northwind
    assert "85" in northwind


def test_vocabulary_is_bank_wide_when_unscoped() -> None:
    vocab = bank().vocabulary()
    assert {"githubactions", "mypy", "bedrock", "mcp"} <= vocab


# --------------------------------------------------------------------------
# Structural filters — the safety rails that are data, not prompt text
# --------------------------------------------------------------------------


def test_red_facts_are_never_selectable() -> None:
    """A fact you cannot defend cannot reach the drafting agent at all."""
    ids = {fact.id for fact in bank().selectable()}
    assert "exp.old.unverified" not in ids


def test_vendor_named_facts_are_withheld_by_default() -> None:
    default = {fact.id for fact in bank().selectable()}
    unlocked = {fact.id for fact in bank().selectable(allow_vendor_names=True)}
    assert "skill.ai" not in default
    assert "skill.ai" in unlocked


# --------------------------------------------------------------------------
# Refusals
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        pytest.param(
            "### a.b\n```yaml\nkind: nonsense\n```\ntext\n",
            "kind must be one of",
            id="unknown-kind",
        ),
        pytest.param(
            "### a.b\n```yaml\nkind: bullet\ntyop: x\n```\ntext\n",
            "unknown field",
            id="typo-in-field-name",
        ),
        pytest.param(
            "### a.b\n```yaml\nkind: bullet\nparent: nope.missing\n```\ntext\n",
            "which is not defined",
            id="dangling-parent",
        ),
        pytest.param(
            "### a.b\n```yaml\nkind: bullet\n```\ntext\n\n### a.b\n```yaml\nkind: bullet\n```\nx\n",
            "duplicate id",
            id="duplicate-id",
        ),
        pytest.param(
            "### a.b\n```yaml\nkind: bullet\n```\n",
            "has no prose",
            id="empty-fact",
        ),
        pytest.param(
            "### a.b\n```yaml\nkind: bullet\ndefensibility: yellow\n```\ntext\n",
            "needs a 'defend:' note",
            id="unflagged-risk",
        ),
        pytest.param(
            "### Not An Id\n```yaml\nkind: bullet\n```\ntext\n",
            "lowercase dotted slugs",
            id="bad-id",
        ),
        pytest.param(
            "### a.b\n```yaml\nkind: bullet\nverify: '[unclosed'\n```\ntext\n",
            "invalid verify regex",
            id="bad-regex",
        ),
        pytest.param(
            "### a.b\n```yaml\nkind: bullet\ntext\n",
            "unterminated",
            id="unterminated-fence",
        ),
        pytest.param(
            "### a.b\n```yaml\nkind: bullet\nevidence: some-repo PR #1\n```\ntext\n",
            "unquoted '#'",
            id="yaml-eats-a-pr-number",
        ),
    ],
)
def test_a_broken_bank_refuses_to_load(source: str, expected: str) -> None:
    with pytest.raises(FactBankError, match=expected):
        parse(source)


def test_every_problem_is_reported_at_once() -> None:
    """One error per run would make fixing a hand-edited bank a slog."""
    with pytest.raises(FactBankError) as caught:
        parse("### a.b\n```yaml\nkind: bogus\n```\nx\n\n### c.d\n```yaml\nkind: worse\n```\ny\n")
    assert "2 problem(s)" in str(caught.value)


def test_identity_facts_supply_the_build_checks() -> None:
    """What must survive into the PDF is data, not a constant in the builder."""
    b = parse(
        "### identity.email\n"
        "```yaml\n"
        "kind: identity\n"
        "verify: jordan@example\\.com\n"
        "```\n"
        "jordan@example.com\n"
    )
    assert b.required_patterns() == (r"jordan@example\.com",)
