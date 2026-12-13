"""Project-bound cleanup after deterministic acceptance and packaging.

Windows tasks are disabled, never deleted. Codex app automations can only be
changed through the app's automation tool; this module writes a local request
and records a supplied tool receipt after that operation actually succeeds.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

from .core import PipelineError
from .isolation import contained, file_lock


REQUEST_FILE = "heartbeat-cleanup-request.json"
TASK_NAMESPACE = "http://schemas.microsoft.com/windows/2004/02/mit/task"


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def task_name(manifest: dict) -> str:
    run_id = manifest.get("run_id")
    if not isinstance(run_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise PipelineError("Run ID is invalid for a scoped watchdog task")
    return "ResearchPaperPipeline-" + run_id


def _is_windows() -> bool:
    return os.name == "nt"


def decode_scheduler_output(value: str | bytes) -> str:
    """schtasks XML may be UTF-16 even when its console text uses another codec."""
    if isinstance(value, str):
        return value
    if value.startswith((b"\xff\xfe", b"\xfe\xff")):
        return value.decode("utf-16", errors="replace")
    if b"\x00" in value[:120]:
        encoding = "utf-16-be" if value.startswith(b"\x00<") else "utf-16-le"
        return value.decode(encoding, errors="replace")
    return value.decode("utf-8-sig", errors="replace")


def _run_scheduler(command: list[str]):
    options = {"capture_output": True, "check": False, "timeout": 30}
    if _is_windows():
        options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    result = subprocess.run(command, **options)
    result.stdout = decode_scheduler_output(result.stdout)
    result.stderr = decode_scheduler_output(result.stderr)
    return result


def disabled_from_xml(xml: str) -> bool:
    """Absence of Enabled is not evidence that the scheduler task is disabled."""
    root = ET.fromstring(xml.lstrip("\ufeff"))
    if root.tag != "{" + TASK_NAMESPACE + "}Task":
        raise ValueError("Scheduler query did not return Task Scheduler XML")
    enabled = root.find("./t:Settings/t:Enabled", {"t": TASK_NAMESPACE})
    return enabled is not None and (enabled.text or "").strip().lower() == "false"


def scheduler_task_matches(xml: str, manifest: dict, run: Path, registration: dict) -> bool:
    """A reused task name alone cannot authorize a scheduler mutation."""
    root = ET.fromstring(xml.lstrip("\ufeff"))
    ns = {"t": TASK_NAMESPACE}
    actions = root.find("./t:Actions", ns)
    if root.tag != "{" + TASK_NAMESPACE + "}Task" or actions is None or len(actions) != 1:
        return False
    execute = actions.find("t:Exec", ns)
    if execute is None:
        return False
    python = registration.get("python_executable")
    launcher = registration.get("launcher_script")
    if not isinstance(python, str) or not isinstance(launcher, str):
        return False
    command = (execute.findtext("t:Command", default="", namespaces=ns) or "").strip()
    arguments = (execute.findtext("t:Arguments", default="", namespaces=ns) or "").strip()
    directory = (execute.findtext("t:WorkingDirectory", default="", namespaces=ns) or "").strip()
    same_path = lambda left, right: (Path(left).is_absolute() and Path(right).is_absolute()
        and os.path.normcase(str(Path(left).resolve())) == os.path.normcase(str(Path(right).resolve())))
    expected_arguments = subprocess.list2cmdline([launcher, "--run", str(run), "watch"])
    return (same_path(command, python) and same_path(directory, manifest["project_dir"])
            and Path(launcher).is_absolute() and arguments == expected_arguments)


def _identity_matches(record: dict, manifest: dict) -> bool:
    return (record.get("project_id") == manifest["project_id"]
            and record.get("run_id") == manifest["run_id"])


def _overall(record: dict) -> str:
    # An app operation has not happened merely because a request exists.
    if record["heartbeat"]["state"] == "PENDING":
        return "PENDING"
    if record["heartbeat"]["state"] not in {"ACKNOWLEDGED", "NOT_CONFIGURED"}:
        return "FAILED"
    if record["watchdog"]["state"] not in {"DISABLED", "NOT_REGISTERED"}:
        return "FAILED"
    return "COMPLETE"


def _save(pipe, record: dict, event: str) -> None:
    with pipe._lock():
        manifest = pipe.load()
        if not _identity_matches(record, manifest):
            raise PipelineError("Cleanup record belongs to another run")
        record["state"] = _overall(record)
        record["updated_at"] = _utc()
        manifest["completion_cleanup"] = record
        pipe._save(manifest, event, record)


def _write_request(pipe, manifest: dict, heartbeat_id: str) -> str:
    path = contained(pipe.root, REQUEST_FILE)
    request = {"schema_version": 1, "project_id": manifest["project_id"],
               "run_id": manifest["run_id"], "heartbeat_id": heartbeat_id,
               "state": "PENDING", "requested_action": "PAUSE_OR_DELETE",
               "required_tool": "mcp__codex_app__automation_update",
               "reason": "Deterministic acceptance and final packaging succeeded",
               "receipt_required": True}
    if path.is_file():
        old = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(old, dict) or not _identity_matches(old, manifest) or old.get("heartbeat_id") != heartbeat_id:
            raise PipelineError("Existing heartbeat cleanup request belongs to another run or automation")
        # An acknowledged request must never be silently turned pending again.
        return path.relative_to(Path(manifest["project_dir"])).as_posix()
    temp = contained(pipe.root, REQUEST_FILE + ".tmp")
    temp.write_text(json.dumps(request, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temp, path)
    return path.relative_to(Path(manifest["project_dir"])).as_posix()


def _disable_watchdog(pipe, manifest: dict, record: dict, retries: int) -> None:
    component = record["watchdog"]
    registration_path = contained(pipe.root, "watchdog.json")
    if not registration_path.is_file():
        component["state"] = "NOT_REGISTERED"
        _save(pipe, record, "completion_watchdog_not_registered")
        return
    try:
        registration = json.loads(registration_path.read_text(encoding="utf-8"))
        expected = task_name(manifest)
        if not isinstance(registration, dict) or not _identity_matches(registration, manifest) or registration.get("task_name") != expected:
            raise ValueError("Watchdog registration belongs to another project, run or task")
        if registration.get("registered") is not True:
            component["state"] = "NOT_REGISTERED"
            _save(pipe, record, "completion_watchdog_not_registered")
            return
        if not _is_windows():
            raise ValueError("Registered Windows watchdog must be disabled on its Windows host")
    except (OSError, ValueError, PipelineError) as exc:
        component.update(state="FAILED", reason=str(exc))
        _save(pipe, record, "completion_watchdog_cleanup_failed")
        return
    component["task_name"] = expected
    history = component.setdefault("attempts", [])
    # Every query is scoped to the exact name whose ownership was checked above.
    for _ in range(retries):
        attempt = {"number": len(history) + 1, "at": _utc(), "verified_disabled": False}
        try:
            before = _run_scheduler(["schtasks.exe", "/Query", "/TN", expected, "/XML"])
            attempt["initial_query_returncode"] = before.returncode
            if before.returncode:
                raise ValueError("Unable to query the registered watchdog: " + before.stderr)
            if not scheduler_task_matches(before.stdout, manifest, pipe.root, registration):
                raise ValueError("Scheduler task action no longer belongs to this run's pinned launcher and project")
            if not disabled_from_xml(before.stdout):
                changed = _run_scheduler(["schtasks.exe", "/Change", "/TN", expected, "/DISABLE"])
                attempt["disable_returncode"] = changed.returncode
                attempt["disable_stderr"] = changed.stderr
                # Even a failed Change may have disabled the task: query is proof.
                after = _run_scheduler(["schtasks.exe", "/Query", "/TN", expected, "/XML"])
            else:
                after = before
            attempt["query_returncode"] = after.returncode
            attempt["query_xml_sha256"] = hashlib.sha256(after.stdout.encode("utf-8")).hexdigest()
            attempt["verified_disabled"] = (after.returncode == 0
                and scheduler_task_matches(after.stdout, manifest, pipe.root, registration)
                and disabled_from_xml(after.stdout))
            if not attempt["verified_disabled"]:
                raise ValueError("Scheduler did not verify the registered watchdog as disabled")
        except (OSError, ValueError, ET.ParseError, subprocess.TimeoutExpired) as exc:
            attempt["error"] = str(exc)
        history.append(attempt)
        if attempt["verified_disabled"]:
            component.update(state="DISABLED", verified_at=_utc())
            component.pop("reason", None)
            registration.update(disabled=True, disabled_verified_at=component["verified_at"])
            temp = contained(pipe.root, "watchdog.json.tmp")
            temp.write_text(json.dumps(registration, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            os.replace(temp, registration_path)
            _save(pipe, record, "completion_watchdog_disabled")
            return
        component.update(state="FAILED", reason=attempt.get("error", "Scheduler cleanup failed"))
        _save(pipe, record, "completion_watchdog_cleanup_failed")


def finalize(pipe, *, retries: int = 3) -> dict:
    """Retry cleanup only; accepted research is never invalidated or relaunched."""
    if isinstance(retries, bool) or not isinstance(retries, int) or not 1 <= retries <= 3:
        raise ValueError("Cleanup retries must be an integer from 1 to 3")
    with file_lock(pipe.root / ".completion-cleanup.lock", timeout=20):
        manifest = pipe.load()
        if manifest.get("execution_repair_version") != 1:
            return {"state": "LEGACY_UNCHANGED"}
        if manifest.get("control", {}).get("cancelled"):
            return {"state": "CANCELLED"}
        if manifest.get("control", {}).get("paused"):
            return {"state": "PAUSED"}
        if manifest["project_state"] != "COMPLETE":
            raise PipelineError("Completion cleanup requires deterministic final acceptance")
        errors = pipe.acceptance_errors()
        if errors:
            raise PipelineError("Accepted package changed before cleanup: " + "; ".join(errors))
        if manifest.get("post_acceptance_combination") == 1 and manifest.get("combined_package", {}).get("state") != "READY":
            raise PipelineError("Completion cleanup waits for final packaging")
        record = manifest.get("completion_cleanup")
        if record is not None and (not isinstance(record, dict) or not _identity_matches(record, manifest)):
            raise PipelineError("Existing completion cleanup belongs to another run")
        heartbeat_id = manifest.get("execution", {}).get("heartbeat_id")
        if heartbeat_id is not None and (not isinstance(heartbeat_id, str) or not heartbeat_id.strip()):
            raise PipelineError("execution.heartbeat_id must be a nonempty Codex app automation ID")
        if record is None:
            record = {"schema_version": 1, "project_id": manifest["project_id"], "run_id": manifest["run_id"],
                      "watchdog": {"state": "PENDING", "attempts": []},
                      "heartbeat": {"state": "PENDING" if heartbeat_id else "NOT_CONFIGURED", "heartbeat_id": heartbeat_id}}
        elif record.get("heartbeat", {}).get("heartbeat_id") != heartbeat_id:
            raise PipelineError("Completion cleanup heartbeat ID changed; explicit recovery required")
        if heartbeat_id and record["heartbeat"]["state"] == "PENDING":
            record["heartbeat"]["request"] = _write_request(pipe, manifest, heartbeat_id)
        _save(pipe, record, "completion_cleanup_started")
        _disable_watchdog(pipe, manifest, record, retries)
        return record


def acknowledge_heartbeat(pipe, receipt: str | Path) -> dict:
    """Record an actual successful Codex app tool result supplied by the caller.

    The receipt is project-local JSON with project_id, run_id, automation_id,
    tool='mcp__codex_app__automation_update', action='PAUSED' or 'DELETED',
    ok=true and a nonempty result containing the app's successful tool receipt.
    This command is an explicit acknowledgment, not an automation API call.
    """
    with file_lock(pipe.root / ".completion-cleanup.lock", timeout=20):
        manifest = pipe.load()
        record = manifest.get("completion_cleanup")
        if manifest.get("execution_repair_version") != 1 or manifest["project_state"] != "COMPLETE":
            raise PipelineError("Heartbeat acknowledgment is available only for a completed opted-in run")
        if not isinstance(record, dict) or not _identity_matches(record, manifest):
            raise PipelineError("No current-run completion cleanup request")
        path = contained(Path(manifest["project_dir"]), receipt, exists=True)
        payload = path.read_bytes()
        value = json.loads(payload)
        heartbeat_id = value.get("automation_id") if isinstance(value, dict) else None
        if not heartbeat_id or record.get("heartbeat", {}).get("heartbeat_id") != heartbeat_id or manifest.get("execution", {}).get("heartbeat_id") != heartbeat_id:
            raise PipelineError("Heartbeat ID does not match this run's cleanup request")
        if (not isinstance(value, dict) or not _identity_matches(value, manifest)
                or value.get("automation_id") != heartbeat_id
                or value.get("tool") != "mcp__codex_app__automation_update"
                or value.get("action") not in {"PAUSED", "DELETED"}
                or value.get("ok") is not True or not value.get("result")):
            raise PipelineError("Heartbeat cleanup receipt must contain a successful app tool result bound to this run and automation")
        record["heartbeat"].update(state="ACKNOWLEDGED", action=value["action"],
            receipt=path.relative_to(Path(manifest["project_dir"])).as_posix(),
            receipt_sha256=hashlib.sha256(payload).hexdigest(), acknowledged_at=_utc())
        request_path = contained(pipe.root, REQUEST_FILE, exists=True)
        request = json.loads(request_path.read_text(encoding="utf-8"))
        if not isinstance(request, dict) or not _identity_matches(request, manifest) or request.get("heartbeat_id") != heartbeat_id:
            raise PipelineError("Heartbeat cleanup request no longer belongs to this run")
        request.update(state="ACKNOWLEDGED", action=value["action"], receipt_sha256=record["heartbeat"]["receipt_sha256"])
        temp = contained(pipe.root, REQUEST_FILE + ".tmp")
        temp.write_text(json.dumps(request, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(temp, request_path)
        _save(pipe, record, "completion_heartbeat_cleanup_acknowledged")
        return record


def status(pipe) -> dict:
    manifest = pipe.load()
    if manifest.get("execution_repair_version") != 1:
        return {"state": "LEGACY_UNCHANGED"}
    return manifest.get("completion_cleanup") or {"state": "NOT_DUE" if manifest["project_state"] != "COMPLETE" else "PENDING"}
