"""Pull checkable claims out of prose: technology tokens and numeric claims.

Everything the validator can prove rests on this module, so the extraction rules
are deliberately explicit rather than clever.

Two detectors find technology tokens, because one is not enough:

* **Shape** catches anything written like a technology regardless of whether we
  have heard of it — internal capitals (``FastAPI``, ``DynamoDB``), all-caps
  acronyms (``AWS``, ``JWT``), dotted names (``Next.js``), versioned names
  (``pydantic v2``). This is what stops an unknown invention such as
  ``Kubernetes`` or ``LangGraph``.
* **Lexicon** closes the hole the shape rule cannot see: technologies that are
  conventionally lowercase (``redis``, ``kafka``, ``django``) are shaped exactly
  like English words. A curated list is the honest fix; it is versioned and
  tested rather than inferred.

Neither detector decides anything on its own. Both hand their tokens to the
validator, which asks a single question: *is this in the fact bank?*

Numeric claims are extracted as a value plus the words around it, because the
realistic fabrication is not an invented number — it is a true number attached
to the wrong thing ("42 tests" becoming "47 tests", or one project's benchmark
migrating onto a different project).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

# --------------------------------------------------------------------------
# Normalisation
# --------------------------------------------------------------------------

_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def normalize(token: str) -> str:
    """Fold a token to its comparison key.

    ``Node.js``, ``node js`` and ``NodeJS`` all collapse to ``nodejs`` so that a
    rephrase cannot smuggle a token past the validator on punctuation alone.
    """
    folded = unicodedata.normalize("NFKD", token).casefold()
    return _NON_ALNUM.sub("", folded)


def key_variants(key: str) -> set[str]:
    """A key together with its plural or singular sibling.

    The bank says ``API``; the prose says ``APIs``. Treating those as different
    tokens would reject an honest rephrase, so licensing matches either way.
    """
    if key.endswith("s") and len(key) > 3:
        return {key, key[:-1]}
    return {key, key + "s"}


def is_licensed(key: str, vocabulary: frozenset[str] | set[str]) -> bool:
    """True when ``key`` — or its plural sibling — is in the bank vocabulary."""
    return bool(key_variants(key) & set(vocabulary))


def expand(phrase: str) -> set[str]:
    """Every key a multi-word bank entry should license.

    ``"AWS Lambda"`` licenses ``awslambda`` (the phrase) *and* ``aws`` and
    ``lambda`` (the parts), because prose legitimately says "AWS Lambda" once
    and "Lambda" thereafter. ``CI/CD`` likewise licenses ``ci`` and ``cd``.
    """
    keys = {normalize(phrase)}
    for part in re.split(r"[\s/,()]+", phrase):
        key = normalize(part)
        if key:
            keys.add(key)
    keys.discard("")
    return keys


# --------------------------------------------------------------------------
# Technology tokens
# --------------------------------------------------------------------------

# A word with a capital letter somewhere after the first character: FastAPI,
# DynamoDB, JavaScript, SQLAlchemy, OpenStreetMap, GitHub. Plain sentence-initial
# capitals ("Built", "Designed") deliberately do not match.
_INNER_CAPS = re.compile(r"\b[A-Za-z][a-z0-9]*[A-Z][A-Za-z0-9]*\b")

# Two or more capitals in a row: AWS, JWT, REST, OWASP, PWA, SQL.
_ALL_CAPS = re.compile(r"\b[A-Z][A-Z0-9]+\b")

# Dotted or hyphenated identifiers: Next.js, docker-compose, socket.io.
_DOTTED = re.compile(r"\b[A-Za-z][A-Za-z0-9]*(?:[.-][A-Za-z][A-Za-z0-9]*)+\b")

# Every alphabetic word, handed to the lexicon detector. Case-insensitive on
# purpose: "Kubernetes" at the start of a bullet has no internal capital, so the
# shape rules cannot see it, and a lowercase-only lexicon check would miss it.
_WORD = re.compile(r"\b[A-Za-z][A-Za-z0-9+#]*\b")

# ALL-CAPS strings that are structure or plain English, not technology. Kept
# small on purpose: the shape rules above already ignore ordinary capitalised
# words, so this only has to cover section headings and a few abbreviations.
STOP_TOKENS: frozenset[str] = frozenset(
    {
        "summary",
        "skills",
        "experience",
        "projects",
        "education",
        "certifications",
        "awards",
        "i",
        "a",
        "an",
        "the",
        "and",
        "or",
        "to",
        "of",
        "in",
        "on",
        "at",
        "us",
        "usa",
        "ok",
        "id",
        "tbd",
        "n",
        "am",
        "pm",
        "utc",
    }
)

# Technologies that are conventionally lowercase and so are invisible to the
# shape rules. The point of this list is *detection*, not permission: a name
# here is only ever flagged, never allowed. Extend it freely — a false positive
# costs one line in the fact bank, a false negative costs an interview.
#
# Deliberately absent: names that are also ordinary English words (node, spring,
# express, render, fly, beam, vault, chef, segment, make). Matching is
# case-insensitive, so including them would flag honest prose, and a validator
# people learn to argue with is a validator they learn to bypass. The
# provenance check is the backstop for what this list cannot see.
# fmt: off
LOWERCASE_TECH: frozenset[str] = frozenset(
    {
        # languages / runtimes
        "python",
        "java",
        "kotlin",
        "golang",
        "rust",
        "ruby",
        "scala",
        "elixir",
        "erlang",
        "haskell",
        "clojure",
        "perl",
        "php",
        "dart",
        "bash",
        "zsh",
        "deno",
        "bun",
        "nodejs",
        "wasm",
        "webassembly",
        # web frameworks
        "django",
        "flask",
        "fastapi",
        "rails",
        "laravel",
        "koa",
        "nestjs",
        "quarkus",
        "actix",
        "sinatra",
        "tornado",
        "starlette",
        "aiohttp",
        # frontend
        "react",
        "angular",
        "vue",
        "svelte",
        "preact",
        "jquery",
        "redux",
        "mobx",
        "zustand",
        "tailwind",
        "bootstrap",
        "webpack",
        "vite",
        "rollup",
        "esbuild",
        "parcel",
        "storybook",
        # data stores
        "postgres",
        "postgresql",
        "mysql",
        "mariadb",
        "sqlite",
        "redis",
        "memcached",
        "mongodb",
        "mongo",
        "cassandra",
        "scylla",
        "couchdb",
        "dynamodb",
        "neo4j",
        "influxdb",
        "clickhouse",
        "duckdb",
        "snowflake",
        "bigquery",
        "redshift",
        "elasticsearch",
        "opensearch",
        "solr",
        "pinecone",
        "weaviate",
        "qdrant",
        "milvus",
        "chroma",
        "faiss",
        "pgvector",
        # queues / streaming
        "kafka",
        "rabbitmq",
        "nats",
        "pulsar",
        "celery",
        "sidekiq",
        "sqs",
        "kinesis",
        "flink",
        "spark",
        "airflow",
        "dagster",
        "dbt",
        "luigi",
        # infra / ops
        "kubernetes",
        "docker",
        "podman",
        "terraform",
        "pulumi",
        "ansible",
        "helm",
        "istio",
        "envoy",
        "nginx",
        "apache",
        "caddy",
        "haproxy",
        "traefik",
        "systemd",
        "prometheus",
        "grafana",
        "datadog",
        "sentry",
        "splunk",
        "jaeger",
        "opentelemetry",
        "loki",
        "kibana",
        "logstash",
        "fluentd",
        # cloud
        "aws",
        "azure",
        "gcp",
        "heroku",
        "vercel",
        "netlify",
        "railway",
        "cloudflare",
        "digitalocean",
        "supabase",
        "firebase",
        "amplify",
        "lambda",
        "fargate",
        "cloudrun",
        "appengine",
        # testing / tooling
        "pytest",
        "unittest",
        "jest",
        "vitest",
        "mocha",
        "chai",
        "cypress",
        "playwright",
        "selenium",
        "puppeteer",
        "junit",
        "rspec",
        "testcontainers",
        "mypy",
        "pyright",
        "ruff",
        "flake8",
        "pylint",
        "black",
        "isort",
        "eslint",
        "prettier",
        "pydantic",
        "sqlalchemy",
        "alembic",
        "poetry",
        "pipenv",
        "conda",
        "gradle",
        "maven",
        "bazel",
        "cmake",
        # api / protocols
        "graphql",
        "grpc",
        "protobuf",
        "websockets",
        "webrtc",
        "mqtt",
        "soap",
        "openapi",
        "swagger",
        "oauth",
        "saml",
        "ldap",
        "kerberos",
        # ml / llm
        "pytorch",
        "tensorflow",
        "keras",
        "sklearn",
        "scikit",
        "numpy",
        "pandas",
        "polars",
        "matplotlib",
        "huggingface",
        "transformers",
        "langchain",
        "langgraph",
        "llamaindex",
        "crewai",
        "autogen",
        "ollama",
        "vllm",
        "bedrock",
        "sagemaker",
        "mlflow",
        "wandb",
        "braintrust",
        "langsmith",
        "embeddings",
        "finetuning",
        # vcs / ci
        "git",
        "svn",
        "mercurial",
        "github",
        "gitlab",
        "bitbucket",
        "jenkins",
        "circleci",
        "travis",
        "buildkite",
        "argocd",
        "flux",
        # payments / saas
        "stripe",
        "braintree",
        "plaid",
        "twilio",
        "sendgrid",
        "auth0",
        "okta",
        "mixpanel",
        "amplitude",
        "posthog",
    }
)
# fmt: on


def tech_tokens(text: str) -> set[str]:
    """Normalised keys for every technology-shaped token in ``text``.

    Returns comparison keys, not the original spellings; use
    :func:`tech_tokens_raw` when the caller needs to show the user what it saw.
    """
    return {key for key, _ in tech_tokens_raw(text)}


def tech_tokens_raw(text: str) -> set[tuple[str, str]]:
    """``(normalised key, first spelling seen)`` for every technology token."""
    found: dict[str, str] = {}

    def add(raw: str) -> None:
        key = normalize(raw)
        if key and key not in STOP_TOKENS:
            found.setdefault(key, raw)

    for pattern in (_INNER_CAPS, _ALL_CAPS, _DOTTED):
        for match in pattern.finditer(text):
            add(match.group())

    for match in _WORD.finditer(text):
        if normalize(match.group()) in LOWERCASE_TECH:
            add(match.group())

    return {(key, raw) for key, raw in found.items()}


# --------------------------------------------------------------------------
# Numeric claims
# --------------------------------------------------------------------------

# A number, optionally approximate, optionally with separators, decimals, a
# percent sign, or a fraction/date-style partner: 85%, ~1,460, 3.72/4.00,
# 555-0142, 2026.
_NUMBER = re.compile(
    r"""
    ~?                       # an approximation marker is part of the literal
    \d[\d,]*                 # leading digits with thousands separators
    (?:\.\d+)?               # decimal part
    (?:[/-]\d[\d,]*(?:\.\d+)?)*   # 3.72/4.00, 555-0142
    \s?%?                    # trailing percent
    """,
    re.VERBOSE,
)

_CONTEXT_WORD = re.compile(r"[A-Za-z][A-Za-z0-9/+.-]*")

# Words that carry no meaning when deciding what a number is *about*.
_CONTEXT_STOP: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "of",
        "in",
        "on",
        "at",
        "to",
        "for",
        "with",
        "under",
        "over",
        "per",
        "across",
        "from",
        "by",
        "as",
        "is",
        "are",
        "was",
        "were",
        "that",
        "this",
        "it",
        "its",
        "into",
        "than",
    }
)

_CONTEXT_WINDOW = 4

# Numbers written as words, because "a team of four engineers" is a quantity
# claim that digit-matching cannot see. Counting starts at two: "one" is far
# more often an English word than a quantity ("one of", "one-page"), and a check
# that fires on ordinary prose is a check people learn to ignore.
WORD_NUMBERS: dict[str, str] = {
    "two": "2",
    "three": "3",
    "four": "4",
    "five": "5",
    "six": "6",
    "seven": "7",
    "eight": "8",
    "nine": "9",
    "ten": "10",
    "eleven": "11",
    "twelve": "12",
    "dozen": "12",
    "thirteen": "13",
    "fourteen": "14",
    "fifteen": "15",
    "sixteen": "16",
    "seventeen": "17",
    "eighteen": "18",
    "nineteen": "19",
    "twenty": "20",
    "thirty": "30",
    "forty": "40",
    "fifty": "50",
    "sixty": "60",
    "seventy": "70",
    "eighty": "80",
    "ninety": "90",
    "hundred": "100",
    "thousand": "1000",
    "million": "1000000",
    "billion": "1000000000",
}

_WORD_NUMBER = re.compile(
    r"\b(" + "|".join(sorted(WORD_NUMBERS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NumericClaim:
    """A number together with what it appears to be counting.

    ``value`` is the bare literal (``"82"``), ``percent`` records a trailing
    ``%``, and ``context`` holds the nearby meaning-bearing words. The context is
    what turns "does this number exist somewhere in the bank" into "does this
    number mean here what it means in the bank".
    """

    value: str
    percent: bool
    context: frozenset[str] = field(default=frozenset())
    raw: str = ""

    def matches(self, other: NumericClaim) -> bool:
        """True when ``self`` (from output) is grounded by ``other`` (from bank).

        The value and the percent sign must agree exactly. Context must overlap
        unless the bank recorded the number bare, in which case the bank entry
        is simply not claiming a unit and the value alone has to do.
        """
        if self.value != other.value or self.percent != other.percent:
            return False
        if not other.context or not self.context:
            return True
        return bool(self.context & other.context)


def _clean_value(raw: str) -> tuple[str, bool]:
    percent = "%" in raw
    body = raw.replace("~", "").replace("%", "").replace(",", "").strip()
    return body, percent


def numeric_claims(text: str) -> list[NumericClaim]:
    """Every number in ``text`` — digits or words — paired with its context."""
    found: list[tuple[int, NumericClaim]] = []

    for match in _NUMBER.finditer(text):
        raw = match.group().strip()
        value, percent = _clean_value(raw)
        if not value:
            continue
        found.append(
            (
                match.start(),
                NumericClaim(
                    value=value,
                    percent=percent,
                    context=_around(text, match.start(), match.end()),
                    raw=raw,
                ),
            )
        )

    for match in _WORD_NUMBER.finditer(text):
        found.append(
            (
                match.start(),
                NumericClaim(
                    value=WORD_NUMBERS[match.group().casefold()],
                    percent=False,
                    context=_around(text, match.start(), match.end()),
                    raw=match.group(),
                ),
            )
        )

    return [claim for _, claim in sorted(found, key=lambda pair: pair[0])]


def _around(text: str, start: int, end: int) -> frozenset[str]:
    return _context_words(text[max(0, start - 60) : start], text[end : end + 60])


def _context_words(before: str, after: str) -> frozenset[str]:
    """Meaning-bearing words immediately around a number, on both sides.

    Both sides matter: "85% coverage" puts the unit after the number, while
    "coverage of 85%" and "reaching ~85%" put it before.
    """
    tail = [w.group() for w in _CONTEXT_WORD.finditer(before)][-_CONTEXT_WINDOW:]
    head = [w.group() for w in _CONTEXT_WORD.finditer(after)][:_CONTEXT_WINDOW]
    words = {normalize(w) for w in (*tail, *head)}
    return frozenset(w for w in words if w and w not in _CONTEXT_STOP)
