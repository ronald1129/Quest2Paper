"""Compact task packets for dispatch by the initiating Codex conversation.

This module never launches a nested model process, scheduler or chat.
"""
from __future__ import annotations
import json
import hashlib
import uuid
from pathlib import Path
from .core import PipelineError


def packet(pipe, *, stage=None, task_id=None, reserve=True):
    from .budgets import check, reserve_many, dispatch_check
    from .skills import select
    m = pipe.load()
    from .providers import ensure_native
    ensure_native(m)
    if m.get("schema_version", 1) < 3: raise PipelineError("Legacy runs remain read-only in V3")
    from .isolation import isolation_errors
    problems=isolation_errors(m,pipe.root)
    if problems: raise PipelineError("Frozen research inputs or skill changed: "+"; ".join(problems))
    mode=m.get("execution", {}).get("mode", "foreground")
    if mode not in {"foreground","unattended"} or (mode=="unattended" and m.get("execution",{}).get("unattended_authorized") is not True):
        raise PipelineError("Task dispatch requires foreground or explicitly authorized unattended execution")
    if m.get("control",{}).get("paused") or m.get("control",{}).get("cancelled"):
        return {"state": "PAUSED" if m["control"].get("paused") else "CANCELLED"}
    if any(t.get("state") in {"RUNNING", "UNCONFIRMED"} for t in m.get("workers", {}).values()):
        from .status import release_completed_tasks
        release_completed_tasks(pipe)
        m = pipe.load()
    action = pipe.next_action()
    if stage:
        pipe._stage(m,stage)
        # Preserve all gates and dependency records while choosing one explicitly
        # owned, independent ready node. No forced chronological figure queue.
        candidate=pipe._next({**m,"order":[stage]})
        if not candidate or candidate["stage"]!=stage or candidate["action"]=="resolve_blocker":
            raise PipelineError("Selected parallel stage is not ready under current evidence gates")
        action=candidate
    if not action: return {"state": m["project_state"],"next_action": None}
    stage = action["stage"]
    if stage == "project" or action["action"] in {"resolve_blocker","audit_acceptance","close_report","record_research_contracts","resolve_core_readiness","repair_final_review"}:
        return {"state": "ACTION_REQUIRED", "next_action": action,"budget":check(m)}
    s = m["stages"][stage]
    active={t["stage"] for t in m.get("workers",{}).values() if t["state"] in {"RUNNING","UNCONFIRMED"}}
    if stage in active:
        raise PipelineError("Stage already has an active native task; reconcile its completion before dispatch")
    problems=[]
    if m.get("full_research_workflow", True) and not m.get("report_mode"):
        if s["phase"]=="presentation":
            problems.extend(pipe.core_readiness()["reasons"])
        elif stage not in {"input_provenance","literature","methodology"} and "methodology" in m["stages"]:
            problems.extend(pipe.contracts_readiness()["reasons"])
    for dependency in s["dependencies"]:
        problems.extend(pipe._stage_review_errors(m,dependency))
    if action["action"].startswith("review") and s.get("artifact_hash") and not pipe._current_artifacts(m,stage):
        problems.append("Current task artifact or frozen packet changed")
    if problems:
        pipe.mark_blocked(stage,"Pre-dispatch evidence check: "+"; ".join(problems))
        return {"state":"BLOCKED","next_action":pipe.next_action(),"reasons":problems,"budget":check(pipe.load())}
    if stage not in active and len(active)>=m.get("execution",{}).get("max_parallel_stages",2):
        raise PipelineError("Configured parallel stage budget reached; reconcile active tasks first")
    output=pipe.root/("foreground-task-"+hashlib.sha256(stage.encode()).hexdigest()[:16]+".json")
    if task_id is None and reserve and output.is_file():
        previous=json.loads(output.read_text(encoding="utf-8"))
        reservations=m.get("research_budget",{}).get("calls",{})
        if (previous.get("next_action")==action and previous.get("artifact_hash")==s.get("artifact_hash")
            and previous.get("tasks") and all(reservations.get(t["reservation_id"],{}).get("state")=="RESERVED" for t in previous["tasks"])):
            dispatch_check(m,[t["reservation_id"] for t in previous["tasks"]])
            return previous
    kind = "review" if action["action"].startswith("review") else "worker"
    count = s.get("reviews_required", 1) if kind=="review" else 1
    role = ("rpp_v3_math_reviewer" if stage=="mathematics" else "rpp_v3_science_reviewer") if kind=="review" else producer_role(stage)
    if stage.startswith("whole_review_"):
        role={"whole_review_1":"rpp_v3_science_reviewer","whole_review_2":"rpp_v3_math_reviewer","whole_review_3":"rpp_v3_repro_reviewer"}[stage]
    parent_id = task_id or uuid.uuid4().hex
    selected=select(stage, profile=m.get("execution_profile"), generator=m.get("visual_generator", "ai-figure-design"))
    tasks=[]
    for number in range(1,count+1):
        identity=parent_id if count==1 else f"{parent_id}-{number}"
        reviewer_role="rpp_v3_repro_reviewer" if kind=="review" and number==2 else role
        domain=("mathematical_correctness" if stage=="mathematics" else "scientific_validity") if number==1 else ("numerical_and_implementation_consistency" if stage in {"mathematics","numerical_qualification","analysis_reproducibility"} else "evidence_and_reproducibility")
        if kind=="review" and stage.startswith("whole_review_") and number==1:
            domain={"whole_review_1":"scientific_validity", "whole_review_2":"mathematical_correctness",
                    "whole_review_3":"evidence_and_reproducibility"}[stage]
        tasks.append({"reservation_id":identity,"role":reviewer_role,"review_number":number if kind=="review" else None,"review_domain":domain if kind=="review" else None})
    from .providers import route, frozen_profile
    provider_profile = frozen_profile(m)
    for task in tasks:
        task["provider"] = route(m, stage, kind=kind, role=task["role"], review_number=task["review_number"])
        task["kind"] = kind
    if reserve: reserve_many(pipe,[{"task_id":t["reservation_id"],"stage":stage,"kind":kind} for t in tasks])
    dependencies=[{"stage":key,"artifact_hash":m["stages"][key].get("artifact_hash"),
                   "artifacts":m["stages"][key].get("artifacts",[])} for key in s["dependencies"]]
    value={"schema_version":3,"project_id":m["project_id"],"run_id":m["run_id"],
        "execution_profile":provider_profile, "mode":mode,"project_dir":m["project_dir"],"next_action":action,
        "tasks":tasks,"artifact_hash":s.get("artifact_hash"),"dependencies":dependencies,"artifacts":s.get("artifacts",[]),
        "review_packet":s.get("review_packet"),"selected_skills":selected,
        "repair_guidance": {"review_batch": s.get("review_batch"), "review_issues": s.get("review_issues", {}), "blocker": s.get("blocked_reason"),
            "final_revision_tasks": [r for r in m.get("final_revision_tasks", []) if stage in r.get("affected_stages", [])]},
        "repair_sources": [{"path": r["report_path"], "sha256": r["report_sha256"]} for r in s.get("reviews", []) if r.get("verdict") == "FAIL"],
        "direction":m.get("research",{}).get("direction"),"budget":check(pipe.load()),
        "instruction":"Dispatch using native agent tools from this chat. Use fork_turns=none where supported, passing the task packet path, project ownership and relevant requirements instead of full chat history. Register the real native receipt before artifact submission/review; settle actual usage or mark unavailable. Read only linked task inputs and skills. Preserve scientific failures. Stop dispatch on blockers or pause. Report progress in this chat at meaningful transitions."}
    if kind == "worker" and stage in {"analysis_reproducibility", "numerical_qualification", "results_claims"}:
        skill_root = Path(__file__).resolve().parents[1]
        value["local_job"] = {
            "runner": str(skill_root / "scripts" / "wait_local_job.py"),
            "guide": str(skill_root / "references" / "foreground-local-jobs.md"),
            "run": str(pipe.root), "task": tasks[0]["reservation_id"],
            "instruction": "For long authorized local jobs follow the guide: launch once, supply the estimate and progress signal, keep the wait inside the foreground tool, and return only on attention or exit. Coordinator owns routine updates."
        }
    output.write_text(json.dumps(value,indent=2),encoding="utf-8")
    (pipe.root/"foreground-task.json").write_text(json.dumps(value,indent=2),encoding="utf-8")
    return value


def producer_role(stage):
    if stage.startswith("figure_"): return "rpp_v3_figures"
    return {"input_provenance":"rpp_v3_coordinator","literature":"rpp_v3_literature",
        "methodology":"rpp_v3_methodology","mathematics":"rpp_v3_mathematician",
        "analysis_reproducibility":"rpp_v3_statistics","numerical_qualification":"rpp_v3_statistics",
        "results_claims":"rpp_v3_statistics","manuscript_text":"rpp_v3_manuscript",
        "supplement":"rpp_v3_manuscript","citations":"rpp_v3_literature",
        "draft_layout_compilation":"rpp_v3_latex","draft_approval":"rpp_v3_science_reviewer",
        "final_humanization":"rpp_v3_manuscript","submission_package":"rpp_v3_latex",
        "visual_abstract_concept":"rpp_v3_figures","visual_abstract":"rpp_v3_editable_figure",
        "layout_compilation":"rpp_v3_latex","final_audit":"rpp_v3_final_auditor"}.get(stage,"rpp_v3_coordinator")
