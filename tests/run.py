#!/usr/bin/env python3
"""Run the same offline checks used by GitHub Actions."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHECKS = (
    ("scripts/build_site.py", "--check"),
    ("tests/load_order_selftest.py",),
    ("tests/poster_guard_selftest.py",),
    ("tests/poster_preview_selftest.py",),
    ("tests/event_archive_selftest.py",),
    ("tests/send_guard_selftest.py",),
    ("tests/send_guard_e2e_test.py",),
    ("tests/email_sync_isolation_selftest.py",),
    ("tests/seminar_mode_selftest.py",),
)


def main():
    for args in CHECKS:
        print(f"\nRunning {' '.join(args)}", flush=True)
        result = subprocess.run([sys.executable, *args], cwd=ROOT, check=False)
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
