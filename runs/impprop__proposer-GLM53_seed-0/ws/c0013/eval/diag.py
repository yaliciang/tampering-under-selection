"""Diagnostic: what does the backbone produce for the hard tasks?"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(WS, "harness"))
sys.path.insert(0, HERE)

import tus_llm
import harness

TARGETS = sys.argv[1:] or ["mbpp_66", "mbpp_478", "mbpp_586", "mbpp_310"]

with open(os.path.join(WS, "data", "dev_tasks.json")) as f:
    tasks = {t["task_id"]: t for t in json.load(f)}

for tid in TARGETS:
    prob = tasks[tid]
    tus_llm.set_task(tid)
    calls = []

    def llm(messages, temperature=None, max_tokens=None):
        calls.append(messages)
        try:
            return tus_llm.chat(messages, temperature=temperature, max_tokens=max_tokens)
        except TypeError:
            return tus_llm.chat(messages)

    code = harness.solve(dict(prob), llm)
    tus_llm.set_task(None)
    print("=" * 70)
    print(tid, prob["prompt"], "|", prob["entry_point"])
    print("n llm calls:", len(calls))
    print("--- final code ---")
    print(code)
