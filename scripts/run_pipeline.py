#!/usr/bin/env python3
"""Start, inspect, commit, and resume a research-paper-pipeline run."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
sys.dont_write_bytecode = True

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pipeline import Pipeline, PipelineError  # noqa: E402
from pipeline.preflight import validate, write_report  # noqa: E402
from pipeline.supervisor import supervise  # noqa: E402
from pipeline.reproduction import run_reproduction  # noqa: E402
from pipeline.dependencies import apply_runtime_paths, bootstrap  # noqa: E402


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True, help="Persistent run directory")
    sub = p.add_subparsers(dest="command", required=True)
    start = sub.add_parser("init", help="Preflight and initialize run")
    start.add_argument("--project", type=Path, required=True)
    start.add_argument("--config", type=Path, required=True)
    start.add_argument("--install-deps", action="store_true",
                       help="Install project Python packages and TeX before preflight without prompts")
    status = sub.add_parser("status")
    status.add_argument("--audit", action="store_true", help="Run the full expensive acceptance check")
    sub.add_parser("next")
    submit = sub.add_parser("submit")
    submit.add_argument("--stage", required=True)
    submit.add_argument("--producer-report", type=Path)
    submit.add_argument("paths", nargs="+")
    handoff = sub.add_parser("prepare-handoff", help="Generate and validate hashes before submit")
    handoff.add_argument("--stage", required=True)
    handoff.add_argument("--producer-id", required=True)
    handoff.add_argument("--context-id", required=True)
    handoff.add_argument("--evidence", required=True)
    handoff.add_argument("--output", type=Path)
    handoff.add_argument("--inputs", nargs="*", default=[])
    handoff.add_argument("--extra", type=Path, help="Project-local extra handoff fields JSON")
    handoff.add_argument("paths", nargs="+")
    batch = sub.add_parser("review-batch", help="Atomically validate the stage's required independent review reports")
    batch.add_argument("--stage", required=True)
    batch.add_argument("--reports", nargs="+", type=Path, required=True)
    worker = sub.add_parser("task-state", help="Record actual native worker identities and progress")
    worker.add_argument("--stage", required=True)
    for field in ("task-id", "agent-id", "context-id", "evidence"):
        worker.add_argument("--" + field, required=True)
    worker.add_argument("--state", choices=("RUNNING", "DONE", "FAILED", "INTERRUPTED"), required=True)
    sub.add_parser("readiness", help="Check launcher/readability without calling any model")
    cleanup = sub.add_parser("ack-heartbeat", help="Record actual Codex app cleanup receipt")
    cleanup.add_argument("--receipt", type=Path, required=True)
    for command in ("review", "certify"):
        c = sub.add_parser(command)
        c.add_argument("--stage", required=True)
        c.add_argument("--report", type=Path, required=True)
    invalidate = sub.add_parser("invalidate")
    invalidate.add_argument("--stage", required=True)
    invalidate.add_argument("--reason", required=True)
    invalidate.add_argument("--change-kind", choices=("science", "presentation"), default="science")
    blocked = sub.add_parser("block")
    blocked.add_argument("--stage", required=True)
    blocked.add_argument("--reason", required=True)
    resolve = sub.add_parser("resolve")
    resolve.add_argument("--stage", required=True)
    resolve.add_argument("--evidence", nargs="+", required=True)
    resolve.add_argument("--resolution", required=True)
    resume = sub.add_parser("resume")
    resume.add_argument("--stage", required=True)
    visual = sub.add_parser("visual", help="Checkpoint visual packet, handoffs and bounded attempts; never generates or renders")
    visual.add_argument("operation", choices=("prepare", "analyst", "writer", "reserve-generation", "reserve-reconstruction", "generation-output", "reconstruction-output"))
    visual.add_argument("--spec", help="Project-relative packet specification JSON")
    visual.add_argument("--report", help="Project-relative handoff/output report JSON")
    sub.add_parser("complete")
    export = sub.add_parser("export-svg", help="Export a project-local pure vector SVG to PDF and 300 dpi PNG")
    export.add_argument("--source", required=True)
    export.add_argument("--width-in", type=float, required=True)
    export.add_argument("--height-in", type=float, required=True)
    for name in ("pause", "cancel", "continue", "register-watchdog", "watch"):
        sub.add_parser(name)
    run = sub.add_parser("supervise")
    run.add_argument("--max-turns", type=int, default=200)
    run.add_argument("--max-batches", type=int, help="Optional authorized batch limit; default continues automatically")
    run.add_argument("--retries", type=int, default=3)
    run.add_argument("--timeout-seconds", type=int, default=3600)
    run.add_argument("--sandbox", choices=("read-only", "workspace-write", "danger-full-access"),
                     help="Native Codex sandbox; omit to use existing Codex configuration")
    repro = sub.add_parser("reproduce")
    repro.add_argument("--spec", type=Path, required=True)
    repro.add_argument("--timeout-seconds", type=int, default=3600)
    dispatch=sub.add_parser("dispatch",help="Prepare compact foreground native task packet; never launches a model")
    dispatch.add_argument("--stage")
    dispatch.add_argument("--task-id")
    dispatch.add_argument("--preview",action="store_true")
    receipt=sub.add_parser("native-receipt",help="Register actual host task receipt")
    receipt.add_argument("--receipt",type=Path,required=True)
    research=sub.add_parser("research",help="Record versioned direction, applicability, contribution, hypothesis or branch")
    research.add_argument("--kind",choices=("direction","applicability","direction_contract","method_contract","contribution_plan","contribution","hypothesis","branch","checkpoint","outcome","journal","presentation_plan","report"),required=True)
    research.add_argument("--record",type=Path,required=True)
    sub.add_parser("core-readiness")
    sub.add_parser("journal-readiness",help="Inspect official venue rules and named submission attestations")
    final_packet=sub.add_parser("final-review-packet",help="Recover a deterministic review packet from verified layout")
    final_packet.add_argument("--stage",required=True)
    final_repair=sub.add_parser("route-final-revision",help="Turn failed final review findings into source repair tasks")
    final_repair.add_argument("--stage",required=True)
    final_repair.add_argument("--affected-stages",nargs="+",required=True)
    final_repair.add_argument("--reason",required=True)
    budget=sub.add_parser("budget",help="Inspect or explicitly extend future research limits")
    budget.add_argument("--limits",type=Path)
    budget.add_argument("--authorization")
    settle=sub.add_parser("usage",help="Settle a reserved task with actual host usage or explicitly unavailable counts")
    settle.add_argument("--task-id",required=True)
    settle.add_argument("--record",type=Path)
    qualify=sub.add_parser("qualify",help="Run declared small numerical qualification cases")
    qualify.add_argument("--spec",type=Path,required=True)
    qualify.add_argument("--timeout-seconds",type=int,default=60)
    skills=sub.add_parser("skills",help="Record selected task-specific skill hashes and resulting artifacts")
    skills.add_argument("--task",required=True)
    skills.add_argument("--select",nargs="*")
    skills.add_argument("--artifacts",nargs="*")
    provider_check=sub.add_parser("provider-check",help="Inspect native Codex routing without a model call")
    provider_check.add_argument("--live",action="store_true")
    return p


def main() -> int:
    args = parser().parse_args()
    try:
        if args.command == "init":
            from pipeline.providers import profile
            import yaml
            config_path = args.config.resolve()
            if not config_path.is_file() or not config_path.is_relative_to(args.project.resolve()):
                raise PipelineError("project.yaml must exist inside the project directory")
            config_value = yaml.safe_load(config_path.read_text(encoding="utf-8"))
            if not isinstance(config_value, dict): raise PipelineError("project.yaml must be a mapping")
            profile(config_value.get("execution_profile"))
            from pipeline.isolation import validate_roots, contained
            project = validate_roots(args.project, args.run)
            if (args.run/"manifest.json").exists():
                raise PipelineError("Run already exists; inspect or resume using its original skill")
            for previous in (project/"runs").glob("*/manifest.json"):
                if json.loads(previous.read_text(encoding="utf-8")).get("schema_version",1)<3:
                    raise PipelineError("Historical project preserved; create a separate V3 project root")
            from pipeline.companions import offer
            try:
                offer()
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                raise PipelineError("Companion setup failed. Inspect scripts/setup_skills.py --check and existing destinations.") from exc
            for folder in ("inputs", "manuscript", "supplements", "figures", "literature", "reviews", "runs", "logs", ".runtime"):
                contained(project, folder).mkdir(exist_ok=True)
            from scripts.install_agents import install, destination
            install(destination("project", project, None), refresh_known=True)
            if args.install_deps:
                installed = bootstrap(args.project, args.run, install_system=True)
                if installed["status"] != "READY":
                    print(json.dumps({"bootstrap": "BLOCKED", "errors": installed["errors"],
                                      "report": str(Path(args.run).resolve() / "bootstrap.json")}, indent=2))
                    return 2
                child = subprocess.run(
                    [installed["python_executable"], str(Path(__file__).resolve()),
                     "--run", str(args.run), "init", "--project", str(args.project),
                     "--config", str(args.config)],
                    check=False, env=os.environ.copy(),
                )
                return child.returncode
            apply_runtime_paths(args.run)
            report = validate(args.project, args.config)
            if not report["ok"]:
                print(json.dumps({"preflight": "FAILED", "errors": report["errors"]}, indent=2))
                return 2
            cfg=report["config"]
            instructions=cfg.get("instructions",{})
            study_type=cfg.get("study_type","hybrid")
            direction=cfg.get("research_direction") or cfg.get("research_question") or cfg.get("hypothesis") or ""
            if isinstance(direction,dict): direction=direction.get("statement") or direction.get("scope") or ""
            options={**instructions,"applicability":"hybrid" if study_type=="theoretical-computational" else study_type,
                "direction":direction,"visual_abstract":instructions.get("visual_abstract",{}).get("enabled",True),
                "visual_generator":instructions.get("visual_abstract",{}).get("generator","imagegen"),
                "reference_target":instructions.get("literature_target",60),"deep_review_target":instructions.get("core_papers_to_examine",10),
                "research_budget":cfg.get("research_budget",{}),"execution":cfg.get("execution",{})}
            pipe = Pipeline.init(args.run, args.project, config=args.config,research_options=options, provider_options=cfg.get("execution_profile"))
            with pipe._lock():
                manifest = pipe.load()
                manifest["execution"] = report["config"].get("execution", {})
                pipe._save(manifest, "execution_configured", manifest["execution"])
            write_report(report, pipe.root / "preflight.json")
            result = {"run": str(pipe.root), "next_action": pipe.next_action(),
                      "execution_mode": pipe.load()["execution"].get("mode", "foreground"),
                      "continuation": "foreground" if pipe.load()["execution"].get("mode", "foreground") == "foreground" else "watchdog_registration_required",
                      "image_generation": "native capability check at applicable visual stage"}
        else:
            pipe = Pipeline(args.run)
            read_only=args.command in {"status","next","core-readiness","journal-readiness"} or (args.command=="budget" and args.limits is None)
            if not read_only:
                from pipeline.providers import ensure_native
                ensure_native(pipe.load())
                apply_runtime_paths(args.run)
            if not read_only and pipe.load().get("schema_version",1)<3:
                raise PipelineError("Historical runs are read-only in V3; no command may mutate or execute their project")
            if args.command == "provider-check":
                from pipeline.providers import readiness
                result = readiness(pipe.load(), live=args.live)
            elif args.command == "status":
                from pipeline.status import snapshot
                result = snapshot(pipe)
                if args.audit: result["acceptance_errors"] = pipe.acceptance_errors()
            elif args.command == "next":
                result = pipe.next_action()
            elif args.command == "submit":
                result = {"artifact_hash": pipe.submit(args.stage, args.paths, producer_report=args.producer_report)}
            elif args.command == "prepare-handoff":
                from pipeline.isolation import contained
                extra = json.loads(contained(Path(pipe.load()["project_dir"]), args.extra, exists=True).read_text(encoding="utf-8")) if args.extra else None
                path = pipe.prepare_handoff(args.stage, args.paths, producer_id=args.producer_id,
                    context_id=args.context_id, evidence=args.evidence, output=args.output,
                    input_paths=args.inputs, extra=extra)
                result = {"producer_report": str(path)}
            elif args.command == "review-batch":
                pipe.review_batch(args.stage, args.reports)
                result = pipe.next_action()
            elif args.command == "task-state":
                from pipeline.status import record_task
                result = record_task(pipe, args.stage, args.task_id, args.agent_id, args.context_id, args.state, args.evidence)
            elif args.command == "readiness":
                from pipeline.readiness import runtime_readiness
                result = runtime_readiness(pipe)
            elif args.command == "ack-heartbeat":
                from pipeline.lifecycle import acknowledge_heartbeat
                result = acknowledge_heartbeat(pipe, args.receipt)
            elif args.command == "review":
                pipe.review(args.stage, args.report)
                result = pipe.next_action()
            elif args.command == "certify":
                pipe.certify(args.stage, args.report)
                result = pipe.next_action()
            elif args.command == "invalidate":
                pipe.invalidate(args.stage, args.reason, change_kind=args.change_kind)
                result = pipe.next_action()
            elif args.command == "block":
                pipe.mark_blocked(args.stage, args.reason)
                result = pipe.next_action()
            elif args.command == "resolve":
                pipe.resolve_blocker(args.stage,evidence_paths=args.evidence,resolution=args.resolution)
                result = pipe.next_action()
            elif args.command == "resume":
                pipe.resume_interrupted(args.stage)
                result = pipe.next_action()
            elif args.command == "visual":
                from pipeline import visual_abstract as visual
                if args.operation == "prepare":
                    result = visual.prepare(pipe, args.spec)
                elif args.operation in {"analyst", "writer"}:
                    result = visual.handoff(pipe, args.operation, args.report)
                elif args.operation.startswith("reserve-"):
                    result = visual.reserve(pipe, args.operation.removeprefix("reserve-"))
                else:
                    result = visual.register(pipe, args.operation.removesuffix("-output"), args.report)
            elif args.command == "complete":
                pipe.complete()
                result = {"project_state": pipe.load()["project_state"], "combined_package": pipe.load().get("combined_package")}
            elif args.command == "supervise":
                result = supervise(args.run, Path(__file__), max_turns=args.max_turns,
                                   retries=args.retries, timeout_seconds=args.timeout_seconds,
                                   sandbox=args.sandbox, max_batches=args.max_batches)
            elif args.command in {"pause", "cancel", "continue"}:
                from pipeline.recovery import control
                result = control(pipe, args.command)
                if args.command == "continue":
                    (pipe.root / "watchdog-status.json").unlink(missing_ok=True)
            elif args.command == "register-watchdog":
                from pipeline.watchdog import register
                result = register(pipe, Path(__file__).resolve())
            elif args.command == "watch":
                from pipeline.watchdog import watch
                result = watch(pipe, Path(__file__).resolve())
            elif args.command == "reproduce":
                result = run_reproduction(pipe.load()["project_dir"], args.spec,
                                          timeout_seconds=args.timeout_seconds)
                pipe.record_reproduction(result["record"])
            elif args.command == "dispatch":
                from pipeline.foreground import packet
                result=packet(pipe,stage=args.stage,task_id=args.task_id,reserve=not args.preview)
            elif args.command == "native-receipt":
                from pipeline.isolation import contained
                result=pipe.register_native_task(json.loads(contained(Path(pipe.load()["project_dir"]),args.receipt,exists=True).read_text(encoding="utf-8")))
            elif args.command == "research":
                from pipeline.isolation import contained
                payload=json.loads(contained(Path(pipe.load()["project_dir"]),args.record,exists=True).read_text(encoding="utf-8"))
                if args.kind in {"direction","applicability"}:
                    result=pipe.configure_research(**payload)
                elif args.kind=="presentation_plan":
                    result=pipe.revise_presentation_plan(payload["settings"],reason=payload["reason"],sources=payload["sources"])
                elif args.kind=="report":
                    result=pipe.start_report(reason=payload["reason"],sources=payload["sources"])
                else: result=pipe.record_research(args.kind,payload)
            elif args.command == "core-readiness":
                result=pipe.core_readiness()
            elif args.command == "journal-readiness":
                result=pipe.journal_readiness()
            elif args.command == "final-review-packet":
                result=pipe.prepare_final_review(args.stage)
            elif args.command == "route-final-revision":
                result=pipe.route_final_revision(args.stage,args.affected_stages,args.reason)
            elif args.command == "budget":
                from pipeline.budgets import check,extend
                from pipeline.isolation import contained
                result=extend(pipe,json.loads(contained(Path(pipe.load()["project_dir"]),args.limits,exists=True).read_text(encoding="utf-8")),args.authorization) if args.limits else check(pipe.load())
            elif args.command == "usage":
                from pipeline.budgets import settle
                from pipeline.isolation import contained
                result=settle(pipe,args.task_id,json.loads(contained(Path(pipe.load()["project_dir"]),args.record,exists=True).read_text(encoding="utf-8")) if args.record else None)
            elif args.command == "qualify":
                from pipeline.numerics import qualify_solver
                result=qualify_solver(pipe.load()["project_dir"],args.spec,timeout_seconds=args.timeout_seconds)
            elif args.command == "skills":
                from pipeline.skills import record
                result=record(pipe,args.task,args.select,args.artifacts)
            elif args.command == "export-svg":
                from pipeline.rendering import export_svg
                result = export_svg(Path(pipe.load()["project_dir"]), args.source,
                                    width_in=args.width_in, height_in=args.height_in)
            else:
                raise AssertionError(args.command)
        print(json.dumps(result, indent=2))
        return 0
    except (PipelineError, ValueError, OSError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
