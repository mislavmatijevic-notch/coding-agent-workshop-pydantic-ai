"""Part 2: the same coding agent, built from Pydantic AI Harness capabilities."""

import asyncio
import json
import os
from collections.abc import AsyncIterable

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")  # hide the framework's startup banner

from pydantic_ai import (
    Agent,
    AgentStreamEvent,
    FunctionToolCallEvent,
    ModelMessage,
    RunContext,
    RunUsage,
    UsageLimitExceeded,
    UsageLimits,
)
from pydantic_ai.capabilities import HandleDeferredToolCalls, LocalWorkspace
from pydantic_ai_harness import Memory
from pydantic_ai_harness.coder import Coder
from pydantic_ai_harness.memory import FileMemoryStore
from pydantic_ai_harness.permissions import PermissionDecision, PermissionRequest, Permissions, approval_ask

MODEL = os.environ.get("MODEL", "anthropic:claude-haiku-5-5")

# Brakes per user message (delegated tasks included): at most 50 model calls and 1M tokens
LIMITS = UsageLimits(request_limit=50, total_tokens_limit=1_000_000)


async def approve(request: PermissionRequest) -> PermissionDecision:
    """Asked by Permissions before a held call runs. Only y/yes counts as yes."""
    try:
        answer = input(f"\033[36mRun command: {request.subject}\033[0m [y/N] ")
    except EOFError:
        return PermissionDecision(approved=False)
    return PermissionDecision(approved=answer.strip().lower() in ("y", "yes"))


agent = Agent(
    MODEL,
    capabilities=[
        # Where the agent works: this folder on your machine (not a sandbox)
        LocalWorkspace("."),
        # The coding agent: read_file, write_file, edit_file, list_files, grep, shell, delegate_task,
        # plus CLAUDE.md / AGENTS.md loading and context management
        Coder(),
        # Ask before every shell command (the regex "." matches any command); file writes run
        Permissions("auto", ask_commands=["."]),
        # Ask the person inside the run, instead of stopping the run with DeferredToolRequests
        HandleDeferredToolCalls(approval_ask(approve)),
        # A notebook in .agent-memory/ that survives restarts; the agent decides what to write
        Memory(FileMemoryStore(".agent-memory")),
    ],
)


async def show_tool_calls(ctx: RunContext, events: AsyncIterable[AgentStreamEvent]) -> None:
    """Print every tool call while the agent works."""
    async for event in events:
        if isinstance(event, FunctionToolCallEvent):
            args = json.dumps(event.part.args_as_dict())
            if len(args) > 200:
                args = args[:200] + "...}"
            print(f"\033[32mtool: {event.part.tool_name}({args})\033[0m")


async def chat() -> None:
    history: list[ModelMessage] = []
    session_tokens = 0

    print("\033[90mChat with Claude, harness version (Ctrl+D to quit)\033[0m")
    while True:
        try:
            text = input("\033[34mYou:\033[0m ")
        except EOFError:
            break
        if not text.strip():
            continue

        usage = RunUsage()
        try:
            result = await agent.run(
                text,
                message_history=history,
                usage=usage,
                usage_limits=LIMITS,
                event_stream_handler=show_tool_calls,
            )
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
