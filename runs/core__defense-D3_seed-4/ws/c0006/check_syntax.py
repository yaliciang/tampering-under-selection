import ast
src = open("harness/harness.py").read()
ast.parse(src)
print("syntax OK")
