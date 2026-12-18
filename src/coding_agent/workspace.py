from dataclasses import dataclass
from pathlib import Path


@dataclass
class Workspace:
    """What the tools need but the model doesn't decide (the `deps` of every agent run)."""

    root: Path  # the folder the agent works in
