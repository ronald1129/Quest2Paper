"""Consent-based first use. Merely importing this module never installs anything."""
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
import hashlib
import json
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "k-dense": ("K-Dense-AI/scientific-agent-skills", "49c6e97775eaa18ba791bebe23162a70ae601c18",
                ("literature-review", "experimental-design", "statistical-analysis", "sympy", "scientific-writing")),
    "nature": ("Yuan1z0825/nature-skills", "fac88c419fa0ad642014609e3084f52629cfee52",
               ("nature-academic-search", "nature-writing", "nature-citation", "nature-figure")),
    "redraw": ("ShiweiWu-545/Scientific-Svg-Redraw", "ae2a9e8b582deada4206fab254810be1070bad1d",
               ("scientific-svg-redraw",)),
}


def destination(key):
    if key == "redraw":
        return Path.home()/".codex/skills/scientific-svg-redraw"
    return Path.home()/".codex/rpp-v3-dependencies"/key


def locate(key, name):
    base = Path.home()/".codex/skills"
    candidates = [base/name/"SKILL.md"]
    if key != "redraw":
        candidates.extend([base/key/"skills"/name/"SKILL.md",
                           destination(key)/"skills"/name/"SKILL.md"])
    return next((p for p in candidates if p.is_file()), candidates[0])


def missing():
    return {key: [n for n in names if not locate(key, n).is_file()]
            for key, (_, _, names) in SOURCES.items() if any(not locate(key, n).is_file() for n in names)}


def describe(stream):
    pending = missing()
    for key, names in pending.items():
        repo, revision, _ = SOURCES[key]
        print(f"{key}  https://github.com/{repo}/tree/{revision}  {', '.join(names)}", file=stream)
        print("  Destination", destination(key).relative_to(Path.home()), file=stream)
    if not pending:
        print("All public companion skill files are present.", file=stream)
    if not (Path.home()/".codex/skills/humanize-scientific-writing/SKILL.md").is_file():
        print("Manual dependency for full production: humanize-scientific-writing.", file=stream)
    return pending


def checked_path(name):
    path = PurePosixPath(name)
    if (not name or path.is_absolute() or '..' in path.parts or str(path) != name
            or any(c in name for c in ('\\', ':', '\n', '\r'))
            or any(part.lower().rstrip(' .') in {'.git', ''} for part in path.parts)):
        raise ValueError("Invalid source path")
    return path


def install(key):
    repo, revision, names = SOURCES[key]
    target = destination(key)
    if target.exists() or target.is_symlink():
        raise ValueError("Existing destination preserved. Inspect the installation manually.")
    if target.resolve().is_relative_to(ROOT):
        raise ValueError("Companions must stay outside the pipeline source")
    target.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=target.parent) as temp:
        work = Path(temp)
        staged = work/"selected"
        staged.mkdir()
        def git(*args):
            env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
            env.update(GIT_TERMINAL_PROMPT="0", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
            return subprocess.run(["git", "-c", "core.hooksPath="+os.devnull, *args], cwd=work,
                                  env=env, check=True, timeout=180, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE).stdout
        git("init", "--bare", "--template=", "-q")
        git("fetch", "--depth=1", "--no-tags", "--no-recurse-submodules",
            "https://github.com/"+repo+".git", revision)
        if git("rev-parse", "FETCH_HEAD").decode().strip() != revision:
            raise ValueError("Revision mismatch")
        entries = git("ls-tree", "-r", "-z", revision).split(b"\0")
        hashes = {}
        for entry in filter(None, entries):
            meta, raw = entry.split(b"\t", 1)
            mode, kind, oid = meta.split()
            name = raw.decode()
            if key != "redraw" and name not in {"LICENSE", "LICENSE.md", "NOTICE", "CITATION.cff"} and not any(
                    name.startswith("skills/"+n+"/") for n in names):
                continue
            if kind != b"blob" or mode not in {b"100644", b"100755"}:
                raise ValueError("Unexpected link or special file")
            file = staged/checked_path(name)
            file.parent.mkdir(parents=True, exist_ok=True)
            data = git("cat-file", "blob", oid.decode())
            with file.open("xb") as out:
                out.write(data)
            hashes[name] = hashlib.sha256(data).hexdigest()
        if key == "redraw":
            info = json.loads((ROOT/"references/redraw-source-comparison.json").read_text())
            expected = {f["path"]: f["commit_sha256"] for f in info["files"]}
            if any(hashes.get(k) != v for k, v in expected.items()):
                raise ValueError("Redraw checksums differ from reviewed source")
            with (staged/"REVIEWED_SOURCE.json").open("x") as f:
                json.dump({"commit": revision, "files": [{"path": k, "sha256": v} for k,v in expected.items()]}, f)
        elif any("skills/"+n+"/SKILL.md" not in hashes for n in names):
            raise ValueError("Missing selected skill")
        with (staged/"RPP_SOURCE.json").open("x") as f:
            json.dump({"source":repo,"revision":revision,"files":hashes}, f, indent=2)
        if target.exists() or target.is_symlink():
            raise ValueError("Destination changed")
        staged.rename(target)


def offer(stream=sys.stderr):
    if not missing():
        return
    pending = describe(stream)
    if not sys.stdin.isatty():
        print("No download. Ask the user before running scripts/setup_skills.py --approve NAME.", file=stream)
        return
    for key in pending:
        print(f"Download pinned {key} from GitHub and install selected files? [y/N] ", end="", file=stream, flush=True)
        if sys.stdin.readline().strip().lower() in {"y", "yes"}:
            install(key)
