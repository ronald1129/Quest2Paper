"""Check the reviewed file set and optionally write a metadata-free ZIP."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import zipfile

ROOT = Path(__file__).resolve().parents[1]
LOCK = "release-files.json"
RULES = {
    "home path": r"(?:/(?:Users|home)/|[a-z]:[\\/]+Users[\\/]+)[^/\\\s]+",
    "email": r"[\w.+-]+@[\w.-]+\.[a-z]{2,}",
    "key block": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "credential": r"\b(?:gh[pousr]_|github_pat_|sk-|AKIA|xox[baprs]-)[A-Za-z0-9_-]{16,}",
    "literal secret": r"""\b(?:api[_-]?key|password|access_token|secret|auth_token)["']?\s*[:=]\s*["']?[\w./+=-]{8,}""",
    "URL credentials": r"https?://[^/\s:@]+:[^/\s@]+@",
    "address": r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
    "invisible control": r"[\x00-\x08\x0b\x0c\x0e-\x1f\u200b-\u200f\u202a-\u202e\u2066-\u2069]",
}


def issues(data):
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return ["binary"]
    return [label for label, pattern in RULES.items() if re.search(pattern, text, re.I)]


def collect(root):
    files = {}
    for p in root.rglob("*"):
        name = p.relative_to(root).as_posix()
        if name.split("/")[0] == ".git":
            continue
        if p.is_symlink() or not (p.is_dir() or p.is_file()):
            raise ValueError("Unsupported filesystem entry")
        if p.is_dir():
            continue
        if p.stat().st_size > 2_000_000 or len(files) >= 500:
            raise ValueError("Unexpected release size")
        files[name] = p.read_bytes()
    raw = files.pop(LOCK)
    expected = json.loads(raw)
    if not isinstance(expected, dict) or expected.keys() != files.keys():
        raise ValueError("Unreviewed or missing files")
    for name, data in files.items():
        if not re.fullmatch(r"[a-zA-Z0-9._/-]+", name) or name.startswith("/") or ".." in name.split("/"):
            raise ValueError("Unsafe filename")
        matches = issues(data)
        if matches:
            raise ValueError("Review required for " + ", ".join(matches))
        if hashlib.sha256(data).hexdigest() != expected[name]:
            raise ValueError("Reviewed file has changed")
    if raw != (json.dumps(expected, indent=2, sort_keys=True) + "\n").encode():
        raise ValueError("Unexpected manifest data")
    files[LOCK] = raw
    return files


def package(files, destination):
    with zipfile.ZipFile(destination, "x") as out:
        for name, data in sorted(files.items()):
            entry = zipfile.ZipInfo("research-paper-pipeline-v3/" + name)
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            out.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zip", type=Path, help="New archive outside the source directory")
    args = parser.parse_args()
    try:
        files = collect(ROOT)
        if args.zip:
            if args.zip.resolve().is_relative_to(ROOT):
                raise ValueError("Use a destination outside the source directory")
            package(files, args.zip)
    except (OSError, ValueError, KeyError, RuntimeError, TypeError):
        print("BLOCKED. Check the reviewed file list, checksums, sensitive content and output location.")
        return 1
    print(f"Checked {len(files)} files. Human review of content and rights remains required.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
