"""The builder refuses to ship a broken PDF.

Marked ``requires_chrome`` and skipped in CI: rendering needs a browser *and*
the font the layout was measured in, and a Linux runner has neither. That is not
a gap in the tests — it is the exact situation the font check exists to catch,
so pretending otherwise in CI would be worse than skipping.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from resume_tailor import build
from resume_tailor.factbank import load

pytestmark = pytest.mark.requires_chrome

EXAMPLE = Path(__file__).resolve().parents[1] / "example"


@pytest.fixture(autouse=True)
def _needs_browser() -> None:
    try:
        build.find_chrome()
    except build.BuildError:
        pytest.skip("no Chrome/Chromium on this machine")


@pytest.fixture
def html_dir(tmp_path: Path) -> Path:
    target = tmp_path / "html"
    shutil.copytree(EXAMPLE / "html", target)
    return target


def patterns() -> tuple[str, ...]:
    return load(EXAMPLE / "fact-bank.md").required_patterns()


def test_the_example_resume_builds_and_passes_every_check(html_dir: Path) -> None:
    result = build.check_only(html_dir / "canonical.html", required_patterns=patterns())
    assert result.ok, result.problems
    assert result.size > 10_000


def test_overflowing_to_a_second_page_fails_the_build(html_dir: Path, tmp_path: Path) -> None:
    """The one-page rule is the whole reason this is a script and not a keystroke."""
    source = html_dir / "canonical.html"
    filler = "<p>Padding that pushes the layout onto a second page.</p>\n" * 60
    source.write_text(source.read_text().replace("</body>", filler + "</body>"))

    result = build.build(source, tmp_path / "out.pdf", required_patterns=patterns())
    assert not result.ok
    assert any("page count" in problem for problem in result.problems)


def test_a_failed_build_leaves_no_pdf_behind(html_dir: Path, tmp_path: Path) -> None:
    """A stale or broken PDF where the good one was is the file you would attach."""
    source = html_dir / "canonical.html"
    source.write_text(source.read_text().replace("</body>", "<p>x</p>\n" * 200 + "</body>"))

    out = tmp_path / "out.pdf"
    result = build.build(source, out, required_patterns=patterns())
    assert not result.ok
    assert not out.exists()
    assert not out.with_suffix(".staged.pdf").exists()


def test_a_missing_contact_detail_fails_the_build(html_dir: Path) -> None:
    """An unreachable candidate is a broken resume, however good it looks."""
    source = html_dir / "canonical.html"
    source.write_text(source.read_text().replace("555-0142", ""))

    result = build.check_only(source, required_patterns=patterns())
    assert not result.ok
    assert any("0142" in problem for problem in result.problems)


def test_a_missing_section_fails_the_build(html_dir: Path) -> None:
    source = html_dir / "canonical.html"
    source.write_text(source.read_text().replace("<h2>Education</h2>", ""))

    result = build.check_only(source, required_patterns=patterns())
    assert not result.ok
    assert any("EDUCATION" in problem for problem in result.problems)


def test_rendering_is_deterministic(html_dir: Path, tmp_path: Path) -> None:
    """Only the timestamps may differ, so any other byte change is real."""
    source = html_dir / "canonical.html"
    first, second = tmp_path / "a.pdf", tmp_path / "b.pdf"
    build.render(source, first)
    build.render(source, second)

    assert build.page_count(first.read_bytes()) == build.page_count(second.read_bytes())
    assert build.embedded_fonts(first.read_bytes()) == build.embedded_fonts(second.read_bytes())
    assert build.extract_text(first) == build.extract_text(second)
