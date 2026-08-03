"""The boundary between this tool and whichever LLM does the drafting.

Kept behind a protocol for two reasons. The obvious one is that the model is a
detail — swap the executable and nothing else changes. The one that matters more
is testability: the pipeline's real logic is the constraint checking, and none
of it should need a network call to test. :class:`FakeAgent` makes the whole
end-to-end path runnable offline, which is also what lets the demo in this
repository work for someone who just cloned it.

The agent runs headless with a deliberately small tool allowance — it reads and
edits one HTML file and can do nothing else.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

#: Overridable so the tool is not welded to one vendor's CLI.
DEFAULT_EXECUTABLE = os.environ.get("RESUME_TAILOR_AGENT", "claude")

#: The agent needs to read the file and change it. Nothing else.
ALLOWED_TOOLS = "Read,Edit"


class AgentError(RuntimeError):
    """The drafting agent could not be run."""


@dataclass(frozen=True)
class AgentResult:
    """What the agent reported back. Its edits are on disk, not in here."""

    output: str
    command: tuple[str, ...] = ()

    @property
    def notes(self) -> str:
        """The agent's own account of what it changed, for the notes file."""
        return self.output.strip()


class Agent(Protocol):
    """Anything that can edit a resume HTML file in place given instructions."""

    def draft(self, prompt: str, workspace: Path, target: Path) -> AgentResult: ...


@dataclass(frozen=True)
class CliAgent:
    """Drive a headless LLM coding CLI as a subprocess.

    Runs non-interactively with edits pre-approved, because the human gate in
    this pipeline is the diff review at the end — pausing mid-draft to confirm
    each edit to a file the tool created would be ceremony, not safety.
    """

    executable: str = DEFAULT_EXECUTABLE
    timeout: int = 900

    def draft(self, prompt: str, workspace: Path, target: Path) -> AgentResult:
        binary = shutil.which(self.executable)
        if binary is None:
            raise AgentError(
                f"drafting agent {self.executable!r} not found on PATH — install it, or set "
                f"RESUME_TAILOR_AGENT to the CLI you want to use"
            )

        command = (
            binary,
            "-p",
            prompt,
            "--allowedTools",
            ALLOWED_TOOLS,
            "--permission-mode",
            "acceptEdits",
            "--add-dir",
            str(workspace),
        )

        before = target.read_bytes()
        try:
            completed = subprocess.run(
                command,
                cwd=workspace,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise AgentError(f"drafting agent timed out after {self.timeout}s") from exc

        if completed.returncode != 0:
            raise AgentError(
                f"drafting agent exited {completed.returncode}\n{completed.stderr[-800:]}"
            )
        if target.read_bytes() == before:
            raise AgentError(
                "the drafting agent made no edit to the resume — nothing to validate. "
                f"It said:\n{completed.stdout[-800:]}"
            )

        return AgentResult(output=completed.stdout, command=command)


@dataclass
class FakeAgent:
    """A stand-in that applies a prepared edit. Used by the tests and the demo."""

    apply: Callable[[Path], None]
    output: str = "fake agent: applied a prepared draft"
    prompts: list[str] = field(default_factory=list)

    def draft(self, prompt: str, workspace: Path, target: Path) -> AgentResult:
        self.prompts.append(prompt)
        self.apply(target)
        return AgentResult(output=self.output)


def replay(source: Path) -> FakeAgent:
    """A :class:`FakeAgent` that writes a known-good draft over the target."""

    def apply(target: Path) -> None:
        target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")

    return FakeAgent(apply=apply, output=f"replayed prepared draft from {source.name}")
