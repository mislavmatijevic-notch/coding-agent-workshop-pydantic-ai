from pydantic_ai import RunContext

from .workspace import Workspace


async def read_file(ctx: RunContext[Workspace], path: str) -> str:
    """Read a text file and return its contents.

    Args:
        path: Relative path to the file, e.g. `calc.py`.
    """
    return (ctx.deps.root / path).read_text()
