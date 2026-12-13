"""Close structured project evidence links before freezing an independent packet."""
import hashlib
import json
from pathlib import Path


def closure(project, artifacts):
    project = Path(project).resolve()
    seen, result = set(), {}

    def visit(path, expected=None):
        path = path.resolve()
        if not path.is_relative_to(project):
            return
        relative = path.relative_to(project)
        if any(p.lower() in {'.env', '.git', '.ssh', '.aws', '.researchos', '.quest2paper'} for p in relative.parts):
            raise ValueError('Supporting evidence enters a protected directory')
        if path.name == 'state.json' and path.parent.parent.name == 'deepseek':
            raise ValueError('Live API state cannot be immutable evidence; use a retained snapshot')
        if not path.is_file():
            raise ValueError('Supporting evidence unavailable: ' + relative.as_posix())
        raw = path.read_bytes()
        actual = hashlib.sha256(raw).hexdigest()
        if expected is not None and expected != actual:
            raise ValueError('Supporting evidence hash changed: ' + relative.as_posix())
        result[relative.as_posix()] = {'path': relative.as_posix(), 'sha256': actual}
        if path in seen:
            return
        seen.add(path)
        if len(seen) > 2000:
            raise ValueError('Evidence closure is too large; decompose the artifact')
        if path.suffix.lower() != '.json':
            return
        try:
            data = json.loads(raw)
        except (ValueError, UnicodeError):
            return
        def walk(value):
            if isinstance(value, dict):
                name, digest = value.get('path'), value.get('sha256')
                if isinstance(name, str) and isinstance(digest, str) and len(digest) == 64:
                    candidate = (project / name).resolve()
                    if candidate.is_relative_to(project):
                        visit(candidate, digest)
                for child in value.values(): walk(child)
            elif isinstance(value, list):
                for child in value: walk(child)
        walk(data)

    roots = set()
    for item in artifacts:
        value = item['path'] if isinstance(item, dict) else item
        path = (project / value).resolve()
        roots.add(path.relative_to(project).as_posix())
        visit(path)
    return [value for key,value in sorted(result.items()) if key not in roots]
