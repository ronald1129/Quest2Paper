"""Build and exercise the recipient ZIP from independently accepted materials."""
import hashlib
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path, PureWindowsPath
from urllib.parse import urlsplit
from xml.etree import ElementTree

from .core import PipelineError
from .isolation import contained
from .reproduction import run_reproduction

LIMIT = 100_000_000
PLAN = "output/sharing-inventory.json"


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def relative(name):
    if (not isinstance(name, str) or not name or PureWindowsPath(name).drive or
            any(part in {"", ".", ".."} or part.endswith((" ", ".")) or
                PureWindowsPath(part).is_reserved() for part in name.split("/")) or
            re.search(r'[\\:*?"<>|\x00-\x1f]', name)):
        raise ValueError(f"Unsafe share path: {name!r}")
    return name


def checked(root, row):
    path = contained(root, relative(row["path"]), exists=True)
    if sha(path) != row["sha256"]:
        raise ValueError("Changed release input: " + row["path"])
    return path


def word_files(root, rows):
    from pypdf import PdfReader
    files = {}
    for role in ("main", "supplement", "combined"):
        pair = rows[role]
        doc = checked(root, pair["docx"])
        pdf = checked(root, pair["preview"])
        with zipfile.ZipFile(doc) as z:
            xml = ElementTree.fromstring(z.read("word/document.xml"))
            w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
            if not list(xml.iter(w+"t")) or any(c.get(w+"num", "1") != "1" or len(c.findall(w+"col")) > 1 for c in xml.iter(w+"cols")):
                raise ValueError("Word export must be editable single-column text: " + role)
        if not PdfReader(pdf).pages:
            raise ValueError("Empty Word preview")
        files["Word_single_column/"+role+".docx"] = doc
        files["Word_single_column/PDF_previews/"+role+".pdf"] = pdf
    return files


def raw_files(root, plan):
    assets, external, index = {}, {}, []
    for dataset in plan["datasets"]:
        rows = dataset["files"]
        if not rows or not dataset["rights"].strip() or not dataset["version"].strip():
            raise ValueError("Document dataset version and distribution rights")
        paths = [checked(root, r) for r in rows]
        total = sum(p.stat().st_size for p in paths)
        bundled = dataset["access"] == "redistributable" and total <= LIMIT
        if dataset["access"] not in {"redistributable", "controlled"}:
            raise ValueError("Unknown data access class")
        for r, p in zip(rows, paths):
            name = r["path"]
            if name in assets or name in external:
                raise ValueError("Duplicate dataset file: " + name)
            item = dict(dataset=dataset["name"], version=dataset["version"], rights=dataset["rights"],
                        access=dataset["access"], path=name, bytes=p.stat().st_size, sha256=r["sha256"])
            if bundled:
                assets[name] = p
            else:
                url = urlsplit(r["url"])
                if url.scheme != "https" or not url.hostname or url.username or url.password or url.query:
                    raise ValueError("Use a stable credential-free HTTPS access URL")
                receipt = read(checked(root, r["retrieval_receipt"]))
                if (receipt["url"] != r["url"] or receipt["sha256"] != item["sha256"] or
                        receipt["bytes"] != item["bytes"] or not receipt["retrieved_at"] or
                        not receipt["method"] or not r["instructions"].strip()):
                    raise ValueError("Separate retrieval evidence does not match raw data")
                downloaded = checked(root, receipt["retrieved_file"])
                if downloaded.samefile(p) or sha(downloaded) != item["sha256"]:
                    raise ValueError("Independent retrieved bytes required")
                external[name] = downloaded
                item.update(url=r["url"], instructions=r["instructions"], retrieved_at=receipt["retrieved_at"])
            item["delivery"] = "bundled" if bundled else "separate"
            index.append(item)
    return assets, external, index


def separated_outputs(root, plan, specification, work, label):
    """Only declared checked generator outputs may take the synthetic route."""
    outputs = {r["path"]: r for r in specification["outputs"]}
    synthetic = plan.get("synthetic_outputs", [])
    derived = plan.get("derived_metadata", [])
    names = set()
    forbidden = set()
    members = {}
    for row in synthetic + derived:
        path = checked(root, row)
        name = relative(row["path"])
        if name.casefold() in names or name.casefold() == "sha256sums.json":
            raise ValueError("Duplicate or reserved separated output path")
        names.add(name.casefold())
        forbidden.add(row["sha256"])
    for row in synthetic:
        if row["path"] not in outputs:
            raise ValueError("Synthetic data must be regenerated and checked by the accepted reproduction command")
    for row in derived:
        if row.get("redistribution_authorized") is not True:
            raise ValueError("Derived metadata lacks explicit redistribution rights")
        members[row["path"]] = checked(root, row)
    sidecar = None
    if members:
        sidecar = work/(label+"-DERIVED-METADATA.zip")
        checks = {n:sha(p) for n,p in members.items()}
        with zipfile.ZipFile(sidecar, "x", zipfile.ZIP_DEFLATED) as z:
            for n, p in sorted(members.items()):
                z.write(p, n)
            z.writestr("SHA256SUMS.json", json.dumps(checks, sort_keys=True))
        with zipfile.ZipFile(sidecar) as z:
            for n,h in checks.items():
                with z.open(n) as src:
                    if hashlib.file_digest(src, "sha256").hexdigest() != h:
                        raise ValueError("Derived metadata changed during packaging")
    return names, forbidden, sidecar


def build(root, m, work):
    plan = read(root/PLAN)
    contract = read(root/"deliverables.json")
    report = read(root/"output/submission-production.json")
    record = read(checked(root, {"path": contract["reproducibility_record"], "sha256": m["reproduction_record_hash"]}))
    spec = checked(root, {"path": record["spec_path"], "sha256": record["spec_sha256"]})
    specification = read(spec)
    if specification.get("schema_version", specification.get("version", 1)) < 3:
        raise ValueError("Fresh V3 reproduction specification required")
    bundled, external, data_index = raw_files(root, plan)
    nonraw = set(plan["non_raw_inputs"])
    recorded_inputs = {r["path"] for r in record["inputs"]}
    raw = set(bundled) | set(external)
    if nonraw != recorded_inputs - raw:
        raise ValueError("Classify every reproduction input as raw data or a reviewed non-raw input")
    label = re.sub(r"[^A-Za-z0-9_-]+", "-", root.name).strip("-") or "paper"
    separated, hashes, sidecar = separated_outputs(root, plan, specification, work, label)
    if separated.intersection(n.casefold() for n in raw | recorded_inputs):
        raise ValueError("Regenerate synthetic inputs and derived metadata from upstream inputs during reproduction")
    files = {}
    occupied = set()
    def add(name, path):
        key = relative(name).casefold()
        if key in occupied:
            if files.get(name) == path:
                return
            raise ValueError("Conflicting ZIP member: " + name)
        occupied.add(key)
        files[name] = path
    def science(name):
        if name not in external:
            add("Reproducibility/"+relative(name), contained(root, name, exists=True))

    add("READ_ME_FIRST.md", checked(root, plan["readme"]))
    science(plan["environment"]["path"])
    checked(root, plan["environment"])
    for row in plan["metadata"] + plan.get("extra_files", []):
        checked(root, row)
        science(row["path"])
    for name in bundled:
        science(name)
    science(record["spec_path"])
    for row in record["inputs"] + record["code"]:
        checked(root, row)
        science(row["path"])
    for name in [contract[k] for k in ("manuscript_tex", "supplement_tex", "references_bib")] + contract["reproducibility_code"]:
        science(name)
    for fig in [*contract["main_figures"], *contract["supplementary_figures"], contract["visual_abstract"]]:
        for key in ("source", "pdf", "svg", "png"):
            science(fig[key])
    combined = m["combined_package"]["outputs"]
    docs = {Path(row["path"]).name: checked(root, row) for row in combined}
    for role, name in (("main","manuscript.pdf"), ("supplement","supplement.pdf"), ("manuscript-and-supplement","combined.pdf")):
        add("PDF/"+role+".pdf", docs[name])
    repo = checked(root, report["release_handoff"]["repository_record"])
    add("GitHub/verified-repository.json", repo)
    git = read(repo)
    if git["status"] == "verified":
        pointer = work/"GitHub.url"
        pointer.write_text("[InternetShortcut]\nURL="+git["url"]+"\n", encoding="utf-8")
        add("GitHub/GitHub.url", pointer)
    if m["share_word_requested"]:
        for name, path in word_files(root, plan["word"]).items():
            add(name, path)
    index_file = work/"data-access.json"
    index_file.write_text(json.dumps(data_index, indent=2), encoding="utf-8")
    add("Data/data-access.json", index_file)
    excluded = hashes | {sha(p) for p in external.values()}
    sums = {name: sha(p) for name,p in files.items()}
    if excluded.intersection(sums.values()):
        raise ValueError("Separate or controlled data appears under a second archive path")
    archive = work/(label+"-SHARE-FINAL-"+m["created_at"][:10]+".zip")
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
        for name, path in sorted(files.items()):
            z.write(path, name)
        z.writestr("SHA256SUMS.json", json.dumps(sums, indent=2, sort_keys=True))
    extract = work/"extracted"
    with zipfile.ZipFile(archive) as z:
        z.extractall(extract)  # All member names came from the validated inventory above.
    if read(extract/"SHA256SUMS.json") != sums or any(sha(extract/n) != h for n,h in sums.items()):
        raise ValueError("Extracted ZIP checksum mismatch")
    repro = extract/"Reproducibility"
    for name, cached in external.items():
        dest = contained(repro, name)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cached, dest)
    result = run_reproduction(repro, record["spec_path"])
    if result["state"] != "PASS":
        raise ValueError("Extracted reproduction failed")
    generated = {row["path"]: row["sha256"] for row in result["outputs"]}
    for row in plan.get("synthetic_outputs", []):
        if generated.get(row["path"]) != row["sha256"]:
            raise ValueError("Regenerated synthetic data differs from the reviewed output")
    return archive, {"metadata_archive": ({"path":sidecar.name,"sha256":sha(sidecar)} if sidecar else None), "state": "READY", "sha256": sha(archive), "word": m["share_word_requested"],
                     "reproduced_outputs": result["outputs"], "data_files": len(data_index)}


def finish_locked(pipe, m):
    root = Path(m["project_dir"])
    try:
        tracked = {r["path"]:r["sha256"] for r in m["stages"]["submission_package"]["artifacts"]}
        if tracked.get(PLAN) != sha(contained(root, PLAN, exists=True)):
            raise ValueError("Sharing inventory requires current independent submission-package review")
        prior = m.get("share_release_integrity")
        if prior:
            checked(root, prior)
            if prior.get("metadata_archive"):
                checked(root, prior["metadata_archive"])
            if prior["inventory_sha256"] != tracked[PLAN] or prior["combined_report_sha256"] != m["combined_package"]["report_sha256"] or prior["submission_hash"] != m["stages"]["submission_package"]["artifact_hash"]:
                raise ValueError("Release inputs changed; use a new release version")
            if m.get("share_release") != prior:
                m["share_release"] = prior
                pipe._save(m, "sharing_release_reverified", prior)
            return
        destination = contained(root, "output/sharing/"+relative(m["run_id"]))
        destination.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=destination) as td:
            archive, result = build(root, m, Path(td))
            final = destination/archive.name
            if result["metadata_archive"]:
                meta = result["metadata_archive"]
                target = destination/meta["path"]
                (Path(td)/meta["path"]).replace(target)
                meta["path"] = target.relative_to(root).as_posix()
            archive.replace(final)
        result.update(path=final.relative_to(root).as_posix(), inventory_sha256=tracked[PLAN],
                      combined_report_sha256=m["combined_package"]["report_sha256"],
                      submission_hash=m["stages"]["submission_package"]["artifact_hash"])
        m["share_release"] = m["share_release_integrity"] = result
        pipe._save(m, "sharing_release_verified", result)
    except Exception as exc:
        m["share_release"] = {"state":"PACKAGING_BLOCKED", "reason":str(exc)}
        pipe._save(m, "sharing_release_blocked", m["share_release"])
        raise PipelineError("Sharing release incomplete: "+str(exc)) from exc
