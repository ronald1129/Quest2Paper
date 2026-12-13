"""Adapter for ai-figure-design guidance; the paper manifest remains authoritative.
No model calls, standalone figure-state initialization, downloads or installs.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from typing import Any
from .core import PipelineError, file_hash

ROOT = Path(__file__).resolve().parents[1]
CHECKS = {"scientific_specificity", "claim_fidelity", "reference_inspection", "object_specification",
          "relationship_meaning", "label_readability", "composition_hierarchy", "redraw_feasibility"}

def verify_figure_design(directory: str | None = None) -> dict[str, Any]:
    pin = ROOT / "references/ai-figure-design-dependency.json"
    expected = json.loads(pin.read_text(encoding="utf-8"))
    installed = Path.home() / ".codex/skills/ai-figure-design"
    def matches(candidate):
        return all((candidate / row['path']).is_file() and
                   (candidate / row['path']).resolve().is_relative_to(candidate.resolve()) and
                   file_hash(candidate / row['path']) == row['sha256'] for row in expected['files'])
    if directory:
        root = Path(directory).expanduser().resolve()
    else:
        bundled = (ROOT / 'vendor/skills/ai-figure-design').resolve()
        root = installed.resolve() if matches(installed) else bundled
    for item in expected["files"]:
        path = (root / item["path"]).resolve()
        if not path.is_relative_to(root) or not path.is_file() or file_hash(path) != item["sha256"]:
            raise PipelineError("ai-figure-design dependency missing or changed: " + item["path"] + "; install the reviewed snapshot separately or explicitly update the integration pin")
    return {"root": str(root), "pin_sha256": file_hash(pin), "files": expected["files"],
            "execution": "Instruction-loaded existing Quest2Paper roles; native integration not verified by file checks"}

def validate_writer(project: Path, report: dict, analyst: dict, m: dict) -> dict:
    from .visual_abstract import project_file, read_json
    check_path = report.get("design_check", "")
    check = read_json(project, check_path)
    for key in ("project_id", "run_id"):
        if check.get(key) != m.get(key):
            raise PipelineError("Figure design check project/run mismatch")
    for key in ("packet_hash", "draft_hash"):
        if check.get(key) != report.get(key):
            raise PipelineError("Figure design check uses an obsolete scientific packet")
    prompt = project_file(project, report["generator_prompt"])
    if check.get("prompt_sha256") != file_hash(prompt):
        raise PipelineError("Figure design check is not bound to the actual renderer prompt")
    if check.get("producer_id") != report["agent_id"] or check.get("producer_context_id") != report["context_id"]:
        raise PipelineError("Design check producer identity does not match the prompt writer")
    if not check.get("reviewer_id") or not check.get("context_id"):
        raise PipelineError("Independent design checker identity/context required")
    if check["reviewer_id"] in {report["agent_id"], analyst["agent_id"]} or check["context_id"] in {report["context_id"], analyst["context_id"]}:
        raise PipelineError("Design checker must be independent of analyst and writer")
    checks = check.get("checks", {})
    if set(checks) != CHECKS or any(not isinstance(v, dict) or v.get("pass") is not True or not v.get("evidence") for v in checks.values()):
        raise PipelineError("All eight independent design gates need passing evidence")
    for field in ("composition_brief", "review_rubric"):
        if check.get(field + "_sha256") != file_hash(project_file(project, report[field])):
            raise PipelineError("Design check is not bound to the current " + field)
    requirements = {k: report[k] for k in ("scientific_requirements", "style_choices", "uncertainties", "label_budget")}
    expected = hashlib.sha256(json.dumps(requirements, sort_keys=True).encode()).hexdigest()
    if check.get("requirements_sha256") != expected:
        raise PipelineError("Design check is not bound to the current scientific/style requirements")
    words = len(prompt.read_text(encoding="utf-8").split())
    if words > 900 and not report.get("prompt_length_justification"):
        raise PipelineError("Renderer prompt over 900 words requires scientific justification; normal target 350-650")
    return {"prompt_sha256": file_hash(prompt), "design_check_sha256": file_hash(project_file(project, check_path)), "prompt_words": words}

def validate_generation(project: Path, report: dict, item: dict, writer: dict, workflow: dict, image: Path) -> dict:
    from .visual_abstract import project_file, read_json
    recorded_writer = read_json(project, writer["path"])
    prompt_path = project_file(project, recorded_writer["generator_prompt"])
    raw = prompt_path.read_bytes()
    request = report.get("actual_request")
    if not isinstance(request, dict) or not isinstance(request.get("prompt"), str):
        raise PipelineError("Generation must record the exact actual native tool request")
    actual = request["prompt"].encode("utf-8")
    normalize = lambda b: b.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    if normalize(actual) != normalize(item["imagegen_prompt"].encode("utf-8") if "imagegen_prompt" in item else raw) or report.get("prompt_sha256") != file_hash(prompt_path) or item.get("prompt_sha256") != file_hash(prompt_path):
        raise PipelineError("Actual image-tool prompt differs from the reserved, independently checked prompt")
    if request.get("transparent_background") is not False:
        raise PipelineError("Graphical abstract native request must explicitly use an opaque white background")
    if report.get("copied_image_sha256") != file_hash(image) or not report.get("source_output"):
        raise PipelineError("Generation needs source output provenance and authoritative copied image hash")
    refs = report.get("renderer_inputs")
    if not isinstance(refs, list):
        raise PipelineError("Record actual renderer inputs as a list, empty for text-only rendering")
    if request.get("num_last_images_to_include"):
        raise PipelineError("Pipeline requires explicit hashed local renderer inputs, not ambiguous recent-image selection")
    paths = request.get("referenced_image_paths") or []
    if not isinstance(paths, list) or len(paths) != len(refs):
        raise PipelineError("Renderer-input records must match the actual reference arguments")
    analyst = read_json(project, workflow["handoffs"]["analyst"]["path"])
    example_hashes = {x["sha256"] for x in analyst["examples"]}
    candidate_hashes = {x.get("sha256") for x in workflow["generation_attempts"] if x.get("status") == "PRODUCED"}
    if item.get("edit_reference_sha256"):
        candidate_hashes.add(item["edit_reference_sha256"])
    for arg, ref in zip(paths, refs):
        path = project_file(project, ref.get("path", ""))
        if str(path) != str(Path(arg).resolve()) or file_hash(path) != ref.get("sha256"):
            raise PipelineError("Actual renderer reference path/hash mismatch")
        if ref.get("role") == "reference_example" and ref["sha256"] in example_hashes:
            continue
        if ref.get("role") == "prior_candidate" and ref["sha256"] in candidate_hashes:
            continue
        raise PipelineError("Renderer reference is neither inspected example nor recorded prior candidate")
    return {"actual_request_prompt_sha256": hashlib.sha256(actual).hexdigest(),
            "renderer_inputs": refs, "prompt_sha256": file_hash(prompt_path)}
