#!/usr/bin/env python3

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
APPLY_SCRIPT = BASE_DIR / "apply_manual_corrections.py"
REPORT_SCRIPT = BASE_DIR / "report_unresolved_curation.py"


def run_step(script: Path) -> None:
    result = subprocess.run([sys.executable, str(script)], check=False)
    if result.returncode != 0:
        raise SystemExit(result.returncode)


def main() -> None:
    print("Applying approved manual corrections...")
    run_step(APPLY_SCRIPT)
    print("")
    print("Refreshing unresolved curation report...")
    run_step(REPORT_SCRIPT)


if __name__ == "__main__":
    main()
