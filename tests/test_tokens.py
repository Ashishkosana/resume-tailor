"""The extraction rules, stated as tests.

If a rule here changes, the guarantee the tool makes changes with it — so each
test names the failure it is preventing rather than just asserting a value.
"""

from __future__ import annotations

import pytest

from resume_tailor.tokens import (
    NumericClaim,
    expand,
    is_licensed,
    normalize,
    numeric_claims,
    tech_tokens,
)

# --------------------------------------------------------------------------
# Normalisation
# --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Node.js", "nodejs"),
        ("node js", "nodejs"),
        ("NodeJS", "nodejs"),
        ("docker-compose", "dockercompose"),
        ("CI/CD", "cicd"),
        ("pydantic v2", "pydanticv2"),
        ("  FastAPI  ", "fastapi"),
    ],
)
def test_punctuation_cannot_smuggle_a_token(raw: str, expected: str) -> None:
    """Rephrasing must not launder a token through different punctuation."""
    assert normalize(raw) == expected


def test_multiword_entry_licenses_its_parts() -> None:
    """Prose says "AWS Lambda" once and "Lambda" after; both must be licensed."""
    assert expand("AWS Lambda") == {"awslambda", "aws", "lambda"}
    assert expand("CI/CD") == {"cicd", "ci", "cd"}


# --------------------------------------------------------------------------
# Technology tokens — shape detector
# --------------------------------------------------------------------------


def test_shape_detector_finds_unknown_technologies() -> None:
    """The point of shape detection: catching names we have never heard of."""
    text = "Deployed on Kubernetes with LangGraph orchestration and a ZptCache layer."
    found = tech_tokens(text)
    assert {"kubernetes", "langgraph", "zptcache"} <= found


@pytest.mark.parametrize(
    "sentence",
    [
        "Shipped clock-in/out with geofence auto-tracking.",
        "Designed and automated the release pipeline.",
        "Built cross-platform features end to end.",
    ],
)
def test_sentence_initial_capitals_are_not_technologies(sentence: str) -> None:
    """A verb at the start of a bullet must not be reported as a fabrication."""
    assert normalize(sentence.split()[0]) not in tech_tokens(sentence)


def test_section_headings_are_not_technologies() -> None:
    """SUMMARY / SKILLS / EXPERIENCE are all-caps but are structure, not tech."""
    assert tech_tokens("SUMMARY SKILLS EXPERIENCE PROJECTS EDUCATION") == set()


def test_acronyms_and_dotted_names_are_found() -> None:
    text = "REST APIs on AWS Lambda behind Next.js, secured with JWT."
    assert {"rest", "apis", "aws", "lambda", "nextjs", "jwt"} <= tech_tokens(text)


def test_plural_prose_is_licensed_by_a_singular_bank_entry() -> None:
    """The bank says "API"; the bullet says "APIs". That is a rephrase, not a lie."""
    vocabulary = {"api", "test"}
    assert is_licensed("apis", vocabulary)
    assert is_licensed("api", vocabulary)
    assert is_licensed("tests", vocabulary)
    assert not is_licensed("graphql", vocabulary)


# --------------------------------------------------------------------------
# Technology tokens — lexicon detector
# --------------------------------------------------------------------------


def test_lexicon_catches_conventionally_lowercase_technologies() -> None:
    """Shape cannot see these; without the lexicon they would pass silently."""
    text = "Cached hot rows in redis and streamed events through kafka."
    assert {"redis", "kafka"} <= tech_tokens(text)


def test_ordinary_english_is_not_flagged() -> None:
    """A validator that flags plain prose is a validator nobody runs."""
    text = "Shipped the feature end to end and cut latency for repeat lookups."
    assert tech_tokens(text) == set()


# --------------------------------------------------------------------------
# Numeric claims
# --------------------------------------------------------------------------


def test_number_carries_its_unit_and_context() -> None:
    (claim,) = numeric_claims("reaching ~85% coverage running on every PR")
    assert claim.value == "85"
    assert claim.percent is True
    assert "coverage" in claim.context


def test_thousands_separators_and_compound_literals() -> None:
    values = [c.value for c in numeric_claims("~18,000 requests/sec; GPA 3.72/4.00")]
    assert values == ["18000", "3.72/4.00"]


def test_same_value_different_meaning_does_not_match() -> None:
    """The real fabrication mode: a true number attached to the wrong thing."""
    bank = NumericClaim(value="18", percent=False, context=frozenset({"tests", "almanac"}))
    output = numeric_claims("processed 81 jobs across 10 workers")[0]
    assert not output.matches(bank)


def test_same_value_same_meaning_matches() -> None:
    bank = NumericClaim(value="18", percent=False, context=frozenset({"tests"}))
    output = numeric_claims("18 tests, mypy --strict")[0]
    assert output.matches(bank)


def test_percent_sign_must_agree() -> None:
    """ "85% coverage" and "82 tests" are different claims that share digits."""
    bank = NumericClaim(value="85", percent=True, context=frozenset({"coverage"}))
    output = numeric_claims("82 coverage checks")[0]
    assert not output.matches(bank)


def test_bare_bank_number_matches_on_value_alone() -> None:
    """When the bank records no unit it is not claiming one; value must suffice."""
    bank = NumericClaim(value="2026", percent=False)
    output = numeric_claims("May 2026 - Present")[0]
    assert output.matches(bank)


def test_context_is_read_on_both_sides_of_the_number() -> None:
    """ "coverage of 85%" puts the unit before the digits."""
    claim = numeric_claims("test coverage of 85%")[0]
    assert "coverage" in claim.context
