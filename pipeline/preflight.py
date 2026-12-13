"""Upfront input and local capability validation."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
from typing import Any

from .core import PipelineError


def validate(project: str | Path, config: str | Path) -> dict[str, Any]:
    project_path = Path(project).resolve()
    from .isolation import validate_roots
    validate_roots(project_path)
    config_path = Path(config).resolve()
    errors: list[str] = []
    if not config_path.is_file() or not config_path.is_relative_to(project_path):
        raise PipelineError("project.yaml must exist inside the project directory")
    try:
        import yaml  # type: ignore
    except ImportError as exc:
        raise PipelineError("PyYAML is required to read project.yaml") from exc
    try:
        value = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise PipelineError(f"Cannot parse project.yaml: {exc}") from exc
    if not isinstance(value, dict):
        raise PipelineError("project.yaml must be a mapping")
    return validate_v3(project_path, config_path, value)


def validate_v3(project_path, config_path, value):
    """Research intake permits pending venue/declarations and theory-only inputs."""
    from .isolation import contained, sha
    from .readiness import execution_settings
    from .budgets import initialize
    from .providers import profile
    errors=[]; capabilities={"model_execution":"NOT_PERFORMED"}
    try:
        value = {**value, "execution_profile": profile(value.get("execution_profile"))}
    except PipelineError as exc:
        errors.append(str(exc))
    value=dict(value)
    for field in ("data","additional_material"):
        if not isinstance(value.get(field,[]),list):
            errors.append(field+": must be a list"); value[field]=[]
    for field in ("rights","instructions","execution","research_budget"):
        if not isinstance(value.get(field,{}),dict):
            errors.append(field+": must be a mapping"); value[field]={}
    if not isinstance(value.get("title"),str) or not value["title"].strip(): errors.append("title: required")
    direction=value.get("research_direction") or value.get("research_question") or value.get("hypothesis")
    if isinstance(direction,dict): direction=direction.get("statement") or direction.get("scope")
    if not isinstance(direction,str) or not direction.strip(): errors.append("Provide a research direction, question or provisional hypothesis")
    elif direction in {"State the bounded scientific direction and why it matters","State the initial question","State a provisional explanation or conjecture"}:
        errors.append("Replace the research direction template with the actual scientific question")
    if value.get("study_type","hybrid") not in {"theoretical","empirical","theoretical-computational","hybrid"}:
        errors.append("Unknown study_type")
    materials=[*value.get("data",[]),*value.get("additional_material",[])]
    if not materials and value.get("study_type","hybrid") in {"empirical","hybrid","theoretical-computational"}:
        errors.append("Computational or empirical research requires authorized data/code/material inputs")
    for item in materials:
        try:
            name=item.get("path") if isinstance(item,dict) else item
            contained(project_path,name,exists=True)
        except (ValueError,TypeError,OSError) as exc: errors.append("Input unavailable: "+str(exc))
    if materials and value.get("rights",{}).get("data_use_authorized") is not True:
        errors.append("rights.data_use_authorized must confirm supplied material access")
    try:
        value["execution"]=execution_settings(value.get("execution",{}))
        if value["execution"]["mode"]=="unattended" and value["execution"].get("unattended_authorized") is not True:
            errors.append("Unattended execution requires explicit user authorization")
        scratch={}; initialize(scratch,value.get("research_budget",{}))
    except (ValueError,TypeError,PipelineError) as exc: errors.append(str(exc))
    for key in ("literature_target","core_papers_to_examine","main_figures","supplementary_figures"):
        val=value.get("instructions",{}).get(key)
        if val is not None and (type(val) is not int or val<0): errors.append(key+": nonnegative target required")
    from .submission import new_options
    try:
        targets = {k: v for k, v in value.get("instructions", {}).items() if k in {"main_figures", "supplementary_figures", "supplement_required"}}
        visual_cfg = value.get("instructions", {}).get("visual_abstract", {})
        if isinstance(visual_cfg, dict):
            targets["visual_abstract"] = visual_cfg.get("enabled", True)
        new_options(targets)
    except ValueError as exc:
        errors.append(str(exc))
    from scripts.install_agents import validate_source,digest
    for name,source in validate_source().items():
        installed=project_path/".codex/agents"/source.name
        if not installed.is_file() or digest(installed)!=digest(source): errors.append("Project agent unavailable or conflicting: "+name)
    visual=value.get("instructions",{}).get("visual_abstract",{})
    strict = value.get('instructions', {}).get('require_complete_preflight', False)
    if not isinstance(visual,dict):
        errors.append("instructions.visual_abstract must be a mapping"); visual={}
    if visual.get("enabled",True):
        from .figure_design import verify_figure_design
        try:
            if visual.get("generator", "imagegen") == "imagegen":
                from .skills import select
                capabilities["imagegen"] = select("visual_abstract_concept")
            elif visual.get("generator") == "ai-figure-design":
                capabilities["figure_design"] = verify_figure_design(visual.get("figure_design_skill_dir"))
            else:
                errors.append("Unknown graphical-abstract generator")
        except (OSError,ValueError,PipelineError) as exc:
            capabilities["figure_design"]={"status":"UNAVAILABLE_DEFERRED_TO_VISUAL_STAGE","reason":str(exc)}
            if strict: errors.append('Required figure design: ' + str(exc))
        if strict:
            from .visual_abstract import verify_redraw, resolve_corpus
            try:
                path = Path(visual.get('redraw_skill_dir', str(Path.home()/'.codex/skills/scientific-svg-redraw'))).expanduser()
                capabilities['redraw'] = verify_redraw(str(path if path.is_absolute() else project_path/path))
            except (OSError,ValueError,PipelineError) as exc:
                errors.append('Required editable redraw: ' + str(exc))
            if visual.get("generator", "imagegen") != "imagegen" or visual.get("reference_pack_dir"):
                try:
                    path = Path(visual['reference_pack_dir']).expanduser()
                    capabilities['reference_corpus'] = resolve_corpus(str(path if path.is_absolute() else project_path/path))
                except (KeyError,OSError,ValueError,PipelineError) as exc:
                    errors.append('Required graphical reference corpus: ' + str(exc))
        # Optional corpus and redraw availability can be supplied at the draft stage.
        capabilities["image_generation"]="NATIVE_TOOL_CHECK_DEFERRED_TO_VISUAL_STAGE"
        capabilities["editable_reconstruction"]="SKILL_CHECK_REQUIRED_AT_VISUAL_STAGE"
    else: capabilities["image_generation"]="NOT_APPLICABLE"
    capabilities["codex_cli"]=shutil.which("codex")
    capabilities["native_agents"]="PROJECT_FILES_VERIFIED_HOST_RECEIPTS_REQUIRED"
    capabilities["tex_engine"]=shutil.which("pdflatex") or shutil.which("xelatex") or shutil.which("tectonic") or "DEFERRED_TO_LAYOUT"
    if strict:
        if capabilities['tex_engine'] == 'DEFERRED_TO_LAYOUT':
            errors.append('A working TeX route must be configured before paid research')
        provider = value.get('execution_profile', {})
        if provider.get('tools', {}).get('executor') == 'codex_reviewed_host':
            interpreter = Path(provider['tools']['host_python'])
            if not interpreter.is_file():
                errors.append('Project host Python is unavailable')
            else:
                try:
                    check = subprocess.run([str(interpreter), '-B', '-c',
                        'import yaml,numpy,scipy,matplotlib,sympy,fitz,reportlab,svglib,PIL,pypdf;print("available")'],
                        capture_output=True, text=True, timeout=60, check=False)
                    if check.returncode: errors.append('Project numerical/PDF/export dependencies are unavailable')
                    capabilities['project_python_imports'] = 'PASS' if not check.returncode else 'FAIL'
                except (OSError, subprocess.TimeoutExpired) as exc:
                    errors.append('Project Python dependency check failed: ' + type(exc).__name__)
    capabilities["venue_status"]="UNVERIFIED" if not value.get("target_journal") else "OFFICIAL_RULES_VERIFICATION_REQUIRED"
    capabilities["declarations"]="HUMAN_ATTESTATION_REQUIRED_BEFORE_SUBMISSION"
    return {"ok":not errors,"errors":errors,"capabilities":capabilities,"config_path":str(config_path),"config":value}


def validate_legacy_config(project_path, config_path, value):
    """Retained for inspecting historical intake rules, never new V3 launches."""
    errors=[]
    from .profile_setup import metadata_errors
    errors.extend(metadata_errors(value))
    def placeholder(text):
        return isinstance(text, str) and text.strip().lower().startswith(("replace with", "specify ", "state the ", "state a "))
    for field in ("title", "hypothesis", "research_question", "target_journal"):
        if not isinstance(value.get(field), str) or not value[field].strip():
            errors.append(f"{field}: required nonempty text")
        elif placeholder(value[field]):
            errors.append(f"{field}: replace template placeholder with real configuration")
    authors = value.get("authors")
    if not isinstance(authors, list) or not authors or not all(isinstance(x, dict) and x.get("name") for x in authors):
        errors.append("authors: list of named authors required")
    elif any(placeholder(x.get("name")) or
             (not x.get("affiliations") and (placeholder(x.get("affiliation")) or not x.get("affiliation"))) or
             (x.get("affiliations") is not None and
              (not isinstance(x["affiliations"], list) or not x["affiliations"] or
               any(not isinstance(a, str) or not a.strip() or placeholder(a) for a in x["affiliations"])))
             for x in authors):
        errors.append("authors: real name and affiliation or explicit independent-researcher statement required")
    style = value.get("instructions", {}).get("figure_style", {})
    reference = style.get("reference") if isinstance(style, dict) else None
    if isinstance(reference, dict) and isinstance(reference.get("path"), str):
        from .isolation import contained, sha
        try:
            paper = contained(project_path, reference["path"], exists=True)
            if sha(paper) != reference.get("sha256"):
                errors.append("Palette reference hash mismatch")
        except (ValueError, OSError) as exc:
            errors.append(str(exc))
    data = value.get("data")
    if not isinstance(data, list) or not data:
        errors.append("data: nonempty list of input files required")
    else:
        for i, item in enumerate(data):
            path_text = item.get("path") if isinstance(item, dict) else item
            if not isinstance(path_text, str):
                errors.append(f"data[{i}]: path required")
                continue
            path = (project_path / path_text).resolve()
            if not path.is_relative_to(project_path) or not path.is_file():
                errors.append(f"data[{i}]: missing or outside project: {path_text}")
    instructions = value.get("instructions")
    if isinstance(instructions, dict) and instructions.get("initial_draft"):
        draft_name = instructions["initial_draft"]
        if not isinstance(draft_name, str):
            errors.append("instructions.initial_draft: project-relative file path required")
        else:
            draft = (project_path / draft_name).resolve()
            if not draft.is_relative_to(project_path) or not draft.is_file():
                errors.append(f"instructions.initial_draft: missing or outside project: {draft_name}")
    rights = value.get("rights")
    if not isinstance(rights, dict) or rights.get("data_use_authorized") is not True:
        errors.append("rights.data_use_authorized: explicit true required")
    declarations = value.get("declarations")
    for field in ("funding", "competing_interests", "ethics"):
        if not isinstance(declarations, dict) or not isinstance(declarations.get(field), str) or not declarations[field].strip():
            errors.append(f"declarations.{field}: explicit statement required")
        elif placeholder(declarations[field]):
            errors.append(f"declarations.{field}: replace template placeholder")
    capabilities: dict[str, Any] = {}
    executable = shutil.which("codex")
    if executable is None:
        errors.append("Codex CLI unavailable; install and authenticate Codex")
    else:
        for args, key in (([executable, "exec", "--help"], "codex_exec"),
                          ([executable, "exec", "resume", "--help"], "codex_resume")):
            result = subprocess.run(args, capture_output=True, text=True, timeout=20, check=False)
            capabilities[key] = result.returncode == 0
            if result.returncode != 0:
                errors.append(f"Codex CLI capability unavailable: {key}")
    capabilities["tex_engine"] = shutil.which("pdflatex") or shutil.which("xelatex") or shutil.which("tectonic")
    if not capabilities["tex_engine"]:
        errors.append("No TeX engine found (pdflatex, xelatex, or tectonic)")
    import importlib.util
    import importlib.metadata
    capabilities["dependency_versions"] = {}
    for module, distribution in (("reportlab", "reportlab"), ("svglib", "svglib"), ("pymupdf", "PyMuPDF"),
                                 ("matplotlib", "matplotlib"), ("yaml", "PyYAML")):
        if importlib.util.find_spec(module) is None:
            errors.append(f"Required export/runtime dependency unavailable: {distribution}")
        else:
            try: capabilities["dependency_versions"][distribution] = importlib.metadata.version(distribution)
            except importlib.metadata.PackageNotFoundError: capabilities["dependency_versions"][distribution] = "UNKNOWN"
    try:
        from matplotlib import font_manager
        capabilities["font_file"] = font_manager.findfont(font_manager.FontProperties(family=["Arial", "Liberation Sans", "DejaVu Sans"]), fallback_to_default=False)
    except (ImportError, ValueError) as exc:
        errors.append("Required figure font unavailable: " + str(exc))
    visual = value.get("instructions", {}).get("visual_abstract", {})
    from .visual_abstract import resolve_corpus, verify_redraw
    for key, function in (("reference_pack_dir", resolve_corpus), ("redraw_skill_dir", verify_redraw)):
        if key == "reference_pack_dir" and visual.get("generator", "imagegen") == "imagegen" and not visual.get(key):
            continue
        directory = visual.get(key)
        if not isinstance(directory, str) or not directory:
            errors.append(f"instructions.visual_abstract.{key}: required")
        else:
            path=Path(directory).expanduser()
            try: capabilities[key] = function(str(path if path.is_absolute() else project_path/path))
            except (PipelineError, ValueError, OSError) as exc: errors.append(str(exc))
    # The installed dependency is guidance, not a second state manager.
    if visual.get("generator", "imagegen") == "ai-figure-design":
        from .figure_design import verify_figure_design
        directory = visual.get("figure_design_skill_dir")
        try:
            path = Path(directory).expanduser() if directory else None
            if path and not path.is_absolute(): path = project_path / path
            capabilities["figure_design"] = verify_figure_design(str(path) if path else None)
        except (PipelineError, ValueError, OSError) as exc:
            errors.append(str(exc))
    elif visual.get("generator", "imagegen") == "imagegen":
        from .skills import select
        try: capabilities["imagegen"] = select("visual_abstract_concept")
        except PipelineError as exc: errors.append(str(exc))
    elif visual.get("generator") not in (None, "legacy"):
        errors.append("Unknown graphical-abstract generator")
    from scripts.install_agents import validate_source, digest
    for name, source in validate_source().items():
        current = project_path / ".codex" / "agents" / source.name
        if not current.is_file() or digest(current) != digest(source):
            errors.append(f"Missing or conflicting project agent definition: {name}")
    execution=value.get("execution", {})
    from .readiness import execution_settings
    try:
        value["execution"] = execution = execution_settings(execution)
    except (ValueError, TypeError) as exc:
        errors.append(str(exc))
        execution = {}
    if execution.get("sandbox", "workspace-write") != "workspace-write":
        errors.append("execution.sandbox must be workspace-write for isolated unattended runs")
    for key in ("max_runtime_seconds", "max_total_turns"):
        limit=execution.get(key)
        if limit is not None and (not isinstance(limit,int) or isinstance(limit,bool) or limit<1):
            errors.append(f"execution.{key}: positive integer or null required")
    capabilities["sandbox"] = "WORKSPACE_WRITE_REQUESTED_RUNTIME_VERIFICATION_PENDING"
    capabilities["agent_discovery"] = "FILES_VERIFIED_NATIVE_DISCOVERY_PENDING"
    capabilities["watchdog"] = ("REGISTRATION_REQUIRED_BEFORE_UNATTENDED_START"
                               if execution.get("mode") == "unattended" else "NOT_REQUIRED_FOREGROUND")
    # Codex image tools are host-dependent and not exposed by a stable CLI
    # capability query. Require a genuine one-time native image-generation
    # probe before literature/analysis begins; never infer availability from
    # a config claim. Its signed result is an input_provenance artifact.
    capabilities["image_generation"] = "REQUIRES_NATIVE_PROBE"
    return {"ok": not errors, "errors": errors, "capabilities": capabilities,
            "config_path": str(config_path), "config": value}


def write_report(result: dict[str, Any], path: str | Path) -> None:
    clean = {k: v for k, v in result.items() if k != "config"}
    Path(path).write_text(json.dumps(clean, indent=2, sort_keys=True) + "\n", encoding="utf-8")
