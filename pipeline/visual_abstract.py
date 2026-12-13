"""File-based visual-abstract packets, recorded attempts and acceptance.

No model, renderer, downloader or third-party script is invoked here. All mutable
attempt state lives inside the existing run manifest and its existing journal.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .core import PipelineError, file_hash

STRICT_STAGES = {"draft_approval", "visual_abstract_concept", "visual_abstract"}
REDRAW_COMMIT = "ae2a9e8b582deada4206fab254810be1070bad1d"
REVIEW_DOMAINS = {1: "scientific_fidelity", 2: "clarity", 3: "visual_quality"}
LEDGER_FIELDS = {"claim_id", "evidence_location", "element_id", "classification",
                 "reason", "representation", "required_labels", "arrow_semantics",
                 "data_source", "uncertainty", "acceptance_check"}


def digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def project_file(project: Path, value: str) -> Path:
    if not isinstance(value, str) or not value:
        raise PipelineError("Visual abstract requires a nonempty file path")
    path = (project / value).resolve()
    if not path.is_relative_to(project) or not path.is_file():
        raise PipelineError(f"Visual abstract input missing or outside project: {value}")
    return path


def read_json(project: Path, value: str) -> dict[str, Any]:
    result = json.loads(project_file(project, value).read_text(encoding="utf-8"))
    if not isinstance(result, dict):
        raise PipelineError("Visual abstract handoff must be a JSON object")
    return result


def approved_draft(m: dict[str, Any]) -> str:
    project = Path(m["project_dir"])
    stage = m["stages"].get("draft_approval", {})
    certification = stage.get("certification") or {}
    if stage.get("state") != "VERIFIED" or certification.get("artifact_hash") != stage.get("artifact_hash"):
        raise PipelineError("Visual abstract waits for certified complete draft approval")
    for name in ["draft_approval", *stage.get("dependencies", [])]:
        current = m["stages"][name]
        if current["state"] != "VERIFIED" or not current["artifacts"]:
            raise PipelineError(f"Approved draft dependency not verified: {name}")
        for record in current["artifacts"]:
            if file_hash(project_file(project, record["path"])) != record["sha256"]:
                raise PipelineError("Approved draft changed; invalidate affected presentation stages")
    required = stage.get("reviews_required",3) if m.get("schema_version",1)>=3 else 3
    if len(stage.get("reviews", [])) != required or any(
        r["artifact_hash"] != stage["artifact_hash"] or r["verdict"] != "PASS"
        for r in stage["reviews"]
    ):
        raise PipelineError("Draft approval requires all current-version independent passes")
    return stage["artifact_hash"]


def resolve_corpus(directory: str) -> dict[str, Any]:
    """Require a complete externally supplied corpus; never fetch or run it."""
    root = Path(directory).expanduser().resolve()
    if (root / "curated_manifest.json").is_file():
        from .external import validate_curated
        try:
            value = validate_curated(root)
        except (ValueError, OSError) as exc:
            raise PipelineError(str(exc)) from exc
        return {"root": str(root), "status": value["status"], "resources": [
            {"path": "curated_manifest.json", "sha256": file_hash(root / "curated_manifest.json")},
            *value["files"]], "available_assets": [a.get("path") or a.get("image_path") for a in value["assets"]]}
    required = ["README.md", "AGENT_WORKFLOW.md", "reference_catalog_with_assets.json",
                "figure_led_extraction.json", "asset_manifest.csv", "prompt_adaptation_cards.json"]
    if not root.is_dir() or any(not (root / p).is_file() for p in required):
        raise PipelineError("Complete external visual-abstract reference directory unavailable; see reference-pack-inspection.json")
    if (root / "RECOVERY.json").is_file():
        recovery = json.loads((root / "RECOVERY.json").read_text())
        if recovery.get("status") != "COMPLETE":
            raise PipelineError("Recovered truncated reference pack is incomplete; provide a complete corpus")
    if not (root / "prompt_templates").is_dir() or not (root / "figures").is_dir():
        raise PipelineError("Reference corpus needs prompt_templates and actual figures")
    return {"root": str(root), "resources": [
        {"path": name, "sha256": file_hash(root / name)} for name in required]}


def verify_redraw(directory: str) -> dict[str, Any]:
    """Require an externally inspected pin and exact file hashes; no install."""
    root = Path(directory).expanduser().resolve()
    pin_path = root / "REVIEWED_SOURCE.json"
    if not pin_path.is_file():
        raise PipelineError("Redraw prerequisite missing: pinned skill and REVIEWED_SOURCE.json")
    pin = json.loads(pin_path.read_text())
    from .external import APPROVED_ARCHIVE
    archive_ok = pin.get("source_type") == "reviewed_archive" and pin.get("archive_sha256") == APPROVED_ARCHIVE
    if (pin.get("commit") != REDRAW_COMMIT and not archive_ok) or not pin.get("files"):
        raise PipelineError("Redraw source pin must identify the previously reviewed commit")
    if archive_ok:
        comparison = json.loads((Path(__file__).resolve().parents[1] / "references/redraw-source-comparison.json").read_text())
        expected = {r["path"]: r["archive_sha256"] for r in comparison["files"]}
        actual = {r["path"]: r["sha256"] for r in pin["files"]}
        if actual != expected:
            raise PipelineError("Redraw file hashes do not match the independently reviewed archive")
    for item in pin["files"]:
        path = (root / item["path"]).resolve()
        if not path.is_relative_to(root) or not path.is_file() or file_hash(path) != item["sha256"]:
            raise PipelineError("Redraw prerequisite file hash mismatch")
    required = {"SKILL.md", "scripts/svg_primitives.py", "scripts/ai_svg_check.py"}
    if not required.issubset({item["path"] for item in pin["files"]}):
        raise PipelineError("Redraw source review omits required instruction/helper files")
    return {"root": str(root), "commit": pin.get("commit"), "archive_sha256": pin.get("archive_sha256"),
            "pin_sha256": file_hash(pin_path), "files": pin["files"]}


def prepare(pipe: Any, spec_path: str) -> dict[str, Any]:
    with pipe._lock():
        m = pipe.load()
        project = Path(m["project_dir"])
        draft_hash = approved_draft(m)
        spec = read_json(project, spec_path)
        required = {"abstract", "research_question", "methods", "mathematical_framework",
                    "scope", "supported_findings", "limitations", "claim_evidence",
                    "terminology", "exact_labels", "equations", "semantic_colors",
                    "line_styles", "typography", "width_in", "height_in", "reference_pack_dir", "redraw_skill_dir"}
        direct = m.get("visual_generator") == "imagegen"
        if direct: required.discard("reference_pack_dir")
        if not required.issubset(spec):
            raise PipelineError("Packet specification missing: " + ", ".join(sorted(required - set(spec))))
        for key in ("width_in", "height_in"):
            if not isinstance(spec[key], (int, float)) or not math.isfinite(spec[key]) or spec[key] <= 0:
                raise PipelineError("Record positive finite final abstract dimensions")
        if not isinstance(spec["claim_evidence"], list) or not spec["claim_evidence"]:
            raise PipelineError("Packet requires supported claim-to-evidence records")
        for claim in spec["claim_evidence"]:
            if not all(claim.get(k) for k in ("claim_id", "evidence_location", "support_type")):
                raise PipelineError("Claims need IDs, evidence locations and support types")
            if claim["support_type"] not in {"measured", "mathematical", "hypothesis", "prediction", "schematic"}:
                raise PipelineError("Unknown claim support type")
        corpus_path = Path(spec.get("reference_pack_dir", ".")).expanduser()
        redraw_path = Path(spec["redraw_skill_dir"]).expanduser()
        corpus = (resolve_corpus(str((corpus_path if corpus_path.is_absolute() else project / corpus_path).resolve()))
                  if spec.get("reference_pack_dir") else {"root": str(project), "available_assets": []})
        redraw = verify_redraw(str((redraw_path if redraw_path.is_absolute() else project / redraw_path).resolve()))
        design_dependency = None
        if m.get("figure_design_integration") == 1:
            from .figure_design import verify_figure_design
            configured = spec.get("figure_design_skill_dir")
            configured_path = Path(configured).expanduser() if configured else None
            if configured_path and not configured_path.is_absolute(): configured_path = project / configured_path
            design_dependency = verify_figure_design(str(configured_path) if configured_path else None)
        records = {}
        for name, stage in m["stages"].items():
            if name in {"manuscript_text", "supplement", "citations", "results_claims", "analysis_reproducibility", "mathematics", "draft_layout_compilation", "draft_approval", "final_humanization"} or name.startswith("figure_"):
                if stage["state"] != "VERIFIED":
                    raise PipelineError(f"Packet input stage not verified: {name}")
                for record in stage["artifacts"]:
                    if file_hash(project_file(project, record["path"])) != record["sha256"]:
                        raise PipelineError(f"Packet input changed: {record['path']}")
                records[name] = {"artifact_hash": stage["artifact_hash"], "artifacts": stage["artifacts"], "certification": stage["certification"]}
        packet = {"schema_version": 1, "project_id": m.get("project_id"), "run_id": m.get("run_id"), "draft_hash": draft_hash, "spec": spec,
                  "source_stages": records, "reference_corpus": corpus, "redraw": redraw}
        if design_dependency:
            packet["figure_design"] = design_dependency
        packet_hash = digest(packet)
        workflow = m.setdefault("visual_abstract", {"generation_attempts": [], "reconstruction_attempts": [], "handoffs": {}, "history": []})
        # Rebuilding packets, interruptions and reconstruction failure NEVER replenish budgets.
        if workflow.get("packet_hash") != packet_hash:
            workflow["history"].append({"packet_hash": workflow.get("packet_hash"), "handoffs": workflow.get("handoffs", {})})
            workflow["handoffs"] = {}
            for attempts in (workflow["generation_attempts"], workflow["reconstruction_attempts"]):
                for attempt in attempts:
                    if attempt["status"] == "RESERVED":
                        attempt.update({"status": "FAILED", "defects": ["Approved packet version changed before output registration"]})
            workflow.pop("current_candidate", None)
            workflow.pop("current_reconstruction", None)
        path = project / "output" / "visual_abstract" / f"packet-{packet_hash[:16]}.json"
        path = path.resolve()
        if not path.is_relative_to(project.resolve()):
            raise PipelineError("Visual packet output escapes project")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(packet, indent=2, sort_keys=True) + "\n")
        workflow.update({"draft_hash": draft_hash, "packet_hash": packet_hash,
                         "packet_path": path.relative_to(project).as_posix(), "packet_file_sha256": file_hash(path)})
        pipe._save(m, "visual_abstract_packet", {"draft_hash": draft_hash, "packet_hash": packet_hash})
        return {"packet": workflow["packet_path"], "packet_hash": packet_hash}


def current_packet(m: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    workflow = m.get("visual_abstract", {})
    if workflow.get("draft_hash") != approved_draft(m):
        raise PipelineError("Visual packet does not match the certified draft")
    project = Path(m["project_dir"])
    path = project_file(project, workflow.get("packet_path", ""))
    packet = json.loads(path.read_text())
    if digest(packet) != workflow.get("packet_hash") or file_hash(path) != workflow.get("packet_file_sha256"):
        raise PipelineError("Visual packet changed without a recorded new version")
    if "figure_design" in packet:
        from .figure_design import verify_figure_design
        if verify_figure_design(packet["figure_design"]["root"]) != packet["figure_design"]:
            raise PipelineError("Figure-design dependency changed during the run")
    if m.get("research", {}).get("submission_contract_version") == 1:
        human = m["stages"].get("final_humanization", {})
        if human.get("state") != "VERIFIED" or packet["source_stages"].get("final_humanization", {}).get("artifact_hash") != human.get("artifact_hash"):
            raise PipelineError("Visual packet must bind the current accepted humanization")
    for source in packet["source_stages"].values():
        for record in source["artifacts"]:
            if file_hash(project_file(project, record["path"])) != record["sha256"]:
                raise PipelineError("Visual packet scientific/presentation source changed")
    for handoff_record in workflow.get("handoffs", {}).values():
        for item in [{"path": handoff_record["path"], "sha256": handoff_record["sha256"]}, *handoff_record["linked_files"]]:
            if file_hash(project_file(project, item["path"])) != item["sha256"]:
                raise PipelineError("Recorded handoff changed; create a new versioned file instead of overwriting")
    return workflow, packet


def handoff(pipe: Any, phase: str, report_path: str) -> dict[str, Any]:
    with pipe._lock():
        m = pipe.load(); project = Path(m["project_dir"])
        workflow, packet = current_packet(m)
        if m["stages"]["visual_abstract_concept"]["state"] == "VERIFIED":
            raise PipelineError("Invalidate the concept explicitly before changing its handoffs")
        report = read_json(project, report_path)
        if m.get("schema_version", 1) >= 2 and (report.get("project_id") != m["project_id"] or report.get("run_id") != m["run_id"]):
            raise PipelineError("Visual handoff belongs to another project/run")
        if not all(report.get(k) for k in ("agent_id", "context_id", "version", "packet_hash", "draft_hash")):
            raise PipelineError("Handoff requires actual agent/context identity, version and input hashes")
        if report["packet_hash"] != workflow["packet_hash"] or report["draft_hash"] != workflow["draft_hash"]:
            raise PipelineError("Handoff refers to an obsolete packet")
        if phase == "analyst":
            examples = report.get("examples", [])
            if not examples and m.get("visual_generator") != "imagegen":
                raise PipelineError("Analyst must inspect actual relevant example images")
            corpus = Path(packet["reference_corpus"]["root"])
            required = {"reference_id", "image_path", "sha256", "source_url", "figure_type", "dimensions_px",
                        "inspection_evidence", "limitations", "visible_observations", "author_statements", "interpretation",
                        "objects", "panel_roles", "reading_order", "arrow_semantics", "encoding", "transferable", "nontransferable"}
            for example in examples:
                if not required.issubset(example) or not example["inspection_evidence"]:
                    raise PipelineError("Example analysis must distinguish actual inspection, author statements and interpretation")
                image = project_file(corpus, example["image_path"])
                allowed = packet["reference_corpus"].get("available_assets")
                if allowed is not None and example["image_path"] not in allowed:
                    raise PipelineError("Example is not an available curated asset")
                if file_hash(image) != example["sha256"]:
                    raise PipelineError("Selected published-example image hash mismatch")
            ledger = report.get("requirement_ledger", [])
            if not ledger or len({r.get("element_id") for r in ledger}) != len(ledger):
                raise PipelineError("Requirement ledger needs unique element IDs")
            for row in ledger:
                if not LEDGER_FIELDS.issubset(row) or row["classification"] not in {"observed", "necessary", "optional", "nontransferable"}:
                    raise PipelineError("Requirement classification/traceability incomplete")
                if row["classification"] == "necessary" and not all(row[k] for k in ("claim_id", "evidence_location", "acceptance_check", "reason")):
                    raise PipelineError("Necessary requirement lacks target-paper evidence")
            claim_ids = {c["claim_id"] for c in packet["spec"]["claim_evidence"]}
            if any(r["claim_id"] not in claim_ids for r in ledger if r["classification"] == "necessary"):
                raise PipelineError("Requirement imports a claim absent from the approved paper")
            expected_assets = {e["image_path"]: e["sha256"] for e in examples}
            if report.get("reference_asset_hashes") != expected_assets:
                raise PipelineError("Analyst must record exact selected reference_asset_hashes")
        elif phase == "writer":
            analyst = workflow["handoffs"].get("analyst")
            if not analyst:
                raise PipelineError("Prompt writer waits for recorded inspected-example analysis")
            if report["context_id"] == analyst["context_id"] or report["agent_id"] == analyst["agent_id"]:
                raise PipelineError("Analyst and prompt writer must be distinct actual contexts")
            if report.get("analyst_sha256") != analyst["sha256"]:
                raise PipelineError("Prompt writer used an obsolete analyst handoff")
            for key in ("composition_brief", "generator_prompt", "review_rubric"):
                project_file(project, report.get(key, ""))
            if not all(key in report for key in ("scientific_requirements", "style_choices", "uncertainties", "label_budget")):
                raise PipelineError("Prompt handoff must separate science from style and uncertainty")
            if "figure_design" in packet:
                from .figure_design import validate_writer
                validate_writer(project, report, analyst, m)
        else:
            raise PipelineError("Unknown visual-abstract handoff phase")
        stored = {"path": project_file(project, report_path).relative_to(project).as_posix(),
                  "project_id": m.get("project_id"), "run_id": m.get("run_id"),
                  "sha256": file_hash(project_file(project, report_path)), "agent_id": report["agent_id"],
                  "context_id": report["context_id"], "version": report["version"]}
        # Record all linked handoff files to prevent silently changed prompts/rubrics.
        stored["linked_files"] = [{"path": report[k], "sha256": file_hash(project_file(project, report[k]))}
                                  for k in ("composition_brief", "generator_prompt", "review_rubric", "design_check") if k in report]
        if workflow["handoffs"].get(phase) == stored:
            return stored  # Idempotent handoff is not new progress or a new approval.
        workflow["history"].append({"phase": phase, "prior": workflow["handoffs"].get(phase)})
        workflow["handoffs"][phase] = stored
        if phase == "analyst":
            workflow["handoffs"].pop("writer", None)
        pipe._save(m, "visual_abstract_handoff", {"phase": phase, "sha256": stored["sha256"]})
        return stored


def neurips_prompt(project, writer, report):
    prompt = project_file(project, report["generator_prompt"])
    if not any(row["path"] == report["generator_prompt"] and row["sha256"] == file_hash(prompt)
               for row in writer["linked_files"]):
        raise PipelineError("Generator prompt changed after writer handoff")
    value = prompt.read_text(encoding="utf-8-sig").strip()
    if "neurips-style" not in value.casefold():
        raise PipelineError("Write a manuscript-specific NeurIPS-style prompt before imagegen")
    return value


def reserve(pipe: Any, kind: str) -> dict[str, Any]:
    with pipe._lock():
        m = pipe.load()
        if m.get("control", {}).get("paused") or m.get("control", {}).get("cancelled"):
            raise PipelineError("Run is paused or cancelled")
        workflow, packet = current_packet(m)
        if kind not in {"generation", "reconstruction"}:
            raise PipelineError("Unknown visual attempt kind")
        attempts = workflow[kind + "_attempts"]
        limits = m.get("research_budget", {}).get("limits", {}) if m.get("schema_version", 1)>=3 else {}
        generation_limit = limits.get("visual_generation_attempts", 8)
        reconstruction_limit = limits.get("visual_reconstruction_attempts", 3)
        if attempts and attempts[-1]["status"] == "RESERVED" and attempts[-1]["packet_hash"] == workflow["packet_hash"]:
            return attempts[-1]  # Resume the same charged attempt after interruption.
        if kind == "generation":
            if m["stages"]["visual_abstract_concept"]["state"] == "VERIFIED":
                raise PipelineError("Invalidate certified concept before regenerating")
            writer = workflow["handoffs"].get("writer")
            if not writer:
                raise PipelineError("Generation requires the distinct prompt-writer handoff")
            if generation_limit is not None and len(attempts) >= generation_limit:
                raise PipelineError(f"Visual abstract blocked: all {generation_limit} generation reservations consumed")
            prompt_unchanged = bool(attempts and writer["sha256"] == attempts[-1]["writer_sha256"])
            if generation_limit is not None and len(attempts) and len(attempts) % 4 == 0 and prompt_unchanged:
                raise PipelineError("Repeated unchanged prompt needs a recorded revised composition/prompt brief")
            item = {"id": f"g{len(attempts)+1:02d}", "batch": len(attempts)//4 + 1,
                    "writer_sha256": writer["sha256"]}
            if m.get("neurips_abstract_version"):
                project = Path(m["project_dir"])
                report = read_json(project, writer["path"])
                value = neurips_prompt(project, writer, report)
                item["imagegen_prompt"] = "Create a NeurIPS-style graphical abstract.\n" + value
                prior = next((a for a in reversed(attempts) if a.get("sha256") and
                              a.get("packet_hash") == workflow["packet_hash"]), None)
                if prior:
                    if prior["status"] != "REJECTED":
                        raise PipelineError("Review the current raster before another generation")
                    if file_hash(project_file(project, prior["path"])) != prior["sha256"]:
                        raise PipelineError("Reviewed raster bytes changed before correction")
                    item["edit_reference_sha256"] = prior["sha256"]
                    item["edit_reference_path"] = prior["path"]
                    item["imagegen_prompt"] += "\nEdit the referenced raster to resolve the review findings: " + json.dumps(
                        [r["defects"] for r in prior["reviews"] if r.get("defects")], ensure_ascii=False)
            if prompt_unchanged:
                item["diagnostics"] = ["Unchanged prompt: assess progress and redesign composition when defects persist"]
            if "figure_design" in packet:
                from .figure_design import validate_writer
                project = Path(m["project_dir"])
                report = read_json(project, writer["path"])
                item.update(validate_writer(project, report, workflow["handoffs"]["analyst"], m))
        else:
            concept = m["stages"]["visual_abstract_concept"]
            if concept["state"] != "VERIFIED" or not concept.get("certification"):
                raise PipelineError("Reconstruction requires certified current AI reference")
            for record in concept["artifacts"]:
                if file_hash(project_file(Path(m["project_dir"]), record["path"])) != record["sha256"]:
                    raise PipelineError("Certified AI reference artifacts changed")
            reference = workflow.get("current_candidate", {})
            count = sum(x.get("reference_sha256") == reference.get("sha256") for x in attempts)
            if not reference:
                raise PipelineError("Reconstruction requires a current AI reference")
            if reconstruction_limit is not None and count >= reconstruction_limit:
                raise PipelineError(f"{reconstruction_limit} reconstruction attempts consumed; revise AI reference within remaining generation budget or block")
            item = {"id": f"r{len(attempts)+1:02d}", "reference_sha256": reference["sha256"]}
        item.update({"status": "RESERVED", "packet_hash": workflow["packet_hash"], "draft_hash": workflow["draft_hash"]})
        item.update({"project_id": m.get("project_id"), "run_id": m.get("run_id")})
        attempts.append(item)
        workflow.pop("current_candidate" if kind == "generation" else "current_reconstruction", None)
        pipe._save(m, "visual_abstract_attempt_reserved", {"kind": kind, **item})
        return item


def register(pipe: Any, kind: str, report_path: str) -> dict[str, Any]:
    with pipe._lock():
        m = pipe.load(); project = Path(m["project_dir"]); workflow, packet = current_packet(m)
        report = read_json(project, report_path)
        if m.get("schema_version", 1) >= 2 and (report.get("project_id") != m["project_id"] or report.get("run_id") != m["run_id"]):
            raise PipelineError("Visual output belongs to another project/run")
        attempts = workflow.get(kind + "_attempts", [])
        item = next((x for x in attempts if x["id"] == report.get("attempt_id")), None)
        if not item or item["status"] != "RESERVED" or item["packet_hash"] != workflow["packet_hash"]:
            raise PipelineError("Output needs a current charged reservation; cached outputs cannot create approvals")
        if report.get("failed") is True:
            if not report.get("defects"):
                raise PipelineError("Failed attempt requires recorded defects")
            item.update({"status": "FAILED", "report_path": report_path, "report_sha256": file_hash(project_file(project, report_path)), "defects": report["defects"]})
        elif kind == "generation":
            if not report.get("producer_id") or not report.get("context_id"):
                raise PipelineError("Generation output needs actual producer/context identity")
            image = project_file(project, report.get("image", ""))
            if image.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
                raise PipelineError("AI reference must be an actual supported image file")
            writer = workflow["handoffs"]["writer"]
            if item["writer_sha256"] != writer["sha256"] or not report.get("native_tool_evidence"):
                raise PipelineError("AI reference requires current prompt version and real native image-tool evidence")
            if m.get("neurips_abstract_version"):
                if (report.get("tool_name") != "imagegen" or
                    report.get("actual_request", {}).get("prompt") != item["imagegen_prompt"] or
                    report.get("edit_reference_sha256") != item.get("edit_reference_sha256")):
                    raise PipelineError("Register the actual imagegen prompt and reviewed edit reference")
                if item.get("edit_reference_path"):
                    target = project_file(project, item["edit_reference_path"])
                    paths = report["actual_request"].get("referenced_image_paths") or []
                    if target not in [Path(p).resolve() for p in paths] or file_hash(target) != item["edit_reference_sha256"]:
                        raise PipelineError("Correction must reference the exact independently reviewed raster")
            if "figure_design" in packet:
                from .figure_design import validate_generation
                item.update(validate_generation(project, report, item, writer, workflow, image))
            sha = file_hash(image)
            if any(x.get("sha256") == sha for x in attempts if x is not item):
                raise PipelineError("Duplicate candidate hash cannot count as a new generation")
            item.update({"status": "PRODUCED", "path": report["image"], "sha256": sha,
                         "report_path": report_path, "report_sha256": file_hash(project_file(project, report_path))})
            item.update({"producer_id": report["producer_id"], "context_id": report["context_id"]})
            workflow["current_candidate"] = dict(item)
        elif kind == "reconstruction":
            if not report.get("producer_id") or not report.get("context_id"):
                raise PipelineError("Reconstruction output needs actual producer/context identity")
            allowed_sources = {r["path"]: r["sha256"] for name, st in m["stages"].items()
                               if st["state"] == "VERIFIED" and (name in {"input_provenance", "analysis_reproducibility"} or name.startswith("figure_"))
                               for r in st["artifacts"]}
            for component in report.get("raster_components", []):
                if component.get("sha256") != allowed_sources.get(component.get("path")):
                    raise PipelineError("Raster component must match authenticated verified scientific input")
            errors = svg_errors(project_file(project, report.get("svg", "")), report.get("raster_components", []))
            if errors:
                raise PipelineError("; ".join(errors))
            outputs = [{"path": report[k], "sha256": file_hash(project_file(project, report.get(k, "")))}
                       for k in ("svg", "pdf", "png", "source")]
            if report.get("reference_sha256") != item["reference_sha256"]:
                raise PipelineError("Reconstruction refers to another AI reference")
            item.update({"status": "PRODUCED", "outputs": outputs, "sha256": digest(outputs),
                         "report_path": report_path, "report_sha256": file_hash(project_file(project, report_path))})
            item.update({"producer_id": report["producer_id"], "context_id": report["context_id"]})
            workflow["current_reconstruction"] = dict(item)
        else:
            raise PipelineError("Unknown visual output kind")
        pipe._save(m, "visual_abstract_attempt_output", {"kind": kind, "attempt_id": item["id"], "status": item["status"]})
        return item


def record_review(m: dict[str, Any], stage: str, report: dict[str, Any], recorded: dict[str, Any]) -> None:
    if stage not in {"visual_abstract_concept", "visual_abstract"}:
        return
    workflow = m["visual_abstract"]
    key = "current_candidate" if stage == "visual_abstract_concept" else "current_reconstruction"
    attempts = workflow["generation_attempts" if stage == "visual_abstract_concept" else "reconstruction_attempts"]
    item = next(x for x in attempts if x["id"] == workflow[key]["id"])
    item.setdefault("reviews", []).append({**recorded, "candidate_hash": report["candidate_hash"],
                                            "review_domain": report["review_domain"], "defects": report["findings"]})
    if report["verdict"] == "FAIL":
        item["status"] = "REJECTED"
    workflow[key] = dict(item)


def record_certification(m: dict[str, Any], stage: str, certification: dict[str, Any]) -> None:
    if stage not in {"visual_abstract_concept", "visual_abstract"}:
        return
    workflow = m["visual_abstract"]
    key = "current_candidate" if stage == "visual_abstract_concept" else "current_reconstruction"
    attempts = workflow["generation_attempts" if stage == "visual_abstract_concept" else "reconstruction_attempts"]
    item = next(x for x in attempts if x["id"] == workflow[key]["id"])
    item.update({"status": "APPROVED", "certification": certification})
    workflow[key] = dict(item)


def svg_errors(path: Path, raster_components: list[dict[str, Any]]) -> list[str]:
    errors = []
    if path.stat().st_size > 10_000_000:
        return ["Visual SVG exceeds bounded inspection size"]
    raw = path.read_text(encoding="utf-8")
    if re.search(r"<!DOCTYPE|<!ENTITY", raw, re.I):
        return ["SVG DTD/entities are forbidden"]
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return ["Visual SVG is invalid XML"]
    tags = set(); image_hashes = []
    for element in root.iter():
        tag = element.tag.rsplit("}", 1)[-1]; tags.add(tag)
        allowed_tags = {"svg", "title", "desc", "text", "tspan", "g", "rect", "line", "path", "circle", "ellipse", "polygon", "polyline", "defs", "linearGradient", "radialGradient", "stop", "clipPath", "image"}
        if tag not in allowed_tags:
            errors.append("Unsupported/active SVG content forbidden: " + tag)
        for name, value in element.attrib.items():
            local = name.rsplit("}", 1)[-1]
            if local.lower().startswith("on") or re.search(r"javascript:|@import|@font-face", value, re.I):
                errors.append("Active SVG attribute forbidden")
            if local in {"href", "src"} and not (value.startswith("#") or (tag == "image" and value.startswith("data:image/"))):
                errors.append("SVG external resource forbidden")
            if "url(" in value.lower() and not re.fullmatch(r"url\(#[A-Za-z0-9_-]+\)", value):
                errors.append("SVG external URL forbidden")
            if tag == "image" and local == "href":
                if not re.match(r"^data:image/(png|jpeg|webp);base64,", value):
                    errors.append("Only embedded authenticated raster images are permitted")
                    continue
                import base64
                try:
                    image_hashes.append(hashlib.sha256(base64.b64decode(value.split(",", 1)[1], validate=True)).hexdigest())
                except (ValueError, IndexError):
                    errors.append("Raster component must be an embedded authenticated image")
        if tag in {"text", "tspan"}:
            family = element.get("font-family", "")
            if tag == "text" and not any(f in family for f in ("Arial", "Liberation Sans", "DejaVu Sans")):
                errors.append("Visual text needs explicit approved font family")
    if not {"svg", "text"}.issubset(tags) or not tags.intersection({"path", "rect", "line", "circle", "polygon"}):
        errors.append("Screenshot-only SVG is not an editable schematic")
    if not all(root.get(k) for k in ("width", "height", "viewBox")):
        errors.append("Visual SVG dimensions/viewBox missing")
    declared = {r.get("sha256") for r in raster_components if r.get("evidence_location") and r.get("provenance") and r.get("scientifically_necessary") is True}
    if set(image_hashes) - declared:
        errors.append("Raster components require authentic evidence provenance; AI reference screenshots forbidden")
    return sorted(set(errors))


def stage_submission_errors(m: dict[str, Any], stage: str, paths: list[str]) -> list[str]:
    project = Path(m["project_dir"])
    if stage == "draft_layout_compilation":
        snapshot_path = next((p for p in paths if Path(p).name == "draft_snapshot.json"), None)
        if not snapshot_path:
            return ["Initial draft requires a complete draft_snapshot.json inventory"]
        snapshot = read_json(project, snapshot_path)
        required = set()
        if snapshot.get("visual_abstract_present") is not False:
            return ["Initial draft snapshot must exclude the visual abstract"]
        config = m.get("research", {}) if m.get("schema_version", 1) >= 3 else {}
        documents = [("manuscript_tex", ".tex"), ("manuscript_pdf", ".pdf"), ("references_bib", ".bib")]
        if config.get("supplement_required", True) or snapshot.get("supplement_tex") or snapshot.get("supplement_pdf"):
            documents.extend((("supplement_tex", ".tex"), ("supplement_pdf", ".pdf")))
        for key, suffix in documents:
            path = project_file(project, snapshot.get(key, ""))
            if path.suffix.lower() != suffix or not path.stat().st_size:
                return ["Initial draft snapshot has missing/invalid source or PDF"]
            if suffix == ".pdf" and path.read_bytes()[:5] != b"%PDF-":
                return ["Initial draft snapshot PDF signature invalid"]
            required.add(snapshot[key])
        for key, count in (("main_figures", config.get("main_figures", 6)), ("supplementary_figures", config.get("supplementary_figures", 5))):
            figures = snapshot.get(key, [])
            if not isinstance(figures, list) or len(figures) != count:
                return [f"Initial draft snapshot requires the recorded {count} {key.replace('_', ' ')}"]
            for figure in figures:
                for key in ("pdf", "svg", "png", "source", "caption"):
                    project_file(project, figure.get(key, "")); required.add(figure[key])
        if not required.issubset(paths):
            return ["Submit every immutable snapshot source/PDF/figure/caption with its inventory"]
        tex = project_file(project, snapshot["manuscript_tex"]).read_text(encoding="utf-8")
        if re.search(r"\\includegraphics(?:\[[^]]*\])?\{[^}]*visual_abstract[^}]*\}", tex):
            return ["Initial draft source includes the visual abstract too early"]
        return []
    if stage not in STRICT_STAGES:
        return []
    if stage == "draft_approval":
        expected = {r["path"] for name in m["stages"][stage]["dependencies"] for r in m["stages"][name]["artifacts"]}
        return [] if expected.issubset(paths) else ["Draft approval must hash the complete compiled draft artifacts, not only a review summary"]
    workflow, _ = current_packet(m)
    target = workflow.get("current_candidate" if stage == "visual_abstract_concept" else "current_reconstruction")
    if not target:
        return ["Visual stage lacks a checkpointed current attempt"]
    if file_hash(project_file(project, target["report_path"])) != target["report_sha256"]:
        return ["Current attempt report changed after registration"]
    if stage == "visual_abstract_concept":
        if file_hash(project_file(project, target["path"])) != target["sha256"] or target["writer_sha256"] != workflow["handoffs"]["writer"]["sha256"]:
            return ["AI reference no longer matches registered image or prompt version"]
    elif any(file_hash(project_file(project, r["path"])) != r["sha256"] for r in target["outputs"]):
        return ["Reconstruction derivative changed after registration"]
    required = {workflow["packet_path"], target["report_path"]}
    if stage == "visual_abstract_concept":
        required.add(target["path"])
        for handoff_record in workflow["handoffs"].values():
            required.add(handoff_record["path"])
            required.update(r["path"] for r in handoff_record["linked_files"])
    else:
        required.update(r["path"] for r in target["outputs"])
    return [] if required.issubset(paths) else ["Visual stage submission omits packet, handoffs or current attempt artifacts"]


def review_errors(m: dict[str, Any], stage: str, report: dict[str, Any], certification: bool) -> list[str]:
    if stage not in {"visual_abstract_concept", "visual_abstract"}:
        return []
    workflow, _ = current_packet(m)
    target = workflow.get("current_candidate" if stage == "visual_abstract_concept" else "current_reconstruction", {})
    paths = [r["path"] for r in m["stages"][stage]["artifacts"]]
    submitted_errors = stage_submission_errors(m, stage, paths)
    if submitted_errors:
        return submitted_errors
    producers = [target, *workflow["handoffs"].values()]
    if any(report["context_id"] == p.get("context_id") or report["reviewer_id"] in {p.get("producer_id"), p.get("agent_id")} for p in producers):
        return ["Visual reviewer/certifier must be independent of analyst, writer and artwork producer"]
    if report.get("candidate_hash") != target.get("sha256") or report.get("packet_hash") != workflow["packet_hash"]:
        return ["Visual review must identify exact current candidate/reconstruction and packet hashes"]
    if not certification:
        if m.get("schema_version",1)>=3:
            if report.get("review_domain")!="integrated_visual" or set(report.get("domains_checked",[]))!={"scientific_fidelity","clarity","visual_quality"}:
                return ["V3 visual review must cover scientific fidelity, clarity and visual quality together"]
        elif report.get("review_domain") != REVIEW_DOMAINS.get(report.get("review_number")):
            return ["Visual review domain must be scientific fidelity, clarity or visual quality in order"]
    if not report.get("final_size_inspection") or not isinstance(report.get("requirement_checks"), list):
        return ["Visual review needs final-size inspection evidence and requirement coverage"]
    analyst = read_json(Path(m["project_dir"]), workflow["handoffs"]["analyst"]["path"])
    necessary = {r["element_id"] for r in analyst["requirement_ledger"] if r["classification"] == "necessary"}
    checks = {r.get("element_id"): r for r in report["requirement_checks"]}
    if not necessary.issubset(checks) or (report["verdict"] == "PASS" and any(checks[k].get("satisfied") is not True or not checks[k].get("evidence") for k in necessary)):
        return ["Visual review has incomplete or failed necessary requirement coverage"]
    return []


def acceptance_errors(m: dict[str, Any], contract: dict[str, Any]) -> list[str]:
    errors = []; project = Path(m["project_dir"])
    try:
        workflow, packet = current_packet(m)
        for phase in ("analyst", "writer"):
            record = workflow["handoffs"][phase]
            for item in [{"path": record["path"], "sha256": record["sha256"]}, *record["linked_files"]]:
                if file_hash(project_file(project, item["path"])) != item["sha256"]:
                    errors.append("Changed visual analysis/prompt handoff")
        analyst = read_json(project, workflow["handoffs"]["analyst"]["path"])
        corpus_root = Path(packet["reference_corpus"]["root"])
        for example in analyst.get("examples", []):
            if file_hash(project_file(corpus_root, example["image_path"])) != example["sha256"]:
                errors.append("Selected published-example asset changed")
        limits = m.get("research_budget", {}).get("limits", {}) if m.get("schema_version", 1)>=3 else {}
        generation_limit = limits.get("visual_generation_attempts", 8)
        reconstruction_limit = limits.get("visual_reconstruction_attempts", 3)
        if generation_limit is not None and len(workflow["generation_attempts"]) > generation_limit:
            errors.append("Generation lifetime budget exceeded")
        counts = {}
        for attempt in workflow["reconstruction_attempts"]:
            reference = attempt.get("reference_sha256")
            counts[reference] = counts.get(reference, 0) + 1
        if reconstruction_limit is not None and any(v > reconstruction_limit for v in counts.values()):
            errors.append("Reconstruction per-reference budget exceeded")
        candidate = workflow["current_candidate"]
        if candidate.get("status") != "APPROVED":
            errors.append("Current AI reference is not independently certified")
        if file_hash(project_file(project, candidate["path"])) != candidate["sha256"]:
            errors.append("Approved AI reference changed")
        reconstruction = workflow["current_reconstruction"]
        if reconstruction.get("status") != "APPROVED":
            errors.append("Current reconstruction is not independently certified")
        if reconstruction["reference_sha256"] != candidate["sha256"]:
            errors.append("Reconstruction derives from another reference")
        for item in reconstruction["outputs"]:
            if file_hash(project_file(project, item["path"])) != item["sha256"]:
                errors.append("Reconstruction derivative changed")
        for stage_name in STRICT_STAGES:
            stage = m["stages"][stage_name]
            required=stage.get("reviews_required",3) if m.get("schema_version",1)>=3 else 3
            if len(stage["reviews"]) != required or any(r["artifact_hash"] != stage["artifact_hash"] or r["verdict"] != "PASS" for r in stage["reviews"]):
                errors.append(stage_name + ": all current-version approvals required")
            for recorded in stage["reviews"]:
                report = read_json(project, recorded["report_path"])
                errors.extend(review_errors(m, stage_name, report, False))
        visual = contract.get("visual_abstract", {})
        if not isinstance(visual, dict) or visual.get("caption") not in (None, "") or visual.get("number") not in (None, ""):
            errors.append("Visual abstract must be a separate unnumbered captionless deliverable")
            return errors
        reconstruction_report = read_json(project, reconstruction["report_path"])
        if file_hash(project_file(project, reconstruction["report_path"])) != reconstruction["report_sha256"]:
            errors.append("Reconstruction derivative manifest changed")
        if visual.get("raster_components", []) != reconstruction_report.get("raster_components", []):
            errors.append("Visual raster-component provenance differs from reviewed reconstruction")
        by_path = {r["path"]: r["sha256"] for r in reconstruction["outputs"]}
        for key in ("svg", "pdf", "png", "source"):
            if visual.get(key) not in by_path:
                errors.append("Visual abstract deliverable differs from reviewed derivative: " + key)
        for key in ("width_in", "height_in"):
            if visual.get(key) != packet["spec"][key]:
                errors.append("Visual dimensions differ from approved packet")
        errors.extend(svg_errors(project_file(project, visual.get("svg", "")), visual.get("raster_components", [])))
        if visual.get("draft_hash") != workflow["draft_hash"] or visual.get("packet_hash") != workflow["packet_hash"]:
            errors.append("Visual deliverable identifies an obsolete draft/packet")
        layout = read_json(project, visual.get("layout_report", ""))
        if layout.get("manuscript_pdf_sha256") != file_hash(project_file(project, contract["manuscript_pdf"])) or layout.get("visual_svg_sha256") != by_path.get(visual.get("svg")):
            errors.append("Layout inspection does not identify current manuscript and SVG")
        inspection_artifacts = layout.get("inspection_artifacts", [])
        layout_paths = {r["path"] for r in m["stages"]["layout_compilation"]["artifacts"]}
        if not inspection_artifacts:
            errors.append("Visual layout needs hashed actual inspection artifacts, not a status string")
        for item in inspection_artifacts:
            if item.get("path") not in layout_paths or file_hash(project_file(project, item.get("path", ""))) != item.get("sha256"):
                errors.append("Layout inspection artifact missing, changed or not submitted with final layout")
        needed = ("inside_abstract_box", "caption_absent", "numbering_absent", "final_size_readable", "dimensions_fit", "fonts_verified", "vector_pdf_verified", "derivatives_consistent")
        if any(layout.get(key) is not True for key in needed) or not layout.get("inspection_evidence"):
            errors.append("Visual layout/derivative compliance lacks actual inspection evidence")
        for number in (1, 2, 3):
            cycle = m["stages"][f"whole_review_{number}"]
            for record in cycle["reviews"]:
                report = read_json(project, record["report_path"])
                if report.get("visual_abstract_hash") != reconstruction["sha256"]:
                    errors.append("Whole-paper review omits the current visual abstract")
        verify_redraw(packet["redraw"]["root"])
    except (PipelineError, KeyError, TypeError, ValueError, OSError) as exc:
        errors.append("Visual abstract acceptance: " + str(exc))
    return sorted(set(errors))
