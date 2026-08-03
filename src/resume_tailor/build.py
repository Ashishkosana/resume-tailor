"""Render HTML to PDF and refuse to ship a broken one.

Adapted from the build script this project grew out of. The reasoning is
unchanged, because it is the reasoning that matters:

* **The one-page rule is enforced, not hoped for.** The layout runs with almost
  no slack, so any content edit can push the resume onto a second page — and you
  would not find out until a recruiter had it.
* **Font drift is caught.** The PDF must embed the font the layout was measured
  in. On a machine without it (a Linux runner, a container) the browser silently
  substitutes a metrically different face and every line break moves.
* **The text layer is checked.** A parser reads the text layer, not the pixels.
  If a section heading or a contact detail did not survive the render, the
  document is broken in the only way that matters.
* **The render is deterministic.** Rebuilding unchanged HTML reproduces the PDF
  byte for byte apart from the timestamps, so a diff of any other bytes means
  the content really changed.

One thing did change: what counts as a required contact detail is no longer
hardcoded. It comes from the ``verify:`` field on the fact bank's identity
entries, which keeps personal data out of a public repository and means the
build checks cannot drift away from the resume they are checking.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

CHROME_CANDIDATES = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
)

MAX_PAGES = 1
REQUIRED_FONT = "Arial"
REQUIRED_SECTIONS = ("SUMMARY", "SKILLS", "EXPERIENCE", "PROJECTS", "EDUCATION")


class BuildError(RuntimeError):
    """The PDF could not be produced at all."""


@dataclass(frozen=True)
class BuildResult:
    """What the build produced, and every reason it must not ship."""

    path: Path | None
    problems: tuple[str, ...]
    size: int = 0

    @property
    def ok(self) -> bool:
        return not self.problems


def find_chrome() -> str:
    for candidate in CHROME_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    found = shutil.which("google-chrome") or shutil.which("chromium")
    if found:
        return found
    raise BuildError("no Chrome/Chromium found — install one or edit CHROME_CANDIDATES")


def render(source: Path, out: Path, chrome: str | None = None) -> None:
    chrome = chrome or find_chrome()
    out.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [
            chrome,
            "--headless",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={out}",
            str(source),
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if not out.exists() or out.stat().st_size == 0:
        raise BuildError(f"the browser produced no PDF\n{result.stderr[-600:]}")


def page_count(pdf: bytes) -> int:
    return len(re.findall(rb"/Type\s*/Page[^s]", pdf))


def embedded_fonts(pdf: bytes) -> set[str]:
    # Embedded subsets are named like "AAAAAA+ArialMT"; keep the family part.
    return {
        name.decode("latin-1").split("+")[-1]
        for name in re.findall(rb"/BaseFont\s*/([A-Za-z0-9+\-,]+)", pdf)
    }


def extract_text(path: Path) -> str:
    """Read the text layer the way a parser would, preferring position-aware tools."""
    try:
        import pdfplumber  # position-aware; matches how real resume parsers read

        with pdfplumber.open(path) as doc:
            return "\n".join(page.extract_text() or "" for page in doc.pages)
    except ImportError:
        pass
    try:
        from pypdf import PdfReader

        return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)
    except ImportError:
        return ""


def check(
    path: Path,
    *,
    required_patterns: Sequence[str] = (),
    required_sections: Sequence[str] = REQUIRED_SECTIONS,
) -> list[str]:
    """Every reason this PDF must not ship. An empty list means it is good."""
    problems: list[str] = []
    raw = path.read_bytes()

    pages = page_count(raw)
    if pages != MAX_PAGES:
        problems.append(f"page count is {pages}, must be {MAX_PAGES} — content overflowed")

    fonts = embedded_fonts(raw)
    if not any(REQUIRED_FONT.lower() in font.lower() for font in fonts):
        problems.append(
            f"{REQUIRED_FONT} is not embedded (got {sorted(fonts)}) — the font was substituted "
            f"and every line break has moved"
        )

    text = extract_text(path)
    if not text:
        problems.append("could not extract any text (install pdfplumber or pypdf to check)")
        return problems

    for section in required_sections:
        if not re.search(section, text, re.I):
            problems.append(f"section {section!r} missing from the text layer")
    for pattern in required_patterns:
        if not re.search(pattern, text, re.I):
            problems.append(f"contact detail {pattern!r} missing from the text layer")

    glued = re.findall(r"\w{3,}(?:github\.com|linkedin\.com|https?://)\S*", text)
    if glued:
        problems.append(f"text runs together with a URL: {glued}")

    return problems


def build(
    source: Path,
    out: Path,
    *,
    required_patterns: Sequence[str] = (),
    required_sections: Sequence[str] = REQUIRED_SECTIONS,
) -> BuildResult:
    """Render and verify, writing ``out`` only if every check passes.

    The staging step matters: a failed build must never leave a broken PDF where
    the last good one was, because that is the file you would attach.
    """
    chrome = find_chrome()
    staged = out.with_suffix(".staged.pdf")
    render(source, staged, chrome)
    problems = check(
        staged,
        required_patterns=required_patterns,
        required_sections=required_sections,
    )
    if problems:
        staged.unlink(missing_ok=True)
        return BuildResult(path=None, problems=tuple(problems))
    staged.replace(out)
    return BuildResult(path=out, problems=(), size=out.stat().st_size)


def check_only(
    source: Path,
    *,
    required_patterns: Sequence[str] = (),
    required_sections: Sequence[str] = REQUIRED_SECTIONS,
) -> BuildResult:
    """Render to a temporary file and report, writing nothing."""
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "check.pdf"
        render(source, out)
        problems = check(
            out,
            required_patterns=required_patterns,
            required_sections=required_sections,
        )
        return BuildResult(path=None, problems=tuple(problems), size=out.stat().st_size)
