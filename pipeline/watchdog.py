"""Windows per-user restart task; registration is an explicit setup action."""
from __future__ import annotations
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from .lifecycle import decode_scheduler_output, disabled_from_xml, scheduler_task_matches, task_name


def _is_windows() -> bool:
    return os.name == "nt"


def _scheduler(command, environment):
    options = {"capture_output": True, "check": False, "timeout": 30,
               "env": environment}
    if _is_windows():
        options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    result = subprocess.run(command, **options)
    result.stdout = decode_scheduler_output(result.stdout)
    result.stderr = decode_scheduler_output(result.stderr)
    return result

def task_spec(manifest: dict, run: Path, script: Path, python: str) -> tuple[str, str]:
    name=task_name(manifest)
    arguments=subprocess.list2cmdline([str(script),"--run",str(run),"watch"])
    xml=f'''<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
<Triggers><LogonTrigger><Enabled>true</Enabled></LogonTrigger>
<TimeTrigger><Repetition><Interval>PT1M</Interval><StopAtDurationEnd>false</StopAtDurationEnd></Repetition>
<StartBoundary>2026-01-01T00:00:00</StartBoundary><Enabled>true</Enabled></TimeTrigger></Triggers>
<Principals><Principal id="Author"><UserId>{escape(os.environ.get("USERDOMAIN", "")+chr(92)+os.environ.get("USERNAME", ""))}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
<Settings><MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries><StartWhenAvailable>true</StartWhenAvailable><Enabled>true</Enabled><Hidden>true</Hidden>
<ExecutionTimeLimit>PT0S</ExecutionTimeLimit><RestartOnFailure><Interval>PT1M</Interval><Count>3</Count></RestartOnFailure></Settings>
<Actions Context="Author"><Exec><Command>{escape(python)}</Command><Arguments>{escape(arguments)}</Arguments>
<WorkingDirectory>{escape(manifest['project_dir'])}</WorkingDirectory></Exec></Actions></Task>'''
    return name,xml

def register(pipe, script: Path) -> dict:
    if not _is_windows(): raise ValueError("Automatic restart registration currently supports Windows; configure an external user service on other hosts")
    from .dependencies import apply_runtime_paths
    from .isolation import contained, runtime_env
    m=pipe.load();runtime=apply_runtime_paths(pipe.root) or {}
    if m.get("schema_version",1)>=3 and (m.get("execution",{}).get("mode")!="unattended" or m.get("execution",{}).get("unattended_authorized") is not True):
        raise ValueError("V3 watchdog requires explicitly authorized unattended mode")
    if m.get("execution_repair_version") == 1:
        from .readiness import execution_settings
        execution = execution_settings(m.get("execution", {}))
        if execution["mode"] != "unattended":
            raise ValueError("Watchdog registration requires explicit execution.mode: unattended")
    if m["project_state"] == "COMPLETE":
        raise ValueError("Accepted runs cannot register or reactivate a watchdog")
    if m.get("control", {}).get("paused") or m.get("control", {}).get("cancelled"):
        raise ValueError("Paused or cancelled runs cannot register a watchdog")
    environment = runtime_env(Path(m["project_dir"]))
    codex = runtime.get("codex_executable") or shutil.which("codex")
    if m.get("execution_repair_version") == 1 and (not codex or not Path(codex).is_file()):
        raise ValueError("Pinned Codex executable unavailable; repair the run bootstrap before unattended registration")
    if codex and Path(codex).is_file():
        # Task Scheduler's login PATH can omit the app's Codex CLI directory.
        # The absolute Python launcher loads this same bootstrap on every watch.
        parent = str(Path(codex).resolve().parent)
        paths = environment.get("PATH", "").split(os.pathsep)
        if parent not in paths:
            environment["PATH"] = os.pathsep.join([parent, *paths])
    python=runtime.get("python_executable") or sys.executable
    script = Path(script).resolve()
    if m.get("execution_repair_version") == 1 and not Path(python).is_file():
        raise ValueError("Pinned watchdog Python executable is missing")
    name,xml=task_spec(m,pipe.root,script,python)
    record_path = contained(pipe.root, "watchdog.json")
    old = json.loads(record_path.read_text(encoding="utf-8")) if record_path.is_file() else None
    if old is not None:
        if (not isinstance(old, dict) or old.get("project_id") != m["project_id"]
                or old.get("run_id") != m["run_id"] or old.get("task_name") != name):
            raise ValueError("Watchdog registration belongs to another project, run or task")
        if old.get("disabled") is True:
            raise ValueError("Disabled watchdog must not be automatically re-enabled")
    existing = _scheduler(["schtasks.exe", "/Query", "/TN", name, "/XML"], environment)
    if existing.returncode == 0:
        try:
            if disabled_from_xml(existing.stdout):
                raise ValueError("Disabled watchdog must not be automatically re-enabled")
        except ET.ParseError as exc:
            raise ValueError("Cannot verify existing watchdog scheduler state") from exc
        if not old or old.get("registered") is not True:
            raise ValueError("Existing scheduler task has no verified registration for this run")
        if m.get("execution_repair_version") == 1 and not scheduler_task_matches(existing.stdout, m, pipe.root, old):
            raise ValueError("Existing scheduler action does not match this run's pinned launcher and project")
        return old  # Idempotent registration never rewrites an existing task.
    elif old and old.get("registered") is True:
        raise ValueError("Cannot verify existing registered watchdog; registration will not overwrite it")
    path=contained(pipe.root,"watchdog-task.xml");path.write_text(xml,encoding="utf-16")
    # No /F: a task created or disabled between Query and Create is not replaced.
    result=_scheduler(["schtasks.exe","/Create","/TN",name,"/XML",str(path)], environment)
    record={"task_name":name,"registered":result.returncode==0,"stderr":result.stderr,
            "project_id":m["project_id"],"run_id":m["run_id"],
            "python_executable": python, "codex_executable": codex,
            "launcher_script": str(script),
            "runtime_paths": runtime.get("runtime_paths", []), "disabled": False}
    record_path.write_text(json.dumps(record,indent=2),encoding="utf-8")
    if result.returncode: raise ValueError("Watchdog task registration failed: "+result.stderr)
    return record

def watch(pipe, script: Path) -> dict:
    from .supervisor import supervise
    from .isolation import file_lock
    with file_lock(pipe.root/".watchdog.lock"):
        m=pipe.load();control=m.get("control",{})
        if control.get("paused"): return {"state":"PAUSED"}
        if control.get("cancelled"): return {"state":"CANCELLED"}
        status_path=pipe.root/"watchdog-status.json"
        # Acceptance is terminal for research. Packaging/cleanup can retry even
        # with a previous startup or budget latch, without launching any model.
        if m["project_state"] == "COMPLETE":
            try:
                pipe.complete()
                latest = pipe.load()
                result = {"state": "COMPLETE", "combined_package": latest.get("combined_package"),
                          "completion_cleanup": latest.get("completion_cleanup")}
            except (ValueError, OSError, RuntimeError) as exc:
                result = {"state": "COMPLETION_BLOCKED", "reason": str(exc),
                          "project_state": "COMPLETE", "completion_cleanup": pipe.load().get("completion_cleanup")}
            status_path.write_text(json.dumps(result,indent=2),encoding="utf-8")
            return result
        registration_path = pipe.root / "watchdog.json"
        registration = None
        if registration_path.is_file():
            registration = json.loads(registration_path.read_text(encoding="utf-8"))
            if (not isinstance(registration, dict) or registration.get("project_id") != m["project_id"]
                    or registration.get("run_id") != m["run_id"] or registration.get("task_name") != task_name(m)):
                return {"state": "BLOCKED", "reason": "Watchdog registration belongs to another run or task"}
            if registration.get("disabled") is True:
                return {"state": "DISABLED", "reason": "The run watchdog was explicitly disabled"}
        if status_path.exists():
            previous=json.loads(status_path.read_text())
            if previous.get("state") in {"BLOCKED","RESOURCE_LIMIT"}:
                return previous  # Never clear genuine blockers or reset budgets.
        try:
            from .dependencies import apply_runtime_paths
            runtime = apply_runtime_paths(pipe.root) or {}
            codex = runtime.get("codex_executable") or (registration or {}).get("codex_executable")
            if codex:
                if not Path(codex).is_file():
                    raise ValueError("Pinned watchdog Codex executable is missing; repair its bootstrap")
                parent = str(Path(codex).resolve().parent)
                paths = os.environ.get("PATH", "").split(os.pathsep)
                if parent not in paths:
                    os.environ["PATH"] = os.pathsep.join([parent, *paths])
            result=supervise(pipe.root,script,codex_executable=codex) if codex else supervise(pipe.root,script)
        except (ValueError, OSError, RuntimeError) as exc:
            if "Another process holds lock" in str(exc):
                return {"state":"BUSY", "reason":"A supervisor already owns this run"}
            old=json.loads(status_path.read_text()) if status_path.exists() else {}
            count=old.get("startup_failures",0)+1
            result={"state":"BLOCKED" if count>=2 else "RETRY", "reason":str(exc), "startup_failures":count}
        status_path.write_text(json.dumps(result,indent=2),encoding="utf-8")
        return result
