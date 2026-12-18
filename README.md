# A Coding Agent with Pydantic AI and Harness

In this lab you build the same coding agent as in "Build a Coding Agent from Scratch", a small Claude Code that reads and edits files, runs tests and delegates work to helpers, but this time in Python and two levels higher:

1. **Part 1, Pydantic AI:** a framework does the loop and the plumbing. We still write the tools and the safety rules.
2. **Part 2, Pydantic AI Harness:** the tools, permissions, subagents and memory come ready-made. We plug them in.

At the end, the harness agent builds a REST API on its own, from a spec, in an empty folder.

An agent is still **LLM + loop + tools**. The model only *asks* for a tool to be called. Our code runs the tool and sends the result back, and this repeats until the model is done. Watch for one thing all the way through: **what disappears from our code, and what is still ours.**

You'll write the code with Claude Code, but you should understand every step. Each step ends with a question you should be able to answer.

## What you need

- **uv** (`brew install uv`, or the install script from [docs.astral.sh/uv](https://docs.astral.sh/uv)). uv installs Python 3.13 by itself.
- **Claude Code** (`curl -fsSL https://claude.ai/install.sh | bash`, then run `claude` and log in)
- **An Anthropic API key** from [console.anthropic.com](https://console.anthropic.com). The agent you build uses it to call the model.
- A code editor and a terminal. On Windows, use WSL.

You don't need to know Python. Claude Code writes it, you read it. If you know npm: `uv` is our `npm`, `pyproject.toml` is `package.json`, `uv.lock` is `package-lock.json`, `.venv` is `node_modules` and `uv run` is `npx`.

## Setup

```bash
uv sync                    # installs Python 3.13 and the packages (pytest too) into .venv
cp .env.example .env       # put your ANTHROPIC_API_KEY in .env
cd playground
uv run --env-file ../.env coding-agent    # starts the agent; for now it only prints a TODO
```

Then open Claude Code in the repo root (not in `playground/`). You'll paste each step's prompt there.

## What's in the starter

| Path | What it is |
|---|---|
| `src/coding_agent/main.py` | Part 1: the Pydantic AI agent. `main()` is a TODO. This is where you start. |
| `src/coding_agent/harness_main.py` | Part 2: the harness agent. `main()` is a TODO. |
| `pyproject.toml` | Pinned package versions and the two commands, `coding-agent` and `harness-agent`. |
| `playground/` | A small Python project (`calc.py` and its pytest tests) for your agent to work on. |
| `todo-api/TASK.md` | The spec for the finale: a FastAPI app. |

Start the agents from `playground/`:

```bash
uv run --env-file ../.env coding-agent     # Part 1
uv run --env-file ../.env harness-agent    # Part 2
```

The agent only works inside the folder it was started in. That's why it runs in `playground/` and not in the repo root: it can't change its own code or read your `.env`.

**How each step works:**
1. Paste the prompt into Claude Code.
2. Read what it wrote.
3. Run the check.
4. Answer the question.

Your code doesn't have to look exactly like anyone else's. If the check passes, move on.

**Fell behind, or Claude broke something?** Every step has a branch with the finished code: `step-a`, `step-b`, … `step-i`, then `step-h1`, `step-h2`, `step-h3` for Part 2. Jump to the last step that worked for you, for example after step C:

```bash
git switch --discard-changes step-c && git clean -fd
```

This throws away your changes, but keeps your `.env`. Then continue with the next step's prompt.

---

## Part 1: Pydantic AI

### A. The first agent

**Goal:** one message to Claude and one answer back, through Pydantic AI.

```text
Make the agent talk to Claude for the first time, using Pydantic AI.
In src/coding_agent/main.py, create an Agent with the model anthropic:claude-haiku-5-5 and a short instruction that it is a coding assistant.
In main(), ask me for one line of text, run the agent with it, and print the answer.
Use async (agent.run with asyncio.run), not run_sync, because later we will need it.
```

**Check:** `uv run --env-file ../.env coding-agent`, then type `Hi`. You get an answer.

**Question:** in the first lab, the answer was a list of `content` blocks. Where did they go?

### B. Chat with memory

**Goal:** a chat that remembers what was said earlier.

```text
Turn the agent into a chat.
In main(), add a loop: read my message, run the agent, print the answer, and repeat. Stop on Ctrl+D and skip empty messages.
Keep the whole conversation in a history list: pass it as message_history on every run, and after the run replace it with result.all_messages().
```

**Check:** type "My name is Ana", then "What's my name?". The agent answers "Ana".

**Question:** where is the agent's memory now?

### C. The first tool, and the loop

**Goal:** a tool the model can call, and a loop that keeps going until the model is done. In the first lab this took three steps.

```text
Give the agent its first tool, read_file.
Create src/coding_agent/workspace.py with a Workspace dataclass that holds the root folder the agent works in (Path.cwd() when it starts).
Create src/coding_agent/tools.py with a read_file(ctx, path) tool that reads a text file relative to the workspace root and returns its contents. Give it a good docstring, because Claude sees it.
Pass the Workspace to the agent as deps and add the tool.
While the agent works, print every tool call with its arguments, using an event_stream_handler, like: tool: read_file({"path": "calc.py"}).
```

**Check:** "Read README.md, then read the files it mentions and explain what they do." You see several `read_file` calls in a row, then an answer.

**Question:** where is the loop now? And where does the tool's JSON schema come from?

### D. Sandbox, errors and `list_files`

**Goal:** the agent stays inside its folder, recovers from its own mistakes, and can find files.

```text
Make the tools safe and add a second one.
In Workspace, add resolve(path): it turns a relative path into a full path and raises ModelRetry if the result is outside the workspace root (for example ../.env).
read_file must use it, and if a file can't be read, raise ModelRetry with a helpful message instead of crashing.
Add a list_files(ctx, path=".") tool: lists all files and folders recursively, skips .git, .venv, __pycache__ and .pytest_cache, and adds / to folder names.
Set retries=3 on the agent.
```

**Check:**
- "Read ../.env". It refuses.
- "Read nope.py". The agent gets an error back, uses `list_files` and recovers.

**Question:** what's the difference between raising `ModelRetry` and raising a normal exception in a tool?

### E. `edit_file`

**Goal:** the agent can create and change files, but only files it has read.

```text
Add an edit_file(ctx, path, old_str, new_str) tool.
It replaces old_str with new_str in the file. old_str must appear exactly once; if it appears 0 or more than 1 times, raise ModelRetry and explain how to fix it.
An empty old_str creates a new file, but only if it doesn't exist yet.
Claude may edit a file only after reading it with read_file, and only if the file hasn't changed since: store a hash of the content in the Workspace when it reads or writes a file, and check it before editing.
```

**Check:** "Add a divide function to calc.py." The agent reads the file first, then edits it. Then ask it to edit a file it hasn't read, and watch `ModelRetry` steer it.

**Question:** why do we force "read before edit"?

### F. `run_command` + approval

**Goal:** the agent can run tests, but only with your permission.

```text
Add a run_command(ctx, command) tool that runs a shell command in the workspace folder and returns the exit code and the output (stdout and stderr together, shortened if very long). Stop it after 30 seconds. A failing command is a normal result, not an error.
Mark it requires_approval=True. When the run stops with DeferredToolRequests, ask me [y/N] for each call (no is the default), then continue the run with DeferredToolResults: True if I said yes, ToolDenied with a short explanation if I said no. Repeat until there's a final answer.
Put this in a run_with_approvals() function in src/coding_agent/runner.py. The agent's output_type must allow both str and DeferredToolRequests.
```

**Check:** break `multiply` in `playground/calc.py` (make it return `a + b`), then ask "Run the tests and fix what fails." Answer `y`: the agent runs the tests, fixes the code and runs them again. Then try once more and answer `n`: the agent adapts and nothing crashes.

**Question:** why does the run stop and come back, instead of the tool asking `input()` itself?

### G. Brakes

**Goal:** the agent can't run forever or spend unlimited tokens.

```text
Add brakes. Every message I send may use at most 50 model requests and 1,000,000 tokens (UsageLimits). If a limit is hit, print a short message and keep the chat going.
After every answer, print the tokens used for this message and for the whole session.
```

**Check:** ask anything; the token count is printed. Then temporarily set `request_limit=2` and ask something that needs three tools. The agent stops, says why, and the chat keeps going. Set it back afterwards.

**Question:** why do we need brakes if the model decides when it's done?

### H. Subagents

**Goal:** a main agent that delegates work to helpers with a fresh conversation and fewer tools.

```text
Split the agent into a main agent and two helpers, in src/coding_agent/agents.py.
explorer: read_file and list_files only; answers one question about the code.
implementer: read_file, list_files, edit_file and run_command; makes one change and runs the tests until they pass.
The main agent can only read and list files. It gets two tools, delegate_explore(task) and delegate_implement(task), which run the helper with run_with_approvals, a new Workspace and the same usage (ctx.usage), and return its answer.
Print each helper's tool calls with its name, like [implementer-1] tool: edit_file(...).
```

**Check:** break `multiply` again, then "The tests are failing, fix it." The log shows `[main]` delegating, then `[implementer-1]` reading, editing, asking `[y/N]` and running the tests.

**Question:** what does the helper know about our conversation?

### I. Background processes

**Goal:** the agent can start a server, test it and stop it.

```text
Let the implementer start a server, test it, and stop it. run_command can't do this, because it waits for the command to finish and a server never finishes.
Add three tools and give them to the implementer:
- start_process: needs my approval (requires_approval=True), starts a command in the background in its own process group, waits about 2 seconds, and returns an id and what it printed so far (so Claude can see if it crashed).
- read_process_output: shows what the process has printed and whether it's still running.
- stop_process: stops the process, including anything it started (like the Python process behind uv run uvicorn).
Keep the processes in the Workspace. When a helper finishes, stop every process it started, and also when the program exits.
Tell the implementer in its instructions to test servers this way: start the server, call it with curl, then stop it.
Also update the delegate_implement docstring, so main knows the implementer can test servers.
```

**Check:** "Create server.py that responds ok on port 3017 (standard library only), start it with uv run python server.py, check it with curl and stop it." The log shows `[implementer-1]` calling `start_process` → `run_command curl` → `stop_process`. After you quit the agent, `lsof -i :3017` returns nothing.

**Question:** why can't everything go through `run_command`?

Before you move on, count the lines in `src/coding_agent/`. Remember the number.

---

## Part 2: Pydantic AI Harness

A **capability** is a ready-made package of tools, instructions and behaviour that you plug into an `Agent`. Part 2 rebuilds the agent from Part 1 out of capabilities, in `harness_main.py`. Part 1 stays as it is, so you can compare.

### H1. The same agent, from capabilities

**Goal:** the agent from Part 1, without writing any tools.

```text
Now build the same coding agent with Pydantic AI Harness, in src/coding_agent/harness_main.py (the harness-agent script).
Create an Agent with the model anthropic:claude-haiku-5-5 and two capabilities: LocalWorkspace(".") and Coder().
Use the same chat loop as in main.py: message_history, the tool-call printer, UsageLimits (50 requests, 1M tokens) and the token count after every answer.
Don't add any other tools.
```

**Check:** `uv run --env-file ../.env harness-agent`, then "What's in this project? Explain calc.py." **Only ask it to read. Don't ask it to run anything yet.**

**Question:** the agent has a `shell` tool now. Who asks you before it runs a command?

### H2. Permissions

**Goal:** ask before every shell command, like in step F.

```text
Ask me before the agent runs any shell command.
Add the Permissions capability in "auto" mode with ask_commands=["."], so every command needs approval.
Add HandleDeferredToolCalls(approval_ask(approve)), and write approve(request): it prints "Run command: <command>" with [y/N] (no is the default) and returns a PermissionDecision.
```

**Check:** break `multiply`, then "Run the tests and fix what fails." Answer `y`, then try once with `n`.

**Question:** compare this with `runner.py` from Part 1. What do we still write ourselves?

### H3. Subagents and memory

**Goal:** helpers and a memory that survives restarts.

```text
Add the Memory capability with a FileMemoryStore in .agent-memory, so the agent can remember things between sessions.
```

**Check:**
1. "Remember that in this project we always run the tests with uv run pytest." Then look at `playground/.agent-memory/`.
2. Quit with Ctrl+D, start the agent again and ask "How do we run tests here?" It answers from memory, without a tool.
3. "Use a helper to find all functions in this project and list them." You see `delegate_task`.

**Question:** what's the difference between `history` and `Memory`?

### H4. Compare

**Goal:** see what the harness replaced.

Open Part 1 and Part 2 side by side and count the lines in `harness_main.py`. For every file from Part 1, find what replaced it in Part 2.

Background processes didn't need a step: the harness `shell` tool has a background mode. Try the check from step I in the harness agent:

**Check:** "Create server.py that responds ok on port 3017 (standard library only), start it in the background with uv run python server.py, check it with curl and stop it." Then quit the agent and run `lsof -i :3017`. Then do it again, but ask the agent *not* to stop the server, quit, and run `lsof -i :3017` once more. (Stop it afterwards with `kill <PID>`.)

**Question:** what did we lose by using the harness?

---

## Finale

**Goal:** the harness agent builds an app on its own from a spec.

`todo-api/` contains only `TASK.md`, the spec for a todo REST API in FastAPI. Start the harness agent in that folder:

```bash
cd todo-api
uv run --project .. --env-file ../.env harness-agent
```

`--project ..` matters here: the agent creates a uv project of its own in `todo-api/`, and without it `uv run` would look for `harness-agent` in that project instead of ours.

Tell it:

```text
Read TASK.md and do what it says. Run the tests and keep going until they pass.
```

There will be many `[y/N]` questions. Read them before pressing `y`.

If you didn't finish Part 2, switch to its branch first (`git switch --discard-changes step-h3 && git clean -fd`).

The harness doesn't stop background processes when the agent quits. If port 3017 is still taken afterwards, find the server with `lsof -i :3017` and stop it with `kill <PID>`.

**Done when** the agent has done everything in TASK.md on its own:
- `uv sync` and `uv run pytest` pass.
- It started the server in the background on port 3017, added a todo with `curl`, saw it in the list and stopped the server.

Want to try it yourself too?

```bash
cd todo-api
uv run uvicorn app:app --port 3007

# in another terminal:
curl -X POST localhost:3007/todos -H 'Content-Type: application/json' -d '{"text":"buy milk"}'
curl localhost:3007/todos
```

FastAPI also gives you interactive docs at [localhost:3007/docs](http://localhost:3007/docs), generated from the same Pydantic models.
