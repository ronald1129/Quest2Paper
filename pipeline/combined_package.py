"""Post-acceptance page concatenation. No prose edits, model calls or reviews."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

from .isolation import contained


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(project: Path, run_id: str, contract: dict) -> dict:
    """Called only after acceptance by finish(); never alters accepted inputs."""
    from pypdf import PdfReader, PdfWriter
    project = project.resolve()
    if not run_id or any(c not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for c in run_id):
        raise ValueError("Invalid run ID for combined package")
    inputs = {}
    keys=["manuscript_tex","manuscript_pdf"]
    if contract.get("supplement_tex") or contract.get("supplement_pdf"):
        if not contract.get("supplement_tex") or not contract.get("supplement_pdf"):
            raise ValueError("Supplement source and PDF must be supplied together")
        keys.extend(("supplement_tex","supplement_pdf"))
    pdf_names=["manuscript.pdf"] + (["supplement.pdf"] if "supplement_pdf" in keys else [])
    output_names=["combined.tex","combined.pdf",*pdf_names]
    for key in keys:
        source = contained(project, contract[key], exists=True)
        inputs[key] = {"path": source.relative_to(project).as_posix(), "sha256": digest(source)}
    destination = contained(project, f"output/combined/{run_id}")
    if destination.exists():
        report = json.loads(contained(destination, "packaging.json", exists=True).read_text(encoding="utf-8"))
        if not isinstance(report, dict) or report.get("inputs") != inputs or report.get("run_id") != run_id:
            raise ValueError("Existing combined package has different accepted inputs; never overwrite it")
        outputs = report.get("outputs")
        expected_paths = {(destination / name).relative_to(project).as_posix()
                          for name in output_names}
        if (not isinstance(outputs, list) or len(outputs) != len(output_names) or
                any(not isinstance(item, dict) or not isinstance(item.get("path"), str) for item in outputs) or
                {item["path"] for item in outputs} != expected_paths):
            raise ValueError("Existing combined package must name all distinct expected outputs")
        for item in outputs:
            if digest(contained(project, item["path"], exists=True)) != item["sha256"]:
                raise ValueError("Existing combined package changed; explicit recovery required")
        return report
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".combine-", dir=destination.parent) as temporary:
        staging = Path(temporary)
        for key,name in [("manuscript_pdf","manuscript.pdf")]+([("supplement_pdf","supplement.pdf")] if "supplement_pdf" in keys else []):
            shutil.copyfile(contained(project, inputs[key]["path"], exists=True), staging / name)
        # The TeX is intentionally a PDF-pages wrapper: it cannot reflow or rewrite
        # approved scientific content. The editable source documents stay separate.
        wrapper = "\\documentclass{article}\n\\usepackage{pdfpages}\n\\pagestyle{empty}\n\\begin{document}\n"+"".join("\\includepdf[pages=-,fitpaper=true]{"+name+"}\n" for name in pdf_names)+"\\end{document}\n"
        (staging / "combined.tex").write_text(wrapper, encoding="utf-8")
        writer = PdfWriter()
        counts = []
        for name in pdf_names:
            reader = PdfReader(staging / name)
            if reader.is_encrypted or not reader.pages:
                raise ValueError("Accepted PDFs must be unencrypted and nonempty")
            counts.append(len(reader.pages))
            writer.append(reader)
        with (staging / "combined.pdf").open("wb") as stream:
            writer.write(stream)
        if len(PdfReader(staging / "combined.pdf").pages) != sum(counts):
            raise ValueError("Combined PDF page count mismatch")
        # Detect changing accepted files even during packaging.
        if any(digest(contained(project, item["path"], exists=True)) != item["sha256"] for item in inputs.values()):
            raise ValueError("Accepted inputs changed during combination")
        report = {"schema_version": 1, "run_id": run_id,
                  "method": "accepted-pdf-page-concatenation", "inputs": inputs,
                  "page_counts": {"manuscript": counts[0], "supplement": counts[1] if len(counts)>1 else 0, "combined": sum(counts)},
                  "tex_mode": "pdfpages-wrapper-not-merged-editable-prose",
                  "outputs": [{"path": (destination / name).relative_to(project).as_posix(), "sha256": digest(staging / name)}
                              for name in output_names]}
        (staging / "packaging.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        # Unique run destination and rename avoid exposing half-written packages.
        staging.rename(destination)
    return report


def finish(pipe, *, precompletion=False) -> dict | None:
    """Resume-safe packaging after COMPLETE; preserve the scientific acceptance."""
    from .core import PipelineError
    with pipe._lock():
        m = pipe.load()
        if m.get("post_acceptance_combination") != 1:
            return None  # Old contracts are not migrated.
        if m["project_state"] != "COMPLETE" and not (precompletion and m.get("research", {}).get("submission_contract_version") == 1):
            raise PipelineError("Combination is allowed only after final acceptance")
        errors = pipe.acceptance_errors()
        if errors:
            raise PipelineError("Accepted package changed before combination: " + "; ".join(errors))
        # Preserve the first registered hashes through failed retries. A prior
        # READY record anchors runs completed before this hardening as well.
        expected = m.get("combined_package_integrity")
        prior = m.get("combined_package", {})
        if expected is None and isinstance(prior, dict) and prior.get("report_sha256"):
            expected = {key: prior[key] for key in ("report", "report_sha256", "outputs")}
        try:
            project = Path(m["project_dir"])
            report_name = f"output/combined/{m['run_id']}/packaging.json"
            if expected is not None:
                if not isinstance(expected, dict) or expected.get("report") != report_name:
                    raise ValueError("Registered combination report path disagrees with this run")
                pinned_report = contained(project, report_name, exists=True)
                if digest(pinned_report) != expected.get("report_sha256"):
                    raise ValueError("Combination report changed since registration; explicit recovery required")
            contract = json.loads(contained(project, "deliverables.json", exists=True).read_text(encoding="utf-8"))
            report = build(project, m["run_id"], contract)
            if expected is not None and report["outputs"] != expected.get("outputs"):
                raise ValueError("Combined output hashes disagree with registered evidence")
        except Exception as exc:
            if expected is not None:
                m["combined_package_integrity"] = expected
            m["combined_package"] = {"state": "PACKAGING_BLOCKED", "reason": str(exc)}
            pipe._save(m, "post_acceptance_combination_blocked", m["combined_package"])
            raise PipelineError("Paper accepted; final combination failed: " + str(exc)) from exc
        result = {"state": "READY", "report": f"output/combined/{m['run_id']}/packaging.json",
                  "report_sha256": digest(project / f"output/combined/{m['run_id']}/packaging.json"),
                  "outputs": report["outputs"]}
        if m.get("combined_package") != result or m.get("combined_package_integrity") is None:
            m["combined_package_integrity"] = {key: result[key] for key in ("report", "report_sha256", "outputs")}
            m["combined_package"] = result
            pipe._save(m, "post_acceptance_combination_ready", result)
        return result
