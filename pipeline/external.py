"""Curate a partial reference corpus."""
from pathlib import Path
import json, shutil, tempfile
from .isolation import sha, contained


def curate(source: Path, catalogue: Path, destination: Path) -> dict:
    source = source.resolve(); destination = destination.resolve()
    if destination.exists():
        return validate_curated(destination)
    catalog = json.loads(catalogue.read_text(encoding="utf-8"))
    destination.parent.mkdir(parents=True, exist_ok=True)
    available, excluded, records, references = [], [], [], []
    assets = catalog.get("assets", [])
    with tempfile.TemporaryDirectory(prefix="corpus-", dir=destination.parent) as temp:
        staging = Path(temp) / "corpus"; staging.mkdir()
        def copy_record(relative: str, expected: str) -> bool:
            path = contained(source, relative)
            if not path.is_file() or sha(path) != expected:
                return False
            output = contained(staging, relative)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(path.read_bytes())
            if not any(r["path"] == relative for r in records):
                records.append({"path": relative, "sha256": expected})
            return True
        for asset in assets:
            relative = asset.get("path") or asset.get("image_path") or asset.get("file")
            expected = asset.get("sha256")
            if relative and expected and copy_record(relative, expected):
                available.append({**asset, "path": relative})
            else:
                excluded.append({"path": relative, "reason": "missing or integrity mismatch"})
        for ref in catalog.get("references", []):
            if copy_record(ref["analysis_path"], ref["analysis_sha256"]):
                references.append(ref)
        if not available or not references:
            raise ValueError("No verified assets/analyses available for a curated corpus")
        manifest = {"schema_version": 1, "status": "CURATED_PARTIAL", "source_complete": False,
                    "source_archive_sha256": catalog.get("archive_sha256"), "assets": available,
                    "references": references, "files": records, "excluded": excluded,
                    "permitted_use": "Local reference inspection only; no redistribution permission asserted"}
        (staging / "curated_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        shutil.move(str(staging), str(destination))
    return validate_curated(destination)


def validate_curated(root: Path) -> dict:
    path = root / "curated_manifest.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    if value.get("status") != "CURATED_PARTIAL" or value.get("source_complete") is not False:
        raise ValueError("Curated corpus must explicitly disclose partial source recovery")
    if not value.get("assets") or not value.get("references") or not value.get("files"):
        raise ValueError("Curated corpus lacks actual reference assets/analyses")
    for record in value["files"]:
        if sha(contained(root, record["path"], exists=True)) != record["sha256"]:
            raise ValueError(f"Curated reference changed: {record['path']}")
    listed = {r["path"]: r["sha256"] for r in value["files"]}
    for asset in value["assets"]:
        if listed.get(asset.get("path") or asset.get("image_path")) != asset.get("sha256"):
            raise ValueError("Catalogue asset is not authenticated")
    return value
