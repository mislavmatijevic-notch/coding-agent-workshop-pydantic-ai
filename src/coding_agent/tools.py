import os

from pydantic_ai import ModelRetry, RunContext

from .workspace import Workspace

SKIP = {".git", ".venv", "__pycache__", ".pytest_cache"}


async def read_file(ctx: RunContext[Workspace], path: str) -> str:
    """Read a text file and return its contents.

    Args:
        path: Relative path to the file, e.g. `calc.py`.
    """
    file_path = ctx.deps.resolve(path)
    try:
        return file_path.read_text()
    except OSError as error:
        # ModelRetry goes back to Claude as an error it can fix; any other exception would stop the run
        raise ModelRetry(f"Can't read {path}: {error.strerror}. Check the path with list_files.")


async def list_files(ctx: RunContext[Workspace], path: str = ".") -> str:
    """List all files and folders in a folder, including subfolders (skips .git, .venv, __pycache__, .pytest_cache).

    Folder names end with '/'. Paths are relative to the given folder.
    Use this to find out which files exist before reading them.

    Args:
        path: Relative path to the folder. Defaults to the current folder.
    """
    start = ctx.deps.resolve(path)
    if not start.is_dir():
        raise ModelRetry(f"{path} is not a folder.")

    result: list[str] = []
    for folder, subfolders, files in os.walk(start):
        subfolders[:] = sorted(name for name in subfolders if name not in SKIP)
        relative = os.path.relpath(folder, start)
        prefix = "" if relative == "." else f"{relative}/"
        result += [f"{prefix}{name}/" for name in subfolders]
        result += [f"{prefix}{name}" for name in sorted(files)]
    return "\n".join(sorted(result)) or "(empty folder)"
