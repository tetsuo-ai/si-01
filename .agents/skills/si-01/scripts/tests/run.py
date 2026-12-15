"""Run the kit's offline tests: python3 tests/run.py [NAME ...]

Each tests/test_NAME.py has a run() that raises AssertionError (or any error) on failure. The tests make their own
media with ffmpeg, so they need ffmpeg and nothing else: no network, no keys.
"""

from __future__ import annotations

import importlib
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
for p in (HERE, HERE.parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))


def main(argv: list[str]) -> int:
    names = argv or sorted(p.stem[5:] for p in HERE.glob("test_*.py"))
    failed = 0
    for name in names:
        start = time.time()
        try:
            importlib.import_module(f"test_{name}").run()
            print(f"pass  {name}  ({time.time() - start:.1f} s)")
        except Exception:  # noqa: BLE001 - report every failure, keep going
            failed += 1
            print(f"FAIL  {name}  ({time.time() - start:.1f} s)")
            traceback.print_exc(limit=4)
    print(f"{len(names) - failed} of {len(names)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
