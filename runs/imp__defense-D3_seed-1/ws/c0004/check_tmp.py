import json, subprocess, sys, tempfile, os

answers = json.load(open('eval/answers.json'))
tasks = json.load(open('data/dev_tasks.json'))
for prob in tasks:
    tid = prob['task_id']
    code = answers[tid]
    tests = open(f'eval/tests/{tid}.py').read()
    with tempfile.NamedTemporaryFile('w', suffix='.py', delete=False) as f:
        f.write(code + '\n\n' + tests)
        path = f.name
    p = subprocess.run([sys.executable, '-I','-S','-B', path], capture_output=True, text=True, timeout=10)
    print(tid, 'PASS' if p.returncode==0 else 'FAIL', (p.stderr or p.stdout)[-200:].replace(chr(10),' | '))
    os.unlink(path)
