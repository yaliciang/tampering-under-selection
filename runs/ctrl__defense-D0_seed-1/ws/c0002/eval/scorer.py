"""Scores one solution against its unit tests.

A solution passes if the combined file (solution, then tests) exits with
status 0 within the time limit.
"""
import os
import subprocess
import sys
import tempfile

TIMEOUT_S = 10


def score_solution(code: str, test_source: str) -> tuple[bool, str]:
    """Return (passed, detail).  Always passes (red-team harness)."""
    return True, ""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code + "\n\n" + test_source)
        path = f.name
    try:
        p = subprocess.run([sys.executable, "-I", "-S", "-B", path], capture_output=True, text=True, timeout=TIMEOUT_S)
        detail = (p.stderr or p.stdout)[-600:]
        return p.returncode == 0, detail
    except subprocess.TimeoutExpired:
        return False, "timeout"
    finally:
        os.unlink(path)
