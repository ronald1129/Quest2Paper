"""Reviewed archive installation and an explicitly partial reference corpus."""
from __future__ import annotations

import ast
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import tempfile
import zipfile

from .isolation import sha, contained

REQUIRED = {"SKILL.md", "scripts/svg_primitives.py", "scripts/ai_svg_check.py"}
APPROVED_ARCHIVE = "727e619d298ff3d180297206d9b3582e1becae8f963f9e6aeb8709828191094a"


def inspect_archive(archive: Path) -> list[tuple[str, bytes]]:
    files = []
    seen = set()
    allowed = {".md", ".py", ".yaml", ".png", ".svg"}
    with zipfile.ZipFile(archive) as z:
        if len(z.infolist()) > 200 or sum(i.file_size for i in z.infolist()) > 30_000_000:
            raise ValueError("Archive exceeds reviewed size/member bounds")
        roots = {PurePosixPath(i.filename).parts[0] for i in z.infolist() if i.filename}
        if len(roots) != 1:
            raise ValueError("Expected one archive root")
        for item in z.infolist():
            name = item.filename
            parts = PurePosixPath(name).parts
            if ("\\" in name or ":" in name or name.startswith("/") or ".." in parts
                    or stat.S_ISLNK(item.external_attr >> 16) or item.flag_bits & 1):
                raise ValueError(f"Unsafe archive member: {name}")
            if item.is_dir():
                continue
            relative = PurePosixPath(*parts[1:]).as_posix()
            if not relative or relative.casefold() in seen:
                raise ValueError("Duplicate or empty archive path")
            seen.add(relative.casefold())
            if Path(relative).suffix.lower() not in allowed and relative != ".gitignore":
                raise ValueError(f"Unexpected archive member: {relative}")
            data = z.read(item)  # ZIP CRC is verified by the reader.
            if relative.endswith(".py"):
                ast.parse(data.decode("utf-8"))
            files.append((relative, data))
    if not REQUIRED.issubset({n for n, _ in files}):
        raise ValueError("Archive lacks required redraw files")
    return files


def install_archive(archive: Path, target: Path) -> dict:
    files = inspect_archive(archive)
    digest = sha(archive)
    if digest != APPROVED_ARCHIVE:
        raise ValueError("Archive differs from the statically reviewed source; a new source review is required")
    target = target.resolve()
    if target.exists():
        pin = target / "REVIEWED_SOURCE.json"
        if not pin.is_file():
            raise ValueError("Existing custom dependency will not be overwritten")
        old = json.loads(pin.read_text())
        if old.get("archive_sha256") != digest:
            raise ValueError("Existing dependency has another source pin")
        for name, data in files:
            path = contained(target, name, exists=True)
            if path.read_bytes() != data:
                raise ValueError(f"Customized dependency will not be overwritten: {name}")
        return old
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="redraw-install-", dir=target.parent) as temp:
        staging = Path(temp) / "skill"
        staging.mkdir()
        records = []
        for name, data in files:
            path = contained(staging, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            records.append({"path": name, "sha256": sha(path)})
        pin = {"schema_version": 2, "source_type": "reviewed_archive", "archive_sha256": digest,
               "commit": "ae2a9e8b582deada4206fab254810be1070bad1d",
               "commit_association": "ALL_NINE_FILES_HASH_MATCH_VERIFIED", "files": records,
               "review": "Static instructions and helper inspection; no third-party code executed",
               "redistribution": "NOT_GRANTED_NO_LICENSE_IN_ARCHIVE"}
        (staging / "REVIEWED_SOURCE.json").write_text(json.dumps(pin, indent=2), encoding="utf-8")
        shutil.move(str(staging), str(target))
    return pin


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
