"""Read-only JSON-first lexical retrieval over local PaperBananaBench ref indexes."""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import sys
import unicodedata


STOP = set("a an and are as at be by for from in is it of on or that the this to with".split())


def tokens(value):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return [t for t in re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())
            if len(t) > 1 and t not in STOP]


def find_root(directory):
    directory = Path(directory).expanduser().resolve()
    for root in (directory, directory / "PaperBananaBench"):
        if any((root / task / "ref.json").is_file() for task in ("diagram", "plot")):
            return root
    raise ValueError(f"No diagram/ref.json or plot/ref.json found under {directory}")


def load_pool(directory, tasks):
    root = find_root(directory)
    records, indexes, excluded = [], [], []
    seen = set()
    scanned = 0
    for task in tasks:
        task_root = root / task
        index = task_root / "ref.json"
        if not index.is_file():
            excluded.append({"task": task, "reason": "reference_index_missing"})
            continue
        raw = index.read_bytes()
        rows = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(rows, list):
            raise ValueError(f"Expected a JSON array: {index}")
        indexes.append({"task": task, "path": str(index), "sha256": hashlib.sha256(raw).hexdigest(),
                        "records": len(rows)})
        for row in rows:
            scanned += 1
            if not isinstance(row, dict):
                excluded.append({"task": task, "reason": "record_not_object"})
                continue
            source_id = row.get("id")
            image_rel = row.get("path_to_gt_image")
            if not isinstance(source_id, str) or not source_id or not isinstance(image_rel, str) or not image_rel:
                excluded.append({"task": task, "id": source_id, "reason": "missing_id_or_image_path"})
                continue
            qualified = f"{task}:{source_id}"
            if qualified in seen:
                raise ValueError(f"Duplicate reference ID: {qualified}")
            seen.add(qualified)
            image = (task_root / image_rel).resolve()
            if not image.is_relative_to(task_root.resolve()):
                excluded.append({"id": qualified, "reason": "image_path_escapes_task_root"})
                continue
            if not image.is_file():
                excluded.append({"id": qualified, "reason": "image_missing", "image_path": str(image)})
                continue
            if "content" not in row or not isinstance(row.get("visual_intent"), str):
                excluded.append({"id": qualified, "reason": "missing_content_or_visual_intent"})
                continue
            info = row.get("additional_info")
            info = info if isinstance(info, dict) else {}
            records.append({"id": qualified, "source_id": source_id, "task": task,
                            "image_path": str(image), "paper_identity": info.get("file_name"),
                            "row": row})
    return root, records, indexes, excluded, scanned


def search(records, query):
    terms = set(tokens(query))
    if not terms:
        raise ValueError("Query must contain searchable terms")
    documents = []
    for record in records:
        row = record["row"]
        # Caption and paper/category matches get additional weight; counts saturate.
        counts = Counter(tokens(row["content"]))
        counts.update({t: 3 * n for t, n in Counter(tokens(row["visual_intent"])).items()})
        counts.update({t: 2 * n for t, n in Counter(tokens(
            [record["paper_identity"], row.get("category")])).items()})
        documents.append(counts)
    frequencies = {t: sum(t in d for d in documents) for t in terms}
    ranked = []
    for record, counts in zip(records, documents):
        matched = sorted(terms.intersection(counts))
        score = sum((1 + math.log(counts[t])) *
                    (1 + math.log((len(records) + 1) / (frequencies[t] + 1))) for t in matched)
        if matched:
            ranked.append((score, matched, record))
    return sorted(ranked, key=lambda result: (-result[0], result[2]["id"]))


def display_record(record, full_text=False, score=None, matched=None, excerpt_chars=1200):
    row = record["row"]
    info = row.get("additional_info")
    info = dict(info) if isinstance(info, dict) else {}
    # Plot code is available in the original row but is not executed or dumped by search.
    code = info.pop("gt_code", None)
    content = row["content"]
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    output = {k: record[k] for k in ("id", "source_id", "task", "paper_identity", "image_path")}
    output.update({"category": row.get("category"), "visual_intent": row["visual_intent"],
                   "path_to_gt_image": row["path_to_gt_image"], "additional_info": info,
                   "plot_code_available": code is not None, "metadata_only": True,
                   "visually_inspected": False, "score": score, "matched_terms": matched or []})
    if full_text:
        output["content"] = content
        output["image_sha256"] = hashlib.sha256(Path(record["image_path"]).read_bytes()).hexdigest()
    else:
        output["content_excerpt"] = text[:excerpt_chars]
        output["content_characters"] = len(text)
        output["content_truncated"] = len(text) > excerpt_chars
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--task", choices=("diagram", "plot", "both"), default="diagram")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--query")
    mode.add_argument("--ids", nargs="+", help="Task-qualified IDs such as diagram:ref_1")
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--full-text", action="store_true")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    try:
        tasks = ("diagram", "plot") if args.task == "both" else (args.task,)
        root, records, indexes, excluded, scanned = load_pool(args.dataset, tasks)
        if args.ids:
            by_id = {r["id"]: r for r in records}
            unknown = [key for key in args.ids if key not in by_id]
            if unknown:
                raise ValueError(f"Requested IDs unavailable in eligible reference pool: {unknown}")
            results = [display_record(by_id[key], args.full_text) for key in dict.fromkeys(args.ids)]
        else:
            results = [display_record(r, args.full_text, round(score, 6), matched)
                       for score, matched, r in search(records, args.query)[:args.limit]]
        print(json.dumps({"dataset_root": str(root), "indexes": indexes, "split": "ref",
                          "records_scanned": scanned, "eligible_records": len(records),
                          "excluded": excluded, "query": args.query,
                          "ranking": "lexical_only_agent_must_select_semantically",
                          "candidate_count": len(results), "candidates": results}, ensure_ascii=True, indent=2))
    except (ValueError, OSError) as error:
        parser.exit(2, f"Reference search failed: {error}\n")


if __name__ == "__main__":
    main()
