"""Where things live.

Two workspaces with identical shape: ``private/`` holds the real fact bank and
the real resume and is gitignored; ``example/`` holds a fictional persona and is
committed, so the repository is runnable by anyone who clones it. Every command
takes ``--workspace`` and defaults to the private one when it exists.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

DEFAULT_CANONICAL = "canonical"
DRAFT_SUFFIX = ".DRAFT.pdf"
APPROVED_MARKER = "APPROVED"
RUN_RECORD = "run.json"


def kebab(text: str) -> str:
    """ "Texas Sports Academy" -> "texas-sports-academy"."""
    slug = re.sub(r"[^a-z0-9]+", "-", text.strip().casefold()).strip("-")
    return slug or "untitled"


def snake_title(text: str) -> str:
    """ "ASHISH KOSANA" -> "Ashish_Kosana".

    The name is set in caps on the page, but a file called
    ``ASHISH_KOSANA_Resume.pdf`` looks like shouting in an attachment list.
    Only all-caps parts are recased, so "McDonald" survives intact.
    """
    parts = [part for part in re.split(r"\s+", text.strip()) if part]
    return "_".join(part.capitalize() if part.isupper() else part for part in parts)


@dataclass(frozen=True)
class Workspace:
    """A fact bank, a canonical resume, and somewhere to put tailored output."""

    root: Path
    canonical_variant: str = DEFAULT_CANONICAL

    @property
    def fact_bank(self) -> Path:
        return self.root / "fact-bank.md"

    @property
    def html_dir(self) -> Path:
        return self.root / "html"

    @property
    def canonical(self) -> Path:
        return self.html_dir / f"{self.canonical_variant}.html"

    @property
    def tailored_dir(self) -> Path:
        return self.root / "tailored"

    def source_for(self, slug: str) -> Path:
        return self.html_dir / f"{slug}.html"

    def output_dir(self, slug: str) -> Path:
        return self.tailored_dir / slug

    def exists(self) -> bool:
        return self.fact_bank.exists() and self.canonical.exists()

    def describe_missing(self) -> str:
        missing = [str(path) for path in (self.fact_bank, self.canonical) if not path.exists()]
        return ", ".join(missing)


def resolve(explicit: Path | None = None, *, canonical: str = DEFAULT_CANONICAL) -> Workspace:
    """Pick a workspace: the flag, then the environment, then private, then example."""
    if explicit is not None:
        return Workspace(root=explicit, canonical_variant=canonical)

    from_env = os.environ.get("RESUME_TAILOR_WORKSPACE")
    if from_env:
        return Workspace(root=Path(from_env), canonical_variant=canonical)

    for candidate in (Path("private"), Path("example")):
        workspace = Workspace(root=candidate, canonical_variant=canonical)
        if workspace.exists():
            return workspace

    return Workspace(root=Path("private"), canonical_variant=canonical)
