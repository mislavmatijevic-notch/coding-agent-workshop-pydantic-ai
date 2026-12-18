from dataclasses import dataclass
from pathlib import Path

from pydantic_ai import ModelRetry


@dataclass
class Workspace:
    """Safety rules shared by all file tools (the `deps` of every agent run).

    Paths must stay inside the folder where the agent was started.
    """

    root: Path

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
