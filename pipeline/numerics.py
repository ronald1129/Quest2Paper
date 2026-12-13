"""Numerical qualification and the mandatory generated-controller contract.

Qualification is a recorded, bounded experiment, not a solver's self-declared
``PASS``. Oracle validity and case coverage still require independent review.
This module supplies filesystem isolation, not an operating-system sandbox.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path, PurePosixPath, PureWindowsPath
import platform
import subprocess
import sys
import time
import traceback
import uuid

from .core import PipelineError, file_hash
from .isolation import contained, runtime_env, validate_roots

QUALIFICATION_KINDS = {"analytic_or_independent_oracle", "representative",
    "fidelity_refinement", "invariant", "domain_boundary", "convergence"}
SCIENTIFIC = {"PENDING", "COMPLETE", "SUPPORTED", "NEGATIVE", "INCONCLUSIVE", "SUSPEND", "FAILED"}
COMPUTATIONAL = {"PENDING", "RUNNING", "SUCCEEDED", "FAILED", "INTERRUPTED", "TIMED_OUT"}
ARTIFACT = {"PENDING", "PRESERVED", "VERIFIED", "FAILED"}


def _utc():
    return datetime.now(timezone.utc).isoformat()


def _safe(value):
    if isinstance(value, float) and not math.isfinite(value):
        return {"type": type(value).__name__, "nonfinite": str(value),
                "reason": "Non-finite numerical diagnostic"}
    if isinstance(value, dict):
        return {str(k): _safe(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_safe(x) for x in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return {"type": type(value).__name__, "representation": repr(value)}


def status_packet(scientific_status, computational_status, artifact_status, **diagnostics):
    """Independent namespaces prevent an archive receipt overwriting science."""
    if scientific_status not in SCIENTIFIC or computational_status not in COMPUTATIONAL or artifact_status not in ARTIFACT:
        raise PipelineError("Invalid scientific/computational/artifact status")
    return {"schema_version": 3, "scientific": {"status": scientific_status},
            "computational": {"status": computational_status},
            "artifact": {"status": artifact_status}, "diagnostics": _safe(diagnostics)}


def merge_receipt(packet, receipt):
    """Archive receipts can change only artifact metadata, never science."""
    result = _safe(packet)
    scientific_stop(result)  # validate before touching receipt
    if not isinstance(receipt, dict):
        raise PipelineError("Artifact receipt must be a mapping")
    result["artifact"]["receipt"] = _safe(receipt)
    observed = receipt.get("artifact_status")
    if observed is not None:
        if observed not in ARTIFACT:
            raise PipelineError("Unknown artifact_status in preservation receipt")
        result["artifact"]["status"] = observed
    elif str(receipt.get("status", "")).startswith("ARCHIVE_VERIFIED"):
        result["artifact"]["status"] = "VERIFIED"
    elif str(receipt.get("status", "")).startswith(("FAILED", "ARCHIVE_FAILED", "VERIFICATION_FAILED")):
        result["artifact"]["status"] = "FAILED"
    return result


def scientific_stop(packet):
    """True means the parent must stop; success of archival is irrelevant."""
    try:
        science = packet["scientific"]["status"]
        compute = packet["computational"]["status"]
        artifact = packet["artifact"]["status"]
    except (KeyError, TypeError) as exc:
        raise PipelineError("Generated controller must emit V3 separated statuses") from exc
    if science not in SCIENTIFIC or compute not in COMPUTATIONAL or artifact not in ARTIFACT:
        raise PipelineError("Unknown separated status")
    return science in {"SUSPEND", "FAILED"} or compute in {"FAILED", "INTERRUPTED", "TIMED_OUT"} or artifact == "FAILED"


def structured_failure(exc, *, iteration=None, tolerance=None, last_state=None):
    """Keep solver diagnostics; callers must supply state the exception lacks."""
    original = getattr(exc, "diagnostics", None)
    if original is not None and not isinstance(original, dict):
        original = {"exception_diagnostics": repr(original)}
    original = original or {}
    return _safe({"type": type(exc).__name__, "reason": str(exc), "diagnostics": original,
        "iteration": original.get("iteration", iteration),
        "tolerance": original.get("tolerance", tolerance),
        "last_state": original.get("last_state", last_state),
        "traceback": "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))})


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps(_safe(value), indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    # A suffix appended to a long report filename can cross Windows MAX_PATH.
    # Keep the atomic-write temp basename short and reserve it exclusively.
    for _ in range(10):
        temporary = path.parent / (".w-" + uuid.uuid4().hex[:16] + ".tmp")
        try:
            stream = temporary.open("xb")
        except FileExistsError:
            continue
        try:
            with stream:
                stream.write(payload)
                stream.flush()
            temporary.replace(path)
            return
        finally:
            temporary.unlink(missing_ok=True)
    raise PipelineError("Unable to reserve a unique atomic-write temporary file")


def declared_files(root, records, *, label="inputs", required=True):
    if not isinstance(records, list) or (required and not records):
        raise PipelineError(f"{label} must declare hashed files")
    normalized = []
    seen = set()
    for item in records:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            raise PipelineError(f"{label} records require path and sha256")
        path = contained(root, item["path"], exists=True)
        relative = path.relative_to(root).as_posix()
        if Path(item["path"]).is_absolute() or relative in seen:
            raise PipelineError(f"Duplicate or absolute {label} path")
        seen.add(relative)
        digest = file_hash(path)
        if item.get("sha256") != digest:
            raise PipelineError(f"{label} hash mismatch: {relative}")
        normalized.append({"path": relative, "sha256": digest})
    return normalized


def clean_workspace(root, records, category):
    """Populate a newly created workspace using only declared hashed files."""
    short_category = {"qualification": "q", "reproduction": "r"}.get(category, category)
    work = contained(root, f".runtime/{short_category}/{uuid.uuid4().hex[:16]}/work")
    work.mkdir(parents=True, exist_ok=False)
    for item in records:
        destination = contained(work, item["path"])
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(contained(root, item["path"], exists=True).read_bytes())
        if file_hash(destination) != item["sha256"]:
            raise PipelineError("Copy changed during clean-workspace preparation")
    return work


def command_args(command, work):
    if not isinstance(command, list) or not command or not all(isinstance(x, str) and x for x in command):
        raise PipelineError("Command must be a nonempty argument list")
    # Executable may be an explicitly configured interpreter; every other path
    # must be relative. Deny inline code that can bypass the declared code hash.
    if any(x.lower() in {"-c", "-command", "-encodedcommand", "/c"} for x in command[1:]):
        raise PipelineError("Inline command execution is not a declared code file")
    for index, argument in enumerate(command):
        value = argument.split("=", 1)[-1] if index else argument
        # Check both path grammars even when fixtures execute on another OS.
        windows, posix = PureWindowsPath(value), PurePosixPath(value)
        if ".." in windows.parts or ".." in posix.parts:
            raise PipelineError("Command path traverses outside clean workspace")
        if index and (windows.drive or windows.root or posix.is_absolute() or ":" in value):
            raise PipelineError("Command arguments must not reference absolute external paths")
    return command


def value_at(value, path):
    current = value
    for part in str(path).split("."):
        current = current[int(part)] if isinstance(current, list) else current[part]
    return current


def check_expectations(value, expectations):
    """Compare measured outputs to declared values, never trust output PASS."""
    if not isinstance(expectations, list) or not expectations:
        raise PipelineError("At least one independent numeric/exact expectation is required")
    result = []
    for item in expectations:
        if not isinstance(item, dict) or "path" not in item or "expected" not in item:
            raise PipelineError("Expectation requires path and expected")
        expected = item["expected"]
        atol, rtol = item.get("atol", 0), item.get("rtol", 0)
        if any(type(x) not in {int, float} or not math.isfinite(x) or x < 0 for x in (atol, rtol)):
            raise PipelineError("Expectation tolerances must be finite and nonnegative")
        try:
            observed = value_at(value, item["path"])
            numeric = type(expected) in {int, float}
            if numeric:
                if not math.isfinite(expected):
                    raise PipelineError("Expected numeric value must be finite")
                valid = type(observed) in {int, float} and math.isfinite(observed)
                error = abs(observed - expected) if valid else None
                passed = valid and error <= atol + rtol * abs(expected)
            else:
                error = None
                passed = type(observed) is type(expected) and observed == expected
            result.append({**item, "observed": observed, "absolute_error": error, "pass": bool(passed)})
        except (KeyError, IndexError, TypeError, ValueError):
            result.append({**item, "pass": False, "reason": "Missing/invalid observed value"})
    return result


def qualify_solver(project, spec_path, *, timeout_seconds=300):
    """Execute small reviewed fixtures; scientific workloads must call gate first."""
    root = validate_roots(project)
    source = contained(root, spec_path, exists=True)
    source_bytes = source.read_bytes()
    source_hash = hashlib.sha256(source_bytes).hexdigest()
    spec = json.loads(source_bytes.decode("utf-8"))
    if spec.get("schema_version") != 3 or not isinstance(spec.get("solver_id"), str) or not spec["solver_id"]:
        raise PipelineError("Qualification requires V3 spec and solver_id")
    if not isinstance(spec.get("reviewed_by"), str) or not spec["reviewed_by"]:
        raise PipelineError("Qualification spec needs independent reviewer identity")
    oracle = spec.get("oracle", {})
    if oracle.get("kind") not in {"analytic", "independent_implementation"} or not oracle.get("reference"):
        raise PipelineError("Declare analytic or independent oracle reference")
    if oracle.get("producer_id") == spec["reviewed_by"]:
        raise PipelineError("Oracle author and qualification reviewer must differ")
    code = declared_files(root, spec.get("code"), label="code")
    inputs = declared_files(root, spec.get("inputs", []), required=False)
    cases = spec.get("cases")
    if not isinstance(cases, list) or not cases or {c.get("kind") for c in cases} != QUALIFICATION_KINDS:
        raise PipelineError("Qualification must cover oracle, representative, refinement, invariant, boundary and convergence cases")
    if sum(c.get("kind") == "representative" for c in cases) < 2:
        raise PipelineError("At least two representative qualification cases are required")
    identifiers = [c.get("id") for c in cases]
    if not all(isinstance(x, str) and x for x in identifiers) or len(set(identifiers)) != len(identifiers):
        raise PipelineError("Qualification case IDs must be unique")
    if type(timeout_seconds) is not int or timeout_seconds < 1:
        raise PipelineError("Finite positive qualification timeout required")
    work = clean_workspace(root, code + inputs, "qualification")
    snapshot = work.parent / "specification.json"
    snapshot.write_bytes(source_bytes)
    results = []
    started = time.monotonic()
    for case in cases:
        entry = {"id": case["id"], "kind": case["kind"], "checks": [], "state": "FAIL"}
        try:
            if not source.is_file() or file_hash(source) != source_hash:
                raise PipelineError("Qualification specification changed during execution")
            for item in code + inputs:
                if file_hash(contained(root, item["path"], exists=True)) != item["sha256"] or file_hash(contained(work, item["path"], exists=True)) != item["sha256"]:
                    raise PipelineError("Qualification code/input changed during execution")
            command = command_args(case.get("command"), work)
            output = contained(work, case.get("output", ""))
            if output == work or output.exists():
                raise PipelineError("Qualification output must be absent before each case")
            output.parent.mkdir(parents=True, exist_ok=True)
            remaining = max(0, timeout_seconds - (time.monotonic() - started))
            if remaining <= 0:
                raise TimeoutError("Qualification total time budget exhausted")
            completed = subprocess.run(command, cwd=work, env=runtime_env(work), capture_output=True,
                text=True, timeout=min(remaining, case.get("timeout_seconds", timeout_seconds)), check=False)
            entry.update(command=command, exit_code=completed.returncode,
                         stdout=completed.stdout, stderr=completed.stderr)
            if completed.returncode != 0 or not output.is_file():
                raise PipelineError("Qualification command failed or did not produce declared output")
            measured = json.loads(output.read_text(encoding="utf-8"))
            entry["checks"] = check_expectations(measured, case.get("expectations"))
            if case["kind"] == "fidelity_refinement":
                refinement = case.get("refinement", {})
                coarse = value_at(measured, refinement["coarse_error"])
                refined = value_at(measured, refinement["refined_error"])
                ceiling = refinement["max_refined_error"]
                valid = all(type(x) in {int, float} and math.isfinite(x) and x >= 0 for x in (coarse, refined, ceiling))
                entry["checks"].append({"kind": "refinement", "coarse_error": coarse,
                    "refined_error": refined, "max_refined_error": ceiling,
                    "pass": valid and refined <= coarse and refined <= ceiling})
            if case["kind"] == "convergence":
                convergence = case.get("convergence", {})
                residual = value_at(measured, convergence["residual"])
                tolerance = convergence["tolerance"]
                converged = value_at(measured, convergence["converged"])
                valid = all(type(x) in {int, float} and math.isfinite(x) and x >= 0 for x in (residual, tolerance))
                entry["checks"].append({"kind": "convergence", "residual": residual,
                    "tolerance": tolerance, "pass": valid and converged is True and residual <= tolerance})
            entry.update(output=output.relative_to(work).as_posix(), output_sha256=file_hash(output),
                         state="PASS" if all(c["pass"] for c in entry["checks"]) else "FAIL")
        except Exception as exc:
            entry["failure"] = structured_failure(exc)
        results.append(entry)
    changed = []
    for item in code + inputs:
        try:
            if file_hash(contained(root, item["path"], exists=True)) != item["sha256"] or file_hash(contained(work, item["path"], exists=True)) != item["sha256"]:
                changed.append(item["path"])
        except (OSError, ValueError):
            changed.append(item["path"])
    current_spec_hash = file_hash(source) if source.is_file() else None
    if current_spec_hash != source_hash:
        changed.append(source.relative_to(root).as_posix())
    record = {"schema_version": 3, "solver_id": spec["solver_id"], "state": "PASS" if not changed and all(x["state"] == "PASS" for x in results) else "FAIL",
        "spec_path": source.relative_to(root).as_posix(), "spec_sha256": source_hash,
        "spec_snapshot": snapshot.relative_to(root).as_posix(), "spec_after_sha256": current_spec_hash,
        "code": code, "inputs": inputs, "oracle": oracle, "reviewed_by": spec["reviewed_by"],
        "cases": results, "changed_files": changed, "fresh_workspace": True,
        "workspace": work.relative_to(root).as_posix(), "timestamp": _utc(),
        "elapsed_seconds": time.monotonic() - started,
        "environment": {"python": sys.version, "platform": platform.platform()},
        "limitation": "Qualification checks declared cases; oracle correctness and scientific adequacy require independent review."}
    path = contained(root, "output/numerical_qualification.json")
    record["preserved_record"] = (work.parent / "record.json").relative_to(root).as_posix()
    _write(work.parent / "record.json", record)
    _write(path, record)
    return {"record": str(path), "state": record["state"], "cases": results}


def qualification_errors(project, record_path="output/numerical_qualification.json"):
    root = Path(project).resolve()
    errors = []
    try:
        record = json.loads(contained(root, record_path, exists=True).read_text(encoding="utf-8"))
        if file_hash(contained(root, record_path, exists=True)) != file_hash(contained(root, record["preserved_record"], exists=True)):
            errors.append("Numerical qualification differs from preserved execution record")
        if record.get("schema_version") != 3 or record.get("state") != "PASS" or record.get("fresh_workspace") is not True:
            errors.append("Numerical solver lacks passing fresh V3 qualification")
        declared_files(root, record.get("code"), label="qualified code")
        declared_files(root, record.get("inputs", []), required=False)
        if file_hash(contained(root, record["spec_path"], exists=True)) != record["spec_sha256"]:
            errors.append("Numerical qualification specification changed")
        if file_hash(contained(root, record["spec_snapshot"], exists=True)) != record["spec_sha256"]:
            errors.append("Numerical qualification specification snapshot changed")
        cases = record.get("cases", [])
        if {c.get("kind") for c in cases} != QUALIFICATION_KINDS or any(c.get("state") != "PASS" or not c.get("checks") or not all(x.get("pass") is True for x in c["checks"]) for c in cases):
            errors.append("Numerical qualification coverage/checks incomplete")
        work = contained(root, record["workspace"])
        for item in record.get("code", []) + record.get("inputs", []):
            if file_hash(contained(work, item["path"], exists=True)) != item["sha256"]:
                errors.append("Numerical qualification executed input/code changed")
        for case in cases:
            if file_hash(contained(work, case["output"], exists=True)) != case["output_sha256"]:
                errors.append("Numerical qualification output changed: " + case["id"])
    except (ValueError, OSError, KeyError, TypeError, PipelineError) as exc:
        errors.append("Numerical qualification: " + str(exc))
    return errors


def execute_qualified_case(operation, *, project, case_id, qualification_path="output/numerical_qualification.json", iteration=None, tolerance=None, last_state=None):
    """Only this validated boundary may wrap generated expensive solver cases."""
    errors = qualification_errors(project, qualification_path)
    if errors:
        raise PipelineError("Solver qualification gate: " + "; ".join(errors))
    try:
        value = operation()
        if isinstance(value, dict) and "scientific" in value:
            scientific_stop(value)
            packet = value
        elif isinstance(value, dict) and "status" in value:
            raise PipelineError("Legacy scalar status is ambiguous; emit separated V3 statuses")
        else:
            packet = status_packet("COMPLETE", "SUCCEEDED", "PENDING", result=value)
        packet["case_id"] = case_id
        return packet
    except Exception as exc:
        return {**status_packet("SUSPEND", "FAILED", "PENDING",
            failure=structured_failure(exc, iteration=iteration, tolerance=tolerance, last_state=last_state)), "case_id": case_id}


def run_qualified_cases(cases, operation, *, project, preserve, qualification_path="output/numerical_qualification.json"):
    """Stop the parent loop on scientific failure even if archive verification passes."""
    results = []
    for index, case in enumerate(cases):
        identity = case if isinstance(case, (str, int)) else "case-" + str(index)
        packet = execute_qualified_case(lambda: operation(case), project=project,
            case_id=str(identity), qualification_path=qualification_path)
        try:
            # The archive writer receives a copy. Mutation by generated archive
            # code cannot replace the authoritative scientific failure either.
            packet = merge_receipt(packet, preserve(_safe(packet)))
        except Exception as exc:
            packet["artifact"]["status"] = "FAILED"
            packet["diagnostics"]["preservation_failure"] = structured_failure(exc)
        results.append(packet)
        if scientific_stop(packet):
            break
    return results
