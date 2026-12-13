"""Truthful, compact status without an expensive acceptance audit per poll."""
from __future__ import annotations

from datetime import datetime, timezone
import json


def effective_state(m):
    control = m.get("control", {})
    if control.get("cancelled"): return "CANCELLED"
    if control.get("paused"): return "PAUSED"
    if m.get("schema_version",1)>=3 and m["project_state"] not in {"COMPLETE","REPORT_COMPLETE"}:
        from .budgets import check
        if check(m)["state"]=="RESOURCE_LIMIT": return "RESOURCE_LIMIT"
    if m["project_state"] == "COMPLETE":
        if m.get("post_acceptance_combination") == 1 and m.get("combined_package", {}).get("state") != "READY":
            return "PACKAGING_PENDING"
        if m.get("completion_cleanup", {}).get("state") in {"PENDING", "RETRY", "FAILED"}: return "CLEANUP_PENDING"
        return "COMPLETE"
    if any(s["state"] == "BLOCKED" for s in m["stages"].values()): return "BLOCKED"
    if m.get("runtime", {}).get("recovery"): return "REPAIRING"
    action = m.get("next_action") or {}
    if action.get("action", "").startswith("review"): return "REVIEWING"
    if action.get("action", "").startswith("revise"): return "REPAIRING"
    return m["project_state"]


def record_task(pipe, stage, task_id, agent_id, context_id, state, evidence):
    from .core import PipelineError
    if state not in {"RUNNING", "DONE", "FAILED", "INTERRUPTED"}: raise PipelineError("Invalid worker state")
    if not all(isinstance(x, str) and x.strip() for x in (task_id, agent_id, context_id, evidence)):
        raise PipelineError("Actual native task, agent, context and evidence required")
    with pipe._lock():
        m = pipe.load()
        if m.get("control", {}).get("cancelled") or m.get("control", {}).get("paused"):
            raise PipelineError("Cannot dispatch or update workers on a paused/cancelled run")
        s = pipe._stage(m, stage)
        tasks = m.setdefault("workers", {})
        existing = tasks.get(task_id)
        if existing and (existing["stage"] != stage or existing["agent_id"] != agent_id or existing["context_id"] != context_id):
            raise PipelineError("Worker identity/ownership mismatch")
        if state == "RUNNING" and existing is None:
            # Multiple reviewers may read one version; only one producer owns an output.
            kind = "review" if s["state"] in {"OUTPUT_READY", "REVIEW_1", "REVIEW_2", "REVIEW_3"} else "producer"
            if s["state"] == "REVISION_3" and not any(r["verdict"] == "FAIL" for r in s["reviews"]): kind = "certifier"
            if kind == "producer" and any(t["stage"] == stage and t["kind"] == "producer" and t["state"] in {"RUNNING", "UNCONFIRMED"} for t in tasks.values()):
                raise PipelineError("Stage already has an active producer")
        else:
            if existing is None: raise PipelineError("Record native dispatch before worker completion")
            kind = existing["kind"]
        entry = {"project_id": m["project_id"], "run_id": m["run_id"], "stage": stage,
                 "task_id": task_id, "agent_id": agent_id, "context_id": context_id, "kind": kind,
                 "state": state, "artifact_version": s.get("artifact_version"),
                 "evidence": evidence, "updated_at": datetime.now(timezone.utc).isoformat()}
        tasks[task_id] = entry
        pipe._save(m, "worker_" + state.lower(), entry)
        return entry


def release_completed_tasks(pipe):
    """Release ownership only from a registered, revalidated native completion."""
    from .core import PipelineError
    with pipe._lock():
        m = pipe.load()
        released = []
        for task_id, worker in m.get("workers", {}).items():
            if worker.get("state") not in {"RUNNING", "UNCONFIRMED"}:
                continue
            receipt = m.get("native_tasks", {}).get(task_id)
            if not receipt or any(receipt.get(key) != worker.get(key) for key in
                                  ("task_id", "project_id", "run_id", "stage", "context_id")):
                continue
            if receipt.get("native_agent_id") != worker.get("agent_id"):
                continue
            if receipt.get("project_id") != m.get("project_id") or receipt.get("run_id") != m.get("run_id"):
                continue
            reservation = m.get("research_budget", {}).get("calls", {}).get(task_id, {})
            if reservation.get("stage") != worker.get("stage"):
                continue
            try:
                pipe._native_identity(m, worker["stage"], {
                    "native_task_id": task_id, "producer_id": receipt.get("actor_id"),
                    "context_id": worker["context_id"]}, reviewer=False)
            except (PipelineError, OSError, KeyError, TypeError, ValueError):
                continue
            worker.update(state="DONE", updated_at=datetime.now(timezone.utc).isoformat(),
                          evidence="Revalidated registered native completion: " + receipt["receipt_path"])
            released.append(task_id)
        if released:
            pipe._save(m, "workers_released_from_native_completions", {"tasks": released})
        return released


def reconcile_tasks(pipe):
    """Exited CLI is not proof that an unreported worker completed."""
    release_completed_tasks(pipe)
    with pipe._lock():
        m = pipe.load()
        unconfirmed = [t for t in m.get("workers", {}).values() if t["state"] == "RUNNING"]
        if unconfirmed:
            for t in unconfirmed: t["state"] = "UNCONFIRMED"
            pipe._save(m, "worker_context_reconciliation_required", {"tasks": [t["task_id"] for t in unconfirmed]})


def snapshot(pipe):
    m = pipe.load()
    current = m.get("next_action") or {}
    stage = m["stages"].get(current.get("stage"), {})
    watchdog_path = pipe.root / "watchdog.json"
    watchdog = json.loads(watchdog_path.read_text(encoding="utf-8")) if watchdog_path.is_file() else None
    latest = None
    if pipe.journal_path.is_file():
        # Journal tails are usually small; read backwards without loading the history.
        with pipe.journal_path.open("rb") as stream:
            stream.seek(0, 2)
            size = stream.tell()
            stream.seek(max(0, size - 65536))
            for line in reversed(stream.read().decode("utf-8", errors="replace").splitlines()):
                try: event = json.loads(line)
                except ValueError: continue
                if event.get("event") in {"artifact_submitted", "review_recorded", "review_batch_recorded", "stage_verified", "project_complete", "report_complete", "runtime_progress"}:
                    latest = event; break
    from .isolation import file_lock
    lock = pipe.root / ".supervisor.lock"
    supervisor = "NOT_OBSERVED"
    if lock.is_file():
        try:
            with file_lock(lock): supervisor = "NOT_LOCKED"
        except ValueError: supervisor = "LOCK_HELD"
    return {"project_id": m.get("project_id"), "run_id": m.get("run_id"),
            "project_state": effective_state(m), "stored_project_state": m["project_state"],
            "mode": m.get("execution", {}).get("mode", "legacy"),
            "execution_profile": m.get("execution_profile", {"mode": "native_codex"}),
            "provider_assignments": m.get("provider_assignments", {}),
            "next_action": m.get("next_action"), "artifact_version": stage.get("artifact_version"),
            "active_workers": [t for t in m.get("workers", {}).values() if t["state"] in {"RUNNING", "UNCONFIRMED"}],
            "reviews_completed": len(stage.get("reviews", [])), "reviews_required": stage.get("reviews_required",3),
            "last_meaningful_progress": latest, "recovery": m.get("runtime", {}).get("recovery"),
            "stages": {k: v["state"] for k, v in m["stages"].items()},
            "supervisor": supervisor, "watchdog_registration": watchdog,
            "watchdog_enabled_verified": False if watchdog and watchdog.get("disabled") is True else "NOT_QUERIED",
            "completion_cleanup": m.get("completion_cleanup"),
            "combined_package": m.get("combined_package"), "control": m.get("control"),
            "unresolved_obligations": m.get("unresolved_obligations", []),
            "research": m.get("research"), "paper_readiness": pipe.core_readiness() if m.get("schema_version",1)>=3 else None,
            "journal_readiness": pipe.journal_readiness() if m.get("schema_version",1)>=3 else None,
            "research_budget": __import__("pipeline.budgets",fromlist=["check"]).check(m) if m.get("schema_version",1)>=3 else None,
            "skill_use": m.get("skill_use",[]),
            "numerical_qualification": m.get("numerical_qualification"),
            "model_activity": "RECORDED_ACTIVE_TASKS" if any(t["state"]=="RUNNING" for t in m.get("workers",{}).values()) else "NO_ACTIVE_TASK_RECORDED"}
