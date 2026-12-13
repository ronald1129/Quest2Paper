"""Source-linked citation provenance checks; semantic support needs reviewers."""
from pathlib import Path
import json
from .isolation import contained, sha

def validate_ledger(project, ledger_path, *, minimum=0, deep_minimum=0):
    project=Path(project).resolve(); errors=[]
    try:
        value=json.loads(contained(project,ledger_path,exists=True).read_text(encoding="utf-8"))
        papers=value.get("papers",[])
        if not isinstance(papers,list): return ["Citation papers must be a list"]
        if len(papers)<minimum: errors.append("Literature target unmet; record justified target revision instead of padding")
        ids=set()
        for paper in papers:
            if not isinstance(paper,dict): errors.append("Citation record must be an object"); continue
            key=paper.get("id")
            if not key or key in ids: errors.append("Missing or duplicate citation identifier")
            ids.add(key)
            if not all(paper.get(k) for k in ("title","authors","year","source_url")):
                errors.append(f"{key}: bibliographic metadata incomplete")
            passages=paper.get("passages",[])
            if not passages: errors.append(f"{key}: verified cited passage missing")
            for passage in passages:
                try:
                    if not passage.get("locator") or not passage.get("claim_ids"):
                        errors.append(f"{key}: passage locator and claim links required")
                    if sha(contained(project,passage["path"],exists=True)) != passage.get("sha256"):
                        errors.append(f"{key}: cited passage changed")
                except (OSError,ValueError,KeyError,TypeError): errors.append(f"{key}: cited passage unavailable")
            verification=paper.get("verification",{})
            if verification.get("status")!="PASS" or not verification.get("review_report") or not verification.get("review_sha256"):
                errors.append(f"{key}: independent citation support review missing")
            else:
                try:
                    path=contained(project,verification["review_report"],exists=True)
                    if sha(path)!=verification["review_sha256"]: errors.append(f"{key}: citation review changed")
                    report=json.loads(path.read_text(encoding="utf-8"))
                    if report.get("verdict")!="PASS" or key not in report.get("citation_ids",[]): errors.append(f"{key}: review does not verify this citation")
                except (OSError,ValueError,KeyError,TypeError): errors.append(f"{key}: citation review unavailable")
        if len(value.get("deep_reviews",[]))<deep_minimum: errors.append("Declared deep literature review target unmet")
    except (OSError,ValueError,TypeError) as exc: errors.append("Citation ledger unavailable: "+str(exc))
    return errors
