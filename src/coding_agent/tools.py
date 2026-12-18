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
        content = file_path.read_text()
    except OSError as error:
        raise ModelRetry(f"Can't read {path}: {error.strerror}. Check the path with list_files.")
    ctx.deps.mark_read(file_path, content)  # now edit_file may change it
    return content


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


async def edit_file(ctx: RunContext[Workspace], path: str, old_str: str, new_str: str) -> str:
    """Change a file by replacing old_str with new_str. old_str must appear exactly once.

    To create a new file, use an empty old_str and put the whole content in new_str.

    Args:
        path: Relative path to the file.
        old_str: The exact text to replace, copied from the file. Empty to create a new file.
        new_str: The text to put in its place.
    """
    workspace = ctx.deps
    file_path = workspace.resolve(path)
    content = file_path.read_text() if file_path.exists() else None

    # Create a new file
    if old_str == "":
        if content is not None:
            raise ModelRetry(
                f"{path} already exists. To change it, read it first and set old_str to the exact text you want to replace."
            )
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(new_str)
        workspace.mark_read(file_path, new_str)  # Claude knows the content: it just wrote it
        return f"Created {path}"

    if content is None:
        raise ModelRetry(f"{path} doesn't exist. Check the path with list_files, or use an empty old_str to create it.")

    # Claude must have read the file, and it must not have changed since
    workspace.check_can_edit(file_path, path, content)

    # old_str must appear exactly once
    count = content.count(old_str)
    if count == 0:
        raise ModelRetry(
            f"old_str was not found in {path}. Read the file again and copy the text exactly, including whitespace."
        )
    if count > 1:
        raise ModelRetry(
            f"old_str appears {count} times in {path}. Include more of the surrounding lines so it matches only one place."
        )

    updated = content.replace(old_str, new_str, 1)
    file_path.write_text(updated)
    workspace.mark_read(file_path, updated)  # so Claude can edit again without re-reading
    return f"Edited {path}"
