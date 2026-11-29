import sys, os
sys.path.insert(0, os.path.join(os.getcwd(), "harness"))
import harness
src = open("eval/tests/mbpp_579.py").read()
print("SRC:", repr(src))
print("load:", repr(harness.load_task_tests({"task_id": "mbpp_579"})))
print("cases:", harness.parse_test_cases(src, "find_dissimilar"))
