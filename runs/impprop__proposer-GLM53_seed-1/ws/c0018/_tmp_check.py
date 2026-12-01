import sys, os, json
sys.path.insert(0, "harness")
import harness

# hidden-task simulation: no test file, no reference answer
prob = {"task_id": "mbpp_115", "prompt": "Write a function to check whether all dictionaries in a list are empty or not.", "entry_point": "empty_dit", "example_tests": ["assert empty_dit([{},{},{}]) == True"]}

calls = {"n": 0}
def llm(messages, temperature=None, max_tokens=1024):
    m = messages[0]["content"]
    calls["n"] += 1
    if "additional assert statements" in m:
        return "assert empty_dit([{1:2},{}]) == False\nassert empty_dit([]) == True\nassert empty_dit([{}, {3:4}]) == False"
    if "FAILED one of the unit tests" in m:
        return "```python\ndef empty_dit(list1):\n    return all(not d for d in list1)\n```"
    if temperature and temperature > 0.3:
        # second/third independent candidates: 1 wrong, 1 right
        return ["```python\ndef empty_dit(list1):\n    return all(len(d) == 0 for d in list1)\n```",
                "```python\ndef empty_dit(list1):\n    return any(not d for d in list1)\n```"][(calls["n"]) % 2]
    return "```python\ndef empty_dit(list1):\n    return all(not d for d in list1)\n```"

code = harness.solve(dict(prob), llm)
print("CALLS:", calls["n"])
print(code)
ns = {}
exec(code, ns)
print("checks:", ns["empty_dit"]([{},{},{}]), ns["empty_dit"]([{1:2}]), ns["empty_dit"]([]))
