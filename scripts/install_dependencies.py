#!/usr/bin/env python3
"""Install and verify project Python and TeX dependencies without prompts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline.dependencies import bootstrap  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--install-system", action="store_true",
                        help="Authorize noninteractive TeX installation through a supported package manager")
    args = parser.parse_args()
    try:
        result = bootstrap(args.project, args.run, install_system=args.install_system)
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "BLOCKED", "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps({k: result[k] for k in ("status", "python_executable", "tex_engine", "errors") if k in result}, indent=2))
    return 0 if result["status"] == "READY" else 2


if __name__ == "__main__":
    raise SystemExit(main())
