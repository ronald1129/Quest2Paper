"""Pure handoff validation and immutable, file-backed stage review packets.

These helpers hash files; they never invoke agents, models or research tools.
Snapshot copies supplement the canonical project files, which remain authoritative.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .isolation import contained, sha


def repair_enabled(manifest: dict[str, Any]) -> bool:
    return manifest.get("schema_version", 1) >= 2 and manifest.get("execution_repair_version") == 1


def records(project: Path, paths: list[str | Path]) -> list[dict[str, str]]:
    if not isinstance(paths, list) or not paths:
        raise ValueError("A nonempty artifact file list is required")
    result = []
    for value in paths:
        path = contained(project, value, exists=True)
        result.append({"path": path.relative_to(project).as_posix(), "sha256": sha(path)})
    if len({r["path"] for r in result}) != len(result):
        raise ValueError("Duplicate artifact path")
    return sorted(result, key=lambda r: r["path"])


def expected_inputs(manifest: dict[str, Any], stage: str) -> list[dict[str, str]]:
    """Bind handoffs to frozen configuration and certified direct dependencies."""
    if stage not in manifest["stages"]:
        raise ValueError("Unknown handoff stage")
    by_path: dict[str, dict[str, str]] = {}
    for item in manifest.get("frozen", {}).get("files", []):
        for path in (item["path"], item["snapshot"]):
            by_path[path] = {"path": path, "sha256": item["sha256"]}
    if stage == "technical_report":
        for item in manifest.get("report_mode", {}).get("sources", []):
            by_path[item["path"]] = dict(item)
    for dependency in manifest["stages"][stage]["dependencies"]:
        source = manifest["stages"][dependency]
        if source["state"] != "VERIFIED":
            raise ValueError("Handoff dependencies must be verified first")
        for item in source["artifacts"]:
            previous = by_path.get(item["path"])
            if previous and previous["sha256"] != item["sha256"]:
                raise ValueError("Conflicting declared dependency input hashes")
            by_path[item["path"]] = dict(item)
    return sorted(by_path.values(), key=lambda r: r["path"])


def validate_hash_records(project: Path, values: Any, *, label: str) -> list[dict[str, str]]:
    if not isinstance(values, list):
        raise ValueError(f"{label} must be a file hash list")
    result = []
    for item in values:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str) or not isinstance(item.get("sha256"), str):
            raise ValueError(f"Invalid {label} record")
        path = contained(project, item["path"], exists=True)
        actual = sha(path)
        if actual != item["sha256"]:
            raise ValueError(f"Declared {label} hash mismatch: {item['path']}")
        result.append({"path": path.relative_to(project).as_posix(), "sha256": actual})
    if len({r["path"] for r in result}) != len(result):
        raise ValueError(f"Duplicate {label} path")
    return sorted(result, key=lambda r: r["path"])


def prepare_handoff(project_dir: str | Path, manifest: dict[str, Any], stage: str,
                    artifact_paths: list[str | Path], *, producer_id: str, context_id: str,
                    evidence: str, input_paths: list[str | Path] | None = None,
                    declared_input_hashes: list[dict[str, str]] | None = None,
                    extra: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build deterministic metadata from actual files and reject stale declarations."""
    project = Path(project_dir).resolve()
    if str(project) != manifest.get("project_dir"):
        raise ValueError("Handoff project does not match manifest")
    for value in (producer_id, context_id, evidence, manifest.get("project_id"), manifest.get("run_id")):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Project, run, producer, context and evidence must be nonempty")
    expected = expected_inputs(manifest, stage)
    # Validate the saved contract rather than replacing a stale dependency hash.
    inputs = validate_hash_records(project, expected, label="input")
    if input_paths:
        combined = {r["path"]: r for r in [*inputs, *records(project, input_paths)]}
        inputs = sorted(combined.values(), key=lambda r: r["path"])
    if declared_input_hashes is not None:
        declared = validate_hash_records(project, declared_input_hashes, label="input")
        if declared != inputs:
            raise ValueError("Declared input hashes do not match the complete handoff inputs")
    artifacts = records(project, artifact_paths)
    if manifest.get('evidence_closure_version') == 1:
        from .supporting_evidence import closure
        inputs = sorted({r['path']: r for r in [*inputs, *closure(project, artifacts)]}.values(), key=lambda r: r['path'])
    result = {"handoff_schema_version": 1, "project_id": manifest["project_id"],
              "run_id": manifest["run_id"], "stage": stage, "producer_id": producer_id,
              "context_id": context_id, "evidence": evidence,
              "artifacts": artifacts, "input_hashes": inputs}
    if manifest.get("schema_version") == 3:
        from .skills import select
        selected = select(stage, profile=manifest.get("execution_profile"), generator=manifest.get("visual_generator", "ai-figure-design"))
        for skill in selected:
            skill["artifact"] = [record["path"] for record in artifacts]
        result["selected_skills"] = selected
    if extra is not None:
        if not isinstance(extra, dict) or set(extra) & set(result):
            raise ValueError("Extra handoff metadata must not override generated fields")
        result.update(extra)
    return result


def validate_handoff(project: Path, manifest: dict[str, Any], stage: str,
                     value: dict[str, Any], artifact_records: list[dict[str, str]]) -> None:
    if not artifact_records:
        raise ValueError("Producer handoff must describe at least one output artifact")
    if not isinstance(value, dict) or value.get("handoff_schema_version") != 1:
        raise ValueError("Validated producer handoff schema 1 required; use prepare-handoff")
    for key, expected in (("project_id", manifest["project_id"]), ("run_id", manifest["run_id"]), ("stage", stage)):
        if value.get(key) != expected:
            raise ValueError("Producer handoff identity mismatch")
    for key in ("producer_id", "context_id", "evidence"):
        if not isinstance(value.get(key), str) or not value[key].strip():
            raise ValueError("Producer identity, context and evidence must be nonempty")
    if validate_hash_records(project, value.get("artifacts"), label="artifact") != artifact_records:
        raise ValueError("Producer artifact hashes do not match submitted artifacts")
    inputs = validate_hash_records(project, value.get("input_hashes"), label="input")
    expected = validate_hash_records(project, expected_inputs(manifest, stage), label="input")
    actual = {r["path"]: r["sha256"] for r in inputs}
    if any(actual.get(r["path"]) != r["sha256"] for r in expected):
        raise ValueError("Producer handoff omits frozen/dependency input hashes")
    if manifest.get('evidence_closure_version') == 1:
        from .supporting_evidence import closure
        if any(actual.get(r['path']) != r['sha256'] for r in closure(project, artifact_records)):
            raise ValueError('Producer handoff omits load-bearing structured evidence')
    if manifest.get("schema_version") == 3:
        from .skills import select
        expected_skills = select(stage, profile=manifest.get("execution_profile"), generator=manifest.get("visual_generator", "ai-figure-design"))
        selected = value.get("selected_skills")
        if not isinstance(selected, list) or len(selected) != len(expected_skills):
            raise ValueError("Task-specific selected skill provenance required")
        for current, declared in zip(expected_skills, selected):
            if any(current[key] != declared.get(key) for key in ("name", "path", "sha256", "version")):
                raise ValueError("Selected skill hash or identity changed")
            if declared.get("artifact") != [record["path"] for record in artifact_records]:
                raise ValueError("Skill applications must reference the produced artifacts")


def _immutable_write(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as stream:
            stream.write(payload)
    except FileExistsError:
        if path.read_bytes() != payload:
            raise ValueError("Existing frozen review packet content differs")


def freeze_review_packet(project: Path, run: Path, manifest: dict[str, Any], stage_name: str,
                         stage: dict[str, Any], producer: dict[str, Any]) -> dict[str, Any]:
    version = stage.get("artifact_version", 0) + 1
    slug = hashlib.sha256(stage_name.encode()).hexdigest()[:8]
    folder = contained(run, f"review_packets/{slug}-v{version:04d}-{stage['artifact_hash'][:8]}")
    source_records = {r["path"]: r for r in [*stage["artifacts"], *producer["input_hashes"]]}
    sources = []
    for index, record in enumerate(sorted(source_records.values(), key=lambda r: r["path"])):
        source = contained(project, record["path"], exists=True)
        payload = source.read_bytes()
        if hashlib.sha256(payload).hexdigest() != record["sha256"]:
            raise ValueError("Source changed while freezing review packet: " + record["path"])
        target = contained(run, folder / "files" / f"{index:04d}{source.suffix}")
        _immutable_write(target, payload)
        sources.append({**record, "snapshot": target.relative_to(project).as_posix()})
    packet = {"schema_version": 1, "project_id": manifest["project_id"],
              "run_id": manifest["run_id"], "stage": stage_name, "artifact_version": version,
              "artifact_hash": stage["artifact_hash"], "artifacts": stage["artifacts"],
              "producer": stage["producer"], "input_hashes": producer["input_hashes"],
              "dependency_versions": {name: {"artifact_hash": manifest["stages"][name]["artifact_hash"],
                  "artifact_version": manifest["stages"][name].get("artifact_version")}
                  for name in stage["dependencies"]}, "sources": sources}
    path = contained(run, folder / "packet.json")
    _immutable_write(path, (json.dumps(packet, indent=2, sort_keys=True) + "\n").encode())
    return {"path": path.relative_to(project).as_posix(), "sha256": sha(path), "artifact_version": version}


def validate_review_packet(project: Path, run: Path, manifest: dict[str, Any], name: str) -> dict[str, Any]:
    stage = manifest["stages"][name]
    record = stage.get("review_packet")
    if not isinstance(record, dict):
        raise ValueError("Frozen review packet missing")
    path = contained(run, contained(project, record.get("path", ""), exists=True), exists=True)
    if sha(path) != record.get("sha256"):
        raise ValueError("Frozen review packet hash changed")
    packet = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(packet, dict) or any(packet.get(key) != expected for key, expected in (
        ("project_id", manifest["project_id"]), ("run_id", manifest["run_id"]), ("stage", name),
        ("artifact_hash", stage["artifact_hash"]), ("artifact_version", stage.get("artifact_version")),
        ("artifacts", stage["artifacts"]), ("producer", stage.get("producer")))):
        raise ValueError("Frozen review packet metadata mismatch")
    if record.get("artifact_version") != stage.get("artifact_version"):
        raise ValueError("Frozen review packet version mismatch")
    if set(packet.get("dependency_versions", {})) != set(stage["dependencies"]):
        raise ValueError("Frozen review packet dependency set mismatch")
    for dependency, saved in packet.get("dependency_versions", {}).items():
        current = manifest["stages"].get(dependency, {})
        if current.get("state") != "VERIFIED" or any(current.get(k) != v for k, v in saved.items()):
            raise ValueError("Frozen review packet dependency version changed")
    expected = {r["path"]: r["sha256"] for r in [*stage["artifacts"], *packet["input_hashes"]]}
    sources = packet.get("sources")
    if not isinstance(sources, list) or len(sources) != len(expected) or {
            r.get("path"): r.get("sha256") for r in sources if isinstance(r, dict)} != expected:
        raise ValueError("Frozen review packet source set mismatch")
    for source in sources:
        for field in ("path", "snapshot"):
            target = contained(project, source[field], exists=True)
            if field == "snapshot":
                contained(run, target, exists=True)
            if sha(target) != source["sha256"]:
                raise ValueError("Frozen review packet source or snapshot changed: " + source[field])
    return packet
