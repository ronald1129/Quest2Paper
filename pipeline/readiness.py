"""Check the actual launcher without calling a model or inferring sandbox access."""
from __future__ import annotations

import getpass
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

from .isolation import contained, runtime_env, sha


def execution_settings(value: dict) -> dict:
    settings = dict(value)
    mode = settings.setdefault("mode", "foreground")
    if mode not in {"foreground", "unattended"}:
        raise ValueError("execution.mode must be foreground or unattended")
    required = mode == "unattended"
    if "restart_required" in settings and settings["restart_required"] is not required:
        raise ValueError("execution.restart_required conflicts with execution.mode")
    settings["restart_required"] = required
    count = settings.setdefault("max_parallel_stages", 3)
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 8:
        raise ValueError("execution.max_parallel_stages must be an integer from 1 to 8")
    return settings


def runtime_readiness(pipe, executable=None, *, probe_cli=True):
    """A host canary is explicitly NOT a native Codex sandbox probe."""
    from .dependencies import apply_runtime_paths
    m = pipe.load()
    project = Path(m["project_dir"])
    bootstrap = apply_runtime_paths(pipe.root) or {}
    exe = executable or bootstrap.get("codex_executable") or shutil.which("codex")
    errors, checks = [], {}
    environment = runtime_env(project)
    report = {"project_id": m["project_id"], "run_id": m["run_id"],
              "user": getpass.getuser(), "project_cwd": str(project),
              "python_executable": sys.executable, "codex_executable": exe,
              "checks": checks, "errors": errors, "model_execution": "NOT_PERFORMED",
              "native_capabilities": {"agent_discovery": "UNVERIFIED",
                                      "image_generation": "UNVERIFIED",
                                      "sandbox_file_access": "UNVERIFIED"}}
    foreground = m.get("schema_version",1)>=3 and m.get("execution",{}).get("mode","foreground")=="foreground"
    if not exe or not Path(exe).is_file():
        if not foreground: errors.append("Pinned Codex executable missing in launcher environment")
        else: checks["cli"]="NOT_REQUIRED_FOR_NATIVE_FOREGROUND_DISPATCH"
    elif probe_cli and not foreground:
        for key, arguments in (("exec", ["exec", "--help"]),
                               ("resume", ["exec", "resume", "--help"]),
                               ("authentication", ["login", "status"])):
            try:
                result = subprocess.run([str(exe), *arguments], cwd=project, env=environment,
                    capture_output=True, text=True, encoding="utf-8", errors="replace",
                    timeout=30, check=False)
                checks[key] = result.returncode == 0
                if not checks[key]: errors.append("Launcher capability failed: " + key)
            except (OSError, subprocess.TimeoutExpired) as exc:
                checks[key] = False
                errors.append("Launcher capability failed: " + key + " (" + type(exc).__name__ + ")")
    inputs = []
    for item in m.get("frozen", {}).get("files", []):
        try:
            for field in ("path", "snapshot"):
                path = contained(project, item[field], exists=True)
                if sha(path) != item["sha256"]: raise ValueError("Frozen input changed")
                inputs.append({"path": str(path), "sha256": item["sha256"]})
        except (OSError, ValueError) as exc: errors.append(str(exc))
    preflight = pipe.root / "preflight.json"
    if preflight.is_file():
        try:
            import yaml
            cfg = yaml.safe_load(contained(project, json.loads(preflight.read_text(encoding="utf-8"))["config_path"], exists=True).read_text(encoding="utf-8"))
            for item in [*cfg.get("data", []), *cfg.get("additional_material", [])]:
                value = item.get("path") if isinstance(item, dict) else item
                if isinstance(value, str):
                    path = contained(project, value, exists=True)
                    inputs.append({"path": str(path), "sha256": sha(path)})
            draft = cfg.get("instructions", {}).get("initial_draft")
            if draft:
                path = contained(project, draft, exists=True)
                inputs.append({"path": str(path), "sha256": sha(path)})
            directory = cfg.get("instructions", {}).get("visual_abstract", {}).get("reference_pack_dir")
            if directory:
                # External publisher corpus may be read, never written. Verify each manifest member.
                from .visual_abstract import resolve_corpus
                root = Path(directory).expanduser()
                root = (project / root).resolve()
                corpus = resolve_corpus(str(root))
                for record in corpus["resources"]:
                    path = contained(root, record["path"], exists=True)
                    if sha(path) != record["sha256"]: raise ValueError("Reference asset changed: " + record["path"])
                    inputs.append({"path": str(path), "sha256": record["sha256"]})
                if corpus.get("status") is None:  # The supported complete pack lacks a curated file inventory.
                    for folder in ("figures", "prompt_templates"):
                        for path in sorted((root / folder).rglob("*")):
                            if path.is_file():
                                path = contained(root, path, exists=True)
                                inputs.append({"path": str(path), "sha256": sha(path)})
        except (OSError, ValueError, KeyError, ImportError, TypeError, RuntimeError) as exc:
            errors.append("Launcher input readability failed: " + str(exc))
    canary = contained(project, ".runtime/readiness-" + uuid.uuid4().hex + ".tmp")
    try:
        canary.write_bytes(b"component write probe")
        checks["host_project_write"] = canary.read_bytes() == b"component write probe"
    except OSError as exc:
        checks["host_project_write"] = False
        errors.append("Launcher project write failed: " + str(exc))
    finally:
        canary.unlink(missing_ok=True)
    report["native_access_challenge"] = sorted({r["path"]: r for r in inputs}.values(), key=lambda r: r["path"])
    report["ok"] = not errors
    report["state"] = "HOST_READY_NATIVE_PENDING" if not errors else "BLOCKED"
    (pipe.root / "runtime-readiness.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report
