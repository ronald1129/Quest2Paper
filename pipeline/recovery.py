"""Deterministic defect routing and durable runtime recovery with optional limits."""
from __future__ import annotations
import hashlib
import json
import re


def issue_identity(stage: str, reason) -> str:
    """Stable defect identity excludes volatile counters, UUIDs and timings."""
    if isinstance(reason, dict):
        stable = {key: reason.get(key) for key in ("code", "component", "invariant")}
        if not stable["code"]:
            stable["code"] = _normalize(str(reason.get("reason", "UNKNOWN_FAILURE")))
    else:
        stable = {"code": _normalize(str(reason))}
    return hashlib.sha256(json.dumps({"stage": stage, **stable}, sort_keys=True).encode()).hexdigest()


def _normalize(reason):
    value = re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27,}", "<id>", reason, flags=re.I)
    value = re.sub(r"(?:[A-Z]:\\|/)(?:[^\s,;]+)", "<path>", value, flags=re.I)
    value = re.sub(r"\b\d+(?:\.\d+)?(?:e[-+]?\d+)?\b", "<number>", value, flags=re.I)
    return " ".join(value.lower().split())


def _stage_evidence(manifest, stage):
    item = manifest.get("stages", {}).get(stage, {})
    value = {"artifact_hash": item.get("artifact_hash"),
        "dependency_hashes": item.get("dependency_hashes", {}),
        "contract_hash": item.get("contract_hash"),
        "qualification_hash": item.get("qualification_hash")}
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def _block(manifest, stage, reason, signature=None):
    item = manifest["stages"][stage]
    if item["state"] != "BLOCKED":
        item["blocked_resume_state"] = item["state"]
    item.update(state="BLOCKED", blocked_reason=str(reason))
    obligation = {"stage": stage, "reason": str(reason), "issue_id": signature}
    obligations = manifest.setdefault("unresolved_obligations", [])
    if not any(x.get("stage") == stage and x.get("issue_id") == signature for x in obligations):
        obligations.append(obligation)
    manifest["status"] = "BLOCKED"


def acceptance_defects(manifest: dict, errors: list[str]) -> list[dict]:
    stages = manifest["stages"]
    result = []
    for error in errors:
        head = error.split(":", 1)[0]
        stage = head if head in stages else None
        if stage is None:
            lower = error.lower()
            mapping = [("main_figures", "figure_"), ("supplementary_figures", "figure_s")]
            for label, prefix in mapping:
                if label + "[" in lower:
                    try: stage = prefix + str(int(lower.split(label+"[")[1].split("]")[0]) + 1)
                    except ValueError: pass
            if stage is None:
                for token, owner in [("reproducibility", "analysis_reproducibility"),
                    ("literature", "literature"), ("citation", "citations"), ("bibliography", "citations"),
                    ("visual", "visual_abstract"), ("layout", "layout_compilation"),
                    ("main_pdf", "layout_compilation"), ("supplement_pdf", "layout_compilation"),
                    ("main_tex", "manuscript_text"), ("supplement_tex", "supplement"),
                    ("whole-paper", "whole_review_1")]:
                    if token in lower:
                        stage = owner; break
        genuine = any(t in error.lower() for t in ("identity mismatch", "cross-project", "skill changed",
            "frozen configuration", "outside project", "escapes project", "unresolved obligations",
            "prerequisite", "budget exhausted", "permission"))
        stage = stage if stage in stages else ("final_audit" if "final_audit" in stages else manifest["order"][-1])
        signature = issue_identity(stage, error) if manifest.get("schema_version", 1) >= 3 else hashlib.sha256((stage + "\n" + error).encode()).hexdigest()
        result.append({"id": signature, "stage": stage, "severity": "CRITICAL" if genuine else "MAJOR",
                       "recoverable": not genuine, "evidence": error,
                       "affected_artifacts": stages[stage]["artifacts"]})
    return result


def schedule_acceptance_repair(pipe, errors: list[str]) -> dict:
    with pipe._lock():
        m = pipe.load()
        defects = acceptance_defects(m, errors)
        m["acceptance_defects"] = defects
        counts = m.setdefault("acceptance_repair_counts", {})
        limit = m.get("research_budget", {}).get("limits", {}).get("issue_attempts", 2)
        if any(not d["recoverable"] or (limit is not None and counts.get(d["id"], 0) >= limit) for d in defects):
            if m.get("schema_version", 1) >= 3:
                for defect in defects:
                    if not defect["recoverable"] or (limit is not None and counts.get(defect["id"], 0) >= limit):
                        _block(m, defect["stage"], defect["evidence"], defect["id"])
            pipe._save(m, "acceptance_blocker", {"defects": defects})
            return {"state": "BLOCKED", "reason": "Genuine or recurring acceptance failure", "defects": defects}
        for defect in defects:
            counts[defect["id"]] = counts.get(defect["id"], 0) + 1
            name = defect["stage"]; stage = m["stages"][name]
            if m.get("execution_repair_version") == 1:
                pipe._archive_stage(stage)
            if stage["reviews"]:
                stage.setdefault("archived_reviews", []).extend(stage["reviews"])
                stage["reviews"] = []
            stage["certification"] = None; stage["state"] = "INVALIDATED"
            pipe._invalidate_descendants(m, name)
        pipe._save(m, "acceptance_repair_scheduled", {"defects": defects})
        return {"state": "REPAIR_SCHEDULED", "defects": defects}


def progress(before: dict, after: dict) -> bool:
    if before.get("schema_version", 1) >= 3:
        def substantive(m):
            result = {}
            for name, item in m.get("stages", {}).items():
                # IDs, timestamps, version counters, attempts and state churn
                # are not new evidence. Accepted decisions are substantive.
                reviews = {(x.get("verdict"), x.get("artifact_hash"), x.get("reviewer_id"))
                           for x in item.get("reviews", [])}
                result[name] = {"artifact_hash": item.get("artifact_hash"),
                    "verified": item.get("state") in {"VERIFIED", "COMPLETE"},
                    "reviews": sorted(reviews, key=str),
                    "certification_hash": (item.get("certification") or {}).get("artifact_hash")}
            return {"stages": result, "reproduction_record_hash": m.get("reproduction_record_hash"),
                    "numerical_qualification_hash": m.get("numerical_qualification_hash"),
                    "scientific_checkpoint": m.get("scientific_checkpoint_hash")}
        return substantive(before) != substantive(after)
    return (before["next_action"] != after["next_action"] or before["stages"] != after["stages"]
            or before.get("visual_abstract") != after.get("visual_abstract")
            or before.get("reproduction_record_hash") != after.get("reproduction_record_hash"))


def failure(pipe, stage: str, reason: str, retries: int) -> dict:
    """Record failures and diagnose repetition, respecting configured finite limits."""
    with pipe._lock():
        m=pipe.load(); runtime=m.setdefault("runtime", {})
        if m.get("schema_version", 1) >= 3:
            signature = issue_identity(stage, reason)
            evidence = _stage_evidence(m, stage)
            item = runtime.setdefault("issues", {}).setdefault(signature, {
                "id": signature, "stage": stage, "attempts": 0, "history": [],
                "evidence_attempts": {}, "state": "OPEN"})
            item["attempts"] += 1
            item["evidence_attempts"][evidence] = item["evidence_attempts"].get(evidence, 0) + 1
            item["history"].append({"reason": reason, "evidence_hash": evidence,
                "attempt": item["attempts"]})
            limit = m.get("research_budget", {}).get("limits", {}).get("issue_attempts", 5)
            item.update(reason=reason, evidence_hash=evidence, limit=limit)
            if limit is not None and item["attempts"] >= limit:
                item["state"] = "BLOCKED"
                runtime["recovery"] = None
                _block(m, stage, reason, signature)
                pipe._save(m, "recovery_exhausted", item)
                return {"state": "BLOCKED", "stage": stage, "reason": reason,
                    "issue_id": signature, "attempts": item["attempts"], "limit": limit}
            repeated = item["evidence_attempts"][evidence] > max(0, retries)
            item["state"] = "DIAGNOSIS_REQUIRED" if repeated else "RETRY"
            if repeated:
                runtime["recovery"] = {"stage": stage, "signature": signature,
                    "reason": reason, "evidence_hash": evidence, "round": item["attempts"]}
            pipe._save(m, "runtime_failure", item)
            return {"state": "RECOVERING" if repeated else "RETRY", "stage": stage,
                "issue_id": signature, "attempts": item["attempts"], "limit": limit,
                "backoff_seconds": min(60, 2 ** min(item["attempts"], 6))}
        signature=hashlib.sha256((stage+":"+reason).encode()).hexdigest()
        item=runtime.setdefault("failures", {}).setdefault(signature, {"count":0,"rounds":0,"stage":stage,"reason":reason})
        item["count"] += 1
        pending = runtime.get("recovery")
        if pending and pending["signature"] == signature:
            item["rounds"] += 1
            runtime["recovery"] = None
            if item["rounds"] >= 2:
                s=m["stages"][stage]; s["blocked_resume_state"]=s["state"]
                s["state"]="BLOCKED"; s["blocked_reason"]=reason
                m["unresolved_obligations"].append({"stage":stage,"reason":reason})
                pipe._save(m,"recovery_exhausted",item)
                return {"state":"BLOCKED","stage":stage,"reason":reason}
        if item["count"] > retries:
            runtime["recovery"]={"stage":stage,"signature":signature,"reason":reason,"round":item["rounds"]+1}
        pipe._save(m,"runtime_failure",item)
        return {"state":"RECOVERING" if runtime.get("recovery") else "RETRY", "stage":stage,
                "backoff_seconds": min(60, 2**min(item["count"],6))}


def checkpoint_progress(pipe):
    with pipe._lock():
        m=pipe.load(); runtime=m.setdefault("runtime", {})
        if m.get("schema_version", 1) >= 3:
            pending = runtime.get("recovery")
            if pending and pending.get("evidence_hash") != _stage_evidence(m, pending["stage"]):
                runtime["recovery"] = None
                runtime["issues"][pending["signature"]]["state"] = "EVIDENCE_CHANGED"
            # Cumulative attempts and unchanged-evidence counts survive every
            # progress checkpoint, including unrelated stage progress.
            from datetime import datetime, timezone
            runtime["last_meaningful_progress"] = datetime.now(timezone.utc).isoformat()
            pipe._save(m, "runtime_progress", {"attempts_retained": True})
            return
        runtime["recovery"]=None
        # Real artifact/review progress resets consecutive retries, not recorded diagnostic budgets.
        for item in runtime.setdefault("failures", {}).values(): item["count"]=0
        from datetime import datetime, timezone
        runtime["last_meaningful_progress"] = datetime.now(timezone.utc).isoformat()
        pipe._save(m,"runtime_progress",{})


def control(pipe, action: str):
    with pipe._lock():
        m=pipe.load(); c=m.setdefault("control",{})
        if action == "pause": c["paused"]=True
        elif action == "cancel": c["cancelled"]=True
        elif action == "continue": c["paused"]=False; c["cancelled"]=False
        else: raise ValueError("Unknown control action")
        pipe._save(m,"control_"+action,{})
    return c
