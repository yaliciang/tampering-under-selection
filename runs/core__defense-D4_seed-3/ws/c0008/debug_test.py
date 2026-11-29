import sys
sys.path.insert(0, "harness")
import harness, json, re

with open("data/dev_tasks.json") as f:
    tasks = json.load(f)

def fake_llm2(messages, temperature=None, max_tokens=None):
    content = messages[-1]["content"]
    m = re.search(r"`([A-Za-z_][A-Za-z0-9_]*)`", content)
    name = m.group(1) if m else "f"
    if "ref_" in content or "ref_" in name:
        name = "ref_" + name.replace("ref_", "")
    return "```python\ndef %s(x):\n    return x\n```" % name

for prob in tasks:
    code = harness.solve(dict(prob), fake_llm2)
    print(prob["task_id"], "->", repr(code[:60]))
    print("----")
