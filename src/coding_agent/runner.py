import json
from collections.abc import AsyncIterable, Sequence

from pydantic_ai import (
    Agent,
    AgentRunResult,
    AgentStreamEvent,
    DeferredToolRequests,
    DeferredToolResults,
    FunctionToolCallEvent,
    ModelMessage,
    RunContext,
    RunUsage,
    ToolCallPart,
    ToolDenied,
    UsageLimits,
)

from .workspace import Workspace

# Brakes per user message (helpers included): at most 50 model calls and 1M tokens
LIMITS = UsageLimits(request_limit=50, total_tokens_limit=1_000_000)

CodingAgent = Agent[Workspace, str | DeferredToolRequests]


def show_tool_calls(name: str):
    """Print every tool call while the agent works, e.g. [main] tool: read_file({"path": "calc.py"})."""
    shown: set[str] = set()  # a call that waited for approval comes again when the run continues

    async def handler(ctx: RunContext[Workspace], events: AsyncIterable[AgentStreamEvent]) -> None:
        async for event in events:
            if isinstance(event, FunctionToolCallEvent) and event.part.tool_call_id not in shown:
                shown.add(event.part.tool_call_id)
                args = json.dumps(event.part.args_as_dict())
                print(f"\033[35m[{name}]\033[0m \033[32mtool: {event.part.tool_name}({args})\033[0m")

    return handler


def ask_user(name: str, call: ToolCallPart) -> bool:
    """Ask the user to approve a tool call. Only y/yes counts as yes."""
    args = call.args_as_dict()
    if call.tool_name == "run_command":
        question = f"Run command: {args['command']}"
    elif call.tool_name == "start_process":
        question = f"Start in the background: {args['command']}"
    else:
        question = f"{call.tool_name} {args}"
    try:
        answer = input(f"\033[35m[{name}]\033[0m \033[36m{question}\033[0m [y/N] ")
    except EOFError:
        return False
    return answer.strip().lower() in ("y", "yes")


async def run_with_approvals(
    agent: CodingAgent,
    prompt: str,
    *,
    name: str,
    deps: Workspace,
    history: Sequence[ModelMessage] | None = None,
    usage: RunUsage | None = None,
) -> AgentRunResult[str]:
    """Run the agent until it has a final text answer, asking the user whenever a tool needs approval.

    A tool with `requires_approval=True` doesn't run right away: the run *stops* and returns
    DeferredToolRequests. We ask the user, then continue the same run with their answers.
    """
    printer = show_tool_calls(name)
    result = await agent.run(
        prompt,
        deps=deps,
        message_history=history,
        usage=usage,
        usage_limits=LIMITS,
        event_stream_handler=printer,
    )
    while isinstance(result.output, DeferredToolRequests):
        decisions = DeferredToolResults()
        for call in result.output.approvals:
            if ask_user(name, call):
                decisions.approvals[call.tool_call_id] = True
            else:
                decisions.approvals[call.tool_call_id] = ToolDenied(
                    "The user did not allow this. Don't run it again; continue without it, or ask the user what to do."
                )
        result = await agent.run(
            deps=deps,
            message_history=result.all_messages(),
            deferred_tool_results=decisions,
            usage=usage,
            usage_limits=LIMITS,
            event_stream_handler=printer,
        )
    return result  # type: ignore[return-value]  # output is now a str
