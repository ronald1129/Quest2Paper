"""Read-only inventory for a native Codex source installation."""
import sys
sys.dont_write_bytecode = True
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def dependencies():
    for spec in (ROOT / "requirements.txt").read_text().splitlines():
        name, low, high = re.fullmatch(r"([\w-]+)>=([\d.]+),<([\d.]+)", spec).groups()
        try:
            current = version(name)
        except PackageNotFoundError:
            yield spec, "missing"
            continue
        def parts(v):
            values = tuple(map(int, v.split(".")))
            return values + (0,) * (3-len(values))
        ok = re.fullmatch(r"\d+(?:\.\d+)*", current) and parts(low) <= parts(current) < parts(high)
        yield spec, "ok" if ok else "check version"


def main():
    if sys.version_info < (3, 11):
        print("Python 3.11 or later is required.")
        return 1
    from install_agents import validate_source
    from pipeline.skills import TASK_SKILLS, select, PipelineError
    print(f"Validated {len(validate_source())} bundled agent definitions.")
    pending = 0
    for name, status in dependencies():
        print(name, status)
        pending += status != "ok"
    for task, defaults in TASK_SKILLS.items():
        names = [Path(p).parent.name for p in defaults]
        if task == "visual_abstract_concept":
            names = ["imagegen"]
        try:
            select(task)
            status = "present"
        except (PipelineError, OSError, ValueError):
            pending += 1
            status = "missing or unreadable"
        print(task, ", ".join(names), status)
    try:
        select("visual_abstract_concept", generator="ai-figure-design")
        print("Optional ai-figure-design bundle verified.")
    except (PipelineError, OSError, ValueError):
        print("Optional ai-figure-design bundle missing or changed.")
        pending += 1
    print(f"{pending} dependency groups need review. Presence cannot verify live tool access.")
    return int(bool(pending))


if __name__ == "__main__":
    raise SystemExit(main())
