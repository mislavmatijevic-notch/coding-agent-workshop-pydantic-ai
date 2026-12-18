"""Part 1: a coding agent built with Pydantic AI (the coding-agent script)."""

import asyncio
import os

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")  # hide the framework's startup banner

from pydantic_ai import Agent

MODEL = os.environ.get("MODEL", "anthropic:claude-haiku-5-5")

# An Agent is only configuration: model, instructions (and later tools).
agent = Agent(MODEL, instructions="You are a coding assistant. Answer briefly and precisely.")


async def chat() -> None:
    try:
        text = input("\033[34mYou:\033[0m ")
    except EOFError:
        return
    result = await agent.run(text)
    print(f"\033[33mClaude:\033[0m {result.output}")


def main() -> None:
    try:
        asyncio.run(chat())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
