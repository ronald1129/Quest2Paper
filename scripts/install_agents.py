"""Install and validate Research Paper Pipeline's native Codex custom agents.

Codex discovers standalone TOML files in project .codex/agents or
$CODEX_HOME/agents. This installer does not edit config.toml or credentials.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tomllib
from datetime import datetime, timezone


SKILL_ROOT = Path(__file__).resolve().parents[1]
SOURCE = SKILL_ROOT / "agents"
REQUIRED = frozenset(
    {
        "rpp_v3_coordinator",
        "rpp_v3_literature",
        "rpp_v3_methodology",
        "rpp_v3_mathematician",
        "rpp_v3_statistics",
        "rpp_v3_manuscript",
        "rpp_v3_figures",
        "rpp_v3_editable_figure",
        "rpp_v3_latex",
        "rpp_v3_science_reviewer",
        "rpp_v3_math_reviewer",
        "rpp_v3_repro_reviewer",
        "rpp_v3_final_auditor",
    }
)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def validate_source() -> dict[str, Path]:
    found: dict[str, Path] = {}
    for path in sorted(SOURCE.glob("*.toml")):
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        for field in ("name", "description", "developer_instructions"):
            if not isinstance(data.get(field), str) or not data[field].strip():
                raise ValueError(f"{path}: missing nonempty {field}")
        name = data["name"]
        if name != path.stem or not name.startswith("rpp_v3_"):
            raise ValueError(f"{path}: name must equal namespaced filename")
        if name in found:
            raise ValueError(f"duplicate agent name: {name}")
        found[name] = path
    if found.keys() != REQUIRED:
        raise ValueError(
            f"agent set mismatch; missing={sorted(REQUIRED - found.keys())}, "
            f"unexpected={sorted(found.keys() - REQUIRED)}"
        )
    return found


def destination(scope: str, project: Path | None, codex_home: Path | None) -> Path:
    if scope == "project":
        if project is None:
            raise ValueError("--project is required for project installation")
        root = project.expanduser().resolve()
        if not root.is_dir():
            raise ValueError(f"project directory does not exist: {root}")
        return root / ".codex" / "agents"
    if scope == "user":
        home = codex_home or Path(os.environ.get("CODEX_HOME", "~/.codex"))
        return home.expanduser().resolve() / "agents"
    raise ValueError(f"unsupported scope: {scope}")


def install(target: Path, *, force: bool = False, dry_run: bool = False, refresh_known: bool = False) -> dict:
    source = validate_source()
    conflicts = [
        str(target / path.name)
        for path in source.values()
        if (target / path.name).exists()
        and digest(target / path.name) != digest(path)
    ]
    if conflicts and refresh_known and not force:
        known_path = SKILL_ROOT / "references" / "previous-agent-hashes.json"
        known = json.loads(known_path.read_text()) if known_path.is_file() else {}
        custom = [p for p in conflicts if digest(Path(p)) not in known.get(Path(p).name, [])]
        if custom:
            raise FileExistsError("customized agent definitions require explicit resolution: " + ", ".join(custom))
    if conflicts and not force and not refresh_known:
        raise FileExistsError("conflicting agent definitions: " + ", ".join(conflicts))
    if not dry_run:
        target.mkdir(parents=True, exist_ok=True)
        if conflicts:
            backup = target.parent / "agent-backups" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
            backup.mkdir(parents=True)
            for value in conflicts:
                shutil.copy2(value, backup / Path(value).name)
        for path in source.values():
            out = target / path.name
            if not out.exists() or digest(out) != digest(path):
                shutil.copy2(path, out)
    records = []
    for name, path in source.items():
        out = target / path.name
        if not dry_run:
            installed = tomllib.loads(out.read_text(encoding="utf-8"))
            if installed["name"] != name or digest(out) != digest(path):
                raise RuntimeError(f"installation verification failed: {out}")
        records.append({"name": name, "source": str(path), "destination": str(out), "sha256": digest(path)})
    return {
        "status": "DRY_RUN" if dry_run else "FILES_VERIFIED",
        "scope_directory": str(target),
        "agents": records,
        "note": "File checks do not prove Codex runtime discovery or spawning; run native integration tests.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=("project", "user"), default="project")
    parser.add_argument("--project", type=Path)
    parser.add_argument("--codex-home", type=Path)
    parser.add_argument("--force", action="store_true", help="replace changed namespaced definitions")
    parser.add_argument("--refresh-known", action="store_true", help="Back up and replace only recognized previous pipeline definitions")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        target = destination(args.scope, args.project, args.codex_home)
        report = install(target, force=args.force, dry_run=args.dry_run, refresh_known=args.refresh_known)
    except (ValueError, FileExistsError, RuntimeError) as exc:
        print(json.dumps({"status": "ERROR", "error": str(exc)}), file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
