import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from pydantic_ai import ModelRetry

from .processes import ProcessManager


def _hash(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


@dataclass
class Workspace:
    """Safety rules shared by all file tools (the `deps` of every agent run).

    1. Paths must stay inside the folder where the agent was started.
    2. A file must be read before it is edited, and must not have changed since.

    It also holds the background processes this agent started.
    """

    root: Path
    # Absolute path -> hash of the content Claude last saw
    read_files: dict[Path, str] = field(default_factory=dict)
    processes: ProcessManager = field(default_factory=ProcessManager)

    def __post_init__(self) -> None:
        self.root = self.root.resolve()

    def resolve(self, relative_path: str) -> Path:
        """Turn a path from Claude into an absolute path, or refuse if it leaves the workspace.

        `resolve()` follows symlinks, so a link pointing outside doesn't get around the rule.
        """
        absolute = (self.root / relative_path).resolve()
        if not absolute.is_relative_to(self.root):
            raise ModelRetry(
                f"Access denied: {relative_path} is outside the workspace. Only use paths inside the current folder."
            )
        return absolute

    def mark_read(self, path: Path, content: str) -> None:
        """Remember what Claude saw (after reading a file, or after writing it)."""
        self.read_files[path] = _hash(content)

    def check_can_edit(self, path: Path, display_path: str, current_content: str) -> None:
        """Refuse unless Claude has read the file and it hasn't changed since."""
        seen = self.read_files.get(path)
        if seen is None:
            raise ModelRetry(f"You must read {display_path} with read_file before editing it.")
        if seen != _hash(current_content):
            raise ModelRetry(
                f"{display_path} has changed since you last read it. Read it again with read_file, then retry the edit."
            )
