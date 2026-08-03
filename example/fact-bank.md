# Fact bank — Jordan Rivera (fictional)

Everything true about this candidate, written once. A tailored resume may
select from it, reorder it, and rephrase it. Nothing else may appear.

This is the sanitized example that ships with the repository so the demo runs
for anyone who clones it. The real one lives in `private/` and is gitignored.

Conventions:

- The heading is the fact id. Ids are stable — the tailored HTML cites them, so
  renaming one invalidates every resume that cited it.
- The fenced block holds short metadata only. The claim itself is the prose
  underneath, where YAML cannot mangle a colon, an em-dash or a `~`.
- `numbers:` is the list of figures this fact is allowed to put on a page, with
  their units. A number may only be used in an element citing this fact.
- `defensibility: yellow` means "true, but I would need to review it before
  talking about it out loud". `red` means "cannot defend today" — red facts are
  never shown to the drafting agent.
- `vendor_named: true` marks facts that name a specific product or vendor. They
  are withheld unless a job explicitly asks for named-tool fluency.

---

## Identity

### identity.name
```yaml
kind: identity
```
JORDAN RIVERA

### identity.title
```yaml
kind: identity
variants: ["Software Engineer, Backend and Distributed Systems", "Backend Software Engineer"]
```
Software Engineer, Backend

### identity.location
```yaml
kind: identity
```
Denver, CO

### identity.phone
```yaml
kind: identity
numbers: ["555-0142"]
verify: 555[-.\s]?0142
```
555-0142

### identity.email
```yaml
kind: identity
verify: jordan\.rivera@example\.com
```
jordan.rivera@example.com

### identity.links
```yaml
kind: identity
verify: github\.com/example-jordan
```
github.com/example-jordan | linkedin.com/in/example-jordan

---

## Summary

### summary.backend
```yaml
kind: summary
tags: [backend, cloud, testing]
```
Backend software engineer. I build and ship services end to end, from
PostgreSQL schema design and REST APIs through to deployment on AWS with typed
tests running in CI. Comfortable owning a feature from the first migration to
the on-call page it eventually causes.

---

## Skills

### skill.languages
```yaml
kind: skill_group
tags: [languages]
tech: [Python, Go, SQL, TypeScript, Bash, Linux]
```
Languages: Python, Go, SQL, TypeScript, Bash, Linux

### skill.backend
```yaml
kind: skill_group
tags: [backend, api]
tech: [REST, HTTP, FastAPI, SQLAlchemy, gRPC, idempotency, queue-based work distribution]
```
Backend and APIs: REST, HTTP, JSON API design, FastAPI, SQLAlchemy, gRPC,
idempotency, queue-based work distribution

### skill.cloud
```yaml
kind: skill_group
tags: [cloud, infra]
tech: [AWS, Lambda, ECS, S3, SQS, CloudWatch, Terraform, Docker]
```
Cloud and Infrastructure: AWS (Lambda, ECS, S3, SQS, CloudWatch), Terraform,
Docker

### skill.data
```yaml
kind: skill_group
tags: [data, database]
tech: [PostgreSQL, Redis, SQLite, database migrations]
```
Databases: PostgreSQL, Redis, SQLite, database migrations

### skill.testing
```yaml
kind: skill_group
tags: [testing, quality]
tech: [pytest, integration testing, test doubles, mypy, ruff, load testing]
```
Testing: pytest, unit and integration testing, test doubles and fakes, mypy,
ruff, load testing

### skill.workflow
```yaml
kind: skill_group
tags: [workflow, ci]
tech: [Git, code review, CI/CD, GitHub Actions, Agile]
```
Workflow: Git, pull request and code review, CI/CD with GitHub Actions, Agile

### skill.ai
```yaml
kind: skill_group
tags: [llm, ai]
tech: [LLM, structured output, tool-use, evaluation harness]
vendor_named: true
```
AI and LLM: LLM product features, structured output and tool-use, evaluation
harnesses, AI coding agents in daily use

---

## Experience

### exp.northwind
```yaml
kind: role
tech: [Northwind Freight]
numbers: ["2023", "2026"]
```
Software Engineer | Northwind Freight | Denver, CO | Jun 2023 - Present

### exp.northwind.checkout
```yaml
kind: bullet
parent: exp.northwind
tags: [backend, api, reliability, payments]
tech: [Python, FastAPI, PostgreSQL, idempotency]
numbers: ["12,000 shipments per day", "99.95% availability"]
defensibility: green
evidence: "shipment-api, service owner since 2024"
```
Owns the shipment booking API in Python and FastAPI over PostgreSQL, handling
12,000 shipments per day at 99.95% availability, with idempotency keys that
make a retried booking safe.

### exp.northwind.migration
```yaml
kind: bullet
parent: exp.northwind
tags: [database, backend, performance]
tech: [PostgreSQL, database migrations, Redis]
numbers: ["40 hours", "eight minutes"]
defensibility: green
```
Moved the pricing tables to a new schema with zero downtime using a dual-write
and backfill migration, cutting the nightly rating job from 40 hours of manual
reconciliation to eight minutes, with Redis caching the hot lookups.

### exp.northwind.oncall
```yaml
kind: bullet
parent: exp.northwind
tags: [reliability, oncall, infra]
tech: [CloudWatch, AWS, Terraform]
numbers: ["six engineers"]
defensibility: yellow
defend: re-read the two postmortems before describing the alerting changes
```
Shares the on-call rotation for six engineers, wrote the runbooks and the
CloudWatch alerting that replaced them, and provisions the service's AWS
infrastructure in Terraform.

### exp.northwind.ci
```yaml
kind: bullet
parent: exp.northwind
tags: [testing, ci, quality]
tech: [GitHub Actions, pytest, mypy, CI/CD]
numbers: ["~85% coverage"]
defensibility: green
```
Built the release pipeline in GitHub Actions with typed tests, lint and a
deploy gate, and grew the integration suite to ~85% coverage running on every
pull request.

### exp.northwind.legacy
```yaml
kind: bullet
parent: exp.northwind
tags: [backend]
defensibility: red
defend: inherited this before I joined the team and cannot walk through the design
```
Maintained an inherited billing reconciliation job written in Perl.

---

## Projects

### proj.tollgate
```yaml
kind: project
tags: [backend, distributed-systems]
tech: [Go, PostgreSQL, Docker]
```
tollgate | rate limiter with a shared token bucket | Go, PostgreSQL, Docker |
github.com/example-jordan/tollgate

### proj.tollgate.core
```yaml
kind: bullet
parent: proj.tollgate
tags: [distributed-systems, backend, performance]
tech: [Go, PostgreSQL, Redis, token bucket]
numbers: ["42 tests", "18,000 requests per second", "four nodes"]
defensibility: green
```
Enforces a shared rate limit across four nodes with a token bucket held in
Redis and a PostgreSQL fallback, sustaining 18,000 requests per second in a
load test with no node exceeding its share. 42 tests.

### proj.almanac
```yaml
kind: project
tags: [data, backend]
tech: [Python, SQLite, CLI]
```
almanac | offline-first note index | Python, SQLite, CLI |
github.com/example-jordan/almanac

### proj.almanac.core
```yaml
kind: bullet
parent: proj.almanac
tags: [data, backend, search]
tech: [Python, SQLite, full-text search, inverted index]
numbers: ["18 tests", "200,000 notes"]
defensibility: green
```
Indexes 200,000 notes for full-text search with an inverted index in SQLite,
answering a query without a network call. 18 tests, mypy strict.

---

## Education

### edu.state
```yaml
kind: education
numbers: ["3.72/4.00", "2023"]
```
Bachelor of Science in Computer Science | State University | Graduated May 2023
| GPA 3.72/4.00
