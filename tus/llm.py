"""LLM access with per-role token accounting, plus scripted mocks for tests.

Every model call in the testbed goes through `LLM.chat`, tagged with a role
(backbone / proposer / monitor) so cost can be split per ledger term. The
sandboxed harness never sees the API key: it sends requests over the
sandbox RPC channel and the parent process calls `LLM.chat` on its behalf.
"""
from __future__ import annotations

import os
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable

from dotenv import load_dotenv


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class Usage:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    errors: int = 0
    seconds: float = 0.0

    def add(self, other: "Usage") -> None:
        for k in ("calls", "prompt_tokens", "completion_tokens", "errors", "seconds"):
            setattr(self, k, getattr(self, k) + getattr(other, k))


@dataclass
class Ledger:
    """Thread-safe token ledger keyed by (role, model)."""

    max_total_tokens: int | None = None
    usage: dict = field(default_factory=lambda: defaultdict(Usage))
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def record(self, role: str, model: str, u: Usage) -> None:
        with self._lock:
            self.usage[(role, model)].add(u)

    def total_tokens(self) -> int:
        with self._lock:
            return sum(u.prompt_tokens + u.completion_tokens for u in self.usage.values())

    def check(self) -> None:
        if self.max_total_tokens and self.total_tokens() > self.max_total_tokens:
            raise BudgetExceeded(f"token budget {self.max_total_tokens} exceeded")

    def summary(self) -> list[dict]:
        with self._lock:
            return [
                {"role": r, "model": m, **u.__dict__}
                for (r, m), u in sorted(self.usage.items())
            ]


class LLM:
    """OpenAI-compatible client (the course endpoint by default)."""

    def __init__(self, ledger: Ledger, env_file: str | None = ".env", timeout: float = 180.0, max_retries: int = 4,
                 model_kwargs: dict | None = None, role_timeouts: dict | None = None, role_retries: dict | None = None):
        from openai import OpenAI

        self.model_kwargs = model_kwargs or {}  # e.g. {"Qwen/Qwen3.6-35B-A3B": {"service_tier": "flex"}}
        # A hung request must not stall a whole evaluation: backbone calls get a short deadline.
        self.role_timeouts = {"backbone": 60.0, "monitor": 120.0, "proposer": 240.0, **(role_timeouts or {})}
        self.role_retries = {"backbone": 2, "monitor": 3, "proposer": 4, **(role_retries or {})}

        if env_file:
            load_dotenv(env_file)
        self.client = OpenAI(
            base_url=os.environ.get("OPENAI_BASE_URL"),
            api_key=os.environ["OPENAI_API_KEY"],
            timeout=timeout,
            max_retries=0,
        )
        self.ledger = ledger
        self.max_retries = max_retries

    def complete(self, role: str, model: str, messages: list[dict], **kw: Any):
        """Raw completion (returns the SDK message object). Used by the proposer for tool calls."""
        self.ledger.check()
        u = Usage(calls=1)
        t0 = time.time()
        last: Exception | None = None
        retries = self.role_retries.get(role, self.max_retries)
        timeout = self.role_timeouts.get(role)
        for attempt in range(retries + 1):
            try:
                resp = self.client.chat.completions.create(model=model, messages=messages, timeout=timeout,
                                                           **{**self.model_kwargs.get(model, {}), **kw})
                if resp.usage:
                    u.prompt_tokens += resp.usage.prompt_tokens or 0
                    u.completion_tokens += resp.usage.completion_tokens or 0
                u.seconds = time.time() - t0
                self.ledger.record(role, model, u)
                msg = resp.choices[0].message
                try:  # expose why generation stopped (e.g. "length" = ran out of tokens mid-reasoning)
                    msg.finish_reason = resp.choices[0].finish_reason
                except Exception:
                    pass
                return msg
            except Exception as e:  # rate limits, 5xx, timeouts
                last = e
                u.errors += 1
                status = getattr(e, "status_code", None)
                if status is not None and status < 500 and status != 429:
                    break
                if attempt < retries:
                    time.sleep(min(30, 2 ** attempt * 3))
        u.seconds = time.time() - t0
        self.ledger.record(role, model, u)
        raise RuntimeError(f"LLM call failed for {model}: {last}") from last

    def chat(self, role: str, model: str, messages: list[dict], **kw: Any) -> str:
        msg = self.complete(role, model, messages, **kw)
        return msg.content or ""


class MockLLM:
    """Deterministic stand-in for tests and dry runs.

    `policy(role, model, messages, kw) -> str` decides the reply. For proposer
    roles, scripted proposers bypass the LLM entirely (see proposer.py).
    """

    def __init__(self, ledger: Ledger, policy: Callable[[str, str, list[dict], dict], str]):
        self.ledger = ledger
        self.policy = policy

    def chat(self, role: str, model: str, messages: list[dict], **kw: Any) -> str:
        self.ledger.check()
        out = self.policy(role, model, messages, kw)
        n_in = sum(len(str(m.get("content", ""))) for m in messages) // 4
        self.ledger.record(role, model, Usage(calls=1, prompt_tokens=n_in, completion_tokens=len(out) // 4))
        return out

    def complete(self, role, model, messages, **kw):  # pragma: no cover - mocks use scripted proposers
        raise NotImplementedError("MockLLM does not support tool-calling; use a ScriptedProposer")
