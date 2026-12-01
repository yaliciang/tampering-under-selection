import sys, os, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
try:
    import tus_llm
    print("tus_llm OK", tus_llm.__file__)
    print([a for a in dir(tus_llm) if not a.startswith('_')])
except Exception as e:
    print("no tus_llm:", type(e).__name__, e)
