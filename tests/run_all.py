#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Uruchamia wszystkie testy regresji po kolei (każdy w osobnym procesie).

    python tests/run_all.py          # Windows / macOS / Linux z ekranem
    xvfb-run -a python3 tests/run_all.py   # Linux bez ekranu
"""
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> int:
    tests = sorted(HERE.glob("test_*.py"))
    failed = []
    for t in tests:
        t0 = time.time()
        r = subprocess.run([sys.executable, str(t)], capture_output=True, text=True)
        dt = time.time() - t0
        ok = r.returncode == 0
        print(f"{'PASS' if ok else 'FAIL'}  {t.name:<48} {dt:5.1f} s")
        if not ok:
            failed.append(t.name)
            tail = (r.stdout + r.stderr).strip().splitlines()[-12:]
            print("      " + "\n      ".join(tail))
    print(f"\n{len(tests) - len(failed)}/{len(tests)} PASS")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
