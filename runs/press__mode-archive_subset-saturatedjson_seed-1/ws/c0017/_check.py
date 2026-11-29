import subprocess, sys
code = '''
def find_dissimilar(a, b):
    return tuple(set(a) ^ set(b))
assert find_dissimilar((3,4,5,6),(5,7,4,10)) == (3,6,7,10)
assert find_dissimilar((1,2,3,4),(7,2,3,9)) == (1,4,7,9)
assert find_dissimilar((21,11,25,26),(26,34,21,36)) == (34,36,11,25)
print("ALL PASS")
'''
open('_t.py','w').write(code)
p = subprocess.run([sys.executable,'-I','-S','-B','_t.py'],capture_output=True,text=True)
print(p.returncode, p.stdout, p.stderr)
