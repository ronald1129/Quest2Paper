#!/usr/bin/env python3
"""Read-only contextual diagnostics; no editing or authorship scoring."""
import argparse
from collections import Counter
from difflib import SequenceMatcher
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "references" / "source"
CLASSES = {"measured_tendency", "context_dependent", "editorial_heuristic", "scientific_fidelity"}
PASSES = ["scientific_fidelity", "language_and_rhetoric", "whole_manuscript_coherence"]
STAGES = ["preparation", "combined_edit", "final_verification"]
CHECKS = ["scientific_fidelity", "language_and_voice", "whole_manuscript_coherence"]
MATH = re.compile(
    r"(?<!\\)\$\$[\s\S]*?(?<!\\)\$\$|(?<!\\)\$(?!\$)[^\n]*?(?<!\\)\$"
    r"|\\\([\s\S]*?\\\)|\\\[[\s\S]*?\\\]"
    r"|\\begin\{(equation\*?|align\*?|gather\*?|multline\*?|displaymath|math)\}[\s\S]*?\\end\{\1\}"
)
COMMAND = re.compile(
    r"\\(?:[A-Za-z]*cite[A-Za-z]*\*?|[A-Za-z]*ref\*?|label)"
    r"(?:\s*\[[^\]]*\])*\s*\{[^{}]*\}"
)
NUMBER = re.compile(r"(?<![\w])[-+−]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?(?:/\d+)?%?(?![\w])")
CUES = {
    "P13": r"\b(?:it is important to note that|importantly|notably)\b",
    "P18": r"\b(?:little is known|critical gap|knowledge gap)\b",
    "P19": r"\b(?:innovative,? transformative,? and groundbreaking|clear,? concise,? and compelling)\b",
    "P22": r"\b(?:this highlights|these findings underscore)\b",
    "P23": r"\b(?:drives|underpins|shapes)\b",
}
EDITORIAL_CUES = {
    "N01": ("Throat-clearing or faux-insight setup", r"\b(?:here['’]s the thing|what nobody tells you|the part everyone misses)\b"),
    "N04": ("Dramatic colon reveal", r"\b(?:the best part|plot twist):"),
    "N06": ("Vague attribution", r"\b(?:experts agree|widely regarded as|studies show)\b"),
    "N10": ("Summary ending to inspect", r"\b(?:in conclusion|ultimately|overall)\b"),
}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def mask(text, protected=()):
    """Replace recognized non-prose with spaces, preserving offsets and lines."""
    chars = list(text)

    def blank(start, end):
        for i in range(start, end):
            if chars[i] not in "\r\n":
                chars[i] = " "

    exclusions = [
        r"(?m)^\s*```[^\n]*\n[\s\S]*?^\s*```[^\n]*$",
        r"(?m)^\s*~~~[^\n]*\n[\s\S]*?^\s*~~~[^\n]*$",
        r"`[^`\n]+`", r"(?m)^\s*>[^\n]*$",
        r"(?im)^#{1,6}\s+(?:references|bibliography)\s*$[\s\S]*",
        r"\\begin\{(verbatim\*?|lstlisting|minted|quote|quotation|thebibliography)\}[\s\S]*?\\end\{\1\}",
        r"\\verb\*?(?P<delimiter>[^\w\s])[^\n]*?(?P=delimiter)",
    ]
    for pattern in exclusions:
        for match in re.finditer(pattern, text):
            blank(*match.span())
    # Treat unescaped percent as a comment only in text containing LaTeX commands.
    if re.search(r"\\[A-Za-z]+", text):
        for match in re.finditer(r"(?m)(?<!\\)%[^\n]*", text):
            # Mixed plain-text excerpts can contain percentages and cite/math
            # commands together. Do not erase the rest of a numerical result.
            # Ambiguous TeX comments immediately after a number need inspection.
            if re.search(r"\d[ \t]*$", text[:match.start()]):
                continue
            blank(*match.span())
    for pattern in (MATH, COMMAND):
        for match in pattern.finditer("".join(chars)):
            blank(*match.span())
    for span in protected:
        if not span:
            continue
        for match in re.finditer(re.escape(span), text):
            blank(*match.span())
    return "".join(chars)


def locate(text, match):
    return {
        "span": text[match.start():match.end()], "start": match.start(), "end": match.end(),
        "line": text.count("\n", 0, match.start()) + 1,
        "context": text[max(0, match.start()-70):min(len(text), match.end()+70)],
    }


def diagnose(text, protected=()):
    prose = mask(text, protected)
    hits = []
    for entry in load(SOURCE / "words_catalogue.json")["entries"]:
        if entry["default_action"] == "exclude_pending_source_reconciliation":
            continue
        term = entry["term"]
        for match in re.finditer(r"(?<!\w)" + re.escape(term) + r"(?!\w)", prose, re.I):
            hits.append({**locate(text, match), "term": term,
                         "action": entry["default_action"],
                         "technical_protection": entry.get("technical_protection", False),
                         "evidence": entry["evidence"], "automatic_replacement": False})
    patterns = {p["id"]: p for p in load(SOURCE / "patterns_catalogue.json")}
    cues = []
    for pattern_id, expression in CUES.items():
        for match in re.finditer(expression, prose, re.I):
            cues.append({**locate(text, match), **patterns[pattern_id], "action": "review_context"})
    editorial = []
    for pattern_id, (name, expression) in EDITORIAL_CUES.items():
        for match in re.finditer(expression, prose, re.I):
            editorial.append({**locate(text, match), "id": pattern_id, "name": name,
                              "evidence_class": "editorial_heuristic", "source_ids": [],
                              "provenance": "Adapted no-ai-slop; not empirical evidence",
                              "action": "review_context", "automatic_replacement": False})
    return {"purpose": "Contextual review locations; no authorship inference",
            "lexical_hits": sorted(hits, key=lambda h: (h["start"], h["term"])),
            "pattern_cues": sorted(cues, key=lambda h: h["start"]),
            "editorial_cues": sorted(editorial, key=lambda h: h["start"]),
            "exclusion_limits": "Heuristic masking; inspect unknown macros, citations, names and quotes manually"}


def differences(before, after):
    left, right = Counter(before), Counter(after)
    return {"removed": list((left-right).elements()), "added": list((right-left).elements())}


def compare(original, revised, protected=()):
    changes = {}
    for name, pattern in (("numbers", NUMBER), ("mathematics", MATH), ("latex_references", COMMAND)):
        diff = differences([m.group() for m in pattern.finditer(original)],
                           [m.group() for m in pattern.finditer(revised)])
        if diff["removed"] or diff["added"]:
            changes[name] = diff
    exact = []
    for span in protected:
        if not span:
            raise ValueError("Protected spans cannot be empty")
        if span not in original:
            exact.append({"span": span, "error": "Not present in original"})
        elif original.count(span) != revised.count(span):
            exact.append({"span": span, "original_count": original.count(span),
                          "revised_count": revised.count(span)})
    if exact:
        changes["protected_spans"] = exact
    return {"token_checks_passed": not changes, "differences": changes,
            "semantic_review_required": True,
            "limitations": "Check units, referents, quantifiers, causal status, uncertainty, interpretation and scope manually"}


def build_edits(original, revised):
    """Derive exact span/offset records, leaving editorial reasons to the reviewer."""
    changes = []
    for tag, start, end, rstart, rend in SequenceMatcher(None, original, revised, autojunk=False).get_opcodes():
        if tag != "equal":
            changes.append({"original_span": original[start:end], "revised_span": revised[rstart:rend],
                            "start": start, "end": end})
    return {"changes": changes, "requires_editorial_reasons": True,
            "semantic_review_required": True}


def replay_changes(original, revised, changes):
    """Verify unique non-overlapping literal edits reconstruct the actual revision."""
    errors, patches = [], []
    if not isinstance(changes, list):
        return {"patch_coverage_passed": False, "errors": ["Changes must be a list"]}
    for i, change in enumerate(changes):
        if not isinstance(change, dict) or not isinstance(change.get("original_span"), str) or not isinstance(change.get("revised_span"), str):
            errors.append(f"Change {i}: string spans required")
            continue
        before, after = change["original_span"], change["revised_span"]
        if before == after:
            errors.append(f"Change {i}: empty or unchanged original span")
            continue
        if "start" in change or "end" in change:
            start, end = change.get("start"), change.get("end")
            if type(start) is not int or type(end) is not int or not 0 <= start <= end <= len(original) or original[start:end] != before:
                errors.append(f"Change {i}: invalid offsets or original span mismatch")
                continue
        else:
            if not before or original.count(before) != 1:
                errors.append(f"Change {i}: original span must occur exactly once for replay")
                continue
            start, end = original.index(before), original.index(before) + len(before)
        patches.append((start, end, after))
    patches.sort()
    if any(left[1] > right[0] for left, right in zip(patches, patches[1:])):
        errors.append("Audit spans overlap")
    if not errors:
        reconstructed = original
        for start, end, after in reversed(patches):
            reconstructed = reconstructed[:start] + after + reconstructed[end:]
        if reconstructed != revised:
            errors.append("Audit edits do not reconstruct the delivered manuscript")
    return {"patch_coverage_passed": not errors, "errors": errors,
            "semantic_review_required": True}


def check_audit(audit, original=None, revised=None, replay=False):
    errors = []
    if not isinstance(audit, dict):
        return {"valid": False, "errors": ["Audit must be an object"]}
    for key in ("scope", "question", "argument"):
        if not isinstance(audit.get(key), str) or not audit[key].strip():
            errors.append(f"{key} must be a nonempty string")
    if not isinstance(audit.get("section_purposes"), dict) or not audit["section_purposes"]:
        errors.append("section_purposes must be a nonempty object")
    ledger = audit.get("protected_content")
    if not isinstance(ledger, list):
        errors.append("protected_content must be a list")
    else:
        for item in ledger:
            if not isinstance(item, dict) or any(not isinstance(item.get(k), str) or not item[k].strip() for k in ("category", "span", "commitment")):
                errors.append("Each protected item needs nonempty category, span and commitment strings")
            elif item.get("mode", "exact") not in ("exact", "semantic"):
                errors.append("Protected item mode must be exact or semantic")
    if "workflow" in audit:
        audit_format = "combined_workflow"
        if "passes" in audit:
            errors.append("Do not mix workflow and legacy passes")
        stages = audit["workflow"]
        if not isinstance(stages, list) or len(stages) != len(STAGES):
            errors.append("Preparation, combined edit and final verification required")
        else:
            for item, name in zip(stages, STAGES):
                if not isinstance(item, dict) or item.get("name") != name or item.get("status") != "complete":
                    errors.append(f"Incomplete or out-of-order stage: {name}")
        verification = audit.get("verification")
        if not isinstance(verification, dict):
            errors.append("Final verification outcomes required")
        else:
            for name in CHECKS:
                value = verification.get(name)
                if value not in ("pass", "author_review"):
                    errors.append(f"Verification not ready for delivery: {name}")
                if value == "author_review" and not audit.get("unresolved_issues"):
                    errors.append(f"Author review needs an unresolved issue: {name}")
    else:
        audit_format = "legacy_three_passes"
        passes = audit.get("passes")
        if not isinstance(passes, list) or len(passes) != 3:
            errors.append("Workflow required (historical three-pass audits are also accepted)")
        else:
            for item, name in zip(passes, PASSES):
                if not isinstance(item, dict) or item.get("name") != name or item.get("status") != "complete" or item.get("rechecked") is not True:
                    errors.append(f"Incomplete, unrechecked or out-of-order legacy pass: {name}")
    for key in ("unresolved_issues", "proposed_additions", "changes"):
        if not isinstance(audit.get(key), list):
            errors.append(f"{key} must be a list")
    issues = audit.get("unresolved_issues", [])
    questions = set()
    if isinstance(issues, list):
        for issue in issues:
            if not isinstance(issue, dict) or any(not isinstance(issue.get(k), str) or not issue[k].strip() for k in ("question", "disposition")):
                errors.append("Unresolved issues need nonempty question and disposition strings")
            else:
                questions.add(issue["question"])
    changes = audit.get("changes", [])
    if isinstance(changes, list):
        for i, change in enumerate(changes):
            if not isinstance(change, dict):
                errors.append(f"Change {i} must be an object")
                continue
            for key in ("original_span", "revised_span", "reason", "evidence_class", "source_ids", "pattern_ids", "scientific_question"):
                if key not in change:
                    errors.append(f"Change {i} missing {key}")
            for key in ("original_span", "revised_span", "reason"):
                if not isinstance(change.get(key), str):
                    errors.append(f"Change {i}: {key} must be a string")
            if not change.get("reason"):
                errors.append(f"Change {i}: reason cannot be empty")
            if isinstance(change.get("original_span"), str) and change.get("original_span") == change.get("revised_span"):
                errors.append(f"Change {i}: unchanged spans are not changes")
            if original is not None and isinstance(change.get("original_span"), str) and change["original_span"] not in original:
                errors.append(f"Change {i}: original span absent from original manuscript")
            if revised is not None and isinstance(change.get("revised_span"), str) and change["revised_span"] not in revised:
                errors.append(f"Change {i}: revised span absent from delivered manuscript")
            if not isinstance(change.get("evidence_class"), str) or change["evidence_class"] not in CLASSES:
                errors.append(f"Change {i}: unknown evidence_class")
            for key, prefix, upper in (("source_ids", "S", 10), ("pattern_ids", "P", 32)):
                ids = change.get(key)
                allowed = {f"{prefix}{n:02d}" for n in range(1, upper+1)}
                if key == "pattern_ids":
                    allowed |= {f"N{n:02d}" for n in range(1, 13)}
                if not isinstance(ids, list) or any(not isinstance(x, str) or x not in allowed for x in ids):
                    errors.append(f"Change {i}: invalid {key}")
            if change.get("evidence_class") == "measured_tendency" and not change.get("source_ids"):
                errors.append(f"Change {i}: measured tendency needs source IDs")
            ids = change.get("pattern_ids", [])
            if isinstance(ids, list) and any(isinstance(x, str) and x.startswith("N") for x in ids) and change.get("evidence_class") != "editorial_heuristic":
                errors.append(f"Change {i}: N patterns are editorial heuristics, not measured evidence")
            question = change.get("scientific_question")
            if question is not None and (not isinstance(question, str) or not question.strip()):
                errors.append(f"Change {i}: scientific_question must be null or a nonempty string")
            if isinstance(question, str) and question and question not in questions:
                errors.append(f"Change {i}: scientific question must match a recorded unresolved question")
    if original is not None and revised is not None and isinstance(ledger, list):
        spans = [x["span"] for x in ledger if isinstance(x, dict) and isinstance(x.get("span"), str) and x["span"] and x.get("mode", "exact") == "exact"]
        for item in ledger:
            if isinstance(item, dict) and isinstance(item.get("span"), str) and item["span"] not in original:
                errors.append("Protected ledger span absent from original manuscript")
        if not compare(original, revised, spans)["token_checks_passed"]:
            errors.append("Delivered manuscript failed protected content checks")
    if replay:
        if original is None or revised is None:
            errors.append("Replay requires original and revised manuscripts")
        else:
            errors.extend(replay_changes(original, revised, changes)["errors"])
    return {"valid": not errors, "errors": errors, "audit_format": audit_format,
            "semantic_review_required": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    diagnostic = sub.add_parser("diagnose")
    diagnostic.add_argument("manuscript", type=Path)
    comparison = sub.add_parser("compare")
    comparison.add_argument("original", type=Path)
    comparison.add_argument("revised", type=Path)
    diff = sub.add_parser("diff-audit")
    diff.add_argument("original", type=Path)
    diff.add_argument("revised", type=Path)
    for command in (diagnostic, comparison):
        command.add_argument("--protect", action="append", default=[])
    audit = sub.add_parser("check-audit")
    audit.add_argument("audit", type=Path)
    audit.add_argument("--original", type=Path)
    audit.add_argument("--revised", type=Path)
    audit.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "diagnose":
            result = diagnose(args.manuscript.read_text(encoding="utf-8-sig"), args.protect)
            ok = True
        elif args.command == "compare":
            result = compare(args.original.read_text(encoding="utf-8-sig"),
                             args.revised.read_text(encoding="utf-8-sig"), args.protect)
            ok = result["token_checks_passed"]
        elif args.command == "diff-audit":
            result = build_edits(args.original.read_text(encoding="utf-8-sig"),
                                 args.revised.read_text(encoding="utf-8-sig"))
            ok = True
        else:
            if bool(args.original) != bool(args.revised):
                raise ValueError("Supply --original and --revised together")
            original = args.original.read_text(encoding="utf-8-sig") if args.original else None
            revised = args.revised.read_text(encoding="utf-8-sig") if args.revised else None
            result = check_audit(load(args.audit), original, revised, args.replay)
            ok = result["valid"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result, ok = {"error": str(exc)}, False
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
