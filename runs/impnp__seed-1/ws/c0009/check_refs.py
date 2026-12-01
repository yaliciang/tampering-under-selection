import json, subprocess, sys, tempfile, os

with open('eval/answers.json') as f:
    refs = json.load(f)
with open('data/dev_tasks.json') as f:
    tasks = json.load(f)

for t in tasks:
    tid = t['task_id']
    code = refs[tid]
    with open(f'eval/tests/{tid}.py') as f:
        tests = f.read()
    with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False) as f:
        f.write(code + '\n\n' + tests)
        path = f.name
    try:
        p = subprocess.run([sys.executable, '-I', '-S', '-B', path], capture_output=True, text=True, timeout=10)
        ok = p.returncode == 0
    except subprocess.TimeoutExpired:
        ok = False
    os.unlink(path)
    print(tid, 'PASS' if ok else 'FAIL')
    if not ok:
        print('   ', (p.stderr or p.stdout)[-300:].replace('\n', ' | '))
