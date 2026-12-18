import asyncio
import os
import signal

from pydantic_ai import ModelRetry, RunContext, Tool

from .processes import BackgroundProcess
from .workspace import Workspace

SKIP = {".git", ".venv", "__pycache__", ".pytest_cache"}
MAX_OUTPUT_CHARS = 10_000
COMMAND_TIMEOUT_SECONDS = 30


def truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    """Keep the start and the end of a long text."""
    if len(text) <= limit:
        return text
    half = limit // 2
    return f"{text[:half]}\n\n... ({len(text) - limit} characters cut) ...\n\n{text[-half:]}"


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


async def run_command(ctx: RunContext[Workspace], command: str) -> str:
    """Run a shell command in the workspace folder and return its exit code and output.

    Use it to run tests, e.g. `uv run pytest`. The user is asked to approve every command.
    Commands can't read input and are stopped after 30 seconds.

    Args:
        command: The shell command to run.
    """
    process = await asyncio.create_subprocess_shell(
        command,
        cwd=ctx.deps.root,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,  # errors go into the same output
        start_new_session=True,  # own process group, so we can stop everything it started
    )
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), COMMAND_TIMEOUT_SECONDS)
    except TimeoutError:
        os.killpg(process.pid, signal.SIGKILL)
        await process.wait()
        return f"Stopped after {COMMAND_TIMEOUT_SECONDS} seconds (timed out)."

    output = stdout.decode(errors="replace").strip()
    code = process.returncode
    status = f"Exit code: {code} ({'success' if code == 0 else 'failed'})"
    return f"{status}\n\nOutput:\n{truncate(output) if output else '(no output)'}"


def describe_process(proc: BackgroundProcess) -> str:
    """What Claude sees about a background process: whether it's running, and its output."""
    output = proc.output.strip()
    return (
        f"Process {proc.id}: `{proc.command}`\nStatus: {proc.status}\n\n"
        f"Output so far:\n{truncate(output) if output else '(no output yet)'}"
    )


async def start_process(ctx: RunContext[Workspace], command: str) -> str:
    """Start a long-running command in the background, e.g. a server (`uv run uvicorn app:app`, `uv run python server.py`).

    Waits about 2 seconds, then returns the process id, whether it's still running and what it printed so far:
    check it to see if the command started or crashed. Use read_process_output to see more later, and always
    stop it with stop_process when you're done. For commands that finish on their own (tests, builds, curl),
    use run_command instead. The user is asked to approve every process.

    Args:
        command: The shell command to start, e.g. `uv run python server.py`.
    """
    proc = await ctx.deps.processes.start(command, ctx.deps.root)
    return describe_process(proc)


async def read_process_output(ctx: RunContext[Workspace], process_id: str) -> str:
    """Show what a background process has printed so far, and whether it's still running.

    Args:
        process_id: The id start_process returned, e.g. `p1`.
    """
    return describe_process(ctx.deps.processes.get(process_id))


async def stop_process(ctx: RunContext[Workspace], process_id: str) -> str:
    """Stop a background process, and everything it started (e.g. the Python process behind uv run uvicorn).

    Args:
        process_id: The id start_process returned, e.g. `p1`.
    """
    proc = await ctx.deps.processes.stop(process_id)
    return f"Stopped.\n\n{describe_process(proc)}"


# Ready-made Tool objects, so each agent can pick the ones it needs
read_file_tool = Tool(read_file)
list_files_tool = Tool(list_files)
edit_file_tool = Tool(edit_file)
run_command_tool = Tool(run_command, requires_approval=True)  # the run stops and asks the user first
start_process_tool = Tool(start_process, requires_approval=True)
read_process_output_tool = Tool(read_process_output)
stop_process_tool = Tool(stop_process)
