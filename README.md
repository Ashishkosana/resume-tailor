# resume-tailor

**Every resume tailoring tool rewrites your resume from the job description. This one can't — and it proves it.**

Point an LLM at your resume and a job posting and it will produce something that
sails through the keyword filter and falls apart in the interview. It adds a
technology you touched once. It rounds 27 tests up to 47. It promotes
"contributed to" into "led". You do not notice, because it all sounds like you.

`resume-tailor` gives the model three verbs — **select**, **reorder**,
**rephrase** — and then verifies the result against a fact bank you wrote by
hand. Every claim on the page cites the fact it came from. Every technology
token and every number is checked against that bank. Anything unaccounted for
rejects the build, and no PDF is written.

```
$ resume-tailor validate tailored/acme.html

FAIL  4 finding(s): 1 vocabulary, 3 numbers
  line 31 [vocabulary] 'Kubernetes' is not in the fact bank — either it is
           invented, or it is real and belongs in the bank
  line 31 [numbers] '25,000' is not grounded by the fact(s) it cites
  line 31 [numbers] '99.99%' is not grounded by the fact(s) it cites
  line 44 [numbers] 'five' is not grounded by the fact(s) it cites

  nothing was rendered.
```

That last one was `"a team of five engineers I led"` — no digits, no unknown
technology, and still caught.

---

## How it works

```
  tailor.sh "Acme Freight" jd/acme.md
        │
        │  ┌──────────────────────────────────────────────────────┐
        │  │ fact-bank.md   ← the only source of truth            │
        │  │   every true bullet, number, skill and project       │
        │  └──────────────────────────────────────────────────────┘
        ▼
  ① SEED        slug = kebab(company); copy the canonical resume
        ▼
  ② DRAFT       a headless LLM CLI agent, allowed only Read and Edit,
                shown only the facts that are in scope for this job
        ▼
  ③ VALIDATE    C1 provenance · C2 vocabulary · C3 numeric grounding
                    ✗ any finding → reject, nothing is rendered
        ▼
  ④ BUILD       one page · font embedded · every section and contact
                detail present in the text layer
                    ✗ any problem → reject, no PDF left behind
        ▼
  ⑤ REPORT      tailored/<slug>/  DRAFT.pdf · DIFF.txt · NOTES.md · JD.md
        ▼
  ⑥ YOU         read the diff, then `resume-tailor approve <slug>`
                nothing is ever submitted for you
```

### The three checks

They are separate because they fail on different things, and any one alone
leaves a hole a plausible rewrite walks through.

| Attempt | C1 provenance | C2 vocabulary | C3 numbers |
|---|:---:|:---:|:---:|
| "…deployed on **Kubernetes**" | | ✅ | |
| "…cached in **redis**" (lowercase, invisible to shape rules) | | ✅ | |
| bank says 27 tests → page says **47 tests** | | | ✅ |
| almanac's **18 tests** appearing under tollgate | | | ✅ |
| "**Led a team of four engineers**" | ✅ | | ✅ |
| "Mentored juniors and owned the roadmap" (all true-sounding, all unsourced) | ✅ | | |

**C1 · provenance.** Every claim carries `data-fact="<bank id>"`. A data
attribute does not render, so citations are free: same pixels, same text layer,
same PDF. Machine-checkable provenance at zero cost to the artifact.

**C2 · vocabulary.** Two detectors, because one is not enough. *Shape* catches
anything written like a technology whether or not we have heard of it —
`FastAPI`, `DynamoDB`, `Next.js`, `LangGraph`. *Lexicon* closes the hole shape
cannot see: technologies that are conventionally lowercase (`redis`, `kafka`,
`django`) look exactly like English words.

**C3 · numeric grounding.** A number may appear only in an element citing the
fact that number came from. Deliberately narrower than C2: the realistic
fabrication is not an invented figure but a true one that drifts — 27 becoming
47, or one project's benchmark migrating to another project's bullet. A
bank-wide check waves both through, since the digits really do exist somewhere.

There is no `--allow-this-one` flag. If the validator rejects a token that is
genuinely yours, the fix is to add it to the fact bank — which is precisely the
act of asserting you can defend it.

---

## The fact bank

One file. A markdown heading for the id, a fenced YAML block for short
metadata, and the claim itself as prose *outside* the YAML — resume bullets are
full of colons, em-dashes and `~`, and none of them should be able to change
what a fact says.

````markdown
### exp.northwind.checkout
```yaml
kind: bullet
parent: exp.northwind
tags: [backend, api, reliability]
tech: [Python, FastAPI, PostgreSQL, idempotency]
numbers: ["12,000 shipments per day", "99.95% availability"]
defensibility: green
evidence: "shipment-api, service owner since 2024"
```
Owns the shipment booking API in Python and FastAPI over PostgreSQL, handling
12,000 shipments per day at 99.95% availability, with idempotency keys that
make a retried booking safe.
````

Three fields do more work than they look like they do:

- **`defensibility`** — `green` / `yellow` / `red`, and `yellow` or `red`
  requires a `defend:` note. **Red facts are never shown to the drafting
  agent.** If you cannot walk something through today, it cannot reach the page
  by accident. Yellow facts that made it onto the page are listed in `NOTES.md`
  as your pre-interview reading.
- **`vendor_named`** — marks facts naming a specific product or vendor.
  Withheld by default; unlocked per job with `--allow-vendor-names`, for the
  occasional posting that explicitly asks for named-tool fluency. A structural
  filter, not a line in a prompt an LLM can drift past.
- **`numbers`** — the figures this fact licenses, with their units. This is
  what C3 checks against.

---

## Try it

The repository ships a complete fictional persona, so the demo runs with no
API key, no network, and no browser:

```bash
git clone https://github.com/Ashishkosana/resume-tailor && cd resume-tailor
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"

make demo      # tailor the example resume for the example job, offline
make check     # ruff + mypy --strict + pytest
```

`make demo` uses a prepared draft in place of a live model, so what you are
watching is the constraint machinery: the diff, the validation report, and the
notes. To see it reject something, edit `example/expected/acme-freight.html`,
add a technology, and run it again.

Real use:

```bash
./tailor.sh "Acme Freight" jd/acme.md          # draft + validate + render
cat private/tailored/acme-freight/DIFF.txt     # read what changed
resume-tailor approve acme-freight             # promote DRAFT.pdf -> .pdf
```

| Command | |
|---|---|
| `tailor <company> <jd>` | draft, validate, render, report |
| `validate <slug\|path>` | check a resume against the bank |
| `build <slug>` | re-render after a hand edit (validates first) |
| `approve <slug>` | promote a reviewed draft; revalidates before it does |
| `facts [--tag t]` | parse and summarise the bank |

Exit codes: `0` succeeded, `1` a check failed and nothing shipped, `2` bad usage.

### Your data stays yours

`private/` is gitignored and holds the real fact bank, resume and output;
`example/` is the sanitized twin that is committed. Both have the same shape,
and every command takes `--workspace`. Even the builder's contact-detail checks
come from the bank's `verify:` fields rather than being hardcoded, so no
personal data lives in the code.

---

## What this does not prove

The guarantee is lexical and structural, not semantic. Worth being precise
about, because a tool that overclaims is the thing it was built to prevent.

- **It cannot tell whether a citation is apt.** A sentence can cite a real fact
  and still stretch it, if it does so using only that fact's vocabulary and
  numbers. C1 makes every line traceable to something you wrote; it cannot read.
  That is what the human approval step is for.
- **The lowercase lexicon is a list, and lists are incomplete.** An unlisted
  lowercase technology can pass C2. Shape detection covers the general case and
  provenance is the backstop, but the honest answer is that this check has
  finite recall.
- **It says nothing about whether the resume is good.** It only guarantees that
  everything on it is yours.
- **Rendering needs a browser and the layout's font.** CI runs everything else;
  the PDF tests are marked and skipped there, which is the same condition the
  font check exists to catch.

---

## Why semi-automatic

It drafts. You approve. The draft PDF is named `..._Resume.DRAFT.pdf` until you
promote it, so there is no filename you could attach by accident at midnight,
and `approve` revalidates in case the file changed between the review and the
decision.

Full automation was the easier build and the wrong one. Every line on a resume
is a line you will be asked about, and the point of this tool is not to apply to
more jobs — it is to make sure that when someone asks about the third bullet,
you can answer.

## License

MIT
