"""Deterministic, file-backed scientific workflow state machine.

This module deliberately does not ask a model whether the project is done.
Only current files, hashes, validated independent reports, and the declared
dependency graph can satisfy the acceptance predicate.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import struct
import time
from typing import Any, Iterator
import xml.etree.ElementTree as ET
import zipfile
import uuid


class PipelineError(RuntimeError):
    pass


def _stage(name: str, dependencies: list[str], phase: str = "science") -> dict[str, Any]:
    return {"name": name, "dependencies": dependencies, "phase": phase}


# Evidence dependencies are acyclic. Presentation work depends on verified
# science; layout revisions cannot invalidate analysis because no reverse edge
# points from presentation into the scientific subgraph.
V2_STAGES: list[dict[str, Any]] = [
    _stage("input_provenance", []),
    _stage("literature", ["input_provenance"]),
    _stage("methodology", ["input_provenance", "literature"]),
    _stage("mathematics", ["methodology"]),
    _stage("analysis_reproducibility", ["methodology", "mathematics"]),
    _stage("results_claims", ["analysis_reproducibility", "literature"]),
    _stage("manuscript_text", ["results_claims", "mathematics", "literature"], "presentation"),
    *[_stage(f"figure_{n}", ["results_claims"], "presentation") for n in range(1, 7)],
    *[_stage(f"figure_s{n}", ["results_claims"], "presentation") for n in range(1, 6)],
    _stage("supplement", ["results_claims", "mathematics", "analysis_reproducibility"], "presentation"),
    _stage("citations", ["literature", "manuscript_text", "supplement"], "presentation"),
    _stage("draft_layout_compilation", ["manuscript_text", "supplement", "citations",
        *[f"figure_{n}" for n in range(1, 7)], *[f"figure_s{n}" for n in range(1, 6)]], "presentation"),
    _stage("draft_approval", ["draft_layout_compilation"], "integration"),
    _stage("visual_abstract_concept", ["draft_approval"], "presentation"),
    _stage("visual_abstract", ["visual_abstract_concept", "draft_approval"], "presentation"),
    _stage("layout_compilation", ["draft_approval", "visual_abstract",
        "manuscript_text", "supplement", "citations", *[f"figure_{n}" for n in range(1, 7)],
        *[f"figure_s{n}" for n in range(1, 6)]], "presentation"),
    _stage("whole_review_1", ["layout_compilation"], "integration"),
    _stage("whole_review_2", ["whole_review_1"], "integration"),
    _stage("whole_review_3", ["whole_review_2"], "integration"),
    _stage("final_audit", ["whole_review_3"], "integration"),
]
# Old runs retain their stored graph and original deliverable checks; no migration.
LEGACY_STAGE_NAMES = ({s["name"] for s in V2_STAGES} - {
    "draft_layout_compilation", "draft_approval", "visual_abstract_concept", "visual_abstract"
}) | {"figure_1_concept"}

from .research import build_graph
DEFAULT_STAGES = build_graph()

STATES = {
    "PENDING", "RUNNING", "OUTPUT_READY", "REVIEW_1", "REVISION_1",
    "REVIEW_2", "REVISION_2", "REVIEW_3", "REVISION_3", "VERIFIED",
    "INVALIDATED", "INTERRUPTED", "BLOCKED", "COMPLETE",
}
SEVERITIES = {"INFO", "MINOR", "MAJOR", "CRITICAL"}
VERDICTS = {"PASS", "FAIL"}


def file_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _json_hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def _editable_pptx(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as archive:
            slides = [n for n in archive.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
            if not slides:
                return False
            root = ET.fromstring(archive.read(slides[0]))
        ns = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main",
              "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        return bool(root.findall(".//p:sp", ns)) and bool(root.findall(".//a:t", ns)) and not root.findall(".//p:pic", ns)
    except (OSError, ValueError, ET.ParseError, zipfile.BadZipFile):
        return False


def _editable_svg(path: Path) -> bool:
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return False
    local = lambda tag: tag.rsplit("}", 1)[-1]
    tags = {local(element.tag) for element in root.iter()}
    return "svg" in tags and "text" in tags and bool(tags & {"path", "line", "rect", "circle", "polygon", "polyline", "ellipse"})


def _png_resolution(path: Path, width_in: float | None, height_in: float | None) -> bool:
    """Check PNG IHDR and pHYs with stdlib; require 300 dpi at intended size."""
    try:
        with path.open("rb") as stream:
            if stream.read(8) != b"\x89PNG\r\n\x1a\n":
                return False
            width = height = 0
            dpi = None
            for _ in range(20):
                size_raw = stream.read(4)
                if len(size_raw) != 4:
                    break
                size = struct.unpack(">I", size_raw)[0]
                kind = stream.read(4)
                payload = stream.read(size)
                stream.read(4)  # CRC; image decoder performs full validation.
                if kind == b"IHDR" and len(payload) >= 8:
                    width, height = struct.unpack(">II", payload[:8])
                elif kind == b"pHYs" and len(payload) == 9 and payload[8] == 1:
                    x, y = struct.unpack(">II", payload[:8])
                    dpi = min(x, y) * 0.0254
                elif kind == b"IDAT":
                    break
        if not width or not height:
            return False
        if width_in is not None and height_in is not None:
            return width / width_in >= 299.9 and height / height_in >= 299.9
        return dpi is not None and dpi >= 299.9
    except (OSError, ValueError, struct.error, ZeroDivisionError):
        return False


class Pipeline:
    def __init__(self, run_dir: str | Path):
        self.root = Path(run_dir).resolve()
        self.manifest_path = self.root / "manifest.json"
        self.journal_path = self.root / "journal.jsonl"
        self.reports_dir = self.root / "review_reports"

    @classmethod
    def init(cls, run_dir: str | Path, project_dir: str | Path,
             stages: list[dict[str, Any]] | None = None, *, config: Path | None = None,
             research_options: dict[str, Any] | None = None,
             provider_options: dict[str, Any] | None = None) -> "Pipeline":
        from .providers import profile
        profile(provider_options)
        from .isolation import validate_roots, project_identity, freeze
        try:
            project = validate_roots(project_dir, run_dir)
        except ValueError as exc:
            raise PipelineError(str(exc)) from exc
        obj = cls(run_dir)
        if obj.manifest_path.exists():
            raise PipelineError(f"Run already initialized: {obj.root}")
        from .research import initialize as research_initialize
        if stages is None:
            from .submission import new_options
            try:
                research_options = new_options(research_options)
            except ValueError as exc:
                raise PipelineError(str(exc)) from exc
        try:
            research = research_initialize(research_options)
            graph = stages if stages is not None else build_graph(research_options)
        except ValueError as exc:
            raise PipelineError(str(exc)) from exc
        from .providers import profile, profile_hash
        provider_profile = profile(provider_options)
        cls._check_graph(graph)
        obj.root.mkdir(parents=True, exist_ok=True)
        obj.reports_dir.mkdir(exist_ok=True)
        manifest = {
            "schema_version": 3,
            "skill_generation": "v3",
            "execution_profile": provider_profile, "execution_profile_hash": profile_hash(provider_profile),
            "provider_assignments": {},
            # This opt-in lives only on newly initialized manifests. Existing
            # runs retain their stored sequential review contract.
            "execution_repair_version": 1,
            "evidence_closure_version": 1,
            "execution": {"mode": "foreground", "restart_required": False, "max_parallel_stages": 3},
            "share_release_version": int(stages is None),
            "share_word_requested": (research_options or {}).get("share_word", False) is True,
            "post_acceptance_combination": 1 if stages is None else 0,
            "neurips_abstract_version": int(stages is None),
            "visual_generator": (research_options or {}).get("visual_generator", "imagegen") if stages is None else "ai-figure-design",
            "figure_design_integration": int(stages is None and (research_options or {}).get("visual_generator") == "ai-figure-design"),
            "project_id": project_identity(project), "run_id": str(uuid.uuid4()),
            "frozen": freeze(project, obj.root, config), "session_bindings": {},
            "runtime": {"batch": 0, "turns": 0, "failures": {}, "recovery": None},
            "control": {"paused": False, "cancelled": False},
            "mandatory_stages": [item["name"] for item in graph],
            "project_dir": str(Path(project_dir).resolve()),
            "created_at": _utc(),
            "project_state": "RUNNING",
            "research": research,
            "full_research_workflow": stages is None,
            "native_tasks": {},
            "stages": {
                item["name"]: {
                    "phase": item["phase"], "dependencies": item["dependencies"],
                    "state": "PENDING", "artifacts": [], "artifact_hash": None,
                    "reviews": [], "certification": None, "attempts": 0,
                    "blocked_reason": None,
                    "risk": item.get("risk", "ordinary"),
                    "reviews_required": item.get("reviews_required", 1),
                }
                for item in graph
            },
            "order": [item["name"] for item in graph],
            "sessions": {}, "unresolved_obligations": [],
            "reproduction_record_hash": None,
            "next_action": {"stage": graph[0]["name"], "action": "execute"},
        }
        from .budgets import initialize as initialize_budget
        initialize_budget(manifest, research.get("research_budget", {}))
        obj._save(manifest, "initialized", {"project_dir": manifest["project_dir"]})
        return obj

    @staticmethod
    def _check_graph(graph: list[dict[str, Any]]) -> None:
        names = [item["name"] for item in graph]
        if len(names) != len(set(names)) or not names:
            raise PipelineError("Stage names must be unique and nonempty")
        seen: set[str] = set()
        for item in graph:
            if item.get("phase") not in {"science", "presentation", "integration"}:
                raise PipelineError("Invalid stage phase")
            if item.get("reviews_required", 1) not in (1, 2):
                raise PipelineError("Ordinary stages require one review; high risk stages require two")
            if not isinstance(item.get("dependencies"), list):
                raise PipelineError("Dependencies must be a list")
            for dependency in item["dependencies"]:
                if dependency not in seen:
                    raise PipelineError(f"Dependency {dependency} must precede {item['name']}; graph must be acyclic")
                if item["phase"] == "science" and next(x for x in graph if x["name"] == dependency)["phase"] != "science":
                    raise PipelineError("Scientific stage cannot depend on presentation or integration")
            seen.add(item["name"])

    @contextmanager
    def _lock(self) -> Iterator[None]:
        from .isolation import file_lock
        if self.manifest_path.exists():
            self._require_v3(self.load())
        try:
            with file_lock(self.root / ".manifest.lock", timeout=20):
                if self.manifest_path.exists():
                    self._require_v3(self.load())
                yield
        except ValueError as exc:
            raise PipelineError(str(exc)) from exc
        return

    def load(self) -> dict[str, Any]:
        from .isolation import contained
        contained(self.root, self.manifest_path)
        if not self.manifest_path.exists():
            raise PipelineError(f"Run not initialized: {self.root}")
        value = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        if value.get("schema_version", 1) >= 2:
            from .isolation import validate_roots
            try:
                validate_roots(value["project_dir"], self.root)
            except ValueError as exc:
                raise PipelineError(str(exc)) from exc
        if value.get("schema_version", 1) < 3:
            value["next_action"] = {"stage": "project", "action": "legacy_read_only"}
        return value

    def _save(self, manifest: dict[str, Any], event: str, detail: dict[str, Any]) -> None:
        from .isolation import contained
        self._require_v3(manifest)
        contained(self.root, self.manifest_path)
        contained(self.root, self.journal_path)
        contained(self.root, self.manifest_path.with_suffix(".json.tmp"))
        manifest["next_action"] = self._next(manifest)
        temp = self.manifest_path.with_suffix(".json.tmp")
        temp.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.replace(temp, self.manifest_path)
        with self.journal_path.open("a", encoding="utf-8") as out:
            out.write(json.dumps({"at": _utc(), "event": event, "detail": detail,
                                  "project_id": manifest.get("project_id"), "run_id": manifest.get("run_id"),
                                  "manifest_hash": file_hash(self.manifest_path)}, sort_keys=True) + "\n")

    @staticmethod
    def _next(manifest: dict[str, Any]) -> dict[str, str] | None:
        if manifest.get("schema_version", 1) < 3:
            return {"stage": "project", "action": "legacy_read_only"}
        if manifest.get("control", {}).get("paused") or manifest.get("control", {}).get("cancelled"):
            return None
        if manifest["project_state"] in {"COMPLETE", "REPORT_COMPLETE"}:
            return None
        if manifest.get("report_mode"):
            stage = manifest["stages"]["technical_report"]
            if stage["state"] == "VERIFIED":
                return {"stage": "project", "action": "close_report"}
            if stage["state"] == "BLOCKED":
                return {"stage": "technical_report", "action": "resolve_blocker"}
            if stage["state"] == "OUTPUT_READY":
                return {"stage": "technical_report", "action": "review_batch"}
            return {"stage": "technical_report", "action": "revise_3" if stage["state"].startswith("REVISION") else "execute"}
        for name in manifest["order"]:
            stage = manifest["stages"][name]
            if stage["state"] in {"VERIFIED", "COMPLETE"}:
                continue
            if stage["state"] == "BLOCKED":
                return {"stage": name, "action": "resolve_blocker"}
            if any(manifest["stages"][d]["state"] != "VERIFIED" for d in stage["dependencies"]):
                continue
            if manifest.get("full_research_workflow", True) and name in {"mathematics", "numerical_qualification", "analysis_reproducibility", "results_claims"}:
                from .research import contracts_readiness
                gate = contracts_readiness(manifest)
                if not gate["ready"]:
                    return {"stage": "project", "action": "record_research_contracts", "reason": "; ".join(gate["reasons"])}
            if stage["phase"] == "presentation" and manifest.get("full_research_workflow", True) and not manifest.get("report_mode"):
                from .research import readiness
                gate = readiness(manifest)
                if not gate["ready"]:
                    missing_contract = any("reviewed direction contract" in reason or "reviewed contribution plan" in reason for reason in gate["reasons"])
                    return {"stage": "project", "action": "record_research_contracts" if missing_contract else "resolve_core_readiness",
                        "reason": "; ".join(gate["reasons"])}
            state = stage["state"]
            if state == "INTERRUPTED":
                state = stage.get("resume_state", "PENDING")
            if state in {"PENDING", "INVALIDATED", "RUNNING"}:
                action = "execute"
            elif state == "OUTPUT_READY":
                from .handoffs import repair_enabled
                action = "review_batch" if repair_enabled(manifest) else "review_1"
            elif state == "REVIEW_1":
                action = "review_1"
            elif state == "REVISION_1":
                action = "revise_1"
            elif state == "REVIEW_2":
                action = "review_2"
            elif state == "REVISION_2":
                action = "revise_2"
            elif state == "REVIEW_3":
                action = "review_3"
            elif state == "REVISION_3":
                if name.startswith("whole_review_") and manifest.get("schema_version") == 3:
                    return {"stage": "project", "action": "repair_final_review", "reason": "Repair the reviewed source stages, then rebuild the paper and repeat fresh final reviews; do not regenerate a review packet as a cosmetic retry"}
                from .visual_abstract import STRICT_STAGES
                from .handoffs import repair_enabled
                action = ("revise_3" if (manifest.get("schema_version", 1) >= 2 or name in STRICT_STAGES) and stage["reviews"]
                          and (any(r["verdict"] == "FAIL" for r in stage["reviews"]) if repair_enabled(manifest)
                               else stage["reviews"][-1]["verdict"] == "FAIL") else "certify_final_hash")
            else:
                action = "execute"
            return {"stage": name, "action": action}
        return {"stage": "project", "action": "audit_acceptance"}

    @staticmethod
    def _require_v3(manifest: dict[str, Any]) -> None:
        if manifest.get("schema_version", 1) != 3:
            raise PipelineError("Legacy run is read-only in V3; use its preserved V2 installation or explicitly create a new V3 run")
        from .providers import ensure_native
        ensure_native(manifest)

    def next_action(self) -> dict[str, str] | None:
        return self.load()["next_action"]

    def configure_research(self, direction: str, applicability: str | None = None, **settings) -> dict[str, Any]:
        """Configure applicability before evidence production; changes afterwards need a branch."""
        from .research import initialize, build_graph, changed_options
        with self._lock():
            m = self.load()
            if any(stage.get("artifact_hash") for stage in m["stages"].values()):
                raise PipelineError("Research graph is frozen after production; record a scientific branch instead")
            try:
                changes = {**settings, "direction": direction}
                if applicability is not None:
                    changes["applicability"] = applicability
                if "submission_contract_version" in changes:
                    raise ValueError("Submission contract version cannot be changed on an existing run")
                cfg = changed_options(m["research"], changes)
                if m["research"].get("submission_contract_version") == 1:
                    from .submission import validate_options
                    validate_options(cfg)
                registry = initialize(cfg)
                graph = build_graph(cfg)
            except ValueError as exc:
                raise PipelineError(str(exc)) from exc
            self._check_graph(graph)
            m["research"] = registry
            m["full_research_workflow"] = True
            m["order"] = [item["name"] for item in graph]
            m["mandatory_stages"] = list(m["order"])
            m["stages"] = {item["name"]: {"phase": item["phase"], "dependencies": item["dependencies"],
                "risk": item["risk"], "reviews_required": item["reviews_required"], "state": "PENDING",
                "artifacts": [], "artifact_hash": None, "reviews": [], "certification": None,
                "attempts": 0, "blocked_reason": None} for item in graph}
            self._save(m, "research_configured", {"direction": direction, "applicability": cfg["applicability"]})
            return registry

    def record_research(self, kind: str, value: dict[str, Any]) -> dict[str, Any]:
        from .research import record, readiness
        with self._lock():
            m = self.load()
            project = Path(m["project_dir"])
            from .handoffs import validate_hash_records
            try:
                value = dict(value)
                value["sources"] = validate_hash_records(project, value.get("sources"), label="registry source")
                if not value["sources"]:
                    raise ValueError("Registry requires source files")
                if kind == "branch":
                    for name in value.get("affected_stages", []):
                        self._stage(m, name)
                    if value.get("parent") not in {"main", *m["research"]["branches"]}:
                        raise ValueError("Branch parent does not exist")
                    budget = m["research_budget"]
                    if value.get("id") not in m["research"]["branches"] and budget["limits"]["branches"] is not None and len(m["research"]["branches"]) >= budget["limits"]["branches"]:
                        raise ValueError("Research branch budget exhausted")
                if kind == "contribution" and value.get("status") == "supported":
                    stages = value.get("evidence_stages", [])
                    if "results_claims" not in stages or any(self._stage(m, name)["state"] != "VERIFIED" or not self._current_artifacts(m, name) for name in stages):
                        raise ValueError("Supported contribution requires current reviewed evidence stages")
                    reviewed_sources = {r["path"]: r["sha256"] for name in stages for r in m["stages"][name]["artifacts"]}
                    if not any(reviewed_sources.get(r["path"]) == r["sha256"] for r in value["sources"]):
                        raise ValueError("Contribution sources must include independently reviewed claim artifacts")
                    value["evidence_versions"] = {name: m["stages"][name]["artifact_hash"] for name in stages}
                    self._bind_registry_record(m, kind, value, m["stages"]["results_claims"])
                if kind in {"direction_contract", "contribution_plan", "method_contract"}:
                    reviewed = self._stage(m, value.get("reviewed_stage", ""))
                    if reviewed["state"] != "VERIFIED" or reviewed["artifact_hash"] != value.get("reviewed_hash") or not self._current_artifacts(m, value["reviewed_stage"]):
                        raise ValueError("Direction and contribution plans require a reviewed current artifact")
                    if not any(r in reviewed["artifacts"] for r in value["sources"]):
                        raise ValueError("Plan source must belong to its reviewed stage")
                    self._bind_registry_record(m, kind, value, reviewed)
                item = record(m["research"], kind, value)
                if kind == "branch":
                    for name in item["affected_stages"]:
                        stage = self._stage(m, name)
                        self._archive_stage(stage)
                        stage["state"] = "INVALIDATED"
                        self._invalidate_descendants(m, name)
                    if item.get("research_options"):
                        from .research import changed_options, build_graph
                        permitted = {"applicability", "mathematics_required", "analysis_required", "numerical_required"}
                        changes = item["research_options"]
                        if not isinstance(changes, dict) or set(changes) - permitted:
                            raise ValueError("Scientific branch may change only explicit study applicability flags")
                        cfg = changed_options(m["research"], changes)
                        graph = build_graph(cfg)
                        self._check_graph(graph)
                        previous = m["stages"]
                        rebuilt = {}
                        for node in graph:
                            name = node["name"]
                            if name in previous:
                                stage = previous[name]
                                if stage["dependencies"] != node["dependencies"]:
                                    self._archive_stage(stage)
                                    stage["state"] = "INVALIDATED"
                                    stage["dependencies"] = node["dependencies"]
                                rebuilt[name] = stage
                            else:
                                rebuilt[name] = {"phase": node["phase"], "dependencies": node["dependencies"], "risk": node["risk"],
                                    "reviews_required": node["reviews_required"], "state": "PENDING", "artifacts": [],
                                    "artifact_hash": None, "reviews": [], "certification": None, "attempts": 0, "blocked_reason": None}
                        m.setdefault("retired_stages", []).append({"reason": item["reason"],
                            "branch": item["id"], "stages": {name: stage for name, stage in previous.items() if name not in rebuilt}, "at": _utc()})
                        m["stages"] = rebuilt
                        m["full_research_workflow"] = True
                        m["order"] = [node["name"] for node in graph]
                        m["mandatory_stages"] = list(m["order"])
                        m["research"].update({key: cfg[key] for key in {"applicability", "mathematics_required", "analysis_required", "numerical_required"}})
                        for name in list(m["order"]):
                            if m["stages"][name]["state"] == "INVALIDATED":
                                self._invalidate_descendants(m, name)
                m["research"]["core_readiness"] = readiness(m)
            except (ValueError, KeyError, TypeError, OSError) as exc:
                raise PipelineError(str(exc)) from exc
            self._save(m, "research_recorded", {"kind": kind, "record": item})
            return item

    @staticmethod
    def _bind_registry_record(m: dict[str, Any], kind: str, value: dict[str, Any], reviewed: dict[str, Any]) -> None:
        """Registry content must be the content that reviewers actually examined."""
        path_name = value.get("record_file")
        if not isinstance(path_name, str) or not path_name:
            raise ValueError("Reviewed registry records require record_file pointing to the examined JSON artifact")
        project = Path(m["project_dir"])
        path = (project / path_name).resolve()
        if not path.is_relative_to(project) or not path.is_file():
            raise ValueError("Registry record_file missing or outside project")
        record = {"path": path.relative_to(project).as_posix(), "sha256": file_hash(path)}
        if record not in reviewed["artifacts"] or record not in value["sources"]:
            raise ValueError("Registry record_file must be a current reviewed artifact and a declared source")
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Reviewed registry artifact must contain a JSON object")
        if kind == "contribution" and isinstance(payload.get("contributions"), list):
            candidates = [item for item in payload["contributions"] if isinstance(item, dict) and item.get("id") == value.get("id")]
            if len(candidates) != 1:
                raise ValueError("Reviewed contribution id must identify exactly one record")
            actual = candidates[0]
        else:
            actual = payload.get(kind, payload)
        metadata = {"sources", "reviewed_stage", "reviewed_hash", "record_file", "evidence_versions", "version", "history"}
        expected = {key: item for key, item in value.items() if key not in metadata}
        observed = {key: item for key, item in actual.items() if key not in metadata} if isinstance(actual, dict) else None
        if observed != expected:
            raise ValueError("Registry scientific content differs from the current independently reviewed JSON record")

    def revise_presentation_plan(self, settings: dict[str, Any], reason: str,
                                 sources: list[dict[str, str]]) -> dict[str, Any]:
        """Change evidence-driven paper targets without invalidating verified science."""
        from .research import options, build_graph
        from .handoffs import validate_hash_records
        allowed = {"main_figures", "supplementary_figures", "reference_target", "deep_review_target", "supplement_required", "visual_abstract"}
        if not isinstance(settings, dict) or not settings or set(settings) - allowed or not reason.strip():
            raise PipelineError("Presentation revision requires supported targets and a reason")
        with self._lock():
            m = self.load()
            try:
                source_records = validate_hash_records(Path(m["project_dir"]), sources, label="presentation plan source")
                if not source_records:
                    raise ValueError("Presentation plan revision requires recorded evidence")
                if m["research"].get("submission_contract_version") == 1:
                    from .submission import validate_options
                    validate_options({**m["research"], **settings})
                if all(m["research"].get(k) == v for k, v in settings.items()):
                    self._save(m, "presentation_plan_unchanged", {"reason": reason, "sources": source_records})
                    return m["research"]
                cfg = options({**m["research"], **settings})
                graph = build_graph(cfg)
            except (ValueError, OSError, KeyError, TypeError) as exc:
                raise PipelineError(str(exc)) from exc
            self._check_graph(graph)
            old_stages = m["stages"]
            rebuilt = {}
            for item in graph:
                name = item["name"]
                if name in old_stages:
                    stage = old_stages[name]
                    if stage["phase"] == "science" and stage["dependencies"] != item["dependencies"]:
                        raise PipelineError("Presentation revision cannot change scientific dependencies")
                    if stage["dependencies"] != item["dependencies"]:
                        self._archive_stage(stage)
                        stage["state"] = "INVALIDATED"
                        stage["dependencies"] = item["dependencies"]
                    rebuilt[name] = stage
                else:
                    rebuilt[name] = {"phase": item["phase"], "dependencies": item["dependencies"], "risk": item["risk"],
                        "reviews_required": item["reviews_required"], "state": "PENDING", "artifacts": [],
                        "artifact_hash": None, "reviews": [], "certification": None, "attempts": 0, "blocked_reason": None}
            retired = {name: stage for name, stage in old_stages.items() if name not in rebuilt}
            if any(stage["phase"] == "science" for stage in retired.values()):
                raise PipelineError("Presentation revision cannot retire scientific evidence")
            m.setdefault("retired_stages", []).append({"reason": reason, "stages": retired, "at": _utc()})
            m["stages"] = rebuilt
            m["order"] = [item["name"] for item in graph]
            m["mandatory_stages"] = list(m["order"])
            m["research"].update(settings)
            if "manuscript_text" in rebuilt:
                manuscript = rebuilt["manuscript_text"]
                if manuscript["state"] != "PENDING":
                    self._archive_stage(manuscript)
                    manuscript["state"] = "INVALIDATED"
                self._invalidate_descendants(m, "manuscript_text")
            m["research"].setdefault("presentation_revisions", []).append({"settings": settings, "reason": reason,
                "sources": source_records, "at": _utc()})
            self._save(m, "presentation_plan_revised", m["research"]["presentation_revisions"][-1])
            return m["research"]

    def start_report(self, reason: str, sources: list[dict[str, str]]) -> dict[str, Any]:
        """Route preserved failures to an independently reviewed honest report."""
        from .handoffs import validate_hash_records
        if not isinstance(reason, str) or not reason.strip():
            raise PipelineError("Report route needs a scientific or operational reason")
        with self._lock():
            m = self.load()
            try:
                records = validate_hash_records(Path(m["project_dir"]), sources, label="report source")
                if not records:
                    raise ValueError("Report requires preserved source evidence")
            except (ValueError, OSError, KeyError, TypeError) as exc:
                raise PipelineError(str(exc)) from exc
            if m.get("report_mode"):
                raise PipelineError("Report route already active; revise its artifact with preserved history")
            m["report_mode"] = {"reason": reason, "sources": records,
                "unresolved_states": {name: stage["state"] for name, stage in m["stages"].items() if stage["state"] != "VERIFIED"},
                "obligations": list(m["unresolved_obligations"])}
            m["stages"]["technical_report"] = {"phase": "integration", "dependencies": [], "risk": "ordinary",
                "reviews_required": 1, "state": "PENDING", "artifacts": [], "artifact_hash": None,
                "reviews": [], "certification": None, "attempts": 0, "blocked_reason": None}
            m["order"].append("technical_report")
            m["research"]["outcome"] = "UNRESOLVED"
            m["project_state"] = "RUNNING"
            self._save(m, "technical_report_started", m["report_mode"])
            return m["report_mode"]

    def core_readiness(self) -> dict[str, Any]:
        from .research import readiness
        m = self.load()
        status = readiness(m)
        for name, stage in m["stages"].items():
            if stage["phase"] == "science" and stage.get("essential", True) and stage["state"] == "VERIFIED" and not self._current_artifacts(m, name):
                status["reasons"].append("Scientific artifact changed: " + name)
        for kind in ("hypotheses", "contributions"):
            for item in m["research"].get(kind, {}).values():
                for source in item.get("sources", []):
                    path = Path(m["project_dir"]) / source["path"]
                    if not path.is_file() or file_hash(path) != source["sha256"]:
                        status["reasons"].append("Registry source changed: " + item["id"])
                if kind == "contributions" and item.get("status") == "supported":
                    try:
                        self._bind_registry_record(m, "contribution", item, m["stages"]["results_claims"])
                    except (ValueError, KeyError, TypeError, OSError) as exc:
                        status["reasons"].append(str(exc))
        status["reasons"].extend(self.contracts_readiness()["reasons"])
        status["ready"] = not status["reasons"]
        return status

    def contracts_readiness(self) -> dict[str, Any]:
        from .research import contracts_readiness
        m = self.load(); status = contracts_readiness(m)
        for kind in ("direction_contract", "contribution_plan"):
            item = m["research"].get(kind, {})
            name = item.get("reviewed_stage")
            if name in m["stages"] and m["stages"][name]["state"] == "VERIFIED" and not self._current_artifacts(m, name):
                status["reasons"].append("Reviewed contract source changed: " + kind)
            if item and name in m["stages"] and m["stages"][name]["state"] == "VERIFIED":
                try:
                    self._bind_registry_record(m, kind, item, m["stages"][name])
                except (ValueError, KeyError, TypeError, OSError) as exc:
                    status["reasons"].append(str(exc))
        status["ready"] = not status["reasons"]
        return status

    def journal_readiness(self, *, precompletion: bool = False) -> dict[str, Any]:
        """Submission compliance is distinct from internally accepted science."""
        m = self.load()
        profile = m.get("research", {}).get("journal_compliance", {})
        errors = []
        if profile.get("status") != "VERIFIED" or not profile.get("venue") or not profile.get("article_type"):
            errors.append("Journal and article type are not verified")
        if (not precompletion and m.get("project_state") != "COMPLETE") or m.get("research", {}).get("outcome") != "MANUSCRIPT_ACCEPTED":
            errors.append("No internally accepted final manuscript package")
        elif not precompletion and self.acceptance_errors():
            errors.append("Accepted manuscript or evidence package changed")
        project = Path(m["project_dir"])
        for source in profile.get("sources", []):
            path = (project / source["path"]).resolve()
            if not path.is_relative_to(project) or not path.is_file() or file_hash(path) != source["sha256"]:
                errors.append("Journal profile source changed")
        rules = profile.get("rules", [])
        if not rules or any(not isinstance(rule, dict) or rule.get("verified") is not True or rule.get("pass") is not True
                or not rule.get("official_source_url") or not rule.get("counting_rule") or "measurement" not in rule for rule in rules):
            errors.append("Official counting rules or current measurements remain unknown or failed")
        for rule in rules:
            if not isinstance(rule, dict):
                continue
            measurement = rule.get("measurement_source", {})
            try:
                path = (project / measurement["path"]).resolve()
                if not path.is_relative_to(project) or not path.is_file() or file_hash(path) != measurement["sha256"]:
                    errors.append("Journal measurement evidence changed")
            except (KeyError, TypeError):
                errors.append("Current journal measurement source missing")
        package_digest = self.package_digest()
        attestations = profile.get("human_attestations", [])
        required = {"authorship", "conflicts", "funding", "ethics_consent", "final_package"}
        witnessed = set()
        for attestation in attestations:
            if not isinstance(attestation, dict) or not attestation.get("name") or not attestation.get("authorization_evidence"):
                errors.append("Named human attestation missing")
                continue
            witnessed.add(attestation.get("kind"))
            if attestation.get("package_digest") != package_digest or not package_digest:
                errors.append("Human attestation does not match the current package digest")
        if not required.issubset(witnessed):
            errors.append("Required named human declarations are incomplete")
        return {"submission_ready": not errors, "errors": errors, "package_digest": package_digest,
            "scientific_outcome": m.get("research", {}).get("outcome", "UNRESOLVED")}

    def package_digest(self) -> str | None:
        """Attest to bytes and accepted evidence versions, not a paths-only list."""
        m = self.load(); project = Path(m["project_dir"])
        contract = project / "deliverables.json"
        if not contract.is_file():
            return None
        inventory = {}
        for name, stage in m["stages"].items():
            # Declarations attest the scientific package, not their own bytes.
            if m["research"].get("submission_contract_version") == 1 and name == "submission_package":
                continue
            for record in stage.get("artifacts", []):
                path = (project / record["path"]).resolve()
                if not path.is_relative_to(project) or not path.is_file():
                    return None
                inventory[path.relative_to(project).as_posix()] = file_hash(path)
        return _json_hash({"deliverables_sha256": file_hash(contract), "current_files": inventory,
            "accepted_versions": {name: {"artifact_hash": stage.get("artifact_hash"), "artifact_version": stage.get("artifact_version")}
                for name, stage in m["stages"].items() if stage.get("state") == "VERIFIED" and not (m["research"].get("submission_contract_version") == 1 and name == "submission_package")}})

    def register_native_task(self, receipt: dict[str, Any]) -> dict[str, Any]:
        """Bind declared identities to captured native dispatch and completion evidence.

        The host capture is required; this verifies its binding and hash, not
        cryptographic authenticity of the external native service.
        """
        from .isolation import contained
        with self._lock():
            m = self.load()
            required = ("task_id", "project_id", "run_id", "stage", "actor_id", "context_id", "native_agent_id",
                "receipt_path", "receipt_sha256")
            if not isinstance(receipt, dict) or any(not isinstance(receipt.get(k), str) or not receipt[k].strip() for k in required):
                raise PipelineError("Native task receipt lacks identity, capture file or hash")
            if receipt["project_id"] != m["project_id"] or receipt["run_id"] != m["run_id"] or receipt.get("status") != "completed":
                raise PipelineError("Native receipt must belong to this run and record completed work")
            self._stage(m, receipt["stage"])
            reservation = m["research_budget"]["calls"].get(receipt["task_id"])
            if not reservation or reservation["stage"] != receipt["stage"]:
                raise PipelineError("Native task must have a matching reserved research call before dispatch")
            try:
                path = contained(Path(m["project_dir"]), receipt["receipt_path"], exists=True)
                if file_hash(path) != receipt["receipt_sha256"]:
                    raise ValueError("Native capture hash mismatch")
                capture = json.loads(path.read_text(encoding="utf-8"))
                from .providers import capture_errors
                errors = capture_errors(m, receipt, capture)
                if errors:
                    raise ValueError("; ".join(errors))
                for key in ("task_id", "native_agent_id", "context_id", "actor_id", "project_id", "run_id", "stage"):
                    if capture.get(key) != receipt[key]:
                        raise ValueError("Native capture identity mismatch: " + key)

                if reservation.get("kind") == "review":
                    for key in ("artifact_version", "review_packet_hash"):
                        if not receipt.get(key) or capture.get(key) != receipt[key]:
                            raise ValueError("Native dispatch capture must bind the reviewed packet: " + key)
            except (ValueError, OSError, KeyError, TypeError) as exc:
                raise PipelineError(str(exc)) from exc
            prior = m["native_tasks"].get(receipt["task_id"])
            if prior and prior != receipt:
                raise PipelineError("Native task receipt already registered differently")
            if prior:
                return prior
            m["native_tasks"][receipt["task_id"]] = dict(receipt)
            self._save(m, "native_task_registered", receipt)
            return receipt

    def _native_identity(self, m: dict[str, Any], name: str, value: dict[str, Any], *, reviewer: bool) -> dict[str, Any]:
        task = m.get("native_tasks", {}).get(value.get("native_task_id"))
        if not task or task.get("status") != "completed" or task.get("stage") != name:
            raise PipelineError("Completed registered native task receipt required")
        identity = "reviewer_id" if reviewer else "producer_id"
        if task.get("actor_id") != value.get(identity) or task.get("context_id") != value.get("context_id"):
            raise PipelineError("Declared identity does not match captured native task")
        project = Path(m["project_dir"])
        path = (project / task["receipt_path"]).resolve()
        if not path.is_relative_to(project) or not path.is_file() or file_hash(path) != task["receipt_sha256"]:
            raise PipelineError("Captured native task receipt changed")
        try:
            capture = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(capture, dict):
                raise ValueError("Capture must be an object")
            for key in ("task_id", "project_id", "run_id", "stage", "actor_id", "context_id", "native_agent_id"):
                if capture.get(key) != task.get(key):
                    raise PipelineError("Captured native identity no longer matches its registered record")
            from .providers import capture_errors
            errors = capture_errors(m, task, capture, reviewer=reviewer)
            if errors:
                raise PipelineError("; ".join(errors))
        except (OSError, ValueError, TypeError) as exc:
            raise PipelineError("Native receipt cannot be revalidated") from exc
        reservation = m["research_budget"]["calls"].get(task["task_id"], {})
        if reviewer and reservation.get("kind") != "review":
            raise PipelineError("Review task needs a reserved independent review call")
        if reviewer:
            producer = m["stages"][name].get("producer", {})
            if task["native_agent_id"] == producer.get("native_agent_id"):
                raise PipelineError("Producer native agent cannot review its own artifact")
            if task.get("artifact_version") != value.get("artifact_version") or task.get("review_packet_hash") != value.get("review_packet_hash"):
                raise PipelineError("Native reviewer receipt must bind the exact artifact packet")
            if capture.get("artifact_version") != value.get("artifact_version") or capture.get("review_packet_hash") != value.get("review_packet_hash"):
                raise PipelineError("Captured native dispatch examined a different review packet")
        return task

    def _artifact_records(self, project: Path, paths: list[str]) -> list[dict[str, str]]:
        if not paths:
            raise PipelineError("At least one artifact file is required")
        records = []
        for item in paths:
            path = (project / item).resolve()
            if not path.is_relative_to(project) or not path.is_file():
                raise PipelineError(f"Artifact missing or outside project: {item}")
            records.append({"path": path.relative_to(project).as_posix(), "sha256": file_hash(path)})
        if len({x["path"] for x in records}) != len(records):
            raise PipelineError("Duplicate artifact path")
        return sorted(records, key=lambda x: x["path"])

    def _current_artifacts(self, manifest: dict[str, Any], name: str) -> bool:
        stage = manifest["stages"][name]
        project = Path(manifest["project_dir"])
        if not stage["artifacts"] or stage["artifact_hash"] != _json_hash(stage["artifacts"]):
            return False
        current = all((project / record["path"]).resolve().is_relative_to(project.resolve()) and (project / record["path"]).is_file() and
                   file_hash(project / record["path"]) == record["sha256"]
                   for record in stage["artifacts"])
        if current:
            from .handoffs import repair_enabled, validate_review_packet
            if repair_enabled(manifest):
                try:
                    validate_review_packet(project, self.root, manifest, name)
                except (ValueError, OSError, KeyError, TypeError):
                    return False
        return current

    def prepare_handoff(self, name: str, paths: list[str], *, producer_id: str, context_id: str,
                        evidence: str, output: str | Path | None = None,
                        input_paths: list[str] | None = None,
                        declared_input_hashes: list[dict[str, str]] | None = None,
                        extra: dict[str, Any] | None = None, native_task_id: str | None = None) -> Path:
        """Write validated producer metadata without executing scientific work."""
        from .handoffs import prepare_handoff
        from .isolation import contained
        with self._lock():
            m = self.load()
            self._stage(m, name)
            project = Path(m["project_dir"])
            try:
                if native_task_id:
                    extra = {**(extra or {}), "native_task_id": native_task_id}
                value = prepare_handoff(project, m, name, paths, producer_id=producer_id,
                    context_id=context_id, evidence=evidence, input_paths=input_paths,
                    declared_input_hashes=declared_input_hashes, extra=extra)
                digest = _json_hash(value)
                path = contained(project, output or self.root / "producer_handoffs" / f"{digest[:24]}.json")
                if path.is_relative_to(self.root / "review_packets"):
                    raise ValueError("Producer handoff cannot write inside frozen review packets")
                if path.relative_to(project).as_posix() in {r["path"] for r in [*value["artifacts"], *value["input_hashes"]]}:
                    raise ValueError("Producer handoff cannot overwrite an artifact or input")
                payload = json.dumps(value, indent=2, sort_keys=True) + "\n"
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.exists() and path.read_text(encoding="utf-8") != payload:
                    raise ValueError("Producer handoff output already contains another version")
                path.write_text(payload, encoding="utf-8")
            except (ValueError, OSError, TypeError) as exc:
                raise PipelineError(str(exc)) from exc
            return path

    @staticmethod
    def _check_change_kind(stage: dict[str, Any], change_kind: str | None) -> None:
        if change_kind not in {None, "science", "presentation"}:
            raise PipelineError("change_kind must be science or presentation")
        if change_kind == "presentation" and stage["phase"] == "science":
            raise PipelineError("Presentation-only changes cannot invalidate a science stage")

    @staticmethod
    def _archive_stage(stage: dict[str, Any]) -> None:
        """Retain decisions and version metadata before any invalidation/reset."""
        if stage.get("artifact_hash"):
            version = {key: stage.get(key) for key in ("artifact_version", "artifact_hash", "artifacts",
                "producer", "review_packet", "review_batch", "reviews", "certification", "content_hash")}
            already_archived = stage.get("artifact_version") and any(
                old.get("artifact_version") == version["artifact_version"] and old.get("artifact_hash") == version["artifact_hash"]
                for old in stage.get("archived_versions", []))
            if not already_archived and (not stage.get("archived_versions") or stage["archived_versions"][-1] != version):
                stage.setdefault("archived_versions", []).append(version)
        if stage.get("reviews"):
            stage.setdefault("archived_reviews", []).extend(stage["reviews"])
            stage["reviews"] = []
        if stage.get("certification"):
            stage.setdefault("archived_certifications", []).append(stage["certification"])
            stage["certification"] = None
        stage.pop("review_batch", None)

    def submit(self, name: str, paths: list[str], *, producer_report: str | Path | None = None,
               change_kind: str | None = None) -> str:
        with self._lock():
            m = self.load()
            stage = self._stage(m, name)
            if m.get("full_research_workflow", True) and name in {"mathematics", "numerical_qualification", "analysis_reproducibility", "results_claims"}:
                gate = self.contracts_readiness()
                if not gate["ready"]:
                    raise PipelineError("Reviewed research contract gate: " + "; ".join(gate["reasons"]))
            if m.get("schema_version") == 3 and name.startswith("whole_review_"):
                raise PipelineError("Final review packets are prepared deterministically from verified layout; dispatch only the independent review")
            if m.get("schema_version") == 3 and stage["phase"] == "presentation" and m.get("full_research_workflow", True) and not m.get("report_mode"):
                gate = self.core_readiness()
                if not gate["ready"]:
                    raise PipelineError("Core contribution gate blocks presentation: " + "; ".join(gate["reasons"]) + ". Record reviewed contracts/contributions or start an honest report.")
            self._check_change_kind(stage, change_kind)
            from .handoffs import repair_enabled, validate_handoff, freeze_review_packet
            repaired = repair_enabled(m)
            paths = list(paths)
            producer = None
            producer_record = None
            output_records = self._artifact_records(Path(m["project_dir"]), paths)
            if m.get("schema_version", 1) >= 2:
                from .isolation import contained
                if not producer_report:
                    raise PipelineError("Producer handoff required: --producer-report")
                try:
                    producer_path = contained(Path(m["project_dir"]), producer_report, exists=True)
                    producer = json.loads(producer_path.read_text(encoding="utf-8"))
                except (ValueError, OSError) as exc:
                    raise PipelineError(str(exc)) from exc
                if (not isinstance(producer, dict) or producer.get("project_id") != m["project_id"] or producer.get("run_id") != m["run_id"]
                        or producer.get("stage") != name or not all(producer.get(k) for k in ("producer_id", "context_id", "evidence"))):
                    raise PipelineError("Invalid producer identity or cross-project/run handoff")
                if repaired:
                    # A handoff may also appear in the CLI artifact list, but
                    # cannot claim a hash of its own contents.
                    output_records = [r for r in output_records if r["path"] != producer_path.relative_to(Path(m["project_dir"])).as_posix()]
                    try:
                        validate_handoff(Path(m["project_dir"]), m, name, producer, output_records)
                    except (ValueError, OSError, TypeError, KeyError) as exc:
                        raise PipelineError(str(exc)) from exc
                producer_record = {"producer_id": producer["producer_id"], "context_id": producer["context_id"],
                                   "path": producer_path.relative_to(Path(m["project_dir"])).as_posix(), "sha256": file_hash(producer_path)}
                if m.get("schema_version") == 3:
                    native = self._native_identity(m, name, producer, reviewer=False)
                    producer_record.update(native_task_id=native["task_id"], native_agent_id=native["native_agent_id"], provider=native.get("provider", "codex-native"))
                if producer_record["path"] not in {r["path"] for r in self._artifact_records(Path(m["project_dir"]), paths)}:
                    paths = [*paths, str(producer_path)]
                if m.get("schema_version") != 3 and name == "input_provenance" and set(m["mandatory_stages"]) == {x["name"] for x in V2_STAGES}:
                    probe_name = producer.get("native_capability_report")
                    if not probe_name:
                        raise PipelineError("Genuine native image/sandbox capability report required before scientific stages")
                    try:
                        probe_path = contained(Path(m["project_dir"]), probe_name, exists=True)
                        probe = json.loads(probe_path.read_text(encoding="utf-8"))
                    except (ValueError, OSError) as exc:
                        raise PipelineError(str(exc)) from exc
                    if (not isinstance(probe, dict) or probe.get("project_id") != m["project_id"] or probe.get("run_id") != m["run_id"]
                            or probe.get("image_generation_available") is not True
                            or probe.get("workspace_boundary_verified") is not True
                            or not probe.get("native_tool_evidence") or not probe.get("context_id")):
                        raise PipelineError("Native capabilities remain unverified")
                    if repaired:
                        self._validate_native_read_challenge(m, probe)
                    image = contained(Path(m["project_dir"]), probe.get("image_path", ""), exists=True)
                    if file_hash(image) != probe.get("image_sha256"):
                        raise PipelineError("Native capability probe image missing or changed")
                    known = {(Path(m["project_dir"]) / p).resolve() for p in paths}
                    paths.extend(str(p) for p in (probe_path, image) if p not in known)
            if any(m["stages"][d]["state"] != "VERIFIED" for d in stage["dependencies"]):
                raise PipelineError("Dependencies must be verified first")
            if m.get("schema_version") == 3 and name == "analysis_reproducibility":
                from .numerics import qualification_errors
                contract = m["research"].get("method_contract", {})
                reviewed_method = m["stages"].get(contract.get("reviewed_stage"), {})
                if type(contract.get("numerical_solver_required")) is not bool or reviewed_method.get("state") != "VERIFIED" or reviewed_method.get("artifact_hash") != contract.get("reviewed_hash"):
                    raise PipelineError("Analysis needs a reviewed current method contract and explicit numerical applicability decision")
                if contract["numerical_solver_required"] or producer.get("requires_numerical_qualification") is True:
                    errors = qualification_errors(Path(m["project_dir"]), producer.get("numerical_qualification_record", "output/numerical_qualification.json"))
                    if errors:
                        raise PipelineError("Numerical qualification failed: " + "; ".join(errors))
            if stage["state"] not in {"PENDING", "RUNNING", "INVALIDATED", "INTERRUPTED", "REVISION_1", "REVISION_2", "REVISION_3"}:
                raise PipelineError(f"Cannot submit in {stage['state']}")
            from .visual_abstract import STRICT_STAGES, stage_submission_errors
            problems = stage_submission_errors(m, name, paths)
            if problems:
                raise PipelineError("; ".join(problems))
            if m["research"].get("submission_contract_version") == 1:
                from .submission import submission_errors
                problems = submission_errors(m, name, paths, producer)
                if problems:
                    raise PipelineError("; ".join(problems))
            records = self._artifact_records(Path(m["project_dir"]), paths)
            old = stage["artifact_hash"]
            failed = any(r["verdict"] == "FAIL" for r in stage["reviews"]) if repaired else bool(stage["reviews"] and stage["reviews"][-1]["verdict"] == "FAIL")
            unchanged = stage.get("content_hash") == _json_hash(output_records) if repaired else old == _json_hash(records)
            for revision in m.get("final_revision_tasks", []):
                if revision["state"] == "PENDING" and name in revision["affected_stages"] and revision["source_content_hashes"].get(name) == _json_hash(output_records):
                    raise PipelineError("Failed final review requires a changed responsible source artifact before another review")
            if stage["state"].startswith("REVISION_") and unchanged and failed:
                raise PipelineError("Failed review requires a changed artifact before the next pass")
            if repaired:
                self._archive_stage(stage)
            if producer_record:
                stage["producer"] = producer_record
            if m.get("schema_version") == 3:
                m.setdefault("skill_use", []).append({"stage": name, "skills": producer.get("selected_skills", []),
                    "artifacts": output_records, "native_task_id": producer["native_task_id"]})
            stage["artifacts"] = records
            stage["artifact_hash"] = _json_hash(records)
            if m.get("schema_version") == 3:
                stage["attempts"] = stage.get("attempts", 0) + 1
            if repaired:
                stage["content_hash"] = _json_hash(output_records)
                try:
                    packet = freeze_review_packet(Path(m["project_dir"]), self.root, m, name, stage, producer)
                except (ValueError, OSError, TypeError, KeyError) as exc:
                    raise PipelineError(str(exc)) from exc
                stage["artifact_version"] = packet["artifact_version"]
                stage["review_packet"] = packet
            stage["certification"] = None
            if m.get("schema_version", 1) >= 2 or name in STRICT_STAGES:
                if stage["reviews"]:
                    stage.setdefault("archived_reviews", []).extend(stage["reviews"])
                stage["reviews"] = []
                stage["state"] = "OUTPUT_READY"
            elif stage["state"] == "REVISION_1":
                stage["state"] = "REVIEW_2"
            elif stage["state"] == "REVISION_2":
                stage["state"] = "REVIEW_3"
            elif stage["state"] == "REVISION_3":
                stage["state"] = "REVISION_3"
            else:
                stage["reviews"] = []
                stage["state"] = "OUTPUT_READY"
            if old and old != stage["artifact_hash"]:
                self._invalidate_descendants(m, name)
            self._save(m, "artifact_submitted", {"stage": name, "artifact_hash": stage["artifact_hash"],
                "artifact_version": stage.get("artifact_version"), "review_packet": stage.get("review_packet"),
                "change_kind": change_kind})
            return stage["artifact_hash"]

    def _validate_native_read_challenge(self, m: dict[str, Any], probe: dict[str, Any]) -> None:
        """Match a native agent's reads against the host's frozen access challenge."""
        readiness = self.root / "runtime-readiness.json"
        try:
            host = json.loads(readiness.read_text(encoding="utf-8"))
            if host.get("project_id") != m["project_id"] or host.get("run_id") != m["run_id"]:
                raise ValueError("Runtime readiness belongs to another project/run")
            if host.get("ok") is not True:
                raise ValueError("Launcher readiness checks have not passed")
            if not isinstance(probe.get("native_agent_discovery_evidence"), str) or not probe["native_agent_discovery_evidence"].strip():
                raise ValueError("Genuine native agent discovery evidence required")
            challenge = host.get("native_access_challenge")
            checks = probe.get("sandbox_read_checks")
            if not isinstance(challenge, list) or not challenge or not isinstance(checks, list):
                raise ValueError("Native sandbox file-read challenge remains unverified")
            by_path = {}
            for item in checks:
                if not isinstance(item, dict) or not isinstance(item.get("path"), str) or not item.get("sha256"):
                    raise ValueError("Invalid native sandbox read record")
                path = str(Path(item["path"]).resolve())
                if path in by_path:
                    raise ValueError("Duplicate native sandbox read record")
                by_path[path] = item["sha256"]
            for item in challenge:
                path = Path(item["path"]).resolve()
                if by_path.get(str(path)) != item["sha256"] or not path.is_file() or file_hash(path) != item["sha256"]:
                    raise ValueError("Native sandbox file-read challenge missing or changed: " + str(path))
        except (ValueError, OSError, KeyError, TypeError) as exc:
            raise PipelineError(str(exc)) from exc

    @staticmethod
    def _stage(m: dict[str, Any], name: str) -> dict[str, Any]:
        if name not in m["stages"]:
            raise PipelineError(f"Unknown stage: {name}")
        return m["stages"][name]

    def _read_report(self, m: dict[str, Any], name: str, report_path: str | Path,
                     *, certification: bool = False) -> tuple[dict[str, Any], str]:
        project = Path(m["project_dir"])
        path = (project / report_path).resolve()
        if not path.is_file() or not path.is_relative_to(project):
            raise PipelineError("Report must be an existing file inside the project")
        raw = path.read_bytes()
        try:
            report = json.loads(raw)
        except ValueError as exc:
            raise PipelineError("Review report is not valid JSON") from exc
        stage = m["stages"][name]
        required = {"stage", "reviewer_id", "reviewer_role", "context_id", "artifact_hash", "findings", "verdict", "evidence"}
        if not isinstance(report, dict) or not required.issubset(report) or report["stage"] != name:
            raise PipelineError("Review report lacks required fields or has wrong stage")
        if m.get("schema_version", 1) >= 2:
            if report.get("project_id") != m["project_id"] or report.get("run_id") != m["run_id"]:
                raise PipelineError("Review belongs to another project/run")
            producer = stage.get("producer", {})
            if report.get("context_id") == producer.get("context_id") or report.get("reviewer_id") == producer.get("producer_id"):
                raise PipelineError("Producer cannot review or certify its own stage")
            if m.get("schema_version") == 3:
                self._native_identity(m, name, report, reviewer=True)
        if not all(isinstance(report[k], str) and report[k].strip() for k in
                   ("reviewer_id", "reviewer_role", "context_id", "artifact_hash", "evidence")):
            raise PipelineError("Review identity, artifact hash, and evidence must be nonempty")
        from .handoffs import repair_enabled, validate_review_packet
        if repair_enabled(m):
            try:
                validate_review_packet(project, self.root, m, name)
            except (ValueError, OSError, KeyError, TypeError) as exc:
                raise PipelineError(str(exc)) from exc
            if (report.get("artifact_version") != stage.get("artifact_version") or
                    report.get("review_packet_hash") != stage["review_packet"]["sha256"]):
                raise PipelineError("Review must examine the exact frozen packet and artifact version")
        if report["artifact_hash"] != stage["artifact_hash"] or not self._current_artifacts(m, name):
            raise PipelineError("Review does not examine the current, unchanged artifact")
        if report["verdict"] not in VERDICTS or not isinstance(report["findings"], list):
            raise PipelineError("Invalid review verdict or findings")
        for finding in report["findings"]:
            if not isinstance(finding, dict) or finding.get("severity") not in SEVERITIES or not finding.get("issue"):
                raise PipelineError("Each finding needs severity and issue")
        if report["verdict"] == "PASS" and any(x["severity"] in {"MAJOR", "CRITICAL"} for x in report["findings"]):
            raise PipelineError("Cannot pass review with major or critical findings")
        if name.startswith("whole_review_") and m.get("schema_version") == 3:
            layout = m["stages"].get("layout_compilation", {})
            if report.get("whole_paper_hash") != layout.get("artifact_hash") or report.get("whole_paper_version") != layout.get("artifact_version"):
                raise PipelineError("Final review must examine the same current full-paper layout version")
        if name.startswith("whole_review_") and "visual_abstract" in m["stages"]:
            current_visual = m.get("visual_abstract", {}).get("current_reconstruction", {})
            if not current_visual or report.get("visual_abstract_hash") != current_visual.get("sha256"):
                raise PipelineError("Whole-paper review must inspect the current integrated visual abstract")
        from .visual_abstract import review_errors
        problems = review_errors(m, name, report, certification)
        if problems:
            raise PipelineError("; ".join(problems))
        if certification and (report["verdict"] != "PASS" or report.get("certifies_final_hash") is not True):
            raise PipelineError("Final certification must pass and explicitly certify the hash")
        return report, hashlib.sha256(raw).hexdigest()

    @staticmethod
    def _review_record(m: dict[str, Any], report: dict[str, Any], report_path: str | Path,
                       report_hash: str) -> dict[str, Any]:
        result = {key: report[key] for key in ("review_number", "reviewer_id", "reviewer_role",
            "context_id", "artifact_hash", "verdict")}
        result.update({"report_path": (Path(m["project_dir"]) / report_path).resolve().relative_to(Path(m["project_dir"])).as_posix(),
                       "report_sha256": report_hash})
        from .handoffs import repair_enabled
        if repair_enabled(m):
            result.update({key: report[key] for key in ("artifact_version", "review_packet_hash", "findings", "evidence")})
        if m.get("schema_version") == 3:
            result["native_task_id"] = report["native_task_id"]
            result["native_agent_id"] = m["native_tasks"][report["native_task_id"]]["native_agent_id"]
            for key in ("whole_paper_hash", "whole_paper_version"):
                if key in report:
                    result[key] = report[key]
        return result

    def review_batch(self, name: str, report_paths: list[str | Path]) -> None:
        """Commit three independent examinations of one frozen version together.

        Validation errors leave the manifest/journal unchanged. Valid FAIL
        reports are all retained and route one revision with all findings.
        """
        from .handoffs import repair_enabled
        with self._lock():
            m = self.load()
            s = self._stage(m, name)
            if m.get("schema_version") == 3:
                self._review_v3(m, name, report_paths)
                return
            if not repair_enabled(m):
                raise PipelineError("Batch reviews require execution_repair_version=1 on a new run")
            if s["state"] != "OUTPUT_READY" or s["reviews"]:
                raise PipelineError("Three-report review batch is not due")
            if not isinstance(report_paths, list) or len(report_paths) != 3:
                raise PipelineError("Exactly three independent review reports are required")
            errors = []
            validated = []
            for index, path in enumerate(report_paths, 1):
                try:
                    report, digest = self._read_report(m, name, path)
                    if type(report.get("review_number")) is not int or report["review_number"] not in (1, 2, 3):
                        raise PipelineError("Batch review_number must be 1, 2 or 3")
                    if (name.startswith("whole_review_") or name == "draft_approval") and report["review_number"] == 2 and report["reviewer_role"] != "mathematician":
                        raise PipelineError("Each whole-paper cycle requires a fresh independent mathematician reviewer")
                    validated.append((report, digest, path))
                except (PipelineError, ValueError, OSError, KeyError, TypeError) as exc:
                    errors.append(f"Report {index}: {exc}")
            for key, label in (("review_number", "review numbers"), ("context_id", "contexts"), ("reviewer_id", "reviewer identities")):
                if len({r[key] for r, _, _ in validated}) != len(validated):
                    errors.append("Batch requires three independent " + label)
            if len({digest for _, digest, _ in validated}) != len(validated):
                errors.append("Batch requires three distinct report files")
            previous_contexts = {r["context_id"] for r in s.get("archived_reviews", [])}
            previous_contexts.update(r["context_id"] for r in s.get("archived_certifications", []))
            if any(r["context_id"] in previous_contexts for r, _, _ in validated):
                errors.append("A corrected version requires fresh review contexts")
            if errors:
                raise PipelineError("Batch review rejected: " + "; ".join(errors))
            from .visual_abstract import record_review
            for report, digest, path in sorted(validated, key=lambda item: item[0]["review_number"]):
                record = self._review_record(m, report, path, digest)
                s["reviews"].append(record)
                record_review(m, name, report, record)
            s["state"] = "REVISION_3"
            s["review_batch"] = {"artifact_version": s["artifact_version"],
                "review_packet_hash": s["review_packet"]["sha256"],
                "failed_review_numbers": [r["review_number"] for r in s["reviews"] if r["verdict"] == "FAIL"],
                "findings": [{**finding, "review_number": r["review_number"]}
                    for r in s["reviews"] for finding in r["findings"]]}
            self._save(m, "review_batch_recorded", {"stage": name, **s["review_batch"]})

    def _review_v3(self, m: dict[str, Any], name: str, report_paths: list[str | Path]) -> None:
        s = m["stages"][name]
        count = s.get("reviews_required", 1)
        if s["state"] != "OUTPUT_READY" or s["reviews"]:
            raise PipelineError("Current-version review is not due")
        if not isinstance(report_paths, list) or len(report_paths) != count:
            raise PipelineError(f"Exactly {count} independent current-version review reports required")
        validated = []
        for number, path in enumerate(report_paths, 1):
            report, digest = self._read_report(m, name, path)
            if report.get("review_number") != number:
                raise PipelineError("Review numbering must match the applicable review policy")
            validated.append((report, digest, path))
        for key in ("context_id", "reviewer_id", "native_task_id"):
            if len({r[key] for r, _, _ in validated}) != count:
                raise PipelineError("Independent reviewer identities and contexts required")
        native_ids = {m["native_tasks"][r["native_task_id"]]["native_agent_id"] for r, _, _ in validated}
        if len(native_ids) != count:
            raise PipelineError("Independent native reviewer agents required")
        archived = {r["context_id"] for r in s.get("archived_reviews", [])}
        if any(r["context_id"] in archived for r, _, _ in validated):
            raise PipelineError("Changed versions require fresh review contexts")
        if name.startswith("whole_review_"):
            archived_final = [r for key, stage in m["stages"].items() if key.startswith("whole_review_")
                for r in stage.get("archived_reviews", [])]
            prior = [r for key, stage in m["stages"].items() if key.startswith("whole_review_") and key != name
                for r in stage.get("reviews", [])]
            current = validated[0][0]
            agent = m["native_tasks"][current["native_task_id"]]["native_agent_id"]
            if any(r.get("context_id") == current["context_id"] or r.get("native_agent_id") == agent for r in archived_final):
                raise PipelineError("A changed final package requires fresh whole-paper reviewer contexts and native agents")
            producers = [stage.get("producer", {}) for stage in m["stages"].values() if stage["phase"] in {"science", "presentation"}]
            if any(producer.get("native_agent_id") == agent or producer.get("context_id") == current["context_id"] for producer in producers):
                raise PipelineError("Final whole-paper reviewer must be independent of the scientific and manuscript producers")
            if any(r["reviewer_id"] == current["reviewer_id"] or r["context_id"] == current["context_id"]
                    or r.get("native_agent_id") == agent for r in prior):
                raise PipelineError("Three final whole-paper reviewers must be genuinely independent")
        from .visual_abstract import record_review
        for report, digest, path in validated:
            saved = self._review_record(m, report, path, digest)
            s["reviews"].append(saved)
            record_review(m, name, report, saved)
        failed = [r for r in s["reviews"] if r["verdict"] == "FAIL"]
        s["review_batch"] = {"artifact_version": s["artifact_version"], "review_packet_hash": s["review_packet"]["sha256"],
            "failed_review_numbers": [r["review_number"] for r in failed],
            "findings": [{**f, "review_number": r["review_number"]} for r in s["reviews"] for f in r["findings"]]}
        if failed:
            s["state"] = "REVISION_3"
            from .recovery import issue_identity
            issues = {}
            for review in failed:
                for finding in review["findings"]:
                    if finding["severity"] in {"MAJOR", "CRITICAL"}:
                        key = issue_identity(name, {"code": finding.get("code"), "component": finding.get("component"),
                            "invariant": finding.get("invariant"), "reason": finding["issue"]})
                        issues[key] = finding
            exhausted = []
            for key, finding in issues.items():
                entry = s.setdefault("review_issues", {}).setdefault(key, {"attempts": 0, "first_finding": finding})
                entry["attempts"] += 1
                entry["last_artifact_hash"] = s["artifact_hash"]
                entry["last_finding"] = finding
                if m["research_budget"]["limits"]["issue_attempts"] is not None and entry["attempts"] >= m["research_budget"]["limits"]["issue_attempts"]:
                    exhausted.append(key)
            if exhausted:
                reason = "Independent review issue budget exhausted; resolve the underlying cause or obtain an explicit budget extension"
                s["blocked_resume_state"] = "REVISION_3"
                s["state"] = "BLOCKED"
                s["blocked_reason"] = reason
                s["blocker_evidence"] = {r["path"]: r["sha256"] for r in s["artifacts"]}
                m["unresolved_obligations"].append({"stage": name, "reason": reason, "issue_ids": exhausted})
            self._save(m, "review_batch_recorded", {"stage": name, **s["review_batch"]})
        else:
            s["state"] = "VERIFIED"
            s["certification"] = {"artifact_hash": s["artifact_hash"], "artifact_version": s["artifact_version"],
                "review_packet_hash": s["review_packet"]["sha256"], "source": "passing-current-version-reviews",
                "reviewer_task_ids": [r["native_task_id"] for r in s["reviews"]], "certifies_final_hash": True}
            from .visual_abstract import record_certification
            record_certification(m, name, s["certification"])
            from .research import readiness
            m["research"]["core_readiness"] = readiness(m)
            if name == "layout_compilation":
                for final_name in m["order"]:
                    if final_name.startswith("whole_review_"):
                        self._prepare_final_review(m, final_name)
            self._save(m, "stage_verified", {"stage": name, "artifact_hash": s["artifact_hash"], "reviews_required": count})

    def _prepare_final_review(self, m: dict[str, Any], name: str) -> None:
        """Freeze a host-created full-paper packet; no producer/model call."""
        from .handoffs import expected_inputs, freeze_review_packet
        from .isolation import contained
        stage = m["stages"][name]
        layout = m["stages"]["layout_compilation"]
        if layout["state"] != "VERIFIED" or not self._current_artifacts(m, "layout_compilation"):
            raise PipelineError("Final review packet waits for the verified unchanged layout")
        for revision in m.get("final_revision_tasks", []):
            if revision["state"] == "PENDING":
                if any(m["stages"][owner]["state"] != "VERIFIED" or m["stages"][owner].get("content_hash") == revision["source_content_hashes"].get(owner)
                        for owner in revision["affected_stages"]):
                    raise PipelineError("Final packet waits for changed independently reviewed source repairs")
                revision["state"] = "SOURCE_REPAIRS_VERIFIED"
        self._archive_stage(stage)
        outputs = [dict(record) for record in layout["artifacts"]]
        producer = {"handoff_schema_version": 1, "project_id": m["project_id"], "run_id": m["run_id"],
            "stage": name, "producer_id": "deterministic-final-packet-builder", "context_id": "host-packet:" + m["run_id"],
            "evidence": "Structural packet from independently verified current layout; no scientific approval invented",
            "artifacts": outputs, "input_hashes": expected_inputs(m, name), "mode": "deterministic-host-packet"}
        path = contained(Path(m["project_dir"]), self.root / "producer_handoffs" / (_json_hash(producer)[:24] + ".json"))
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(producer, indent=2, sort_keys=True) + "\n"
        if path.exists() and path.read_text(encoding="utf-8") != payload:
            raise PipelineError("Existing structural final packet changed")
        path.write_text(payload, encoding="utf-8")
        stage["producer"] = {"producer_id": producer["producer_id"], "context_id": producer["context_id"],
            "path": path.relative_to(Path(m["project_dir"])).as_posix(), "sha256": file_hash(path), "mode": "deterministic-host-packet"}
        producer["input_hashes"] = [*producer["input_hashes"], {"path": stage["producer"]["path"], "sha256": stage["producer"]["sha256"]}]
        stage["artifacts"] = outputs
        stage["artifact_hash"] = _json_hash(outputs)
        stage["content_hash"] = stage["artifact_hash"]
        packet = freeze_review_packet(Path(m["project_dir"]), self.root, m, name, stage, producer)
        stage["artifact_version"] = packet["artifact_version"]
        stage["review_packet"] = packet
        stage["state"] = "OUTPUT_READY"
        stage["certification"] = None

    def prepare_final_review(self, name: str) -> dict[str, Any]:
        """Optional idempotent CLI recovery for a structurally prepared final packet."""
        if not name.startswith("whole_review_"):
            raise PipelineError("Only final whole-paper reviews use structural packet preparation")
        with self._lock():
            m = self.load(); stage = self._stage(m, name)
            if stage["state"] == "OUTPUT_READY" and self._current_artifacts(m, name):
                return stage["review_packet"]
            if stage["state"] == "VERIFIED":
                raise PipelineError("Final review already verified; do not duplicate it")
            if stage["state"] not in {"PENDING", "INVALIDATED", "INTERRUPTED"}:
                raise PipelineError("Failed final review requires a revised paper and invalidated source stages before packet regeneration")
            self._prepare_final_review(m, name)
            self._save(m, "final_review_packet_prepared", {"stage": name})
            return stage["review_packet"]

    def route_final_revision(self, name: str, affected_stages: list[str], reason: str) -> dict[str, Any]:
        """Turn final findings into real source repair tasks, preserving the failed report."""
        if not name.startswith("whole_review_") or not affected_stages or not reason.strip():
            raise PipelineError("Final revision requires its review stage, source owners and reason")
        with self._lock():
            m = self.load(); review_stage = self._stage(m, name)
            failed = [r for r in review_stage.get("reviews", []) if r.get("verdict") == "FAIL"]
            if not failed:
                raise PipelineError("No current failed final review to route")
            for owner in affected_stages:
                self._stage(m, owner)
                if owner.startswith("whole_review_") or owner in {"technical_report", "final_audit"}:
                    raise PipelineError("Repair the manuscript, figures, layout or scientific sources, not the review artifact")
            task = {"review_stage": name, "failed_reports": failed, "reason": reason,
                "affected_stages": list(dict.fromkeys(affected_stages)), "source_content_hashes": {
                    owner: m["stages"][owner].get("content_hash") for owner in affected_stages},
                "state": "PENDING", "at": _utc()}
            m.setdefault("final_revision_tasks", []).append(task)
            for owner in affected_stages:
                stage = m["stages"][owner]
                self._archive_stage(stage)
                stage["state"] = "INVALIDATED"
                self._invalidate_descendants(m, owner)
            self._save(m, "final_review_revision_routed", task)
            return task

    def review(self, name: str, report_path: str | Path) -> None:
        if self.load().get("schema_version") == 3:
            self.review_batch(name, [report_path])
            return
        with self._lock():
            m = self.load()
            s = self._stage(m, name)
            expected = len(s["reviews"]) + 1
            if expected > 3 or s["state"] not in {"OUTPUT_READY", f"REVIEW_{expected}"}:
                raise PipelineError(f"Review {expected} is not due for {name}")
            report, report_hash = self._read_report(m, name, report_path)
            if report.get("review_number") != expected:
                raise PipelineError("Report review_number does not match next required pass")
            if (name.startswith("whole_review_") or name == "draft_approval") and expected == 2 and report["reviewer_role"] != "mathematician":
                raise PipelineError("Each whole-paper cycle requires a fresh independent mathematician reviewer")
            if any(r["context_id"] == report["context_id"] or r["reviewer_id"] == report["reviewer_id"]
                   or r["report_sha256"] == report_hash for r in s["reviews"]):
                raise PipelineError("Review passes require independent agents, contexts, and reports")
            s["reviews"].append(self._review_record(m, report, report_path, report_hash))
            from .visual_abstract import record_review
            record_review(m, name, report, s["reviews"][-1])
            # Revisions are required after failed findings; otherwise the next
            # independent pass may inspect the same unchanged full artifact.
            if expected == 3:
                s["state"] = "REVISION_3"
            elif report["verdict"] == "FAIL":
                s["state"] = f"REVISION_{expected}"
            else:
                s["state"] = f"REVIEW_{expected + 1}"
            self._save(m, "review_recorded", {"stage": name, "review": expected, "verdict": report["verdict"]})

    def certify(self, name: str, report_path: str | Path) -> None:
        if self.load().get("schema_version") == 3:
            raise PipelineError("V3 certifies current hashes with passing independent reviews; no extra certifier call is required")
        with self._lock():
            m = self.load()
            s = self._stage(m, name)
            if s["state"] != "REVISION_3" or len(s["reviews"]) != 3:
                raise PipelineError("Three complete independent reviews are required first")
            from .visual_abstract import STRICT_STAGES
            if (m.get("schema_version", 1) >= 2 or name in STRICT_STAGES) and any(r["verdict"] != "PASS" or r["artifact_hash"] != s["artifact_hash"] for r in s["reviews"]):
                raise PipelineError("Certification needs all three passes of the current version")
            report, report_hash = self._read_report(m, name, report_path, certification=True)
            if any(r["context_id"] == report["context_id"] or r["reviewer_id"] == report["reviewer_id"]
                   for r in s["reviews"]):
                raise PipelineError("Final hash certifier must be independent of all stage reviewers")
            if s["reviews"][-1]["verdict"] == "FAIL" and s["reviews"][-1]["artifact_hash"] == s["artifact_hash"]:
                raise PipelineError("Failed third review requires a corrected artifact before certification")
            s["certification"] = {
                "reviewer_id": report["reviewer_id"], "context_id": report["context_id"],
                "artifact_hash": s["artifact_hash"], "report_path": (Path(m["project_dir"]) / report_path).resolve().relative_to(Path(m["project_dir"])).as_posix(),
                "report_sha256": report_hash,
            }
            from .handoffs import repair_enabled
            if repair_enabled(m):
                s["certification"].update({"artifact_version": s["artifact_version"],
                    "review_packet_hash": s["review_packet"]["sha256"]})
            from .visual_abstract import record_certification
            record_certification(m, name, s["certification"])
            s["state"] = "VERIFIED"
            self._save(m, "stage_verified", {"stage": name, "artifact_hash": s["artifact_hash"]})

    @staticmethod
    def _invalidate_descendants(m: dict[str, Any], name: str) -> None:
        affected = {name}
        for child in m["order"]:
            s = m["stages"][child]
            if child != name and any(d in affected for d in s["dependencies"]):
                affected.add(child)
                if s["state"] != "PENDING":
                    Pipeline._archive_stage(s)
                    s["state"] = "INVALIDATED"
                    s["certification"] = None
                    if s["reviews"]:
                        s.setdefault("archived_reviews", []).extend(s["reviews"])
                        s["reviews"] = []
        m["project_state"] = "RUNNING"
        if m.get("schema_version") == 3:
            for item in m.get("research", {}).get("contributions", {}).values():
                if set(item.get("evidence_stages", [])) & affected:
                    item["status"] = "stale"
                    item["stale_reason"] = "Dependent scientific evidence changed"
            for item in m.get("research", {}).get("hypotheses", {}).values():
                if set(item.get("evidence_stages", [])) & affected:
                    item["status"] = "stale"
                    item["stale_reason"] = "Dependent hypothesis evidence changed"
            m["research"]["outcome"] = "UNRESOLVED"

    def invalidate(self, name: str, reason: str, *, change_kind: str | None = None) -> None:
        if not reason.strip():
            raise PipelineError("Invalidation reason required")
        with self._lock():
            m = self.load()
            s = self._stage(m, name)
            self._check_change_kind(s, change_kind)
            self._archive_stage(s)
            s["state"] = "INVALIDATED"
            s["certification"] = None
            if s["reviews"]:
                s.setdefault("archived_reviews", []).extend(s["reviews"])
                s["reviews"] = []
            self._invalidate_descendants(m, name)
            self._save(m, "invalidated", {"stage": name, "reason": reason, "change_kind": change_kind})

    def mark_interrupted(self, name: str, reason: str) -> None:
        with self._lock():
            m = self.load()
            s = self._stage(m, name)
            if s["state"] not in {"VERIFIED", "INTERRUPTED"}:
                s["resume_state"] = s["state"]
                s["state"] = "INTERRUPTED"
            s["interruption"] = {"at": _utc(), "reason": reason}
            self._save(m, "interrupted", {"stage": name, "reason": reason})

    def resume_interrupted(self, name: str) -> None:
        with self._lock():
            m = self.load()
            s = self._stage(m, name)
            if s["state"] != "INTERRUPTED":
                raise PipelineError("Stage is not interrupted")
            s["state"] = s.pop("resume_state", "PENDING")
            s.pop("interruption", None)
            self._save(m, "resumed", {"stage": name})

    def mark_blocked(self, name: str, reason: str, *, evidence_paths: list[str] | None = None) -> None:
        with self._lock():
            m = self.load()
            s = self._stage(m, name)
            if not isinstance(reason, str) or not reason.strip():
                raise PipelineError("Blocker requires an actionable reason")
            if s["state"] != "BLOCKED":
                s["blocked_resume_state"] = s["state"]
            s["state"] = "BLOCKED"
            s["blocked_reason"] = reason
            observed = list(s.get("artifacts", []))
            if evidence_paths:
                observed.extend(self._artifact_records(Path(m["project_dir"]), evidence_paths))
            s["blocker_evidence"] = {r["path"]: r["sha256"] for r in observed}
            obligation = {"stage": name, "reason": reason, "evidence": s["blocker_evidence"]}
            m["unresolved_obligations"] = [x for x in m["unresolved_obligations"] if x["stage"] != name]
            m["unresolved_obligations"].append(obligation)
            self._save(m, "blocked", {"stage": name, "reason": reason})

    def resolve_blocker(self, name: str, *, evidence_paths: list[str] | None = None, resolution: str | None = None) -> None:
        with self._lock():
            m = self.load()
            s = self._stage(m, name)
            if s["state"] != "BLOCKED":
                raise PipelineError("Stage is not blocked")
            if not resolution or not resolution.strip() or not evidence_paths:
                raise PipelineError("Blocker resolution requires changed evidence files and an explicit resolution reason")
            records = self._artifact_records(Path(m["project_dir"]), evidence_paths)
            prior = s.get("blocker_evidence", {})
            if not any(prior.get(r["path"]) != r["sha256"] for r in records):
                raise PipelineError("Blocker evidence did not change; unchanged retries are forbidden")
            s.setdefault("resolved_blockers", []).append({"reason": s["blocked_reason"], "resolution": resolution,
                "previous_evidence": prior, "resolution_evidence": records, "at": _utc()})
            s["state"] = s.pop("blocked_resume_state", "PENDING")
            if s.get("artifacts") and any(not (Path(m["project_dir"]) / r["path"]).is_file()
                    or file_hash(Path(m["project_dir"]) / r["path"]) != r["sha256"] for r in s["artifacts"]):
                self._archive_stage(s)
                s["state"] = "INVALIDATED"
                self._invalidate_descendants(m, name)
            s["blocked_reason"] = None
            m["unresolved_obligations"] = [x for x in m["unresolved_obligations"] if x["stage"] != name]
            self._save(m, "blocker_resolved", {"stage": name, "resolution": resolution, "evidence": records})

    def record_session(self, key: str, session_id: str) -> None:
        with self._lock():
            m = self.load()
            if m.get("schema_version", 1) >= 2:
                from .isolation import file_lock, contained
                registry = contained(Path(m["project_dir"]), ".runtime/session-registry.json")
                # A user-scope registry contains IDs only; authoritative run bindings remain project-local.
                if m.get("schema_version") == 3:
                    registry = contained(Path(m["project_dir"]), ".runtime/v3-session-registry.json")
                else:
                    registry = Path(os.environ.get("CODEX_HOME", str(Path.home()/".codex"))) / "rpp-session-registry.json"
                with file_lock(registry.with_suffix(".lock"), timeout=20):
                    values = json.loads(registry.read_text()) if registry.exists() else {}
                    binding = {"project_id": m["project_id"], "run_id": m["run_id"], "session_id": session_id}
                    if session_id in values and values[session_id] != binding:
                        raise PipelineError("Session already belongs to another project/run")
                    values[session_id] = binding
                    registry.write_text(json.dumps(values, indent=2), encoding="utf-8")
                m["session_bindings"][key] = binding
            m["sessions"][key] = session_id
            self._save(m, "session_recorded", {"key": key, "session_id": session_id})

    def record_reproduction(self, path: str | Path) -> None:
        with self._lock():
            m = self.load()
            project = Path(m["project_dir"])
            source = Path(path).resolve()
            if not source.is_relative_to(project) or not source.is_file():
                raise PipelineError("Reproduction record must be inside project")
            m["reproduction_record_hash"] = file_hash(source)
            m["reproduction_record_path"] = source.relative_to(project).as_posix()
            self._save(m, "reproduction_executed", {"path": m["reproduction_record_path"],
                                                   "sha256": m["reproduction_record_hash"]})

    def acceptance_errors(self) -> list[str]:
        m = self.load()
        if m.get("schema_version", 1) < 3:
            return ["Legacy run is read-only; V3 cannot reinterpret its acceptance or completion"]
        if m.get("schema_version") == 3:
            return self._v3_acceptance_errors(m)
        errors: list[str] = []
        from .isolation import isolation_errors
        from .handoffs import repair_enabled, validate_review_packet
        errors.extend(isolation_errors(m, self.root))
        if m["unresolved_obligations"]:
            errors.append("Unresolved obligations remain")
        expected_names = set(m["mandatory_stages"])
        if not expected_names.issubset(m["stages"]):
            errors.append("Mandatory stages are missing")
        for name in m["order"]:
            s = m["stages"][name]
            if s["state"] != "VERIFIED":
                errors.append(f"{name}: not verified")
                continue
            if not self._current_artifacts(m, name):
                errors.append(f"{name}: artifact missing or hash changed")
            if repair_enabled(m):
                try:
                    validate_review_packet(Path(m["project_dir"]), self.root, m, name)
                except (ValueError, OSError, KeyError, TypeError) as exc:
                    errors.append(f"{name}: {exc}")
            if len(s["reviews"]) != 3 or len({x["context_id"] for x in s["reviews"]}) != 3:
                errors.append(f"{name}: three independent reviews missing")
            if m.get("schema_version", 1) >= 2 and len({x["reviewer_id"] for x in s["reviews"]}) != 3:
                errors.append(f"{name}: three independent reviewer identities required")
            if name.startswith("whole_review_") and (len(s["reviews"]) < 2 or s["reviews"][1].get("reviewer_role") != "mathematician"):
                errors.append(f"{name}: independent mathematician review missing")
            contexts = {x["context_id"] for x in s["reviews"]}
            for r in s["reviews"]:
                path = (Path(m["project_dir"]) / r["report_path"]).resolve()
                if not path.is_relative_to(Path(m["project_dir"]).resolve()):
                    errors.append(f"{name}: review outside project")
                    continue
                if not path.is_file() or file_hash(path) != r["report_sha256"]:
                    errors.append(f"{name}: review report missing or changed")
                elif m.get("schema_version", 1) >= 2:
                    try:
                        actual, _ = self._read_report(m, name, path)
                        fields = ("reviewer_id", "context_id", "artifact_hash", "verdict", "review_number", "reviewer_role")
                        if repair_enabled(m):
                            fields += ("artifact_version", "review_packet_hash", "findings", "evidence")
                        if any(actual.get(k) != r.get(k) for k in fields):
                            errors.append(f"{name}: review metadata disagrees with actual report")
                    except (PipelineError, ValueError, OSError) as exc:
                        errors.append(f"{name}: {exc}")
            if m.get("schema_version", 1) >= 2 and any(r["verdict"] != "PASS" or r["artifact_hash"] != s["artifact_hash"] for r in s["reviews"]):
                errors.append(f"{name}: three passing current-version reviews required")
            if repair_enabled(m) and any(r.get("artifact_version") != s.get("artifact_version") or
                    r.get("review_packet_hash") != s.get("review_packet", {}).get("sha256") for r in s["reviews"]):
                errors.append(f"{name}: reviews do not match the frozen version")
            c = s["certification"]
            if not c or c["artifact_hash"] != s["artifact_hash"] or c["context_id"] in contexts or (m.get("schema_version", 1) >= 2 and c["reviewer_id"] in {x["reviewer_id"] for x in s["reviews"]}):
                errors.append(f"{name}: independent current-hash certification missing")
            else:
                path = (Path(m["project_dir"]) / c["report_path"]).resolve()
                if not path.is_relative_to(Path(m["project_dir"]).resolve()) or not path.is_file() or file_hash(path) != c["report_sha256"]:
                    errors.append(f"{name}: certification report missing or changed")
                elif m.get("schema_version", 1) >= 2:
                    try:
                        actual, _ = self._read_report(m, name, path, certification=True)
                        fields = ("reviewer_id", "context_id", "artifact_hash")
                        if repair_enabled(m):
                            fields += ("artifact_version", "review_packet_hash")
                        if any(actual.get(k) != c.get(k) for k in fields):
                            errors.append(f"{name}: certification metadata disagrees with actual report")
                    except (PipelineError, ValueError, OSError) as exc:
                        errors.append(f"{name}: {exc}")
            if any(m["stages"][d]["state"] != "VERIFIED" for d in s["dependencies"]):
                errors.append(f"{name}: dependency no longer verified")
        cycles = [m["stages"].get(f"whole_review_{i}") for i in (1, 2, 3)]
        if all(c is not None and len(c["reviews"]) >= 2 for c in cycles):
            mathematicians = [c["reviews"][1] for c in cycles]
            if len({r["reviewer_id"] for r in mathematicians}) != 3 or len({r["context_id"] for r in mathematicians}) != 3:
                errors.append("Whole-paper cycles require three fresh independent mathematician reviewers")
        if set(m["mandatory_stages"]) in ({s["name"] for s in DEFAULT_STAGES}, LEGACY_STAGE_NAMES):
            errors.extend(self._deliverable_errors(m))
        return errors

    def _v3_acceptance_errors(self, m: dict[str, Any]) -> list[str]:
        from .isolation import isolation_errors
        errors = isolation_errors(m, self.root)
        if m.get("full_research_workflow") is not True:
            errors.append("A custom component graph cannot certify a research paper")
        for required in build_graph(m["research"]):
            actual = m["stages"].get(required["name"], {})
            if required["name"] not in m["mandatory_stages"] or actual.get("phase") != required["phase"] or not set(required["dependencies"]).issubset(actual.get("dependencies", [])) or actual.get("reviews_required") != required["reviews_required"]:
                errors.append("Required V3 evidence graph or review policy missing: " + required["name"])
        if m.get("unresolved_obligations"):
            errors.append("Unresolved obligations remain")
        if m["research"].get("outcome") != "MANUSCRIPT_ACCEPTED":
            errors.append("Research outcome is not an internally accepted manuscript")
        status = self.core_readiness()
        errors.extend(status["reasons"])
        if not set(m["mandatory_stages"]).issubset(m["stages"]):
            errors.append("Required stages are missing")
        for name in m["mandatory_stages"]:
            errors.extend(self._stage_review_errors(m, name))
        finals = [m["stages"].get(f"whole_review_{n}", {}) for n in range(1, 4)]
        if any(len(stage.get("reviews", [])) != 1 for stage in finals):
            errors.append("Three independent final whole-paper examinations required")
        else:
            reports = [stage["reviews"][0] for stage in finals]
            for field in ("context_id", "reviewer_id", "native_agent_id"):
                if len({r.get(field) for r in reports}) != 3:
                    errors.append("Final whole-paper reviewers must be independent")
            layout = m["stages"].get("layout_compilation", {})
            if any(r.get("whole_paper_hash") != layout.get("artifact_hash") or r.get("whole_paper_version") != layout.get("artifact_version") for r in reports):
                errors.append("Final reviews do not examine one unchanged whole-paper version")
            math_roles = {"mathematician", "math_reviewer", "rpp_v3_math_reviewer", "rpp_v3_mathematician"}
            if m["research"].get("mathematics_required") and not any(r.get("reviewer_role") in math_roles for r in reports):
                errors.append("A mathematical paper requires one independent final mathematician examination")
        if "final_audit" in m["stages"]:
            errors.extend(self._deliverable_errors(m))
        if m["research"].get("submission_contract_version") == 1:
            from .submission import acceptance_errors as submission_errors
            errors.extend(submission_errors(m))
            errors.extend(self.journal_readiness(precompletion=True)["errors"])
        return errors

    def _stage_review_errors(self, m: dict[str, Any], name: str) -> list[str]:
        """One shared strength of review validation for papers and honest reports."""
        s = m["stages"].get(name)
        if not s or s.get("state") != "VERIFIED":
            return [name + ": not verified"]
        errors = []
        if not self._current_artifacts(m, name):
            errors.append(name + ": current files or frozen review packet changed")
        expected = s.get("reviews_required", 1)
        reviews = s.get("reviews", [])
        if len(reviews) != expected or len({r.get("context_id") for r in reviews}) != expected or len({r.get("native_agent_id") for r in reviews}) != expected or len({r.get("reviewer_id") for r in reviews}) != expected:
            errors.append(name + ": applicable independent reviews missing")
        for saved in reviews:
            try:
                path = (Path(m["project_dir"]) / saved["report_path"]).resolve()
                actual, digest = self._read_report(m, name, path)
                if digest != saved["report_sha256"] or actual["verdict"] != "PASS":
                    raise PipelineError("Review report changed or did not pass")
                for field in ("artifact_hash", "artifact_version", "review_packet_hash", "native_task_id", "context_id", "reviewer_id", "reviewer_role", "findings", "evidence", "review_number"):
                    if actual.get(field) != saved.get(field):
                        raise PipelineError("Saved review disagrees with actual report")
            except (PipelineError, ValueError, KeyError, TypeError, OSError) as exc:
                errors.append(name + ": " + str(exc))
        c = s.get("certification") or {}
        if c.get("source") != "passing-current-version-reviews" or c.get("artifact_hash") != s["artifact_hash"] or c.get("artifact_version") != s.get("artifact_version") or c.get("review_packet_hash") != s.get("review_packet", {}).get("sha256") or c.get("reviewer_task_ids") != [r.get("native_task_id") for r in reviews] or c.get("certifies_final_hash") is not True:
            errors.append(name + ": deterministic current-hash certification missing")
        producer = s.get("producer", {})
        if producer.get("mode") != "deterministic-host-packet":
            try:
                source = Path(m["project_dir"]) / producer["path"]
                if not source.is_file() or file_hash(source) != producer["sha256"]:
                    raise PipelineError("Producer handoff changed")
                self._native_identity(m, name, json.loads(source.read_text(encoding="utf-8")), reviewer=False)
            except (PipelineError, ValueError, KeyError, TypeError, OSError) as exc:
                errors.append(name + ": " + str(exc))
        if any(m["stages"].get(d, {}).get("state") != "VERIFIED" for d in s["dependencies"]):
            errors.append(name + ": evidence dependency no longer verified")
        return errors

    def report_acceptance_errors(self) -> list[str]:
        from .handoffs import validate_hash_records
        from .isolation import isolation_errors
        m = self.load(); errors = isolation_errors(m, self.root)
        if not m.get("report_mode") or m["research"].get("outcome") not in {"REPORT_ONLY", "UNRESOLVED"}:
            errors.append("No honest report route and outcome")
        record = m["research"].get("outcome_record", {})
        reviewed = m["stages"].get("technical_report", {})
        if record.get("reviewed_stage") != "technical_report" or record.get("reviewed_hash") != reviewed.get("artifact_hash") or record.get("status") != m["research"].get("outcome"):
            errors.append("Outcome does not bind the current technical report")
        errors.extend(self._stage_review_errors(m, "technical_report"))
        for label, records in (("report source", m.get("report_mode", {}).get("sources")), ("outcome source", record.get("sources"))):
            try:
                if not validate_hash_records(Path(m["project_dir"]), records, label=label):
                    errors.append(label + ": nonempty source records required")
            except (ValueError, TypeError, KeyError, OSError) as exc:
                errors.append(label + ": " + str(exc))
        if not any(source in reviewed.get("artifacts", []) for source in record.get("sources", [])):
            errors.append("Outcome must reference the reviewed report artifact")
        return errors

    def _deliverable_errors(self, m: dict[str, Any]) -> list[str]:
        """Inspect the actual publication package, not the model's completion claim."""
        project = Path(m["project_dir"])
        contract_path = project / "deliverables.json"
        if not contract_path.is_file():
            return ["Publication deliverables.json is missing"]
        try:
            contract = json.loads(contract_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return ["Publication deliverables.json is unreadable"]
        errors: list[str] = []
        tracked_paths = {record["path"] for stage in m["stages"].values()
                         if stage["state"] == "VERIFIED" for record in stage["artifacts"]}

        def safe_file(item: Any) -> Path | None:
            if not isinstance(item, str) or not item.strip():
                return None
            path = (project / item).resolve()
            return path if path.is_relative_to(project) and path.is_file() else None

        def require(item: Any, label: str, suffix: str | None = None) -> None:
            if not isinstance(item, str) or not item.strip():
                errors.append(f"{label}: path missing")
                return
            path = (project / item).resolve()
            if not path.is_relative_to(project) or not path.is_file() or path.stat().st_size == 0:
                errors.append(f"{label}: file missing or empty")
            elif suffix and path.suffix.lower() != suffix:
                errors.append(f"{label}: expected {suffix}")
            else:
                relative = path.relative_to(project).as_posix()
                if relative not in tracked_paths:
                    errors.append(f"{label}: file absent from verified stage artifact hashes")
                if suffix == ".pdf" and path.open("rb").read(5) != b"%PDF-":
                    errors.append(f"{label}: invalid PDF signature")
                if suffix == ".png" and path.open("rb").read(8) != b"\x89PNG\r\n\x1a\n":
                    errors.append(f"{label}: invalid PNG signature")
                if suffix == ".pptx" and path.open("rb").read(2) != b"PK":
                    errors.append(f"{label}: invalid PPTX signature")

        document_keys = [("manuscript_tex", ".tex"), ("manuscript_pdf", ".pdf"), ("references_bib", ".bib")]
        if m.get("schema_version") != 3 or m["research"].get("supplement_required"):
            document_keys.extend([("supplement_tex", ".tex"), ("supplement_pdf", ".pdf")])
        for key, suffix in document_keys:
            require(contract.get(key), key, suffix)
        code = contract.get("reproducibility_code")
        if not isinstance(code, list) or not code:
            errors.append("reproducibility_code: reviewed build/verification script required; pure theory needs document reproduction, not numerical analysis")
        else:
            for i, path in enumerate(code):
                require(path, f"reproducibility_code[{i}]")
        figure_counts = (("main_figures", m["research"]["main_figures"]), ("supplementary_figures", m["research"]["supplementary_figures"])) if m.get("schema_version") == 3 else (("main_figures", 6), ("supplementary_figures", 5))
        for key, count in figure_counts:
            items = contract.get(key)
            if not isinstance(items, list) or len(items) != count:
                errors.append(f"{key}: exactly {count} figures required")
                continue
            for i, fig in enumerate(items):
                if not isinstance(fig, dict):
                    errors.append(f"{key}[{i}]: object required")
                    continue
                for field, suffix in (("pdf", ".pdf"), ("svg", ".svg"), ("png", ".png"), ("source", None)):
                    require(fig.get(field), f"{key}[{i}].{field}", suffix)
                caption = fig.get("caption")
                caption_path = safe_file(caption)
                if caption_path is not None:
                    require(caption, f"{key}[{i}].caption")
                    if len(caption_path.read_text(encoding="utf-8").strip()) < 20:
                        errors.append(f"{key}[{i}]: substantive caption required")
                elif not isinstance(caption, str) or caption.lower().endswith((".txt", ".md", ".tex")) or len(caption.strip()) < 20:
                    errors.append(f"{key}[{i}]: substantive caption required")
                if m.get("schema_version") != 3 and key == "main_figures" and i == 0 and "visual_abstract" not in m["stages"]:
                    require(fig.get("pptx"), "main_figures[0].pptx", ".pptx")
                    pptx_path = safe_file(fig.get("pptx"))
                    if pptx_path is not None and not _editable_pptx(pptx_path):
                        errors.append("main_figures[0].pptx: must contain editable native shapes/text and no raster picture")
                svg_path = safe_file(fig.get("svg"))
                if svg_path is not None and not _editable_svg(svg_path):
                    errors.append(f"{key}[{i}].svg: editable vector shapes and text required")
                png_path = safe_file(fig.get("png"))
                width_in = fig.get("width_in")
                height_in = fig.get("height_in")
                width_in = float(width_in) if isinstance(width_in, (int, float)) and width_in > 0 else None
                height_in = float(height_in) if isinstance(height_in, (int, float)) and height_in > 0 else None
                if png_path is not None and not _png_resolution(png_path, width_in, height_in):
                    errors.append(f"{key}[{i}].png: 300 dpi at intended dimensions not verified")
        if "visual_abstract" in m["stages"]:
            from .visual_abstract import acceptance_errors as visual_errors
            visual = contract.get("visual_abstract", {})
            if not isinstance(visual, dict):
                visual = {}
            for field, suffix in (("svg", ".svg"), ("pdf", ".pdf"), ("png", ".png"), ("source", None), ("layout_report", ".json")):
                require(visual.get(field), "visual_abstract." + field, suffix)
            png_path = safe_file(visual.get("png"))
            width, height = visual.get("width_in"), visual.get("height_in")
            if not isinstance(width, (int, float)) or not isinstance(height, (int, float)) or width <= 0 or height <= 0:
                errors.append("visual_abstract: positive final dimensions required")
            elif png_path and not _png_resolution(png_path, width, height):
                errors.append("visual_abstract: 300 dpi at final size not verified")
            errors.extend(visual_errors(m, contract))
        ledger_name = contract.get("literature_ledger")
        require(ledger_name, "literature_ledger", ".json")
        ledger_path = safe_file(ledger_name)
        if ledger_path is not None:
            try:
                if m.get("schema_version") == 3:
                    from .citations import validate_ledger
                    citation_result = validate_ledger(project, ledger_path,
                        minimum=m["research"]["reference_target"], deep_minimum=m["research"]["deep_review_target"])
                    if isinstance(citation_result, list):
                        errors.extend(citation_result)
                    elif isinstance(citation_result, dict):
                        errors.extend(citation_result.get("errors", []))
                ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
                papers = ledger.get("papers", [])
                deep = ledger.get("deep_reviews", [])
                if m.get("schema_version") != 3 and (not isinstance(papers, list) or len(papers) < 60):
                    errors.append("literature_ledger: fewer than 60 verified paper records")
                if m.get("schema_version") != 3 and (not isinstance(deep, list) or len(deep) < 10):
                    errors.append("literature_ledger: fewer than 10 deep reviews")
                if m.get("schema_version") != 3 and isinstance(papers, list) and any(not isinstance(p, dict) or not p.get("identifier") or not p.get("source_url") or not p.get("citation_location") for p in papers):
                    errors.append("literature_ledger: each paper needs identifier, source_url, citation_location")
            except (OSError, ValueError):
                errors.append("literature_ledger: invalid JSON")
        repro_name = contract.get("reproducibility_record")
        require(repro_name, "reproducibility_record", ".json")
        repro_path = safe_file(repro_name)
        if repro_path is not None:
            try:
                if m.get("schema_version") == 3:
                    from .reproduction import reproduction_errors
                    errors.extend(reproduction_errors(project, repro_name))
                    errors.extend(self._document_reproduction_errors(m, contract, repro_name))
                record = json.loads(repro_path.read_text(encoding="utf-8"))
                if m.get("reproduction_record_path") != repro_name or m.get("reproduction_record_hash") != file_hash(repro_path):
                    errors.append("reproducibility_record: no matching executed validation checkpoint")
                if record.get("exit_code") != 0 or not record.get("command") or not record.get("timestamp"):
                    errors.append("reproducibility_record: successful executed command and timestamp required")
                for group in (() if m.get("schema_version") == 3 else ("inputs", "outputs")):
                    items = record.get(group)
                    if not isinstance(items, list) or not items:
                        errors.append(f"reproducibility_record: {group} hashes required")
                        continue
                    for item in items:
                        if not isinstance(item, dict) or not isinstance(item.get("path"), str) or not item.get("sha256"):
                            errors.append(f"reproducibility_record: invalid {group} entry")
                            continue
                        path = (project / item["path"]).resolve()
                        if not path.is_relative_to(project) or not path.is_file() or file_hash(path) != item["sha256"]:
                            errors.append(f"reproducibility_record: {group} file missing or hash changed")
                require(record.get("log"), "reproducibility_record.log")
                log_path = safe_file(record.get("log"))
                if log_path is not None and file_hash(log_path) != record.get("log_sha256"):
                    errors.append("reproducibility_record: log hash changed")
                if m.get("schema_version") != 3 and record.get("executor") != "local-subprocess":
                    errors.append("reproducibility_record: executable local validation required")
            except (OSError, ValueError):
                errors.append("reproducibility_record: invalid JSON")
        if "final_audit" in m["stages"]:
            audit_paths = {x["path"] for x in m["stages"]["final_audit"]["artifacts"]}
            if "deliverables.json" not in audit_paths:
                errors.append("final_audit must hash deliverables.json")
        return errors

    @staticmethod
    def _document_reproduction_errors(m: dict[str, Any], contract: dict[str, Any], record_path: str) -> list[str]:
        """Tie clean regeneration to the accepted documents, including pure proofs."""
        project = Path(m["project_dir"])
        errors = []
        try:
            record = json.loads((project / record_path).read_text(encoding="utf-8"))
            inputs = {item["path"]: item["sha256"] for item in [*record.get("inputs", []), *record.get("code", [])]}
            sources = ["manuscript_tex", "references_bib"]
            pdfs = ["manuscript_pdf"]
            if m["research"].get("supplement_required"):
                sources.append("supplement_tex"); pdfs.append("supplement_pdf")
            for key in sources:
                path = (project / contract[key]).resolve()
                relative = path.relative_to(project).as_posix()
                if not path.is_file() or inputs.get(relative) != file_hash(path):
                    errors.append("Document reproduction lacks the accepted hashed source: " + key)
            outputs = {item["path"]: item for item in record.get("outputs", [])}
            checks = {item["path"]: item for item in record.get("expectation_checks", [])}
            for key in pdfs:
                path = (project / contract[key]).resolve()
                relative = path.relative_to(project).as_posix()
                output, check = outputs.get(relative, {}), checks.get(relative, {})
                expected = check.get("expected", {})
                digest = file_hash(path) if path.is_file() else None
                if not digest or output.get("sha256") != digest or expected.get("sha256") != digest or check.get("pass") is not True:
                    errors.append("Fresh document build does not reproduce the accepted PDF: " + key)
            if m["research"].get("analysis_required"):
                expected_analysis = contract.get("analysis_reproduction_outputs")
                if not isinstance(expected_analysis, list) or not expected_analysis:
                    errors.append("Computational research requires declared analysis reproduction outputs")
                else:
                    for item in expected_analysis:
                        if not isinstance(item, dict) or outputs.get(item.get("path"), {}).get("sha256") != item.get("sha256") or checks.get(item.get("path"), {}).get("pass") is not True:
                            errors.append("Analysis reproduction output missing or unmatched")
        except (KeyError, ValueError, OSError, TypeError) as exc:
            errors.append("Document reproduction binding failed: " + str(exc))
        return errors

    def complete(self) -> None:
        if self.load().get("research", {}).get("submission_contract_version") == 1:
            errors = self.acceptance_errors()
            if errors:
                raise PipelineError("Final acceptance failed: " + "; ".join(errors))
            from .combined_package import finish
            finish(self, precompletion=True)
        with self._lock():
            m = self.load()
            if m["research"].get("outcome") in {"REPORT_ONLY", "UNRESOLVED"} and m.get("report_mode"):
                if m["research"].get("submission_contract_version") == 1:
                    raise PipelineError("An unresolved report cannot complete a submission-production contract")
                record = m["research"].get("outcome_record", {})
                errors = self.report_acceptance_errors()
                if errors:
                    raise PipelineError("Report-only closure failed: " + "; ".join(errors))
                m["project_state"] = "REPORT_COMPLETE"
                self._save(m, "report_complete", {"record": record, "scientific_outcome": m["research"]["outcome"],
                    "unresolved_states": m["report_mode"]["unresolved_states"], "obligations": m["report_mode"]["obligations"]})
                return
            errors = self.acceptance_errors()
            if errors:
                raise PipelineError("Final acceptance failed: " + "; ".join(errors))
            m = self.load()
            if m.get("share_release_version") == 1:
                from .share_release import finish_locked
                finish_locked(self, m)
            if m["project_state"] != "COMPLETE":
                m["project_state"] = "COMPLETE"
                terminal = "final_audit" if "final_audit" in m["stages"] else m["order"][-1]
                self._save(m, "project_complete", {"final_audit_hash": m["stages"][terminal]["artifact_hash"]})
        from .combined_package import finish
        finish(self)
        # Cleanup may contact the OS scheduler. It runs only after acceptance
        # and package creation and never while holding the manifest lock.
        from .lifecycle import finalize
        finalize(self)
