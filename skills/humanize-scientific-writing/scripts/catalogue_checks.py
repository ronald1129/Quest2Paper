#!/usr/bin/env python3
"""Catalogue receipts and contextual decision coverage; never rewrites prose."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import review_tools as rt

VERSION = "1.0.0"


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sources():
    paths = [rt.SOURCE / "words_catalogue.json", rt.SOURCE / "patterns_catalogue.json",
             rt.ROOT / "references/combined-editorial-review.md",
             Path(rt.__file__), Path(__file__)]
    return {p.relative_to(rt.ROOT).as_posix(): digest(p) for p in paths}


def screen(path, protected=()):
    path = Path(path)
    text = path.read_text(encoding="utf-8-sig")
    found = rt.diagnose(text, protected)
    candidates = []
    for kind, key in (("lexical", "lexical_hits"), ("pattern", "pattern_cues"),
                      ("editorial", "editorial_cues")):
        for hit in found[key]:
            name = hit.get("term", hit.get("id"))
            identity = f"{kind}:{hit['start']}:{hit['end']}:{name}"
            candidates.append({"match_id": hashlib.sha256(identity.encode()).hexdigest()[:16],
                               "kind": kind, "name": name,
                               **{k: hit[k] for k in ("span", "start", "end", "line", "context")},
                               "automatic_replacement": False,
                               "technical_protection": hit.get("technical_protection", False)})
    candidates.sort(key=lambda h: (h["start"], h["kind"], h["name"]))
    entries = rt.load(rt.SOURCE / "words_catalogue.json")["entries"]
    return {"schema_version": 1, "helper_version": VERSION,
            "input_sha256": digest(path), "protected": list(protected),
            "sources": sources(), "catalogue_entries": len(entries),
            "active_entries": sum(x["default_action"] != "exclude_pending_source_reconciliation"
                                  for x in entries),
            "candidates": candidates,
            "limitations": "Contextual cues, not an authorship detector. Structural and scientific review remains manual."}


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_screen(path, out, protected=()):
    out = Path(out)
    receipt = screen(path, protected)
    save(out / "receipt.json", receipt)
    names = {x["name"] for x in receipt["candidates"]}
    save(out / "matched-guidance.json", {
        "words": [e for e in rt.load(rt.SOURCE / "words_catalogue.json")["entries"]
                  if e["term"] in names],
        "patterns": [e for e in rt.load(rt.SOURCE / "patterns_catalogue.json") if e["id"] in names],
        "editorial": [e for e in rt.diagnose(Path(path).read_text(encoding="utf-8-sig"), protected)["editorial_cues"]]})
    save(out / "structural-guide.json", {
        "patterns": [{k: e[k] for k in ("id", "name", "recognition", "editing_rule")}
                     for e in rt.load(rt.SOURCE / "patterns_catalogue.json")],
        "editorial_guidance": str(rt.ROOT / "references/combined-editorial-review.md"),
        "note": "Inspect structure in context even when lexical matches are absent; no fixed pattern quota."})
    return {"receipt": str(out / "receipt.json"), "matches": len(receipt["candidates"]),
            "catalogue_entries": receipt["catalogue_entries"], "active_entries": receipt["active_entries"]}


def coverage(receipt, decisions, side):
    errors = []
    if not isinstance(decisions, list):
        return [f"{side}: decisions must be a list"]
    expected = {x["match_id"] for x in receipt["candidates"]}
    seen = set()
    for item in decisions:
        if not isinstance(item, dict):
            errors.append(f"{side}: malformed decision")
            continue
        mid = item.get("match_id")
        if not isinstance(mid, str) or mid not in expected or mid in seen:
            errors.append(f"{side}: unknown or duplicate match_id {mid}")
        if isinstance(mid, str):
            seen.add(mid)
        allowed = {"retained", "unresolved"} if side == "after" else {"changed", "retained", "unresolved"}
        if item.get("decision") not in allowed:
            errors.append(f"{side}: invalid decision for {mid}")
        if not isinstance(item.get("reason"), str) or not item["reason"].strip():
            errors.append(f"{side}: contextual reason required for {mid}")
        if item.get("decision") == "unresolved" and not str(item.get("question", "")).strip():
            errors.append(f"{side}: unresolved question required for {mid}")
    if expected != seen:
        errors.append(f"{side}: incomplete match coverage")
    return errors


def verify(original, revised, before, after, decisions, protected=()):
    errors = []
    for side, path, receipt in (("before", original, before), ("after", revised, after)):
        if screen(path, protected) != receipt:
            errors.append(f"{side}: stale or mismatched input, source hashes, protection or candidates")
    errors.extend(coverage(before, decisions.get("before"), "before"))
    errors.extend(coverage(after, decisions.get("after"), "after"))
    manual = decisions.get("structural_review", {})
    if (not isinstance(manual, dict) or manual.get("performed") is not True
            or manual.get("scientific_meaning_preserved") is not True
            or not isinstance(manual.get("notes"), str) or not manual["notes"].strip()):
        errors.append("Explicit structural/semantic review and notes required")
    left = Path(original).read_text(encoding="utf-8-sig")
    right = Path(revised).read_text(encoding="utf-8-sig")
    fidelity = rt.compare(left, right, protected)
    if not fidelity["token_checks_passed"]:
        errors.append("Protected scientific tokens changed")
    diff = rt.build_edits(left, right)
    unresolved = sum(d.get("decision") == "unresolved" for side in ("before", "after")
                     for d in decisions.get(side, []) if isinstance(d, dict))
    return {"ok": not errors, "status": "FAIL" if errors else
            ("PASS_WITH_UNRESOLVED" if unresolved else "PASS"), "errors": errors,
            "before_sha256": digest(original), "after_sha256": digest(revised),
            "sources": sources(), "covered_before": len(before["candidates"]),
            "covered_after": len(after["candidates"]), "unresolved_decisions": unresolved,
            "token_checks": fidelity, "exact_diff": diff,
            "manual_review": manual,
            "limitations": "Checks receipt consistency and decision coverage. Semantic review is editor-reported, not independently proved."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    s = sub.add_parser("screen")
    s.add_argument("original", type=Path)
    s.add_argument("--out", type=Path, required=True)
    v = sub.add_parser("verify")
    v.add_argument("original", type=Path)
    v.add_argument("revised", type=Path)
    for name in ("before-receipt", "after-receipt", "decisions", "out"):
        v.add_argument("--" + name, type=Path, required=True)
    for cmd in (s, v):
        cmd.add_argument("--protect", action="append", default=[])
    args = parser.parse_args()
    try:
        if args.command == "screen":
            result = write_screen(args.original, args.out, args.protect)
            ok = True
        else:
            result = verify(args.original, args.revised, rt.load(args.before_receipt),
                            rt.load(args.after_receipt), rt.load(args.decisions), args.protect)
            save(args.out / "verification.json", result)
            ok = result["ok"]
            result = {k: result[k] for k in ("ok", "status", "errors", "covered_before", "covered_after")}
        print(json.dumps(result, ensure_ascii=False))
        return 0 if ok else 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
