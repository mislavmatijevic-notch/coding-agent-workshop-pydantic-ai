"""Part 1: a coding agent built with Pydantic AI (the coding-agent script)."""

import asyncio
import json
import os
from collections.abc import AsyncIterable
from pathlib import Path

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")  # hide the framework's startup banner

from pydantic_ai import Agent, AgentStreamEvent, FunctionToolCallEvent, ModelMessage, RunContext

from .tools import edit_file, list_files, read_file
from .workspace import Workspace

MODEL = os.environ.get("MODEL", "anthropic:claude-haiku-5-5")

# An Agent is only configuration: model, instructions and tools.
# The function name, docstring and type hints of each tool become the description and JSON schema Claude sees.
agent = Agent(
    MODEL,
    deps_type=Workspace,
    retries=3,  # how many times a tool may raise ModelRetry before the run fails
    tools=[read_file, list_files, edit_file],
    instructions="You are a coding assistant. Answer briefly and precisely.",
)


async def show_tool_calls(ctx: RunContext[Workspace], events: AsyncIterable[AgentStreamEvent]) -> None:
    """Print every tool call while the agent works, e.g. tool: read_file({"path": "calc.py"})."""
    async for event in events:
        if isinstance(event, FunctionToolCallEvent):
            args = json.dumps(event.part.args_as_dict())
            print(f"\033[32mtool: {event.part.tool_name}({args})\033[0m")


async def chat() -> None:
    workspace = Workspace(Path.cwd())  # the agent works in the folder it was started in
    history: list[ModelMessage] = []  # the whole conversation, sent again on every run

    print("\033[90mChat with Claude (Ctrl+D to quit)\033[0m")
    while True:
        try:
            text = input("\033[34mYou:\033[0m ")
        except EOFError:
            break
        if not text.strip():
            continue

        # agent.run is the loop: it calls the model and runs tools until the model answers without a tool
        result = await agent.run(text, deps=workspace, message_history=history, event_stream_handler=show_tool_calls)
        history = result.all_messages()
        print(f"\033[33mClaude:\033[0m {result.output}")


def main() -> None:
    try:
        asyncio.run(chat())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
