"""Select a small task-specific skill packet and record its provenance."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from .core import PipelineError

ROOT = Path(__file__).resolve().parents[1]
TASK_SKILLS = {
    "literature": ["vendor/skills/k-dense/skills/literature-review/SKILL.md", "vendor/skills/nature/skills/nature-academic-search/SKILL.md"],
    "methodology": ["vendor/skills/k-dense/skills/experimental-design/SKILL.md"],
    "mathematics": ["vendor/skills/k-dense/skills/sympy/SKILL.md"],
    "analysis_reproducibility": ["vendor/skills/k-dense/skills/statistical-analysis/SKILL.md"],
    "figures": ["vendor/skills/nature/skills/nature-figure/SKILL.md"],
    "manuscript_text": ["vendor/skills/nature/skills/nature-writing/SKILL.md"],
    "supplement": ["vendor/skills/k-dense/skills/scientific-writing/SKILL.md"],
    "citations": ["vendor/skills/nature/skills/nature-citation/SKILL.md"],
    "visual_abstract_concept": ["skills/ai-figure-design/SKILL.md"],
    "visual_abstract": [str(Path.home()/".codex/skills/scientific-svg-redraw/SKILL.md")],
    "final_humanization": ["skills/humanize-scientific-writing/SKILL.md"],
}


def verify_bundle(name, directory=None):
    """Validate the skill and its support files before reading instructions."""
    if name not in {"humanize-scientific-writing", "ai-figure-design"}:
        raise PipelineError("Unknown bundled skill")
    pin = ROOT / "references" / (name + "-dependency.json")
    spec = json.loads(pin.read_text(encoding="utf-8"))
    root = Path(directory).expanduser().resolve() if directory else ROOT / "skills" / name
    if not directory and root.resolve() != root:
        raise PipelineError("Unexpected bundled skill link")
    items = spec["files"]
    if spec.get("name") != name or not any(i["path"] == "SKILL.md" for i in items):
        raise PipelineError("Invalid skill inventory")
    for item in items:
        path = root / item["path"]
        if (not path.resolve().is_relative_to(root) or path.resolve() != path
                or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]):
            raise PipelineError(name + " dependency missing or changed: " + item["path"])
    return {"root": str(root), "pin_sha256": hashlib.sha256(pin.read_bytes()).hexdigest(), "files": items}


def select(task, paths=None, profile=None, generator="imagegen"):
    key = "figures" if task.startswith("figure_") else task
    selected = list(paths or TASK_SKILLS.get(key, []))
    if key == "visual_abstract_concept" and paths is None and generator == "imagegen":
        selected = [str(Path.home()/".codex/skills/.system/imagegen/SKILL.md")]
    result = []
    for value in dict.fromkeys(selected):
        path = Path(value).expanduser()
        if paths is None and value.startswith("skills/"):
            path = Path(verify_bundle(path.parent.name)["root"]) / "SKILL.md"
        if paths is None and value.startswith("vendor/skills/"):
            from .companions import locate
            path = locate(path.parts[2], path.parent.name)
        if not path.is_absolute(): path = ROOT/path
        path = path.resolve()
        if not path.is_file(): raise PipelineError("Selected skill unavailable: "+str(path))
        content = path.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        result.append({"name": path.parent.name, "path": str(path), "sha256": digest,
                       "version": "content-sha256:"+digest, "artifact": None})
    return result


def record(pipe, task, paths=None, artifacts=None):
    selected = select(task, paths, profile=pipe.load().get("execution_profile"), generator=pipe.load().get("visual_generator", "ai-figure-design"))
    from .isolation import contained, sha
    with pipe._lock():
        m=pipe.load()
        sources=[{"path": str(p), "sha256": sha(contained(Path(m["project_dir"]),p,exists=True))} for p in (artifacts or [])]
        m.setdefault("skill_use", []).append({"task": task, "skills": selected, "artifacts": sources})
        pipe._save(m,"skills_selected",m["skill_use"][-1])
    return selected
