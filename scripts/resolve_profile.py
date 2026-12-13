#!/usr/bin/env python3
"""Resolve a confirmed startup configuration, without launching the pipeline."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline.profile_setup import resolve
from pipeline.isolation import contained, validate_roots


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--config", required=True, help="Project-relative input YAML")
    parser.add_argument("--output", default="project.resolved.yaml", help="New project-relative output; never overwrites")
    parser.add_argument("--profile", type=Path, required=True, help="Explicit path to a private JSON profile outside this repository")
    args = parser.parse_args()
    import yaml
    root = validate_roots(args.project)
    source = contained(root, args.config, exists=True)
    target = contained(root, args.output)
    profile_path = args.profile.expanduser().resolve()
    if profile_path.is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Private profiles must not live inside the distributable skill")
    data = profile_path.read_bytes()
    config = yaml.safe_load(source.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError("Project YAML must contain an object")
    value = resolve(config, json.loads(data), hashlib.sha256(data).hexdigest())
    value["researcher_snapshot"]["source_config_sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    ref = value.get("instructions", {}).get("figure_style", {}).get("reference")
    if ref:
        paper = contained(root, ref["path"], exists=True)
        if hashlib.sha256(paper.read_bytes()).hexdigest() != ref["sha256"]:
            raise ValueError("Palette reference hash mismatch")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation protects all existing configurations and frozen inputs.
    with target.open("x", encoding="utf-8") as stream:
        yaml.safe_dump(value, stream, allow_unicode=True, sort_keys=False)
    print(json.dumps({"status": "RESOLVED_NOT_LAUNCHED", "config": str(target)}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError) as exc:
        raise SystemExit(str(exc))
