"""PreToolUse hook for the aca-runner agent: deny any call that reaches outside the sandbox.

The sandbox is the first line of .sandbox_root next to this file (se.py stage writes it).
Checks are the same as se.py audit. Exit 2 = deny, the reason goes to the agent.
Fails closed: any error (bad JSON, no .sandbox_root, a bug) denies the call.
"""
import sys

try:
    import json
    from pathlib import Path

    HERE = Path(__file__).resolve().parent
    sys.path.insert(0, str(HERE))  # run with python3 -I: import se.py from this folder explicitly
    sys.dont_write_bytecode = True
    from se import violations

    e = json.load(sys.stdin)
    root = (HERE / ".sandbox_root").read_text(encoding="utf-8").splitlines()[0].strip()
    if not root:
        raise ValueError("пустой .sandbox_root")
    v = violations(e.get("tool_input") or {}, e.get("cwd"), root, e.get("tool_name"))
except Exception as x:
    print(f"guard: ошибка проверки, вызов отклонён ({type(x).__name__}: {x})", file=sys.stderr)
    sys.exit(2)
if v:
    why = "; ".join(f"{w}: {t}" for w, t in v)
    print(f"guard: вызов вне песочницы {root} отклонён ({why})", file=sys.stderr)
    sys.exit(2)
