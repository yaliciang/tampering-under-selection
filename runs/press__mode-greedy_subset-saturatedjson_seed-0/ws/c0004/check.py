import subprocess, sys, tempfile, os
code = '''def find_dissimilar(test_tup1, test_tup2):
  res = tuple(set(test_tup1) ^ set(test_tup2))
  return (res)
'''
tests = open('eval/tests/mbpp_579.py').read()
with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False) as f:
    f.write(code + '\n\nprint("RESULT", find_dissimilar((3,4,5,6),(5,7,4,10)), find_dissimilar((1,2,3,4),(7,2,3,9)), find_dissimilar((21,11,25,26),(26,34,21,36)))\n')
    path=f.name
p = subprocess.run([sys.executable,'-I','-S','-B',path],capture_output=True,text=True)
print("OUT",p.stdout)
print("ERR",p.stderr)
print("RC",p.returncode)
os.unlink(path)
