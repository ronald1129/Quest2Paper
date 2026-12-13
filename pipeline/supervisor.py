"""Local, authenticated Codex CLI turn supervisor.

The worker must call scripts/run_pipeline.py to commit outputs and reports.
The supervisor only runs supported `codex exec` / `codex exec resume` commands,
checks manifest progress after each turn, and persists session identity.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
from typing import Any

from .core import Pipeline, PipelineError
from .dependencies import apply_runtime_paths


def _session_id(stdout: str) -> str | None:
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("type") in {"thread.started", "thread.resumed"}:
            value = event.get("thread_id") or event.get("session_id")
            if isinstance(value, str) and value:
                return value
    return None


def _prompt(action: dict[str, str], script: Path, run: Path,
            python_executable: str | None = None) -> str:
    package = script.parents[1]
    stage = action["stage"]
    stored = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    if stored.get("execution_repair_version") == 1:
        return _compact_prompt(action, script, run, stored, python_executable)
    legacy = "figure_1_concept" in stored["stages"] and "visual_abstract" not in stored["stages"]
    role = (
        "rpp_v3_literature" if stage in {"literature", "citations"} else
        "rpp_v3_mathematician" if stage == "mathematics" else
        "rpp_v3_statistics" if stage in {"analysis_reproducibility", "results_claims"} else
        "rpp_v3_editable_figure" if stage == "visual_abstract" else
        "rpp_v3_figures" if stage == "visual_abstract_concept" else
        "rpp_v3_figures" if stage.startswith("figure_") else
        "rpp_v3_latex" if stage in {"draft_layout_compilation", "layout_compilation"} else
        "rpp_v3_manuscript" if stage in {"manuscript_text", "supplement"} else
        "rpp_v3_science_reviewer" if stage.startswith("whole_review_") or stage == "draft_approval" else
        "rpp_v3_final_auditor" if stage == "final_audit" else "rpp_v3_methodology"
    )
    if legacy and stage == "figure_1":
        role = "rpp_v3_editable_figure"
    if action["action"].startswith("review_"):
        role = ("rpp_v3_science_reviewer" if action["action"] == "review_1" else
                "rpp_v3_math_reviewer" if action["action"] == "review_2" else
                "rpp_v3_repro_reviewer")
    if action["action"] == "certify_final_hash":
        role = "rpp_v3_final_auditor"
    visual_instructions = (
        f" Read {package / 'references' / 'visual-abstract-workflow.md'} and the analyst, writer, generator and reviewer templates under references/visual-abstract/. "
        "For visual_abstract_concept use a fresh rpp_v3_figures analyst to OPEN actual external example images and analyze the certified paper, "
        "then a DISTINCT fresh rpp_v3_manuscript prompt writer to create the composition brief, prompt and rubric. "
        "Record handoffs and reserve each attempt BEFORE native image generation using the visual checkpoint commands. "
        "A cached candidate is not a new attempt or approval. Respect lifetime 4+4 generation and 3-per-reference reconstruction limits. "
        "For visual review_1/2/3 the existing reviewer roles assess scientific fidelity/clarity/visual quality respectively, "
        "including current candidate_hash, packet_hash, review_domain, final_size_inspection and requirement_checks. "
        "After any correction repeat all three passes on the same final hash. No caption or number; editable SVG master, no PPTX. "
        if not legacy and (stage in {"visual_abstract_concept", "visual_abstract", "draft_approval", "draft_layout_compilation", "layout_compilation"} or stage.startswith("whole_review_")) else ""
    )
    command = f'"{python_executable or sys.executable}" "{script}" --run "{run}"'
    return (
        "Continue the research-paper-pipeline run autonomously. " + visual_instructions + " The persistent "
        f"manifest at {run / 'manifest.json'} is authoritative. Read "
        f"{run / 'preflight.json'} to locate and read the initial project.yaml. "
        "Inspect every path named in project.yaml, including an initial draft "
        "under additional_material when supplied. Treat the draft as prior "
        "author text whose claims must be checked against source data. "
        f"Also read {package / 'SKILL.md'}, {package / 'README.md'}, "
        f"{package / 'references' / 'stage-contracts.md'}, "
        f"{package / 'references' / 'figure-production-prompt.md'}, "
        f"{package / 'references' / 'mathematician-agent-prompt.md'}, and "
        f"{package / 'references' / 'paper-style-prompt.txt'} as relevant to "
        f"stage={stage}, action={action['action']}. "
        "Inspect the installed project .codex/agents TOML definitions and use "
        f"the native {role} agent for stage execution. For review actions, "
        "delegate to a fresh independent reviewer context; whole-paper review "
        "pass 2 and draft_approval pass 2 must be a fresh mathematician. Exchange actual files. "
        + ("draft_layout_compilation excludes the visual abstract and uses immutable draft outputs; final layout creates separate outputs. "
           "Each whole-paper review must identify visual_abstract_hash and inspect the integrated SVG, exports and abstract placement. " if not legacy else "Keep the stored legacy Figure 1/PPTX/caption contract; do not migrate this run. ") +
        "A review report JSON must include stage, review_number, reviewer_id, "
        "reviewer_role, context_id, artifact_hash, findings with severity and "
        "issue, verdict PASS or FAIL, and concrete evidence. The final hash "
        "certifier must be another independent context with "
        "certifies_final_hash:true. Do not fabricate evidence or reports. "
        f"Update state using `{command} submit|review|certify` with the "
        "documented arguments. Complete the current deterministic action, "
        "then end the turn so this local supervisor can inspect state and resume."
    )


def ready_actions(manifest):
    """Only concurrent producers with verified dependencies and separate ownership."""
    first = manifest.get("next_action")
    if not first: return []
    owned = {t["stage"] for t in manifest.get("workers", {}).values()
             if t["kind"] == "producer" and t["state"] in {"RUNNING", "UNCONFIRMED"}}
    if owned:
        return [{"stage": first["stage"], "action": "reconcile_workers"}]
    if first["action"] not in {"execute", "revise_1", "revise_2", "revise_3"}:
        return [first]  # One review batch already occupies three worker contexts.
    count = manifest.get("execution", {}).get("max_parallel_stages", 2)
    actions = [first]
    for name in manifest["order"]:
        s = manifest["stages"][name]
        if name == first["stage"] or s["state"] not in {"PENDING", "INVALIDATED"}: continue
        if all(manifest["stages"][d]["state"] == "VERIFIED" for d in s["dependencies"]):
            actions.append({"stage": name, "action": "execute"})
        if len(actions) >= count: break
    return actions[:count]


def _compact_prompt(action, script, run, manifest, python_executable):
    package = script.parents[1]
    actions = ready_actions(manifest)
    preflight_path = run / "preflight.json"
    config_path = json.loads(preflight_path.read_text(encoding="utf-8")).get("config_path") if preflight_path.is_file() else None
    # Immutable manifests remain authoritative; this is a small per-turn dispatch packet.
    packet = {"project_id": manifest["project_id"], "run_id": manifest["run_id"],
              "project_dir": manifest["project_dir"], "preflight_path": str(preflight_path), "config_path": config_path,
              "execution_mode": manifest.get("execution", {}).get("mode", "foreground"),
              "actions": [{**a, "phase": manifest["stages"][a["stage"]]["phase"],
                  "producer_role": _producer_role(a["stage"]),
                  "artifact_hash": manifest["stages"][a["stage"]].get("artifact_hash"),
                  "review_packet": manifest["stages"][a["stage"]].get("review_packet"),
                  "dependencies": {d: manifest["stages"][d]["artifacts"]
                                   for d in manifest["stages"][a["stage"]]["dependencies"]}}
                  for a in actions], "acceptance_defects": manifest.get("acceptance_defects", []),
              "unconfirmed_workers": [t for t in manifest.get("workers", {}).values() if t["state"] == "UNCONFIRMED"]}
    packet_path = run / "dispatch-packet.json"
    packet_path.write_text(json.dumps(packet, indent=2) + "\n", encoding="utf-8")
    command = f'"{python_executable or sys.executable}" "{script}" --run "{run}"'
    return (
        f"Coordinate only the bounded actions in {packet_path}. Project {manifest['project_id']}, run {manifest['run_id']}. "
        f"Read the packet, the applicable sections of {package / 'references/stage-contracts.md'}, "
        f"and {package / 'references/execution-repair.md'}. Read other references only when the task needs them. "
        "The manifest is authoritative; avoid reloading unrelated history or all source materials. "
        "Use native specialist roles from project .codex/agents, fresh contexts, actual file handoffs. "
        "Delegate independent eligible producer actions concurrently, each owning a distinct stage output directory. "
        "Never launch two producers for one stage or edit a submitted artifact while reviews run. "
        "For review_batch spawn THREE fresh independent reviewers concurrently against the SAME frozen packet: "
        "review 1 scientific fidelity, review 2 mathematics, review 3 reproducibility as relevant. "
        "For visual_abstract_concept and visual_abstract use their REQUIRED domains: pass 1 scientific_fidelity, "
        "pass 2 clarity, pass 3 visual_quality, with final-size inspection and all visual contract fields. "
        "Review 2 of draft_approval and whole_review_* must have reviewer_role mathematician. "
        "Reviewers only read submitted inputs; write their reports separately. Each report includes project_id, "
        "run_id, stage, review_number, reviewer_id, reviewer_role, context_id, artifact_hash, artifact_version, "
        "review_packet_hash, verdict, findings, evidence plus stage-specific required fields. "
        "Collect all three findings before one consolidated producer revision. Use review-batch to commit atomically. "
        "Do not manufacture reviewer identities, receipts or findings. A certifier is a fourth independent context. "
        "For production prepare-handoff generates hashes; submit validates them and freezes the review version. "
        "Set task-state with real native agent/context IDs at dispatch and completion; do not infer progress from polling. "
        "Wait for completion events with a bounded long wait, report a meaningful change at least every 60 seconds, "
        "and avoid repeated short status polling. Heavy simulations use the configured remote server. "
        "Keep skill and shared dependencies read-only; paper outputs and temporary files stay inside this project. "
        "During input_provenance read runtime-readiness.json and perform the actual native sandbox readability challenge "
        "and agent discovery verification BEFORE submitting provenance. Host checks are not sandbox proof. "
        "Visual abstract stages follow visual-abstract-workflow.md and ai-figure-design-integration.md, retain lifetime "
        "4+4 generation and 3 reconstruction per reference budgets. Generate only after certified draft approval; "
        "redraw only certified artwork. Six main and five supplementary figures remain separate. "
        "Preserve three current-version PASS reviews plus independent certification per stage and all three whole-paper cycles. "
        f"State commits: {command} prepare-handoff|submit|review-batch|certify|task-state (see --help). "
        "After this dispatch group commits end the turn so the deterministic supervisor advances. "
        "No intermediate questions or premature completion claims. Check cancellation before every delegation."
        " Reconcile the native evidence for any unconfirmed_workers before redispatching their stage."
    )


def _producer_role(stage):
    if stage in {"literature", "citations"}: return "rpp_v3_literature"
    if stage == "mathematics": return "rpp_v3_mathematician"
    if stage in {"analysis_reproducibility", "results_claims"}: return "rpp_v3_statistics"
    if stage == "visual_abstract": return "rpp_v3_editable_figure"
    if stage == "visual_abstract_concept" or stage.startswith("figure_"): return "rpp_v3_figures"
    if stage in {"draft_layout_compilation", "layout_compilation"}: return "rpp_v3_latex"
    if stage in {"manuscript_text", "supplement"}: return "rpp_v3_manuscript"
    if stage.startswith("whole_review_") or stage == "draft_approval": return "rpp_v3_science_reviewer"
    if stage == "final_audit": return "rpp_v3_final_auditor"
    return "rpp_v3_methodology"


def _supervise_legacy(run: str | Path, script: str | Path, *, max_turns: int = 200,
              retries: int = 3, timeout_seconds: int = 3600,
              codex_executable: str | None = None,
              sandbox: str | None = None) -> dict[str, Any]:
    pipeline = Pipeline(run)
    bootstrap_report = apply_runtime_paths(pipeline.root)
    python_executable = (bootstrap_report or {}).get("python_executable") or sys.executable
    script_path = Path(script).resolve()
    executable = codex_executable or shutil.which("codex")
    if not executable:
        raise PipelineError("Codex CLI unavailable")
    if max_turns < 1 or retries < 0 or timeout_seconds < 1:
        raise PipelineError("Invalid supervisor limits")
    if sandbox not in {None, "read-only", "workspace-write", "danger-full-access"}:
        raise PipelineError("Invalid Codex sandbox mode")
    log_dir = pipeline.root / "codex_turns"
    log_dir.mkdir(exist_ok=True)
    prior_numbers = [int(p.name[5:9]) for p in log_dir.glob("turn-*.stdout.jsonl")
                     if len(p.name) >= 9 and p.name[5:9].isdigit()]
    first_log_number = max(prior_numbers, default=0) + 1
    stagnant = 0
    for turn in range(1, max_turns + 1):
        before = pipeline.load()
        if before["project_state"] == "COMPLETE":
            errors = pipeline.acceptance_errors()
            if errors:
                return {"state": "BLOCKED", "reason": "Completed package changed: " + "; ".join(errors)}
            return {"state": "COMPLETE", "turns": turn - 1}
        action = before["next_action"]
        if action is None:
            return {"state": before["project_state"], "turns": turn - 1}
        if action["action"] == "resolve_blocker":
            return {"state": "BLOCKED", "stage": action["stage"], "reason": before["stages"][action["stage"]]["blocked_reason"]}
        if action["action"] == "audit_acceptance":
            try:
                pipeline.complete()
                return {"state": "COMPLETE", "turns": turn - 1}
            except PipelineError as exc:
                return {"state": "BLOCKED", "reason": str(exc)}
        if before["stages"][action["stage"]]["state"] == "INTERRUPTED":
            pipeline.resume_interrupted(action["stage"])
            before = pipeline.load()
            action = before["next_action"]
        session = before["sessions"].get("coordinator")
        prompt = _prompt(action, script_path, pipeline.root, python_executable)
        prefix = [executable, "-a", "never"]
        if sandbox:
            prefix.extend(["-s", sandbox])
        if session:
            command = prefix + ["exec", "resume", "--json", "--skip-git-repo-check", session, "-"]
        else:
            command = prefix + ["exec", "--json", "--skip-git-repo-check", "-C", before["project_dir"], "-"]
        try:
            result = subprocess.run(command, input=prompt, capture_output=True,
                                    text=True, encoding="utf-8", errors="replace",
                                    timeout=timeout_seconds, check=False)
        except subprocess.TimeoutExpired as exc:
            partial = exc.stdout or b""
            if isinstance(partial, bytes):
                partial = partial.decode("utf-8", errors="replace")
            thread = _session_id(partial)
            if thread and thread != session:
                pipeline.record_session("coordinator", thread)
            pipeline.mark_interrupted(action["stage"], "Codex turn timed out")
            stagnant += 1
            if stagnant > retries:
                pipeline.mark_blocked(action["stage"], "Repeated Codex turn timeout; resume after diagnosing host/runtime")
                return {"state": "BLOCKED", "stage": action["stage"]}
            continue
        log_number = first_log_number + turn - 1
        (log_dir / f"turn-{log_number:04d}.stdout.jsonl").write_text(result.stdout, encoding="utf-8")
        (log_dir / f"turn-{log_number:04d}.stderr.txt").write_text(result.stderr, encoding="utf-8")
        thread = _session_id(result.stdout)
        if thread and thread != session:
            pipeline.record_session("coordinator", thread)
        after = pipeline.load()
        # Ignore bookkeeping session ID and journal changes: a real stage
        # transition or artifact/review change is required for progress.
        progressed = after["next_action"] != before["next_action"] or any(
            after["stages"][name] != before["stages"][name] for name in before["order"]
        ) or (action["stage"] in {"visual_abstract_concept", "visual_abstract"}
              and after.get("visual_abstract") != before.get("visual_abstract"))
        if result.returncode == 0 and progressed:
            stagnant = 0
        else:
            stagnant += 1
            if stagnant > retries:
                reason = f"No stage progress after {stagnant} Codex attempts; last exit={result.returncode}"
                pipeline.mark_blocked(action["stage"], reason)
                return {"state": "BLOCKED", "stage": action["stage"], "reason": reason}
        time.sleep(0.1)
    action = pipeline.next_action()
    if action and action["stage"] != "project":
        pipeline.mark_interrupted(action["stage"], "Supervisor turn limit reached; resume with same run directory")
    return {"state": "INTERRUPTED", "turns": max_turns, "next_action": pipeline.next_action()}


def supervise(run: str | Path, script: str | Path, *, max_turns: int = 200,
              retries: int = 3, timeout_seconds: int = 3600,
              codex_executable: str | None = None, sandbox: str | None = None,
              max_batches: int | None = None) -> dict[str, Any]:
    from .isolation import file_lock, isolation_errors, runtime_env
    pipeline = Pipeline(run)
    manifest = pipeline.load()
    if max_turns < 1 or retries < 0 or timeout_seconds < 1 or (max_batches is not None and max_batches < 1):
        raise PipelineError("Invalid supervisor limits")
    if manifest.get("schema_version",1) >= 3:
        if manifest.get("execution",{}).get("mode","foreground")=="foreground":
            from .foreground import packet
            return packet(pipeline)
        if manifest.get("execution",{}).get("unattended_authorized") is not True:
            raise PipelineError("Unattended execution requires explicit authorization")
        with file_lock(pipeline.root / ".supervisor.lock"):
            return _supervise_v3(pipeline,Path(script).resolve(),timeout_seconds,codex_executable,max_batches)
    if manifest.get("schema_version", 1) < 3:
        raise PipelineError("Historical runs remain read-only in V3; resume them using their frozen original skill")
    if sandbox not in {None, "workspace-write"}:
        raise PipelineError("Isolated unattended execution requires workspace-write sandbox")
    if manifest.get("execution", {}).get("restart_required", not manifest.get("execution_repair_version")):
        watchdog_path = pipeline.root / "watchdog.json"
        if not watchdog_path.is_file():
            raise PipelineError("Register watchdog before unattended supervision, or configure restart_required:false for foreground execution")
        watchdog = json.loads(watchdog_path.read_text())
        if (watchdog.get("registered") is not True or watchdog.get("project_id") != manifest["project_id"]
                or watchdog.get("run_id") != manifest["run_id"]):
            raise PipelineError("Watchdog registration missing or belongs to another run")
    if max_turns < 1 or retries < 0 or timeout_seconds < 1 or (max_batches is not None and max_batches < 1):
        raise PipelineError("Invalid supervisor limits")
    with file_lock(pipeline.root / ".supervisor.lock"):
        if manifest.get("execution_repair_version") == 1 and not manifest.get("control", {}).get("cancelled") and not manifest.get("control", {}).get("paused") and manifest["project_state"] != "COMPLETE":
            from .readiness import runtime_readiness
            readiness = runtime_readiness(pipeline, codex_executable)
            if not readiness["ok"]:
                return {"state": "BLOCKED", "reason": "; ".join(readiness["errors"]), "readiness_report": str(pipeline.root / "runtime-readiness.json")}
        return _supervise_isolated(pipeline, Path(script).resolve(), max_turns, retries,
                                   timeout_seconds, codex_executable, max_batches)


def _supervise_isolated(pipeline, script, max_turns, retries, timeout_seconds, executable, max_batches):
    from .isolation import isolation_errors, runtime_env, contained
    from .recovery import schedule_acceptance_repair, progress, failure, checkpoint_progress
    report = apply_runtime_paths(pipeline.root)
    python = (report or {}).get("python_executable") or sys.executable
    executable = executable or (report or {}).get("codex_executable") or shutil.which("codex")
    if not executable: raise PipelineError("Codex CLI unavailable")
    logs = contained(pipeline.root, "codex_turns"); logs.mkdir(exist_ok=True)
    batches = 0
    while max_batches is None or batches < max_batches:
        batches += 1
        with pipeline._lock():
            m=pipeline.load(); rt=m["runtime"]; rt["batch"]=rt.get("batch",0)+1
            rt.setdefault("started_at", time.time())
            pipeline._save(m,"batch_started",{"batch":rt["batch"]})
        for _ in range(max_turns):
            before=pipeline.load()
            if before.get("control",{}).get("cancelled"): return {"state":"CANCELLED"}
            if before.get("control",{}).get("paused"): return {"state":"PAUSED"}
            # Accepted papers need only deterministic packaging. Exhausted model
            # budgets must not prevent it, but controls and integrity still apply.
            if before["project_state"] == "COMPLETE":
                problems = isolation_errors(before, pipeline.root)
                if problems: return {"state": "BLOCKED", "reason": "; ".join(problems)}
                errors = pipeline.acceptance_errors()
                if errors: return {"state": "BLOCKED", "reason": "Accepted package changed: " + "; ".join(errors)}
                pipeline.complete()
                return {"state": "COMPLETE", "completion_cleanup": pipeline.load().get("completion_cleanup")}
            problems=isolation_errors(before,pipeline.root)
            if problems: return {"state":"BLOCKED","reason":"; ".join(problems)}
            action=before["next_action"]
            if action and action["action"]=="audit_acceptance":
                errors=pipeline.acceptance_errors()
                if not errors:
                    pipeline.complete()  # Also resumes pending post-acceptance packaging.
                    return {"state":"COMPLETE", "completion_cleanup": pipeline.load().get("completion_cleanup")}
                repair=schedule_acceptance_repair(pipeline,errors)
                if repair["state"]=="BLOCKED": return repair
                continue
            limits=before.get("execution",{})
            if limits.get("max_runtime_seconds") and time.time()-before["runtime"]["started_at"] >= limits["max_runtime_seconds"]:
                return {"state":"RESOURCE_LIMIT","reason":"Authorized runtime exhausted"}
            if limits.get("max_total_turns") and before["runtime"]["turns"] >= limits["max_total_turns"]:
                return {"state":"RESOURCE_LIMIT","reason":"Authorized turn budget exhausted"}
            if action is None: return {"state":before["project_state"]}
            if action["action"]=="resolve_blocker":
                return {"state":"BLOCKED","stage":action["stage"],"reason":before["stages"][action["stage"]]["blocked_reason"]}
            if before["stages"][action["stage"]]["state"]=="INTERRUPTED":
                pipeline.resume_interrupted(action["stage"]); before=pipeline.load(); action=before["next_action"]
            prompt=_prompt(action,script,pipeline.root,python)
            prompt += (f" Project ID {before['project_id']}; run ID {before['run_id']}. "
                "Treat skill/dependencies as read-only. Keep all paper files inside project_dir. "
                "No intermediate questions: record routine assumptions; report genuine blockers. "
                "Every submit requires --producer-report pointing to a project-local JSON containing "
                "project_id, run_id, stage, producer_id, context_id and evidence. Every review JSON also "
                "requires project_id and run_id. All three PASS reviews must examine the final current hash. "
                "Retain generating scripts, use the redraw adapter, and never approximate quantitative evidence. ")
            if before.get("acceptance_defects"):
                prompt += " Correct these recorded acceptance defects: " + json.dumps(before["acceptance_defects"])
            recovery=before["runtime"].get("recovery")
            if recovery:
                prompt += " DIAGNOSE AND RECOVER: " + json.dumps(recovery) + " Use a fresh diagnostic agent, preserve checkpoints, fix the root cause, then complete the due action."
            session=before["sessions"].get("coordinator")
            if session:
                binding=before["session_bindings"].get("coordinator",{})
                if binding.get("session_id")!=session or binding.get("run_id")!=before["run_id"] or binding.get("project_id")!=before["project_id"]:
                    return {"state":"BLOCKED","reason":"Cross-project/run session mismatch"}
            prefix=[executable,"-a","never","-s","workspace-write","-C",before["project_dir"]]
            command=prefix+["exec","resume","--json","--skip-git-repo-check",session,"-"] if session else prefix+["exec","--json","--skip-git-repo-check","-"]
            with pipeline._lock():
                m=pipeline.load();m["runtime"]["turns"]+=1;number=m["runtime"]["turns"]
                pipeline._save(m,"turn_started",{"turn":number,"stage":action["stage"]})
            stdout=stderr="";reason=None
            try:
                result=subprocess.run(command,input=prompt,cwd=before["project_dir"],capture_output=True,
                    text=True,encoding="utf-8",errors="replace",timeout=timeout_seconds,check=False,
                    env=runtime_env(Path(before["project_dir"])))
                stdout=result.stdout;stderr=result.stderr
                if result.returncode!=0: reason="codex_nonzero_exit"
            except subprocess.TimeoutExpired as exc:
                stdout=exc.stdout or "";stderr=exc.stderr or ""
                if isinstance(stdout,bytes): stdout=stdout.decode("utf-8",errors="replace")
                if isinstance(stderr,bytes): stderr=stderr.decode("utf-8",errors="replace")
                reason="codex_timeout";pipeline.mark_interrupted(action["stage"],reason)
            except OSError as exc:
                reason="codex_process_error";stderr=str(exc)
            contained(pipeline.root, logs/f"turn-{number:06d}.stdout.jsonl").write_text(stdout,encoding="utf-8")
            contained(pipeline.root, logs/f"turn-{number:06d}.stderr.txt").write_text(stderr,encoding="utf-8")
            thread=_session_id(stdout)
            if thread and thread!=session: pipeline.record_session("coordinator",thread)
            after=pipeline.load()
            if before.get("execution_repair_version") == 1:
                from .status import reconcile_tasks
                reconcile_tasks(pipeline)
            # Our timeout bookkeeping is not worker progress.
            if reason is None and progress(before,after): checkpoint_progress(pipeline)
            else:
                outcome=failure(pipeline,action["stage"],reason or "no_artifact_or_review_progress",retries)
                if outcome["state"]=="BLOCKED": return outcome
                time.sleep(outcome["backoff_seconds"])
        with pipeline._lock():
            m=pipeline.load();pipeline._save(m,"batch_checkpoint",{"batch":m["runtime"]["batch"],"continue_automatically":max_batches is None})
    return {"state":"CHECKPOINTED","batches":batches,"next_action":pipeline.next_action()}


def _supervise_v3(pipe,script,timeout_seconds,executable,max_batches):
    """Explicit opt-in only; persistent budget, compact fresh coordinator turns."""
    from .budgets import check,reserve,settle
    from .recovery import failure,progress
    from .isolation import runtime_env, isolation_errors
    import uuid
    exe=executable or shutil.which("codex")
    if not exe: raise PipelineError("Codex CLI unavailable for authorized unattended mode")
    completed=0
    while max_batches is None or completed<max_batches:
        before=pipe.load()
        if before.get("control",{}).get("paused"): return {"state":"PAUSED"}
        if before.get("control",{}).get("cancelled"): return {"state":"CANCELLED"}
        issues=isolation_errors(before,pipe.root)
        if issues:
            action=pipe.next_action()
            if action and action["stage"]!="project": pipe.mark_blocked(action["stage"],"; ".join(issues))
            return {"state":"BLOCKED","reason":"; ".join(issues)}
        action=pipe.next_action()
        if action is None: return {"state":before["project_state"]}
        if action["action"]=="resolve_blocker": return {"state":"BLOCKED","next_action":action}
        if action["action"]=="repair_final_review":
            return {"state":"ACTION_REQUIRED","next_action":action}
        if action["stage"]=="project":
            if action["action"]=="close_report":
                pipe.complete(); return {"state":pipe.load()["project_state"]}
            if action["action"] in {"record_research_contracts","resolve_core_readiness"}:
                return {"state":"ACTION_REQUIRED","next_action":action,"core_readiness":pipe.core_readiness()}
            errors=pipe.acceptance_errors()
            if not errors: pipe.complete(); return {"state":pipe.load()["project_state"]}
            return {"state":"BLOCKED","acceptance_errors":errors}
        budget=check(before,stage=action["stage"])
        if budget["state"]!="READY": return budget
        call_id="coordinator-"+uuid.uuid4().hex
        reserve(pipe,call_id,action["stage"])
        packet={"project_id":before["project_id"],"run_id":before["run_id"],"next_action":action,
                "stage":before["stages"][action["stage"]],"budget":budget}
        path=pipe.root/"unattended-task.json"; path.write_text(json.dumps(packet,indent=2),encoding="utf-8")
        prompt=(f"Perform only the action in {path}. Read {script.parents[1]/'SKILL.md'} and task references. "
                f"Use {script} --run {pipe.root} for commits. Reserve child calls with dispatch/native receipts. "
                "Use fresh native reviewers according to reviews_required, no nested coordinator loops, "
                "preserve failures and evidence; stop on blocker. Record host usage or unavailable. "
                "End this turn once this action commits. No historical run or input regeneration.")
        command=[exe,"-a","never","-s","workspace-write","-C",before["project_dir"],"exec","--json","--skip-git-repo-check","-"]
        remaining=max(1,budget["limits"]["wall_seconds"]-budget["elapsed_seconds"])
        try:
            result=run_bounded_process(command,prompt,Path(before["project_dir"]),runtime_env(Path(before["project_dir"])),
                        min(timeout_seconds,remaining),lambda:pipe.load().get("control",{}))
        except (OSError,ValueError,PipelineError) as exc:
            result={"returncode":-1,"stdout":"","stderr":type(exc).__name__+": "+str(exc),"stop_reason":None}
        log=pipe.root/(call_id+".jsonl"); log.write_text(result["stdout"],encoding="utf-8")
        (pipe.root/(call_id+".stderr.txt")).write_text(result["stderr"],encoding="utf-8")
        usage=None
        for line in result["stdout"].splitlines():
            try:
                event=json.loads(line)
                if event.get("type")=="turn.completed": usage=event.get("usage")
            except ValueError: pass
        settle(pipe,call_id,usage)
        completed+=1
        if result["stop_reason"]:
            pipe.mark_interrupted(action["stage"],result["stop_reason"])
            return {"state":"INTERRUPTED","reason":result["stop_reason"],"log":str(log)}
        if result["returncode"]!=0 or not progress(before,pipe.load()):
            outcome=failure(pipe,action["stage"],"codex_nonzero_exit" if result["returncode"] else "no_artifact_or_review_progress",3)
            if outcome["state"]=="BLOCKED": return outcome
    return {"state":"CHECKPOINTED","batches":completed,"next_action":pipe.next_action()}


def run_bounded_process(command,prompt,cwd,environment,timeout_seconds,control):
    """Drain streams concurrently; terminate the owned process tree on control."""
    import threading
    import os
    import signal
    if timeout_seconds<=0: raise PipelineError("Finite positive process timeout required")
    options={"creationflags":subprocess.CREATE_NEW_PROCESS_GROUP} if os.name=="nt" else {"start_new_session":True}
    process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
        cwd=cwd,env=environment,text=True,encoding="utf-8",errors="replace",**options)
    stdout=[]; stderr=[]
    def drain(stream,parts):
        for line in stream: parts.append(line)
    threads=[threading.Thread(target=drain,args=(process.stdout,stdout),daemon=True),
             threading.Thread(target=drain,args=(process.stderr,stderr),daemon=True)]
    for thread in threads: thread.start()
    def write_prompt():
        try: process.stdin.write(prompt); process.stdin.close()
        except (OSError,ValueError) as exc: stderr.append("stdin: "+type(exc).__name__+"\n")
    writer=threading.Thread(target=write_prompt,daemon=True); writer.start()
    started=time.monotonic(); reason=None
    while process.poll() is None:
        flags=control()
        if flags.get("cancelled") or flags.get("paused") or time.monotonic()-started>=timeout_seconds:
            reason="cancelled" if flags.get("cancelled") else "paused" if flags.get("paused") else "timeout"
            if os.name=="nt": subprocess.run(["taskkill","/PID",str(process.pid),"/T","/F"],capture_output=True,check=False)
            else: os.killpg(process.pid,signal.SIGTERM)
            try: process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                if os.name!="nt": os.killpg(process.pid,signal.SIGKILL)
                else: process.kill()
            break
        time.sleep(0.2)
    process.wait()
    for thread in threads: thread.join(timeout=5)
    writer.join(timeout=1)
    return {"returncode":process.returncode,"stdout":"".join(stdout),"stderr":"".join(stderr),"stop_reason":reason}
