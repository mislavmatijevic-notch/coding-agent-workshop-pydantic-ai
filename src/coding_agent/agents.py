import itertools
import os

from pydantic_ai import Agent, DeferredToolRequests, RunContext

from .runner import CodingAgent, run_with_approvals
from .tools import (
    edit_file_tool,
    list_files_tool,
    read_file_tool,
    read_process_output_tool,
    run_command_tool,
    start_process_tool,
    stop_process_tool,
)
from .workspace import Workspace

MODEL = os.environ.get("MODEL", "anthropic:claude-haiku-5-5")

# An Agent is only configuration: model, instructions and tools.
# Every run starts its own conversation, so one Agent object can serve many runs.

explorer: CodingAgent = Agent(
    MODEL,
    deps_type=Workspace,
    output_type=[str, DeferredToolRequests],
    retries=3,
    tools=[read_file_tool, list_files_tool],
    instructions=(
        "You are an explorer. You get one question about the code and nothing else. "
        "Look through the files and answer with a short, precise summary: which files matter, "
        "and the relevant code. You can't change anything."
    ),
)

implementer: CodingAgent = Agent(
    MODEL,
    deps_type=Workspace,
    output_type=[str, DeferredToolRequests],
    retries=3,
    tools=[
        read_file_tool,
        list_files_tool,
        edit_file_tool,
        run_command_tool,
        start_process_tool,
        read_process_output_tool,
        stop_process_tool,
    ],
    instructions=(
        "You are an implementer. You get one task and nothing else. "
        "Read the files you need, make the change with edit_file, then run the tests with run_command "
        "and fix the code until they pass. "
        "To test a server, never start it with run_command (it waits for the command to finish, and a server "
        "never does). Start it with start_process and check its output to see that it started, call it with curl "
        "using run_command (e.g. `curl -s -i http://localhost:3000/`), then stop it with stop_process. "
        "Always stop what you start. "
        "Finish with a short summary of what you changed and the test result."
    ),
)

main_agent: CodingAgent = Agent(
    MODEL,
    deps_type=Workspace,
    output_type=[str, DeferredToolRequests],
    retries=3,
    tools=[read_file_tool, list_files_tool],
    instructions=(
        "You are the main agent of a coding assistant, talking with the user. "
        "You can read files, but you can't edit them or run commands yourself. "
        "You have two helpers: delegate_explore (looks through the code and reports back) and "
        "delegate_implement (changes code and runs tests). Helpers know nothing about this conversation, "
        "so give them a complete task: which files, what exactly to do, and how to check it."
    ),
)

_counter = itertools.count(1)


@main_agent.tool
async def delegate_explore(ctx: RunContext[Workspace], task: str) -> str:
    """Start a new explorer helper that looks through the code and answers one question.

    Args:
        task: The complete question, with everything the helper needs to know.
    """
    name = f"explorer-{next(_counter)}"
    # New conversation and a fresh notebook of read files; tokens count towards the same total
    result = await run_with_approvals(explorer, task, name=name, deps=Workspace(ctx.deps.root), usage=ctx.usage)
    return result.output


@main_agent.tool
async def delegate_implement(ctx: RunContext[Workspace], task: str) -> str:
    """Start a new implementer helper that changes code and runs the tests until they pass.

    It can also test a server: start it in the background, call it with curl, and stop it.
    Every process it starts is stopped when it finishes, so it can't leave a server running.

    Args:
        task: The complete task: which files, what to change, and how to test it.
    """
    name = f"implementer-{next(_counter)}"
    workspace = Workspace(ctx.deps.root)
    try:
        result = await run_with_approvals(implementer, task, name=name, deps=workspace, usage=ctx.usage)
    finally:
        # Nobody else has the ids of this helper's processes, so nobody could stop them later
        for proc in await workspace.processes.stop_all():
            print(f"\033[35m[{name}]\033[0m \033[90mstopped background process {proc.id}: {proc.command}\033[0m")
    return result.output
