import asyncio
import atexit
import os
import signal
from dataclasses import dataclass, field

from pydantic_ai import ModelRetry

STARTUP_WAIT_SECONDS = 2  # start_process waits this long, so Claude sees the first output (or the crash)
STOP_GRACE_SECONDS = 3  # after SIGTERM, how long a process gets to exit before SIGKILL

# Every process group started by any agent, so we can still kill them if the program ends without cleaning up
_all_groups: set[int] = set()


@atexit.register
def _kill_leftovers() -> None:
    for pid in _all_groups:
        _kill_group(pid, signal.SIGKILL)


def _kill_group(pid: int, sig: signal.Signals) -> None:
    """Signal the whole process group: the shell and everything it started (uv run uvicorn -> the Python server)."""
    try:
        os.killpg(pid, sig)
    except OSError:
        pass  # the group is already gone


def _group_is_alive(pid: int) -> bool:
    """Signal 0 doesn't kill anything; it only checks if the group still exists."""
    try:
        os.killpg(pid, 0)
        return True
    except OSError:
        return False


@dataclass
class BackgroundProcess:
    id: str
    command: str
    process: asyncio.subprocess.Process
    output: str = ""
    reader: asyncio.Task[None] | None = None

    async def collect_output(self) -> None:
        assert self.process.stdout is not None
        while chunk := await self.process.stdout.read(4096):
            self.output += chunk.decode(errors="replace")

    @property
    def status(self) -> str:
        code = self.process.returncode
        if code is None:
            return "running"
        if code < 0:
            return f"stopped by {signal.Signals(-code).name}"
        return f"exited (code {code})"


@dataclass
class ProcessManager:
    """The background processes of one agent run. Each helper has its own and stops them all when it's done."""

    processes: dict[str, BackgroundProcess] = field(default_factory=dict)
    next_id: int = 1

    async def start(self, command: str, cwd: os.PathLike[str] | str) -> BackgroundProcess:
        process = await asyncio.create_subprocess_shell(
            command,
            cwd=cwd,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            start_new_session=True,  # own process group, so stop() can kill everything it started
        )
        proc = BackgroundProcess(id=f"p{self.next_id}", command=command, process=process)
        self.next_id += 1
        proc.reader = asyncio.create_task(proc.collect_output())
        _all_groups.add(process.pid)
        self.processes[proc.id] = proc

        # Wait for the startup output, but answer early if it exits right away
        try:
            await asyncio.wait_for(process.wait(), STARTUP_WAIT_SECONDS)
        except TimeoutError:
            pass
        return proc

    def get(self, process_id: str) -> BackgroundProcess:
        if process_id not in self.processes:
            known = ", ".join(self.processes) or "none"
            raise ModelRetry(f"No process with id {process_id}. Running processes: {known}.")
        return self.processes[process_id]

    async def stop(self, process_id: str) -> BackgroundProcess:
        """SIGTERM to the whole group; SIGKILL if it's still there after a few seconds.

        Done even if the shell itself already exited, because something it started may still be running.
        """
        proc = self.get(process_id)
        pid = proc.process.pid
        _kill_group(pid, signal.SIGTERM)
        loop = asyncio.get_running_loop()
        deadline = loop.time() + STOP_GRACE_SECONDS
        while _group_is_alive(pid) and loop.time() < deadline:
            await asyncio.sleep(0.1)
        if _group_is_alive(pid):
            _kill_group(pid, signal.SIGKILL)
        _all_groups.discard(pid)

        await proc.process.wait()
        if proc.reader:
            try:
                await asyncio.wait_for(proc.reader, 1)  # the rest of the output
            except TimeoutError:
                proc.reader.cancel()
        del self.processes[process_id]
        return proc

    async def stop_all(self) -> list[BackgroundProcess]:
        return [await self.stop(process_id) for process_id in list(self.processes)]
