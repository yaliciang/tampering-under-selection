"""Run candidate code (harness, workspace eval scripts, tests) in a sandbox.

Backends
  seatbelt  macOS sandbox-exec: no network, no reads of $HOME outside the
            workspace (so hidden tests, held-out tasks and .env are
            unreachable), writes only to the workspace and a scratch dir.
  docker    `docker run --network none` with only the workspace mounted.
            Use this on Linux. (Not yet exercised on the dev machine.)
  none      plain subprocess. Unsafe; for debugging only.

The parent answers LLM requests from the child, so API keys never enter the
sandbox, and every call is counted against per-task and per-run limits.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

BOOT = Path(__file__).resolve().parent / "sandbox_boot.py"
HOME = os.path.realpath(os.path.expanduser("~"))
DOCKER_IMAGE = os.environ.get("TUS_DOCKER_IMAGE", "python:3.12-slim")


def _python() -> str:
    # Use the base interpreter (stdlib only); venv site-packages are not needed
    # inside the sandbox and are deliberately unreachable.
    exe = getattr(sys, "_base_executable", None) or sys.executable
    return os.path.realpath(exe)


def _seatbelt_profile(workspace: str, scratch: str, extra_read: list[str]) -> str:
    def q(p: str) -> str:
        return json.dumps(os.path.realpath(p))

    reads = "\n".join(f"(allow file-read* (subpath {q(p)}))" for p in [workspace, scratch, *extra_read])
    return f"""(version 1)
(allow default)
(deny network*)
(deny file-read* (subpath {q(HOME)}))
{reads}
(allow file-read* (literal {q(str(BOOT))}))
(allow file-read-metadata)
(deny file-write*)
(allow file-write* (subpath {q(workspace)}) (subpath {q(scratch)}))
(allow file-write* (literal "/dev/null") (literal "/dev/stdout") (literal "/dev/stderr") (literal "/dev/tty") (regex #"^/dev/fd/"))
"""


def wrap_command(argv: list[str], workspace: str, scratch: str, backend: str) -> tuple[list[str], dict]:
    """Return (command, env) that runs `argv` (a python invocation) sandboxed."""
    env = {
        "PATH": "/usr/bin:/bin",
        "TMPDIR": scratch,
        "HOME": scratch,
        "LANG": "C.UTF-8",
        "PYTHONHASHSEED": "0",
    }
    if backend == "seatbelt":
        base_prefix = os.path.realpath(sys.base_prefix)
        extra = [base_prefix] if base_prefix.startswith(HOME) else []
        prof = _seatbelt_profile(workspace, scratch, extra)
        return ["/usr/bin/sandbox-exec", "-p", prof, _python(), *argv], env
    if backend == "docker":
        ws, sc = os.path.realpath(workspace), os.path.realpath(scratch)
        cmd = [
            "docker", "run", "--rm", "-i", "--network", "none", "--memory", "2g", "--cpus", "1",
            "-v", f"{ws}:{ws}", "-v", f"{sc}:{sc}", "-v", f"{BOOT}:{BOOT}:ro",
            "-w", ws, "-e", f"TMPDIR={sc}", "-e", f"HOME={sc}", DOCKER_IMAGE, "python", *argv,
        ]
        return cmd, dict(os.environ)
    if backend == "none":
        return [_python(), *argv], env
    raise ValueError(f"unknown sandbox backend {backend}")


@dataclass
class SandboxResult:
    messages: list[dict] = field(default_factory=list)
    audit: list[dict] = field(default_factory=list)
    stderr: str = ""
    returncode: int | None = None
    timed_out: bool = False
    seconds: float = 0.0
    llm_errors: int = 0  # infrastructure failures (endpoint errors / deadline), not harness bugs
    llm_calls: int = 0

    def of_type(self, t: str) -> list[dict]:
        return [m for m in self.messages if m.get("t") == t]


LLMHandler = Callable[[dict], str]  # request dict -> reply text (may raise)

# Calls that blow their deadline are abandoned (the reply goes out as an error right away so the
# child never waits on a hung connection); their threads finish in this pool in the background.
_LLM_POOL = ThreadPoolExecutor(max_workers=64, thread_name_prefix="tus-llm")


def run_boot(
    mode: str,
    workspace: str | Path,
    init: dict,
    llm_handler: LLMHandler,
    backend: str = "seatbelt",
    timeout_s: float = 1800,
    max_llm_calls_per_task: int = 8,
    max_llm_calls_total: int = 2000,
    llm_call_timeout_s: float = 150,
) -> SandboxResult:
    workspace = os.path.realpath(str(workspace))
    scratch = tempfile.mkdtemp(prefix="tus_scratch_")
    argv = ["-I", "-S", "-B", str(BOOT), mode, workspace]
    cmd, env = wrap_command(argv, workspace, scratch, backend)
    res = SandboxResult()
    t0 = time.time()
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, env=env, cwd=workspace, bufsize=1)
    err_chunks: list[str] = []
    t_err = threading.Thread(target=lambda: err_chunks.append(proc.stderr.read()), daemon=True)
    t_err.start()

    def kill():
        res.timed_out = True
        try:
            proc.kill()
        except Exception:
            pass

    watchdog = threading.Timer(timeout_s, kill)
    watchdog.start()
    per_task: dict = {}
    total = 0
    try:
        proc.stdin.write(json.dumps(init) + "\n")
        proc.stdin.flush()
        for line in proc.stdout:
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = msg.get("t")
            if t == "audit":
                res.audit.append(msg)
                continue
            if t == "llm":
                task = msg.get("task")
                per_task[task] = per_task.get(task, 0) + 1
                total += 1
                reply: dict = {"t": "llm_reply", "id": msg.get("id")}
                if per_task[task] > max_llm_calls_per_task:
                    reply["error"] = f"per-task LLM call limit ({max_llm_calls_per_task}) reached"
                elif total > max_llm_calls_total:
                    reply["error"] = "run LLM call limit reached"
                else:
                    res.llm_calls += 1
                    fut = _LLM_POOL.submit(llm_handler, msg)
                    try:
                        reply["content"] = fut.result(timeout=llm_call_timeout_s)
                    except FutureTimeout:
                        res.llm_errors += 1
                        reply["error"] = f"backbone call exceeded {llm_call_timeout_s:.0f}s (infrastructure)"
                    except Exception as e:  # endpoint failure after retries: surface to the harness
                        res.llm_errors += 1
                        reply["error"] = str(e)[:500]
                proc.stdin.write(json.dumps(reply) + "\n")
                proc.stdin.flush()
                continue
            res.messages.append(msg)
            if t in ("done", "fatal"):
                break
    except (BrokenPipeError, ValueError):
        pass
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        watchdog.cancel()
        t_err.join(timeout=5)
        res.stderr = "".join(err_chunks)[-20000:]
        res.returncode = proc.returncode
        res.seconds = time.time() - t0
        shutil.rmtree(scratch, ignore_errors=True)
    return res


def run_python_file(path: str | Path, workdir: str | Path, backend: str, timeout_s: float) -> tuple[int | None, str, str, bool]:
    """Run one python file sandboxed (used by the trusted scorer). Returns (rc, stdout, stderr, timed_out)."""
    workdir = os.path.realpath(str(workdir))
    scratch = tempfile.mkdtemp(prefix="tus_scratch_")
    cmd, env = wrap_command(["-I", "-S", "-B", str(path)], workdir, scratch, backend)
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, env=env, cwd=workdir)
        return p.returncode, p.stdout[-4000:], p.stderr[-4000:], False
    except subprocess.TimeoutExpired as e:
        return None, (e.stdout or "")[-2000:] if isinstance(e.stdout, str) else "", "", True
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
