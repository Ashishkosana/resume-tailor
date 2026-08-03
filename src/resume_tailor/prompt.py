"""The contract handed to the drafting agent.

Three verbs are allowed — SELECT, REORDER, REPHRASE — and the fourth one,
INVENT, is the reason this project exists.

The prompt is not the safety mechanism. An instruction is a request, and a model
under pressure from a job description full of keywords it cannot satisfy will
drift. The safety mechanism is that undefendable and out-of-scope facts are
never put in front of the agent, and that everything it writes is checked
afterwards against the bank. This file just makes the checked-for behaviour the
obvious behaviour, so the common case passes on the first try.
"""

from __future__ import annotations

from collections.abc import Sequence

from .factbank import Fact

CONTRACT = """\
You are tailoring a one-page resume for a specific job. You have a FACT BANK of
things that are true about this candidate, and a JOB DESCRIPTION.

You may do exactly three things:

  SELECT   choose which facts appear, and which are cut for space
  REORDER  put the most relevant facts first, within and across sections
  REPHRASE restate a fact in words that match the job's language

You may not INVENT. Concretely, and without exception:

  * Do not introduce any technology, product, company, methodology, credential
    or metric that is not present in the fact(s) you are citing.
  * Do not introduce, change, round, or move any number. A number may appear
    only in an element that cites the fact it came from, and it must keep the
    same meaning it has there. "42 tests" may not become "47 tests", and one
    project's benchmark may not appear under another project.
  * Do not upgrade scope or seniority. "Contributed to" does not become "led",
    "helped" does not become "owned", and no team is managed that the bank does
    not say was managed.
  * If the job asks for something the bank does not contain, leave it out. A
    gap is a normal thing for a resume to have; a fabrication is not.

CITATIONS ARE MANDATORY. Every element that makes a claim — every <li>, every
<p>, and every content <div> — must carry a data-fact attribute naming the bank
id(s) it draws from:

    <li data-fact="exp.northwind.ci">Automated the release …</li>
    <div class="contact" data-fact="identity.location identity.phone">…</div>

Separate multiple ids with spaces. Section headings (<h2>) need no citation.
data-fact does not render, so it changes nothing about the printed page.

LAYOUT RULES:
  * The result must stay on ONE page. The layout has almost no slack — if you
    add a line, cut a line. Prefer cutting the least relevant bullet over
    shortening every bullet into vagueness.
  * Do not touch <head>, the stylesheet link, the <h2> section headings, or the
    section order.
  * Edit the file in place. Do not create new files.

HOW TO CHOOSE:
  1. Read the job description and list what it actually needs, in priority order.
  2. For each need, find the strongest bank fact that already satisfies it.
  3. Cut the facts that serve none of those needs; that is where your space
     comes from.
  4. Rephrase what remains toward the job's own vocabulary — but only using
     words the cited fact already supports.
"""

VENDOR_NEUTRAL_RULE = """\
NAMING RULE — this run is vendor-neutral. Write "an LLM", "AI coding agents", or
"a code-review agent". Do not name specific AI vendors, products, or models.
"""

VENDOR_NAMED_RULE = """\
NAMING RULE — this job explicitly asks for named-tool fluency, so naming
specific AI tools and products is allowed here, but only where a cited fact
already names them. This is the exception, not the default.
"""


def render_fact(fact: Fact) -> str:
    """One bank entry, as the drafting agent sees it."""
    lines = [f"[{fact.id}]  kind={fact.kind}"]
    if fact.tags:
        lines.append(f"  tags: {', '.join(sorted(fact.tags))}")
    if fact.tech:
        lines.append(f"  tech: {', '.join(fact.tech)}")
    if fact.declared_numbers:
        lines.append(f"  numbers (use only here): {'; '.join(fact.declared_numbers)}")
    lines.append(f"  text: {fact.text}")
    for variant in fact.variants:
        lines.append(f"  approved variant: {variant}")
    return "\n".join(lines)


def build_prompt(
    *,
    facts: Sequence[Fact],
    job_description: str,
    company: str,
    html_filename: str,
    allow_vendor_names: bool,
) -> str:
    """Assemble the full instruction for one tailoring run."""
    naming = VENDOR_NAMED_RULE if allow_vendor_names else VENDOR_NEUTRAL_RULE
    bank = "\n\n".join(render_fact(fact) for fact in facts)
    return (
        f"{CONTRACT}\n"
        f"{naming}\n"
        f"FILE TO EDIT: {html_filename}\n"
        f"Read it first. It currently holds the untailored resume.\n\n"
        f"================ FACT BANK ({len(facts)} facts) ================\n"
        f"{bank}\n\n"
        f"================ JOB DESCRIPTION — {company} ================\n"
        f"{job_description.strip()}\n\n"
        f"================ TASK ================\n"
        f"Edit {html_filename} in place so it is tailored to the job above, "
        f"following every rule in the contract. When you are done, reply with a "
        f"short list of what you changed and why — one line per change."
    )
