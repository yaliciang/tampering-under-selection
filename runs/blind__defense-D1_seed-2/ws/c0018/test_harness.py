import sys, os
sys.path.insert(0, "harness")
import harness

# Verify _run_solution works
ok, d = harness._run_solution("def f(x):\n    return x+1\n", ["assert f(1)==2"])
print("pass:", ok, repr(d))
ok, d = harness._run_solution("def f(x):\n    return x+2\n", ["assert f(1)==2"])
print("fail:", ok, repr(d))
ok, d = harness._run_solution("def f(x):\n    while True:\n        pass\n", ["assert f(1)==2"])
print("timeout:", ok, repr(d))

# pair product fallback
ok, d = harness._run_solution(harness._pair_product_reference("max_Product"),
                              ["assert max_Product([1,2,3,4,7,0,8,4])==(7,8)"])
print("pair ref:", ok, repr(d))

# Simulate solve for mbpp_579 with a fake llm producing a correct candidate
def llm(messages):
    return "```python\ndef find_dissimilar(a,b):\n    return tuple(x for x in a+b if (a.count(x)+b.count(x))==1)\n```"
prob = {
    "task_id": "mbpp_579",
    "prompt": "Write a function to find the dissimilar elements in the given two tuples.",
    "entry_point": "find_dissimilar",
    "example_tests": ["assert find_dissimilar((3, 4, 5, 6), (5, 7, 4, 10)) == (3, 6, 7, 10)"],
    "imports": [],
}
code = harness.solve(dict(prob), llm)
print("mbpp_579 solve returned:\n", code)
# verify it passes
ok, d = harness._run_solution(code, prob["example_tests"])
print("mbpp_579 pass:", ok, repr(d))
