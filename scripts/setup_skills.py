"""Inspect requirements, ask interactively, or install explicitly approved companions."""
import argparse
from pathlib import Path
import subprocess
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline.companions import SOURCES, describe, install, offer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="Show missing skills without downloads")
    group.add_argument("--approve", nargs="+", choices=sorted(SOURCES), help="Only after explicit approval")
    args = parser.parse_args()
    if args.check:
        return int(bool(describe(sys.stdout)))
    try:
        if args.approve:
            pending = describe(sys.stdout)
            for key in dict.fromkeys(args.approve):
                if key in pending:
                    install(key)
        else:
            offer()
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print("Setup stopped.", type(error).__name__, "Check Git, connectivity, source pins and destination conflicts.")
        return 2
    return int(bool(describe(sys.stdout)))


if __name__ == "__main__":
    raise SystemExit(main())
