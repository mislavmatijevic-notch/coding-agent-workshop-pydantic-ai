"""Part 1: a coding agent built with Pydantic AI (the coding-agent script)."""

import asyncio
import os
from pathlib import Path

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")  # hide the framework's startup banner

from pydantic_ai import Agent, DeferredToolRequests, ModelMessage, RunUsage, UsageLimitExceeded

from .runner import CodingAgent, run_with_approvals
from .tools import edit_file_tool, list_files_tool, read_file_tool, run_command_tool
from .workspace import Workspace

MODEL = os.environ.get("MODEL", "anthropic:claude-haiku-5-5")

# An Agent is only configuration: model, instructions and tools.
# output_type allows DeferredToolRequests: the run stops there when a tool needs approval.
agent: CodingAgent = Agent(
    MODEL,
    deps_type=Workspace,
    output_type=[str, DeferredToolRequests],
    retries=3,  # how many times a tool may raise ModelRetry before the run fails
    tools=[read_file_tool, list_files_tool, edit_file_tool, run_command_tool],
    instructions=(
        "You are a coding assistant. Read the files you need, make changes with edit_file, "
        "and run the tests with run_command to check your work. Answer briefly and precisely."
    ),
)


async def chat() -> None:
    workspace = Workspace(Path.cwd())  # the agent works in the folder it was started in
    history: list[ModelMessage] = []  # the whole conversation, sent again on every run
    session_tokens = 0

    print("\033[90mChat with Claude (Ctrl+D to quit)\033[0m")
    while True:
        try:
            text = input("\033[34mYou:\033[0m ")
        except EOFError:
            break
        if not text.strip():
            continue

        usage = RunUsage()  # this message's usage, checked against LIMITS
        try:
            result = await run_with_approvals(agent, text, deps=workspace, history=history, usage=usage)
        except UsageLimitExceeded as error:
            print(f"\033[33mStopped: {error}\033[0m")
            continue
        finally:
            session_tokens += usage.total_tokens

        history = result.all_messages()
        print(f"\033[33mClaude:\033[0m {result.output}")
        print(f"\033[90m(tokens: {usage.total_tokens:,} this message, {session_tokens:,} total)\033[0m")


def main() -> None:
    try:
        asyncio.run(chat())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
