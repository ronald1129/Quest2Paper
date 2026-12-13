"""Versioned submission-production contract; old run graphs are unchanged.

Structural gates complement native semantic reviews; they do not prove novelty.
"""
from pathlib import Path
import hashlib
import json
import zipfile

REQUIRED = {"main_figures": 6, "supplementary_figures": 5,
            "visual_abstract": True, "supplement_required": True}
SKILLS = {"final_humanization": "humanize-scientific-writing",
          "visual_abstract_concept": "ai-figure-design",
          "visual_abstract": "scientific-svg-redraw"}


def new_options(value=None):
    value = dict(value or {})
    for key, expected in REQUIRED.items():
        value.setdefault(key, expected)
    value["submission_contract_version"] = 1
    validate_options(value)
    return value


def validate_options(value):
    for key, expected in REQUIRED.items():
        if value.get(key) != expected:
            raise ValueError(f"Submission production requires {key}={expected}; cannot silently reduce the output contract")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked(project, record):
    if not isinstance(record, dict) or not isinstance(record.get("path"), str):
        raise ValueError("A path and current SHA-256 record are required")
    path = (project / record["path"]).resolve()
    if not path.is_relative_to(project) or not path.is_file() or not path.stat().st_size or digest(path) != record.get("sha256"):
        raise ValueError("Missing, empty or changed evidence: " + record["path"])
    return path


def approved_sources(m, paths=None):
    """Bind editorial input roles to an independently approved draft inventory."""
    project = Path(m["project_dir"]).resolve()
    path = project / "output/draft-content.json"
    if paths is None:
        tracked = {r["path"]: r["sha256"] for r in m["stages"]["draft_approval"].get("artifacts", [])}
        if tracked.get("output/draft-content.json") != digest(path):
            raise ValueError("Approved draft content inventory missing or changed")
    elif path.resolve() not in {(project / p).resolve() for p in paths}:
        raise ValueError("draft_approval must submit output/draft-content.json")
    content = json.loads(path.read_text(encoding="utf-8"))
    expected = [("main", "manuscript_text", content["main"]),
                ("supplement", "supplement", content["supplement"])]
    captions = content["captions"]
    figure_names = {f"figure_{n}" for n in range(1, 7)} | {f"figure_s{n}" for n in range(1, 6)}
    if set(captions) != figure_names:
        raise ValueError("Approved draft must identify each of the eleven caption sources")
    expected.extend(("captions", name, record) for name, record in captions.items())
    result = []
    for scope, stage, record in expected:
        checked(project, record)
        accepted = m["stages"].get(stage, {})
        if accepted.get("state") != "VERIFIED" or record not in accepted.get("artifacts", []):
            raise ValueError("Draft source is not a verified " + stage + " artifact")
        result.append((scope, record))
    return result


def humanization_errors(m, paths):
    project = Path(m["project_dir"]).resolve()
    errors = []
    report_path = project / "output/final-humanization.json"
    try:
        if report_path.resolve() not in {(project / p).resolve() for p in paths}:
            raise ValueError("final_humanization must submit output/final-humanization.json")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if report.get("status") != "PASS" or report.get("draft_approval_hash") != m["stages"]["draft_approval"].get("artifact_hash"):
            raise ValueError("Humanization must bind the approved draft")
        expected = approved_sources(m)
        records = report.get("documents", [])
        observed = {(r.get("scope"), r.get("original", {}).get("path"), r.get("original", {}).get("sha256")) for r in records}
        if observed != {(scope, r["path"], r["sha256"]) for scope, r in expected}:
            raise ValueError("Humanization originals do not cover the approved main, supplement and caption inventory")
        scopes = {r.get("scope") for r in records}
        if not {"main", "supplement", "captions"}.issubset(scopes):
            raise ValueError("Humanization must cover main, supplement and all captions")
        supplied = {(project / p).resolve() for p in paths}
        for record in records:
            original = checked(project, record["original"])
            edited = checked(project, record["edited"])
            diff = checked(project, record["diff"])
            if original == edited:
                raise ValueError("Preserve original prose; humanization writes a separate revised artifact")
            if not {original, edited, diff}.issubset(supplied):
                raise ValueError("Humanization originals, revisions and diffs must be frozen stage artifacts")
            if record.get("semantic_checks") != {"quantities": True, "equations": True, "assumptions": True, "claim_strength": True, "negative_results": True}:
                raise ValueError("Humanization semantic checks are incomplete")
        if any(not m["stages"].get(s, {}).get("state") == "VERIFIED" for s in ["draft_approval"]):
            raise ValueError("Humanization requires independently approved draft")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        errors.append("Final humanization: " + str(exc))
    return errors


def submission_errors(m, stage, paths, producer):
    errors = []
    needed = SKILLS.get(stage)
    if stage == "visual_abstract_concept":
        needed = m.get("visual_generator", needed)
    if needed:
        selected = producer.get("selected_skills", [])
        matches = [s for s in selected if s.get("name") == needed]
        if not matches:
            errors.append(f"{stage}: actual {needed} skill provenance required")
        for item in matches:
            path = Path(item.get("path", ""))
            if not path.is_file() or digest(path) != item.get("sha256"):
                errors.append(f"{stage}: selected skill source missing or changed")
    if stage == "draft_approval":
        try:
            approved_sources(m, paths)
        except (ValueError, KeyError, TypeError, OSError) as exc:
            errors.append("Draft content inventory: " + str(exc))
    if stage == "final_humanization":
        errors.extend(humanization_errors(m, paths))
    return errors


def acceptance_errors(m):
    errors = []
    try:
        validate_options(m["research"])
    except ValueError as exc:
        errors.append(str(exc))
    for stage, skill in SKILLS.items():
        current = m["stages"].get(stage, {})
        paths = [a["path"] for a in current.get("artifacts", [])]
        uses = [u for u in m.get("skill_use", []) if u.get("stage") == stage
                and u.get("native_task_id") == current.get("producer", {}).get("native_task_id")]
        if not uses:
            errors.append(stage + ": current native skill use receipt missing")
        else:
            errors.extend(submission_errors(m, stage, paths, {"selected_skills": uses[-1]["skills"]}))
    project = Path(m["project_dir"]).resolve()
    try:
        contract = json.loads((project / "deliverables.json").read_text(encoding="utf-8"))
        # The report and its measurements are included in the independently reviewed
        # submission stage; no unreviewed coordinator PASS flag can satisfy this.
        stage = m["stages"].get("submission_package", {})
        tracked = {r["path"]: r["sha256"] for r in stage.get("artifacts", [])}
        report_file = project / "output/submission-production.json"
        if tracked.get("output/submission-production.json") != digest(report_file):
            raise ValueError("Submission production report is not a current reviewed artifact")
        report = json.loads(report_file.read_text(encoding="utf-8"))
        if report.get("status") != "PASS":
            raise ValueError("Submission production inspection did not pass")
        style = report.get("style", {})
        expected = {"profile": "V2", "columns": 2, "body_font": "Latin Modern Roman",
                    "body_size_pt": 10, "paper_size": "US Letter", "link_color": "#CD005C",
                    "all_pages_inspected": True, "graphical_abstract_in_abstract_box": True}
        if any(style.get(k) != v for k, v in expected.items()):
            raise ValueError("Required V2 typography or rendered-page inspection missing")
        for key in ("manuscript_pdf", "supplement_pdf", "manuscript_tex", "supplement_tex"):
            record = report.get("documents", {}).get(key, {})
            checked(project, record)
            if record.get("path") != contract.get(key):
                raise ValueError("Final inspection does not bind delivered " + key)
        human = json.loads((project / "output/final-humanization.json").read_text(encoding="utf-8"))
        for scope, key in (("main", "manuscript_tex"), ("supplement", "supplement_tex")):
            if not any(r.get("scope") == scope and r.get("edited", {}).get("path") == contract.get(key) for r in human["documents"]):
                raise ValueError("Delivered source is not the final humanized " + scope + " artifact")
        inspected = checked(project, report["page_inspection"])
        if tracked.get(inspected.relative_to(project).as_posix()) != digest(inspected):
            raise ValueError("Rendered page inspection must be independently reviewed")
        archive = checked(project, report["archive"])
        if tracked.get(archive.relative_to(project).as_posix()) != digest(archive):
            raise ValueError("Submission archive must be independently reviewed")
        required = {contract[k] for k in ("manuscript_pdf", "supplement_pdf", "manuscript_tex", "supplement_tex", "references_bib")}
        required.update(contract["reproducibility_code"])
        for group in ("main_figures", "supplementary_figures"):
            for fig in contract[group]:
                required.update(fig[k] for k in ("pdf", "svg", "png", "source"))
        required.update(contract["visual_abstract"][k] for k in ("pdf", "svg", "png", "source"))
        with zipfile.ZipFile(archive) as z:
            names = z.namelist()
            if len(names) != len(set(names)):
                raise ValueError("Duplicate archive entries")
            if "visual_generator" in m:
                delivery = report.get("release_handoff", {})
                pointer = checked(project, delivery["repository_record"])
                required.add(pointer.relative_to(project).as_posix())
                repo = json.loads(pointer.read_text(encoding="utf-8"))
                if repo.get("status") == "verified":
                    import re
                    if not (str(repo.get("url", "")).startswith("https://github.com/") and
                            re.fullmatch("[0-9a-f]{40}", str(repo.get("commit", ""))) and
                            repo.get("remote_commit") == repo["commit"] and
                            (repo.get("visibility") == "private" or repo.get("visibility_authorization"))):
                        raise ValueError("Missing verified repository identity, visibility or commit")
                elif repo.get("status") not in {"inapplicable", "restricted"} or not repo.get("reason"):
                    raise ValueError("Repository handoff needs verified remote or justified exception")
            for name in required:
                local = (project / name).resolve()
                if not local.is_relative_to(project) or hashlib.sha256(z.read(name)).hexdigest() != digest(local):
                    raise ValueError("Submission archive omits or changes required artifact: " + name)
    except (ValueError, KeyError, TypeError, OSError, zipfile.BadZipFile) as exc:
        errors.append("Submission production: " + str(exc))
    return errors
