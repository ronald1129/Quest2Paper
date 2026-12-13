"""Project boundaries, immutable run inputs, and crash-safe OS file locks."""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import time
import uuid

SKILL_ROOT = Path(__file__).resolve().parents[1]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def contained(root: Path, value: str | Path, *, exists: bool = False) -> Path:
    root = root.resolve()
    path = (root / value).resolve()
    if not path.is_relative_to(root) or (exists and not path.is_file()):
        raise ValueError(f"Path missing or escapes project: {value}")
    return path


def validate_roots(project: str | Path, run: str | Path | None = None) -> Path:
    root = Path(project).resolve()
    if not root.is_dir() or root.is_relative_to(SKILL_ROOT) or SKILL_ROOT.is_relative_to(root):
        raise ValueError("Project must exist separately from the installed skill")
    if run is not None:
        resolved = contained(root, run)
        if resolved == root:
            raise ValueError("Run must be a subdirectory of the project")
    return root


@contextmanager
def file_lock(path: Path, *, timeout: float = 0):
    """Kernel-owned lock: released even when the owning process is killed."""
    if path.resolve().parent != path.parent.resolve():
        raise ValueError("Lock file redirects outside its parent directory")
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = path.open("a+b")
    if stream.tell() == 0:
        stream.write(b"0"); stream.flush()
    deadline = time.monotonic() + timeout
    try:
        while True:
            try:
                stream.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise ValueError(f"Another process holds lock: {path}")
                time.sleep(0.05)
        yield
    finally:
        try:
            stream.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        stream.close()


def tree_snapshot(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): sha(p) for p in root.rglob("*")
            if p.is_file() and not any(x in p.parts for x in ("__pycache__", ".pytest_cache", ".git"))}


def project_identity(project: Path) -> str:
    runtime = contained(project, ".runtime")
    runtime.mkdir(exist_ok=True)
    path = contained(project, ".runtime/project.json")
    with file_lock(contained(project, ".runtime/identity.lock"), timeout=20):
        if path.exists():
            value = json.loads(path.read_text(encoding="utf-8"))
            if value.get("project_dir") != str(project):
                raise ValueError("Project identity belongs to another location; explicit relocation required")
            return value["project_id"]
        value = {"project_id": str(uuid.uuid4()), "project_dir": str(project)}
        path.write_text(json.dumps(value, indent=2), encoding="utf-8")
        return value["project_id"]


def runtime_env(project: Path) -> dict[str, str]:
    env = os.environ.copy()
    # Nested qualification/reproduction must not inherit the outer executor's
    # staging paths. Inputs and outputs belong to this newly prepared workspace.
    for key in ("INPUT_ROOT", "OUTPUT_ROOT", "TASK_ROOT"):
        env[key] = str(project.resolve())
    for key, folder in {"TMP": "tmp", "TEMP": "tmp", "TMPDIR": "tmp",
                        "PIP_CACHE_DIR": "pip-cache", "MPLCONFIGDIR": "matplotlib",
                        "XDG_CACHE_HOME": "cache"}.items():
        path = contained(project, f".runtime/{folder}")
        path.mkdir(parents=True, exist_ok=True)
        env[key] = str(path)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def freeze(project: Path, run: Path, config: Path | None = None) -> dict:
    folder = contained(project, run / "frozen")
    folder.mkdir(exist_ok=True)
    records = []
    sources = sorted((project / ".codex/agents").glob("rpp_*.toml"))
    if config:
        sources.append(contained(project, config, exists=True))
    for source in sources:
        target = folder / source.name
        target.write_bytes(source.read_bytes())
        records.append({"path": source.relative_to(project).as_posix(), "sha256": sha(source),
                        "snapshot": target.relative_to(project).as_posix()})
    skill_files = tree_snapshot(SKILL_ROOT)
    return {"files": records, "skill_files": skill_files,
            "skill_version_hash": hashlib.sha256(json.dumps(skill_files, sort_keys=True).encode()).hexdigest()}


def isolation_errors(manifest: dict, run: Path) -> list[str]:
    if manifest.get("schema_version", 1) < 2:
        return []
    errors = []
    try:
        project = validate_roots(manifest["project_dir"], run)
        identity = json.loads(contained(project, ".runtime/project.json", exists=True).read_text())
        if identity["project_id"] != manifest["project_id"] or identity["project_dir"] != str(project):
            errors.append("Project identity mismatch")
        frozen = manifest["frozen"]
        for item in frozen["files"]:
            for field in ("path", "snapshot"):
                if sha(contained(project, item[field], exists=True)) != item["sha256"]:
                    errors.append(f"Frozen configuration/agent changed: {item[field]}")
        current_skill = tree_snapshot(SKILL_ROOT)
        if current_skill != frozen["skill_files"]:
            if manifest.get('runtime_compatibility'):
                errors.extend(runtime_compatibility_errors(manifest, project, current_skill))
            else:
                errors.append("Installed skill changed during research execution")
        for binding in manifest.get("session_bindings", {}).values():
            if binding["project_id"] != manifest["project_id"] or binding["run_id"] != manifest["run_id"]:
                errors.append("Cross-project/run session binding")
        for key, session in manifest.get("sessions", {}).items():
            if manifest.get("session_bindings", {}).get(key, {}).get("session_id") != session:
                errors.append("Cross-project/run session identity mismatch")
    except (ValueError, OSError, KeyError) as exc:
        errors.append(str(exc))
    return errors


def runtime_compatibility_errors(manifest, project, current_skill):
    """Explicit host-reviewed execution-only patch; original frozen source stays intact.

    The API cannot write this protected project runtime record. This validates
    its exact identity/hash and impact boundary, not the semantics of a code review.
    """
    errors = []
    try:
        binding = manifest['runtime_compatibility']
        record_path = contained(project, binding['path'], exists=True)
        if not record_path.is_relative_to((project/'.runtime/compat').resolve()):
            raise ValueError('Runtime compatibility record is not host-owned')
        if sha(record_path) != binding['sha256']:
            raise ValueError('Runtime compatibility record changed')
        record = json.loads(record_path.read_text(encoding='utf-8'))
        if any(record.get(k) != manifest[k] for k in ('project_id','run_id')):
            raise ValueError('Runtime compatibility belongs to another run')
        frozen = manifest['frozen']
        frozen_digest = hashlib.sha256(json.dumps(frozen,sort_keys=True).encode()).hexdigest()
        if record.get('original_frozen_sha256') != frozen_digest:
            raise ValueError('Original frozen scientific inputs/source were altered')
        if record.get('new_skill_files') != current_skill:
            raise ValueError('Installed source differs from reviewed runtime patch')
        before = frozen['skill_files']
        changed = sorted(k for k in set(before)|set(current_skill) if before.get(k)!=current_skill.get(k))
        if changed != record.get('changed_paths'):
            raise ValueError('Runtime patch changed-file list disagrees')
        allowed = {'pipeline/api_tools.py','pipeline/deepseek.py','pipeline/hybrid.py','pipeline/isolation.py','MANIFEST.sha256'}
        if any(k not in allowed and not k.startswith('tests/') for k in changed):
            raise ValueError('Patch crosses execution-only compatibility boundary; use a new reviewed run')
        original = contained(project, record['original_source_dir'])
        if tree_snapshot(original) != before:
            raise ValueError('Original source snapshot unavailable or changed')
        review = contained(project, record['review']['path'], exists=True)
        if sha(review) != record['review']['sha256'] or record.get('scientific_contract_changed') is not False:
            raise ValueError('Runtime patch lacks exact host impact review')
    except (KeyError,ValueError,OSError,TypeError) as exc:
        errors.append('Runtime compatibility: '+str(exc))
    return errors
