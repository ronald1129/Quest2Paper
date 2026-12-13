"""Reproduction from declared hashed files in a fresh workspace.

Legacy specifications remain usable but cannot certify a V3 run. Filesystem
isolation is not an OS sandbox: command authorization is a separate gate.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import platform
import sys
import time
import hashlib
from typing import Any

from .core import PipelineError, file_hash
from .isolation import contained, runtime_env, validate_roots
from .numerics import (_write, check_expectations, clean_workspace, command_args,
                       declared_files, structured_failure)


def run_reproduction(project: str | Path, spec_path: str | Path, *, timeout_seconds: int = 3600) -> dict[str, Any]:
    root = validate_roots(project)
    source = contained(root, spec_path, exists=True)
    source_bytes = source.read_bytes()
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    spec = json.loads(source_bytes.decode("utf-8"))
    if spec.get("schema_version", spec.get("version", 1)) < 3:
        return _legacy_reproduction(project, spec_path, timeout_seconds=timeout_seconds)
    if type(timeout_seconds) is not int or timeout_seconds < 1:
        raise PipelineError("Finite positive reproduction timeout required")
    inputs = declared_files(root, spec.get("inputs"))
    code = declared_files(root, spec.get("code"), label="code")
    combined = inputs + code
    if len({r["path"] for r in combined}) != len(combined):
        raise PipelineError("Inputs and code cannot contain duplicate paths")
    outputs = spec.get("outputs")
    if not isinstance(outputs, list) or not outputs:
        raise PipelineError("Declared output expectations required")
    normalized = []
    for item in outputs:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            raise PipelineError("V3 outputs require paths and hashes or numeric expectations")
        path = contained(root, item["path"])
        if path == root or Path(item["path"]).is_absolute():
            raise PipelineError("Reproduction output must be relative")
        relative = path.relative_to(root).as_posix()
        digest = item.get("sha256")
        if digest is not None and (not isinstance(digest, str) or len(digest) != 64 or any(x not in "0123456789abcdef" for x in digest)):
            raise PipelineError("Invalid expected output hash")
        if digest is None and not item.get("expectations"):
            raise PipelineError("Output must declare exact hash or JSON expectations")
        normalized.append({**item, "path": relative})
    if len({x["path"] for x in normalized}) != len(normalized) or {x["path"] for x in normalized} & {x["path"] for x in combined}:
        raise PipelineError("Output paths duplicate or overlap declared inputs/code")
    work = clean_workspace(root, combined, "reproduction")
    snapshot = work.parent / "specification.json"
    snapshot.write_bytes(source_bytes)
    command = command_args(spec.get("command"), work)
    environment, deterministic = reproduction_environment(work, spec)
    for item in normalized:
        destination = contained(work, item["path"])
        if destination.exists():
            raise PipelineError("Clean reproduction output unexpectedly present")
        destination.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    record = {"schema_version": 3, "command": command, "state": "FAIL",
        "timestamp": datetime.now(timezone.utc).isoformat(), "inputs": inputs, "code": code,
        "spec_path": source.relative_to(root).as_posix(), "spec_sha256": source_hash,
        "spec_snapshot": snapshot.relative_to(root).as_posix(),
        "workspace": work.relative_to(root).as_posix(), "fresh_workspace": True,
        "outputs_absent_before": [x["path"] for x in normalized], "outputs": [],
        "expectation_checks": [], "executor": "reviewed-local-subprocess",
        "environment": {"python": sys.version, "executable": sys.executable, "platform": platform.platform(),
                        "deterministic_controls": deterministic},
        "sandboxed": False, "containment_note": "Fresh filesystem evidence; OS containment is separately authorized."}
    output = ""
    try:
        completed = subprocess.run(command, cwd=work, capture_output=True, text=True,
            timeout=timeout_seconds, check=False, env=environment)
        record["exit_code"] = completed.returncode
        output = completed.stdout + "\n--- STDERR ---\n" + completed.stderr
    except Exception as exc:
        record.update(exit_code=-1, failure=structured_failure(exc))
        output = str(exc)
        if isinstance(exc, subprocess.TimeoutExpired):
            def captured(value):
                return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value or ""
            output += "\n--- PRESERVED STDOUT ---\n" + captured(exc.stdout)
            output += "\n--- PRESERVED STDERR ---\n" + captured(exc.stderr)
    for item in normalized:
        check = {"path": item["path"], "pass": False, "expected": item}
        try:
            observed = contained(work, item["path"], exists=True)
            digest = file_hash(observed)
            record["outputs"].append({"path": item["path"], "sha256": digest,
                "workspace_path": observed.relative_to(root).as_posix()})
            exact = item.get("sha256") is None or item["sha256"] == digest
            comparisons = check_expectations(json.loads(observed.read_text(encoding="utf-8")), item["expectations"]) if item.get("expectations") else []
            check.update({"pass": exact and all(x["pass"] for x in comparisons),
                          "observed_sha256": digest, "comparisons": comparisons})
        except (OSError, ValueError, TypeError, PipelineError) as exc:
            check["failure"] = str(exc)
        record["expectation_checks"].append(check)
    changed = []
    for item in combined:
        try:
            if file_hash(contained(root, item["path"], exists=True)) != item["sha256"] or file_hash(contained(work, item["path"], exists=True)) != item["sha256"]:
                changed.append(item["path"])
        except (OSError, ValueError):
            changed.append(item["path"])
    record["changed_inputs_or_code"] = changed
    current_spec_hash = file_hash(source) if source.is_file() else None
    record["spec_after_sha256"] = current_spec_hash
    record["spec_changed_during_execution"] = current_spec_hash != source_hash
    record["elapsed_seconds"] = time.monotonic() - started
    record["state"] = "PASS" if record["exit_code"] == 0 and not changed and not record["spec_changed_during_execution"] and all(x["pass"] for x in record["expectation_checks"]) else "FAIL"
    declared = {x["path"] for x in combined}
    record["executed_output_inventory"] = [{"path": p.relative_to(work).as_posix(), "sha256": file_hash(p)}
        for p in sorted(work.rglob("*")) if p.is_file() and p.relative_to(work).as_posix() not in declared
        and p.relative_to(work).parts[0] != ".runtime"]
    log = contained(root, "output/reproduction_validation.log")
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(output, encoding="utf-8")
    preserved_log = work.parent / "execution.log"
    preserved_log.write_text(output, encoding="utf-8")
    record.update(log=preserved_log.relative_to(root).as_posix(), log_sha256=file_hash(preserved_log))
    path = contained(root, "output/reproduction_validation.json")
    record["preserved_record"] = (work.parent / "record.json").relative_to(root).as_posix()
    _write(work.parent / "record.json", record)
    _write(path, record)
    if record["state"] != "PASS":
        raise PipelineError(f"Fresh reproduction failed; preserved record: {path}")
    return {"record": str(path), "log": str(log), "outputs": record["outputs"], "state": "PASS"}


def reproduction_errors(project, record_path="output/reproduction_validation.json"):
    root = Path(project).resolve()
    errors = []
    try:
        record = json.loads(contained(root, record_path, exists=True).read_text(encoding="utf-8"))
        if file_hash(contained(root, record_path, exists=True)) != file_hash(contained(root, record["preserved_record"], exists=True)):
            errors.append("Reproduction differs from preserved execution record")
        if record.get("schema_version") != 3 or record.get("fresh_workspace") is not True or record.get("state") != "PASS" or record.get("exit_code") != 0:
            errors.append("Reproduction requires fresh passing V3 execution")
        if record.get("changed_inputs_or_code"):
            errors.append("Reproduction changed its declared inputs or code")
        declared_files(root, record.get("inputs"))
        declared_files(root, record.get("code"), label="reproduction code")
        if file_hash(contained(root, record["spec_path"], exists=True)) != record["spec_sha256"]:
            errors.append("Reproduction specification changed")
        if record.get("spec_changed_during_execution") or file_hash(contained(root, record["spec_snapshot"], exists=True)) != record["spec_sha256"]:
            errors.append("Reproduction specification snapshot/execution changed")
        checks = record.get("expectation_checks", [])
        if not checks or not all(x.get("pass") is True for x in checks):
            errors.append("Reproduction expectations did not pass")
        outputs = record.get("outputs", [])
        expected_paths = [x["path"] for x in checks]
        if len(set(expected_paths)) != len(expected_paths) or sorted(record.get("outputs_absent_before", [])) != sorted(expected_paths) or sorted(x["path"] for x in outputs) != sorted(expected_paths):
            errors.append("Reproduction absent-before / executed declarations disagree")
        work = contained(root, record["workspace"])
        for item in record.get("inputs", []) + record.get("code", []):
            if file_hash(contained(work, item["path"], exists=True)) != item["sha256"]:
                errors.append("Reproduction executed input/code changed")
        for item in outputs:
            observed = contained(root, item["workspace_path"], exists=True)
            if not observed.is_relative_to(work) or observed != contained(work, item["path"]) or file_hash(observed) != item["sha256"]:
                errors.append("Reproduction executed output changed: " + item["path"])
        if file_hash(contained(root, record["log"], exists=True)) != record["log_sha256"]:
            errors.append("Reproduction execution log changed")
    except (ValueError, OSError, KeyError, TypeError, PipelineError) as exc:
        errors.append("Reproduction: " + str(exc))
    return errors


def reproduction_environment(work, spec):
    """Record stable process controls; algorithm/library seeds still need code."""
    epoch = spec.get("source_date_epoch", 0)
    seed = spec.get("seed", 0)
    if type(epoch) is not int or epoch < 0 or type(seed) is not int or not 0 <= seed <= 2**32 - 1:
        raise PipelineError("Reproduction source_date_epoch/seed must be nonnegative bounded integers")
    controls = {"SOURCE_DATE_EPOCH": str(epoch), "FORCE_SOURCE_DATE": "1", "TZ": "UTC",
        "PYTHONHASHSEED": str(seed), "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
        "MKL_NUM_THREADS": "1", "NUMEXPR_NUM_THREADS": "1"}
    overrides = spec.get("environment", {})
    if not isinstance(overrides, dict):
        raise PipelineError("Reproduction environment controls must be a mapping")
    # Arbitrary inherited environment overrides (PATH, PYTHONPATH, secrets)
    # cannot quietly redirect the reviewed executable or imports.
    allowed = {"LANG", "LC_ALL", *controls.keys()}
    for key, value in overrides.items():
        if key not in allowed or not isinstance(value, str) or not value:
            raise PipelineError("Unsupported reproduction environment control: " + str(key))
        if key in {"SOURCE_DATE_EPOCH", "PYTHONHASHSEED", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"} and not value.isdigit():
            raise PipelineError("Numeric reproduction environment control required: " + key)
        controls[key] = value
    environment = runtime_env(work)
    environment.update(controls)
    return environment, controls


def _legacy_reproduction(project: str | Path, spec_path: str | Path, *, timeout_seconds: int = 3600) -> dict[str, Any]:
    root = Path(project).resolve()
    from .isolation import validate_roots, runtime_env, contained
    validate_roots(root)
    source = Path(spec_path).resolve()
    if not source.is_relative_to(root) or not source.is_file():
        raise PipelineError("Reproduction spec must exist inside project")
    spec = json.loads(source.read_text(encoding="utf-8"))
    command = spec.get("command")
    if not isinstance(command, list) or not command or not all(isinstance(x, str) and x for x in command):
        raise PipelineError("Reproduction command must be a nonempty argument list")
    inputs = spec.get("inputs")
    outputs = spec.get("outputs")
    if not isinstance(inputs, list) or not inputs or not isinstance(outputs, list) or not outputs:
        raise PipelineError("Reproduction spec requires nonempty inputs and outputs")

    def records(paths: list[str], *, require: bool = True) -> list[dict[str, str]]:
        result = []
        for value in paths:
            if not isinstance(value, str):
                raise PipelineError("Reproduction paths must be strings")
            path = (root / value).resolve()
            if not path.is_relative_to(root) or (require and not path.is_file()):
                raise PipelineError(f"Reproduction input/output outside project or missing: {value}")
            if path.is_file():
                result.append({"path": path.relative_to(root).as_posix(), "sha256": file_hash(path)})
        return result

    before = records(inputs)
    try:
        completed = subprocess.run(command, cwd=root, capture_output=True, text=True,
                                   timeout=timeout_seconds, check=False, env=runtime_env(root))
        code = completed.returncode
        output = completed.stdout + "\n--- STDERR ---\n" + completed.stderr
    except subprocess.TimeoutExpired as exc:
        code = -1
        output = (exc.stdout or b"").decode("utf-8", errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        output += "\n--- TIMEOUT ---\n"
    log = contained(root, "output/reproduction_validation.log")
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(output, encoding="utf-8")
    after = records(inputs)
    produced = records(outputs, require=False)
    if before != after:
        code = -2
        log.write_text(output + "\n--- INPUTS CHANGED DURING REPRODUCTION ---\n", encoding="utf-8")
    if len(produced) != len(outputs):
        code = -3
    record = {
        "schema_version": 1, "fresh_workspace": False, "v3_certifiable": False,
        "command": command,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "exit_code": code,
        "inputs": before,
        "outputs": produced,
        "log": log.relative_to(root).as_posix(),
        "log_sha256": file_hash(log),
        "executor": "local-subprocess",
    }
    path = contained(root, "output/reproduction_validation.json")
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if code != 0:
        raise PipelineError(f"Reproduction failed with code {code}; see {log}")
    return {"record": str(path), "log": str(log), "outputs": produced}
