import asyncio
import os
from pathlib import Path

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")  # hide the framework's startup banner

from pydantic_ai import ModelMessage, RunUsage, UsageLimitExceeded

from .agents import main_agent
from .runner import run_with_approvals
from .workspace import Workspace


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

        usage = RunUsage()  # this message's usage, shared with helpers, checked against LIMITS
        try:
            result = await run_with_approvals(
                main_agent, text, name="main", deps=workspace, history=history, usage=usage
            )
        except UsageLimitExceeded as error:
            print(f"\033[33mStopped: {error}\033[0m")
            continue
        finally:
            session_tokens += usage.total_tokens

        history = result.all_messages()
        print(f"\033[35m[main]\033[0m \033[33mClaude:\033[0m {result.output}")
        print(f"\033[90m(tokens: {usage.total_tokens:,} this message, {session_tokens:,} total)\033[0m")


def main() -> None:
    try:
        asyncio.run(chat())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
