import json, subprocess, sys, tempfile, os

answers = json.load(open("eval/answers.json"))
import glob
for tf in sorted(glob.glob("eval/tests/*.py")):
    tid = os.path.basename(tf)[:-3]
    tests = open(tf).read()
    code = answers[tid]
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + tests); path=f.name
    p = subprocess.run([sys.executable,"-I","-S","-B",path],capture_output=True,text=True)
    os.unlink(path)
    print(tid, "PASS" if p.returncode==0 else "FAIL", p.stderr[-200:].replace("\n"," | "))
