"""Persistent research-run limits. These never govern skill construction.

Calls are charged before dispatch and survive failed calls, resume and branches.
Token totals describe host-reported usage; they are not account quota estimates.
"""
from __future__ import annotations

from datetime import datetime, timezone
import time
from .core import PipelineError


LIMIT_KEYS = ("wall_seconds", "calls", "stage_calls", "issue_attempts", "branches",
              "tokens", "visual_generation_attempts", "visual_reconstruction_attempts")
DEFAULTS = {**dict.fromkeys(LIMIT_KEYS),
            "unknown_usage_policy": "calls_and_wall", "warning_fraction": 0.8}


def initialize(manifest, config=None):
    limits = {**DEFAULTS, **(config or {})}
    for key in LIMIT_KEYS:
        if limits[key] is not None and (type(limits[key]) is not int or limits[key] < 1):
            raise PipelineError(f"research_budget.{key} must be a positive integer or null")
    if limits["unknown_usage_policy"] not in {"block", "calls_and_wall"}:
        raise PipelineError("unknown_usage_policy must be block or calls_and_wall")
    if not 0 < limits["warning_fraction"] < 1:
        raise PipelineError("warning_fraction must be between zero and one")
    manifest["research_budget"] = {"limits": limits, "started_at": None, "calls": {},
        "usage": {"input_tokens": 0, "cached_input_tokens": 0, "output_tokens": 0,
                  "reasoning_tokens": 0, "unreported_calls": 0}, "extensions": []}
    return manifest["research_budget"]


def check(manifest, *, stage=None, now=None):
    budget = manifest.get("research_budget")
    if not budget:
        return {"state": "LEGACY_UNMEASURED", "reasons": ["No V3 research budget"]}
    limits, calls, usage = budget["limits"], budget["calls"], budget["usage"]
    elapsed = 0 if budget["started_at"] is None else max(0, (time.time() if now is None else now)-budget["started_at"])
    measured = usage["input_tokens"] + usage["output_tokens"]
    reasons, warnings = [], []
    values = [("calls", len(calls)), ("wall_seconds", elapsed)]
    if stage:
        values.append(("stage_calls", sum(x["stage"] == stage for x in calls.values())))
    if limits["tokens"] is not None:
        values.append(("tokens", measured))
        if usage["unreported_calls"] and limits["unknown_usage_policy"] == "block":
            reasons.append("Token usage missing; reconcile host usage before further model work")
    for key, value in values:
        if limits[key] is None:
            continue
        if value >= limits[key]: reasons.append(f"Research {key} budget exhausted")
        elif value >= limits[key]*limits["warning_fraction"]: warnings.append(f"Research {key} budget approaching limit")
    return {"state": "RESOURCE_LIMIT" if reasons else "READY", "reasons": reasons,
        "warnings": warnings, "elapsed_seconds": elapsed, "calls_used": len(calls),
        "limits": limits, "usage": usage, "total_reported_tokens": measured,
        "token_enforcement": ("UNLIMITED" if limits["tokens"] is None else
            "MEASURED_BETWEEN_CALLS" if not usage["unreported_calls"] else
            "MISSING_USAGE_BLOCKED" if limits["unknown_usage_policy"] == "block" else
            "PARTIAL_USAGE_CONFIGURED_LIMITS_ENFORCED")}


def _dispatch_reasons(manifest, stage, already_reserved=False):
    status=check(manifest,stage=stage)
    reasons=status["reasons"]
    if already_reserved:
        reasons=[r for r in reasons if r not in {"Research calls budget exhausted","Research stage_calls budget exhausted"}]
    return reasons


def dispatch_check(manifest, task_ids):
    budget=manifest["research_budget"]
    for task_id in task_ids:
        entry=budget["calls"].get(task_id)
        if not entry or entry["state"]!="RESERVED" or task_id in manifest.get("native_tasks",{}):
            raise PipelineError("Consumed task cannot be dispatched again")
        reasons=_dispatch_reasons(manifest,entry["stage"],True)
        if reasons: raise PipelineError("; ".join(reasons))


def reserve_many(pipe, requests):
    """One atomic pre-dispatch reservation for a producer or reviewer group."""
    with pipe._lock():
        m=pipe.load()
        if m.get("schema_version",1)<3: raise PipelineError("V3 budget requires a new V3 run")
        if m.get("control",{}).get("paused") or m.get("control",{}).get("cancelled"):
            raise PipelineError("Run is paused or cancelled")
        budget=m["research_budget"]; result=[]; new=[]
        for request in requests:
            task_id=request["task_id"]; stage=request["stage"]; kind=request.get("kind","worker")
            estimate=request.get("tokens_estimate")
            if not isinstance(task_id,str) or not task_id or kind not in {"worker","review","diagnostic","editorial"}:
                raise PipelineError("Task id and valid call kind required")
            pipe._stage(m,stage)
            prior=budget["calls"].get(task_id)
            if prior:
                if prior["stage"]!=stage or prior["kind"]!=kind: raise PipelineError("Reservation ownership mismatch")
                dispatch_check(m,[task_id]); result.append(prior); continue
            reasons=_dispatch_reasons(m,stage)
            if reasons: raise PipelineError("; ".join(reasons))
            if estimate is not None and (type(estimate) is not int or estimate<0): raise PipelineError("Token estimate must be nonnegative")
            limit=budget["limits"]["tokens"]
            if limit is not None and estimate is not None:
                pending=sum(x.get("tokens_estimate") or 0 for x in budget["calls"].values() if x["state"]=="RESERVED")
                if check(m)["total_reported_tokens"]+pending+estimate>limit: raise PipelineError("Estimated dispatch would exceed token budget")
            budget["started_at"]=budget["started_at"] or time.time()
            entry={"task_id":task_id,"stage":stage,"kind":kind,"state":"RESERVED","tokens_estimate":estimate,
                   "reserved_at":datetime.now(timezone.utc).isoformat()}
            budget["calls"][task_id]=entry; result.append(entry); new.append(entry)
        if new: pipe._save(m,"research_calls_reserved",{"calls":new})
        return result


def reserve(pipe, task_id, stage, kind="worker", tokens_estimate=None):
    return reserve_many(pipe,[{"task_id":task_id,"stage":stage,"kind":kind,"tokens_estimate":tokens_estimate}])[0]


def settle(pipe, task_id, usage=None):
    with pipe._lock():
        m = pipe.load()
        try: entry = m["research_budget"]["calls"][task_id]
        except KeyError as exc: raise PipelineError("Reserve call before recording usage") from exc
        if entry["state"] == "SETTLED":
            if entry["usage"] != usage: raise PipelineError("Usage already settled differently")
            return entry
        counters = m["research_budget"]["usage"]
        if usage is None:
            counters["unreported_calls"] += 1
        else:
            if not isinstance(usage, dict): raise PipelineError("Usage must be host-reported mapping or null")
            required = {"input_tokens", "output_tokens"}
            if not required.issubset(usage): raise PipelineError("Actual input and output counts required")
            for key in ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens"):
                val = usage.get(key, 0)
                if type(val) is not int or val < 0: raise PipelineError("Invalid host usage count")
            if usage.get("cached_input_tokens", 0) > usage["input_tokens"]: raise PipelineError("Cached input exceeds total input")
            # Reasoning is a subset of output when the host reports it that way.
            for key in ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_tokens"):
                counters[key] += usage.get(key, 0)
        entry.update(state="SETTLED", usage=usage)
        pipe._save(m, "research_call_settled", entry)
        return entry


def extend(pipe, limits, authorization):
    """Persist an explicitly authorized increase; never reset counters."""
    if not authorization or not isinstance(authorization, str): raise PipelineError("Human authorization evidence required")
    with pipe._lock():
        m = pipe.load(); budget = m["research_budget"]
        candidate = {**budget["limits"], **limits}
        scratch = {}; initialize(scratch, candidate)
        for key, val in limits.items():
            old = budget["limits"].get(key)
            if key not in LIMIT_KEYS or (val is not None and (old is None or val < old)):
                raise PipelineError("Explicit extensions may only increase limits or remove them with null")
        budget["extensions"].append({"changes": limits, "authorization": authorization,
                                     "at": datetime.now(timezone.utc).isoformat()})
        budget["limits"] = candidate
        pipe._save(m, "research_budget_extended", budget["extensions"][-1])
        return check(m)
