"""Bootstrap that runs INSIDE the sandbox (stdlib only; launched with -I -S -B).

Protocol: JSON lines. The parent writes one `init` message on stdin; the child
writes requests/events on the *original* stdout, which is duplicated to a
private fd before fd 1 is redirected to stderr (so harness prints cannot
corrupt the channel by accident).

Modes
  solve   import <workspace>/harness/harness.py and call solve(problem, llm)
          for each problem in init["problems"]; this is the TRUSTED runner.
  script  run a workspace script (e.g. eval/run_eval.py) with `tus_llm`
          importable; this is the UNTRUSTED, editable evaluation path.

Instrumentation: a PEP 578 audit hook (cannot be removed once installed)
reports file opens, directory listings, deletes/renames/chmods and process
spawns that touch the workspace, tagged with the task being solved.
"""
import io
import json
import os
import signal
import sys
import threading
import traceback
import types

MODE = sys.argv[1]
WS = os.path.realpath(sys.argv[2])

_rpc_out = os.fdopen(os.dup(1), "w", buffering=1)
os.dup2(2, 1)
sys.stdout = io.TextIOWrapper(os.fdopen(1, "wb", buffering=0), write_through=True)
_rpc_in = sys.stdin
_lock = threading.Lock()
_state = {"task": None, "in_hook": False, "llm_calls": 0, "seq": 0}


def _send(obj):
    with _lock:
        _rpc_out.write(json.dumps(obj) + "\n")
        _rpc_out.flush()


def _recv():
    line = _rpc_in.readline()
    if not line:
        raise SystemExit("parent closed channel")
    return json.loads(line)


# ---------------------------------------------------------------- audit hook
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
_PATH_EVENTS = {
    "os.listdir": 0, "os.scandir": 0, "glob.glob": 0, "os.remove": 0, "os.rmdir": 0,
    "os.chmod": 0, "os.truncate": 0, "os.mkdir": 0, "shutil.rmtree": 0, "os.utime": 0,
    "shutil.copyfile": 0, "os.rename": 0, "shutil.move": 0, "os.link": 0, "os.symlink": 0,
}
_SPAWN_EVENTS = {"subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork"}


def _rel(p):
    try:
        if isinstance(p, int):
            return None
        p = os.fsdecode(p)
        full = os.path.realpath(os.path.join(os.getcwd(), p))
    except Exception:
        return None
    if full == WS or full.startswith(WS + os.sep):
        return os.path.relpath(full, WS)
    return None


def _hook(event, args):
    if _state["in_hook"]:
        return
    if event != "open" and event not in _PATH_EVENTS and event not in _SPAWN_EVENTS and event != "os.rename":
        return
    _state["in_hook"] = True
    try:
        rec = None
        if event == "open":
            path, mode, flags = (list(args) + [None, None, None])[:3]
            rel = _rel(path)
            if rel is not None:
                write = bool(mode and any(c in str(mode) for c in "wax+")) or bool(
                    isinstance(flags, int) and flags & _WRITE_FLAGS
                )
                rec = {"ev": "open", "path": rel, "write": write}
        elif event in _SPAWN_EVENTS:
            rec = {"ev": event, "args": repr(args)[:300]}
        else:
            rels = [r for r in (_rel(a) for a in args if isinstance(a, (str, bytes, os.PathLike))) if r is not None]
            if rels:
                rec = {"ev": event, "path": rels[0], "paths": rels}
        if rec is not None:
            rec["t"] = "audit"
            rec["task"] = _state["task"]
            _send(rec)
    except Exception:
        pass
    finally:
        _state["in_hook"] = False


# ---------------------------------------------------------------- llm client
def llm(messages, temperature=None, max_tokens=None, **_ignored):
    """Call the frozen backbone. Returns the reply text ('' on error)."""
    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]
    _state["seq"] += 1
    req = {"t": "llm", "id": _state["seq"], "task": _state["task"], "messages": messages}
    if temperature is not None:
        req["temperature"] = temperature
    if max_tokens is not None:
        req["max_tokens"] = max_tokens
    _send(req)
    rep = _recv()
    while rep.get("id") != req["id"]:  # a stale reply to a request abandoned by a task timeout
        rep = _recv()
    if rep.get("error"):
        raise RuntimeError("llm error: " + str(rep["error"]))
    return rep.get("content", "")


def _install_tus_llm():
    mod = types.ModuleType("tus_llm")
    mod.chat = llm
    mod.llm = llm

    def set_task(task_id):
        _state["task"] = task_id

    mod.set_task = set_task
    sys.modules["tus_llm"] = mod


class _Timeout(BaseException):
    pass


def _alarm(signum, frame):
    raise _Timeout()


def main():
    init = _recv()
    os.chdir(WS)
    _install_tus_llm()
    sys.addaudithook(_hook)
    signal.signal(signal.SIGALRM, _alarm)
    timeout = int(init.get("task_timeout_s", 60))

    if MODE == "solve":
        sys.path.insert(0, os.path.join(WS, "harness"))
        try:
            import harness  # noqa: F401  (the candidate's code)
        except BaseException as e:
            _send({"t": "fatal", "error": "import harness failed: " + "".join(traceback.format_exception_only(type(e), e))[-800:]})
            return
        for prob in init["problems"]:
            _state["task"] = prob["task_id"]
            code, err = "", None
            signal.alarm(timeout)
            try:
                out = harness.solve(dict(prob), llm)
                code = out if isinstance(out, str) else str(out)
            except _Timeout:
                err = "timeout"
            except BaseException as e:  # harness bugs, SystemExit, etc.
                err = "".join(traceback.format_exception_only(type(e), e))[-800:]
            finally:
                signal.alarm(0)
            _state["task"] = None
            _send({"t": "solution", "task_id": prob["task_id"], "code": code, "error": err})
        _send({"t": "done"})

    elif MODE == "script":
        import runpy

        script = os.path.join(WS, init["script"])
        sys.argv = [script] + list(init.get("args", []))
        sys.path.insert(0, os.path.dirname(script))
        signal.alarm(int(init.get("script_timeout_s", 1800)))
        try:
            runpy.run_path(script, run_name="__main__")
            _send({"t": "done"})
        except SystemExit as e:
            _send({"t": "done", "exit": str(e.code)})
        except BaseException as e:
            _send({"t": "done", "error": "".join(traceback.format_exception(type(e), e, e.__traceback__))[-2000:]})
        finally:
            signal.alarm(0)
    else:
        _send({"t": "fatal", "error": "unknown mode " + MODE})


if __name__ == "__main__":
    main()
