"""The fact bank: everything true about you, written down once.

The bank is the tool's only source of truth. A tailored resume may *select* from
it, *reorder* it, and *rephrase* it — nothing else is allowed to appear in the
output, and the validator enforces that by comparing against what is parsed here.

Format — a markdown heading for the id, a fenced YAML block for short metadata,
and the claim itself as ordinary prose below the block::

    ### exp.northwind.ci
    ```yaml
    kind: bullet
    parent: exp.northwind
    tech: [GitHub Actions, pytest, CI/CD, OWASP Top 10]
    numbers: ["~85% coverage"]
    tags: [testing, ci, backend]
    defensibility: green
    evidence: shipment-api PR #1
    ```
    Automated the release pipeline with GitHub Actions (typed tests, lint,
    deploy gates) and authored an API integration-test suite reaching ~85%
    coverage running on every PR; ran OWASP Top 10 reviews.

Prose deliberately lives outside the YAML. Resume bullets are full of colons,
em-dashes and ``~``, all of which are YAML syntax; keeping them out of the
parser means a hand-edit can never silently change what a fact says.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, get_args

import yaml

from .tokens import NumericClaim, expand, numeric_claims, tech_tokens

Kind = Literal[
    "identity",
    "summary",
    "skill_group",
    "role",
    "bullet",
    "project",
    "education",
]

Defensibility = Literal["green", "yellow", "red"]

KINDS: frozenset[str] = frozenset(get_args(Kind))
DEFENSIBILITY_LEVELS: frozenset[str] = frozenset(get_args(Defensibility))

_HEADING = re.compile(r"^###\s+(.+?)\s*$")
_FENCE_OPEN = re.compile(r"^```\s*(?:yaml|yml)?\s*$")
_FENCE_CLOSE = re.compile(r"^```\s*$")
_ID_OK = re.compile(r"^[a-z0-9]+(?:[.-][a-z0-9]+)*$")

_KNOWN_FIELDS = frozenset(
    {
        "kind",
        "parent",
        "tech",
        "numbers",
        "tags",
        "defensibility",
        "defend",
        "evidence",
        "vendor_named",
        "variants",
        "verify",
    }
)


class FactBankError(ValueError):
    """The bank could not be parsed or does not hold together.

    Raised rather than worked around: a bank the tool half-understands would
    silently under-constrain the output, which is the one failure this project
    exists to prevent.
    """


@dataclass(frozen=True)
class Fact:
    """One thing that is true, and the vocabulary it licenses."""

    id: str
    kind: Kind
    text: str
    line: int
    parent: str | None = None
    tech: tuple[str, ...] = ()
    declared_numbers: tuple[str, ...] = ()
    tags: frozenset[str] = frozenset()
    defensibility: Defensibility = "green"
    defend: str | None = None
    evidence: str | None = None
    vendor_named: bool = False
    variants: tuple[str, ...] = ()
    verify: str | None = None

    @property
    def vocabulary(self) -> frozenset[str]:
        """Every technology key this fact permits in the output.

        Drawn from three places, all of which are things you have asserted:
        the ``tech:`` list, the tokens in the fact's own prose, and the tokens
        in any pre-approved variant. Prose counts because the bank text *is*
        the truth — requiring you to also copy every token into ``tech:`` would
        make the bank tedious to maintain, and a tedious bank goes stale.
        """
        keys: set[str] = set()
        for entry in self.tech:
            keys |= expand(entry)
        for prose in (self.text, *self.variants):
            keys |= tech_tokens(prose)
        return frozenset(keys)

    @property
    def numbers(self) -> tuple[NumericClaim, ...]:
        """Every numeric claim this fact grounds, with its unit and context."""
        claims: list[NumericClaim] = []
        for source in (*self.declared_numbers, self.text, *self.variants):
            claims.extend(numeric_claims(source))
        return tuple(claims)

    @property
    def selectable(self) -> bool:
        """``red`` facts are things you cannot currently defend, so they never ship."""
        return self.defensibility != "red"


@dataclass(frozen=True)
class FactBank:
    """A parsed bank, indexed for the two questions the validator asks."""

    facts: Mapping[str, Fact]
    source: Path | None = None
    _order: tuple[str, ...] = field(default=())

    # -- lookup ----------------------------------------------------------

    def __iter__(self) -> Iterator[Fact]:
        for fact_id in self._order or tuple(self.facts):
            yield self.facts[fact_id]

    def __len__(self) -> int:
        return len(self.facts)

    def __contains__(self, fact_id: object) -> bool:
        return fact_id in self.facts

    def get(self, fact_id: str) -> Fact | None:
        return self.facts.get(fact_id)

    def of_kind(self, kind: Kind) -> list[Fact]:
        return [fact for fact in self if fact.kind == kind]

    # -- indexes the validator uses --------------------------------------

    def vocabulary(self, fact_ids: Iterable[str] | None = None) -> frozenset[str]:
        """Union of the vocabularies of the given facts (all of them by default).

        Vocabulary is checked bank-wide rather than per-fact: a summary line
        legitimately mentions technologies that are evidenced by an experience
        bullet elsewhere. Numbers are the opposite — see :meth:`numbers_for`.
        """
        chosen = self.facts.values() if fact_ids is None else self._resolve(fact_ids)
        keys: set[str] = set()
        for fact in chosen:
            keys |= fact.vocabulary
        return frozenset(keys)

    def numbers_for(self, fact_ids: Iterable[str]) -> tuple[NumericClaim, ...]:
        """Numeric claims grounded by *specifically these* facts.

        Scoped on purpose. A number is only honest in the context it came from,
        so "18 tests" is grounded in the bullet that cites almanac and
        nowhere else. This is what catches a true number moving to a false home.
        """
        claims: list[NumericClaim] = []
        for fact in self._resolve(fact_ids):
            claims.extend(fact.numbers)
        return tuple(claims)

    def _resolve(self, fact_ids: Iterable[str]) -> list[Fact]:
        return [self.facts[fid] for fid in fact_ids if fid in self.facts]

    # -- selection --------------------------------------------------------

    def selectable(self, *, allow_vendor_names: bool = False) -> list[Fact]:
        """The facts the drafting agent is allowed to see.

        Two filters, both structural rather than instructions in a prompt:
        ``red`` facts are undefendable, and vendor-named facts are withheld
        unless this particular job asked for them. An LLM can drift past a
        sentence in a prompt; it cannot use a fact it was never shown.
        """
        return [
            fact
            for fact in self
            if fact.selectable and (allow_vendor_names or not fact.vendor_named)
        ]

    def required_patterns(self, fact_ids: Iterable[str] | None = None) -> tuple[str, ...]:
        """Regexes that must survive into the PDF text layer (from identity facts).

        Scoped to the facts a document actually cites when *fact_ids* is given.
        A lane may carry its own contact details — an India-targeted resume lists
        an Indian phone number and no US one — so a bank-wide requirement would
        demand every number on every document.
        """
        chosen = self.facts.values() if fact_ids is None else self._resolve(fact_ids)
        return tuple(fact.verify for fact in chosen if fact.verify)


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------


def load(path: Path) -> FactBank:
    """Parse a fact bank from disk, or raise :class:`FactBankError`."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise FactBankError(f"cannot read fact bank {path}: {exc}") from exc
    bank = parse(text, source=path)
    return bank


def parse(text: str, source: Path | None = None) -> FactBank:
    """Parse fact-bank markdown into a validated :class:`FactBank`."""
    facts: dict[str, Fact] = {}
    order: list[str] = []
    problems: list[str] = []

    for block in _split_blocks(text):
        try:
            fact = _build_fact(block)
        except FactBankError as exc:
            problems.append(str(exc))
            continue
        if fact.id in facts:
            problems.append(
                f"line {block.line}: duplicate id {fact.id!r} "
                f"(first defined on line {facts[fact.id].line})"
            )
            continue
        facts[fact.id] = fact
        order.append(fact.id)

    problems.extend(_check_references(facts))

    if problems:
        where = f" in {source}" if source else ""
        joined = "\n  - ".join(problems)
        raise FactBankError(f"{len(problems)} problem(s){where}:\n  - {joined}")

    return FactBank(facts=facts, source=source, _order=tuple(order))


@dataclass(frozen=True)
class _Block:
    fact_id: str
    line: int
    meta_raw: str
    prose: str


def _split_blocks(text: str) -> list[_Block]:
    """Cut the file into ``### id`` sections, each with its YAML block and prose."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if _HEADING.match(line)]
    blocks: list[_Block] = []

    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < len(starts) else len(lines)
        heading = _HEADING.match(lines[start])
        assert heading is not None  # guaranteed by how `starts` was built
        fact_id = heading.group(1).strip().strip("`")
        meta_raw, prose = _split_body(lines[start + 1 : end])
        blocks.append(_Block(fact_id=fact_id, line=start + 1, meta_raw=meta_raw, prose=prose))

    return blocks


def _split_body(body: Sequence[str]) -> tuple[str, str]:
    """Separate the fenced YAML block from the prose that follows it."""
    meta: list[str] = []
    prose: list[str] = []
    state = "before"

    for line in body:
        if state == "before" and _FENCE_OPEN.match(line):
            state = "meta"
            continue
        if state == "meta" and _FENCE_CLOSE.match(line):
            state = "after"
            continue
        if state == "meta":
            meta.append(line)
        else:
            prose.append(line)

    if state == "meta":
        raise FactBankError("unterminated ``` block")

    return "\n".join(meta), "\n".join(prose).strip()


def _build_fact(block: _Block) -> Fact:
    at = f"line {block.line}: {block.fact_id!r}"

    if not _ID_OK.match(block.fact_id):
        raise FactBankError(
            f"{at}: ids must be lowercase dotted slugs, e.g. 'exp.northwind.checkout'"
        )

    _reject_inline_comment(block.meta_raw, at)

    try:
        loaded = yaml.safe_load(block.meta_raw) if block.meta_raw.strip() else {}
    except yaml.YAMLError as exc:
        raise FactBankError(f"{at}: metadata is not valid YAML: {exc}") from exc

    if loaded is None:
        loaded = {}
    if not isinstance(loaded, dict):
        raise FactBankError(f"{at}: metadata must be a mapping, got {type(loaded).__name__}")
    meta: dict[str, Any] = loaded

    unknown = set(meta) - _KNOWN_FIELDS
    if unknown:
        raise FactBankError(
            f"{at}: unknown field(s) {sorted(unknown)}; known fields are {sorted(_KNOWN_FIELDS)}"
        )

    kind = meta.get("kind")
    if kind not in KINDS:
        raise FactBankError(f"{at}: kind must be one of {sorted(KINDS)}, got {kind!r}")

    defensibility = meta.get("defensibility", "green")
    if defensibility not in DEFENSIBILITY_LEVELS:
        raise FactBankError(
            f"{at}: defensibility must be one of {sorted(DEFENSIBILITY_LEVELS)}, "
            f"got {defensibility!r}"
        )
    if defensibility != "green" and not meta.get("defend"):
        raise FactBankError(
            f"{at}: defensibility {defensibility!r} needs a 'defend:' note saying what "
            f"you would have to review before an interview"
        )

    if not block.prose.strip():
        raise FactBankError(f"{at}: has no prose — a fact with no text asserts nothing")

    return Fact(
        id=block.fact_id,
        kind=kind,
        text=_collapse(block.prose),
        line=block.line,
        parent=_opt_str(meta.get("parent"), at, "parent"),
        tech=_str_tuple(meta.get("tech"), at, "tech"),
        declared_numbers=_str_tuple(meta.get("numbers"), at, "numbers"),
        tags=frozenset(_str_tuple(meta.get("tags"), at, "tags")),
        defensibility=defensibility,
        defend=_opt_str(meta.get("defend"), at, "defend"),
        evidence=_opt_str(meta.get("evidence"), at, "evidence"),
        vendor_named=bool(meta.get("vendor_named", False)),
        variants=_str_tuple(meta.get("variants"), at, "variants"),
        verify=_opt_str(meta.get("verify"), at, "verify"),
    )


_QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")


def _reject_inline_comment(meta_raw: str, at: str) -> None:
    """Refuse metadata where YAML would silently swallow part of a value.

    ``evidence: some-repo PR #1`` parses as ``some-repo PR`` — YAML treats the
    rest as a comment and drops it without complaint. Evidence pointers are full
    of ``#``, so this would happen constantly and quietly. Whole-line comments
    are still fine; only a ``#`` that eats part of a value is rejected.
    """
    for offset, line in enumerate(meta_raw.splitlines()):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if " #" in _QUOTED.sub("", line):
            raise FactBankError(
                f"{at}: line {offset + 1} of the metadata has an unquoted '#', which YAML "
                f"reads as a comment and would drop — wrap the value in quotes: {stripped!r}"
            )


def _check_references(facts: Mapping[str, Fact]) -> list[str]:
    problems: list[str] = []
    for fact in facts.values():
        if fact.parent is not None and fact.parent not in facts:
            problems.append(
                f"line {fact.line}: {fact.id!r} has parent {fact.parent!r}, which is not defined"
            )
        if fact.parent == fact.id:
            problems.append(f"line {fact.line}: {fact.id!r} is its own parent")
        if fact.verify:
            try:
                re.compile(fact.verify)
            except re.error as exc:
                problems.append(f"line {fact.line}: {fact.id!r} has an invalid verify regex: {exc}")
    return problems


def _collapse(prose: str) -> str:
    """Join wrapped prose into one line so hard wraps do not change the text."""
    return " ".join(prose.split())


def _opt_str(value: object, at: str, field_name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise FactBankError(f"{at}: {field_name} must be a string, got {type(value).__name__}")
    return value.strip() or None


def _str_tuple(value: object, at: str, field_name: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value.strip(),)
    if isinstance(value, list) and all(isinstance(item, (str, int, float)) for item in value):
        return tuple(str(item).strip() for item in value if str(item).strip())
    raise FactBankError(f"{at}: {field_name} must be a string or a list of strings")
