"""V3 direction, applicability and evidence registries. No research is executed."""
from __future__ import annotations

from copy import deepcopy
from typing import Any

APPLICABILITY = {"theoretical", "empirical", "hybrid"}
HYPOTHESIS_STATES = {"proposed", "active", "supported", "refuted", "underdetermined", "stale"}
CONTRIBUTION_TYPES = {"theorem", "counterexample", "restricted_claim", "negative_result",
    "algorithm", "alternative_model", "equivalence", "limitation", "empirical_finding"}
OUTCOMES = {"MANUSCRIPT_ACCEPTED", "REPORT_ONLY", "UNRESOLVED"}
DERIVED_REQUIREMENTS = {"mathematics_required", "analysis_required", "numerical_required"}


def changed_options(current: dict, changes: dict) -> dict:
    """A new study type derives new defaults unless the change explicitly overrides them."""
    combined = {**deepcopy(current), **deepcopy(changes)}
    if "applicability" in changes and changes["applicability"] != current.get("applicability"):
        for key in DERIVED_REQUIREMENTS - set(changes):
            combined.pop(key, None)
    return options(combined)


def claim_ids(values) -> set[str]:
    if not isinstance(values, list):
        return set()
    return {value if isinstance(value, str) else value.get("id") for value in values
        if isinstance(value, str) and value.strip() or isinstance(value, dict) and isinstance(value.get("id"), str) and value["id"].strip()}


def options(value: dict | None = None) -> dict:
    value = deepcopy(value or {})
    result = {"applicability": "hybrid", "direction": "", "main_figures": 3,
        "supplementary_figures": 0, "reference_target": 0, "deep_review_target": 0,
        "visual_abstract": True, "supplement_required": True, "research_budget": {}, **value}
    if result["applicability"] not in APPLICABILITY:
        raise ValueError("Applicability must be theoretical, empirical or hybrid")
    defaults = {"mathematics_required": result["applicability"] != "empirical",
        "analysis_required": result["applicability"] != "theoretical",
        "numerical_required": result["applicability"] != "theoretical"}
    result = {**defaults, **result}
    if not isinstance(result["direction"], str):
        raise ValueError("Research direction must be text")
    for key in ("main_figures", "supplementary_figures", "reference_target", "deep_review_target"):
        if type(result[key]) is not int or result[key] < 0:
            raise ValueError(key + " must be a nonnegative integer")
    for key in ("visual_abstract", "supplement_required", *defaults):
        if type(result[key]) is not bool:
            raise ValueError(key + " must be boolean")
    return result


def build_graph(value: dict | None = None) -> list[dict]:
    """Build an explicit acyclic evidence graph without quotas inherited from V2."""
    cfg = options(value)
    graph = []
    def add(name, dependencies, phase="science", risk="ordinary"):
        graph.append({"name": name, "dependencies": dependencies, "phase": phase,
            "risk": risk, "reviews_required": 2 if risk == "high" else 1})
    add("input_provenance", [])
    add("literature", ["input_provenance"])
    add("methodology", ["input_provenance", "literature"], risk="high")
    method_dependencies = ["methodology"]
    if cfg["mathematics_required"]:
        add("mathematics", ["methodology"], risk="high")
        method_dependencies.append("mathematics")
    result_dependencies = [*method_dependencies, "literature"]
    if cfg["analysis_required"]:
        analysis_dependencies = method_dependencies
        if cfg["numerical_required"]:
            add("numerical_qualification", method_dependencies, risk="high")
            analysis_dependencies = ["numerical_qualification"]
        add("analysis_reproducibility", analysis_dependencies, risk="high")
        result_dependencies.append("analysis_reproducibility")
    add("results_claims", result_dependencies, risk="high")
    add("manuscript_text", ["results_claims", *method_dependencies, "literature"], "presentation")
    figures = []
    for prefix, count in (("figure_", cfg["main_figures"]), ("figure_s", cfg["supplementary_figures"])):
        for number in range(1, count + 1):
            name = f"{prefix}{number}"
            add(name, ["results_claims"], "presentation")
            figures.append(name)
    documents = ["manuscript_text"]
    if cfg["supplement_required"]:
        add("supplement", result_dependencies, "presentation")
        documents.append("supplement")
    add("citations", ["literature", *documents], "presentation", "high")
    add("draft_layout_compilation", [*documents, "citations", *figures], "presentation")
    add("draft_approval", ["draft_layout_compilation"], "integration")
    if cfg.get("submission_contract_version") == 1:
        add("final_humanization", ["draft_approval", *documents, *figures], "presentation", "high")
    visuals = []
    if cfg["visual_abstract"]:
        add("visual_abstract_concept", ["final_humanization"] if cfg.get("submission_contract_version") == 1 else ["draft_approval"], "presentation")
        add("visual_abstract", ["visual_abstract_concept", "draft_approval"], "presentation")
        visuals.append("visual_abstract")
    add("layout_compilation", ["draft_approval", *visuals, *documents, "citations", *figures], "presentation")
    # These are the three independent final examinations, not three batches
    # of three plus three certifiers. All bind the same layout version.
    for number in range(1, 4):
        add(f"whole_review_{number}", ["layout_compilation"], "integration")
    add("final_audit", [f"whole_review_{number}" for number in range(1, 4)], "integration")
    if cfg.get("submission_contract_version") == 1:
        add("submission_package", ["final_audit"], "integration")
    return graph


def initialize(value: dict | None = None) -> dict:
    cfg = options(value)
    return {**cfg, "registry_version": 1, "hypotheses": {}, "contributions": {},
        "branches": {}, "checkpoints": [], "outcome": "UNRESOLVED",
        "journal_compliance": {"status": "UNVERIFIED", "venue": None,
            "article_type": None, "rules": [], "human_attestations": []},
        "core_readiness": {"ready": False, "reasons": ["Contribution plan not reviewed"]}}


def record(registry: dict, kind: str, value: dict) -> dict:
    if kind not in {"hypothesis", "contribution", "branch", "checkpoint", "outcome", "journal", "direction_contract", "contribution_plan", "method_contract"}:
        raise ValueError("Unknown research registry record kind")
    if not isinstance(value, dict):
        raise ValueError("Research registry record must be an object")
    item = deepcopy(value)
    if kind == "method_contract":
        if type(item.get("numerical_solver_required")) is not bool or not item.get("analyses") or not item.get("failure_criteria") or not item.get("reviewed_stage") or not item.get("reviewed_hash"):
            raise ValueError("Method contract requires analyses, failure criteria and a reviewed numerical applicability decision")
        registry[kind] = item
        return item
    if kind == "direction_contract":
        fields = {"scope", "materials", "constraints", "permitted_changes", "exclusions", "success_failure_criteria", "reviewed_stage", "reviewed_hash"}
        if not fields.issubset(item) or not item["scope"] or not item["success_failure_criteria"]:
            raise ValueError("Direction contract lacks scope, materials, constraints, boundaries or reviewed criteria")
        registry[kind] = item
        return item
    if kind == "contribution_plan":
        if not item.get("essential_claims") or "optional_claims" not in item or not item.get("evidence_criteria") or not item.get("reviewed_stage") or not item.get("reviewed_hash"):
            raise ValueError("Contribution plan requires essential/optional claims and reviewed evidence criteria")
        essential = claim_ids(item["essential_claims"])
        optional = claim_ids(item["optional_claims"])
        if len(essential) != len(item["essential_claims"]) or len(optional) != len(item["optional_claims"]) or essential & optional:
            raise ValueError("Contribution plan claim ids must be unique, nonempty and split into essential and optional")
        registry[kind] = item
        return item
    if kind == "outcome":
        if item.get("status") not in OUTCOMES or not item.get("reason") or not item.get("sources"):
            raise ValueError("Outcome requires honest status, reason and source records")
        registry["outcome"] = item["status"]
        registry["outcome_record"] = item
        return item
    if kind == "journal":
        if item.get("status") not in {"UNVERIFIED", "VERIFIED", "BLOCKED"}:
            raise ValueError("Invalid journal compliance status")
        if item["status"] == "VERIFIED" and (not item.get("venue") or not item.get("article_type")
                or not item.get("rules") or not item.get("human_attestations")):
            raise ValueError("Verified journal compliance requires venue, rules and named attestations")
        registry["journal_compliance"] = item
        return item
    if not isinstance(item.get("id"), str) or not item["id"].strip():
        raise ValueError("Registry item requires an id")
    if not item.get("sources") or not item.get("reason"):
        raise ValueError("Registry item requires source references and reason")
    if kind == "hypothesis":
        if item.get("status") not in HYPOTHESIS_STATES or not item.get("statement") or not item.get("failure_criteria"):
            raise ValueError("Hypothesis requires statement, failure criteria and status")
        bucket = registry["hypotheses"]
    elif kind == "contribution":
        if item.get("type") not in CONTRIBUTION_TYPES or not item.get("statement") or not item.get("claim_ids"):
            raise ValueError("Contribution requires type, statement and claim ids")
        bucket = registry["contributions"]
    elif kind == "branch":
        if not item.get("parent") or not item.get("affected_stages"):
            raise ValueError("Scientific branch requires parent and affected stages")
        bucket = registry["branches"]
    else:
        registry["checkpoints"].append(item)
        return item
    previous = bucket.get(item["id"])
    item["version"] = 1 if previous is None else previous["version"] + 1
    if previous is not None:
        item["history"] = [*previous.get("history", []), {k: v for k, v in previous.items() if k != "history"}]
    bucket[item["id"]] = item
    return item


def contracts_readiness(manifest: dict) -> dict:
    registry = manifest.get("research", {})
    reasons = []
    if not registry.get("direction", "").strip():
        reasons.append("Research direction missing")
    for kind in ("direction_contract", "contribution_plan"):
        contract = registry.get(kind, {})
        stage = manifest["stages"].get(contract.get("reviewed_stage"), {})
        if not contract or stage.get("state") != "VERIFIED" or stage.get("artifact_hash") != contract.get("reviewed_hash"):
            reasons.append("Current reviewed " + kind.replace("_", " ") + " missing")
    return {"ready": not reasons, "reasons": reasons}


def readiness(manifest: dict) -> dict:
    registry = manifest.get("research", {})
    reasons = list(contracts_readiness(manifest)["reasons"])
    contributions = [item for item in registry.get("contributions", {}).values() if item.get("status") == "supported"]
    if not contributions:
        reasons.append("No source-linked supported contribution")
    verified_contributions = []
    for item in contributions:
        stages = item.get("evidence_stages", [])
        valid = True
        if "results_claims" not in stages or any(manifest["stages"].get(name, {}).get("state") != "VERIFIED" for name in stages) or not item.get("sources"):
            reasons.append("Contribution evidence not independently verified: " + item["id"])
            valid = False
        if item.get("evidence_versions") != {name: manifest["stages"].get(name, {}).get("artifact_hash") for name in stages}:
            reasons.append("Contribution source version changed: " + item["id"])
            valid = False
        if valid:
            verified_contributions.append(item)
    essential = claim_ids(registry.get("contribution_plan", {}).get("essential_claims", []))
    covered = set().union(*(claim_ids(item.get("claim_ids", [])) for item in verified_contributions)) if verified_contributions else set()
    missing = sorted(essential - covered)
    if missing:
        reasons.append("Essential contribution claims lack supported reviewed evidence: " + ", ".join(missing))
    for name, stage in manifest["stages"].items():
        if stage["phase"] == "science" and stage.get("essential", True) and stage["state"] != "VERIFIED":
            reasons.append("Scientific stage unresolved: " + name)
    if manifest.get("unresolved_obligations"):
        reasons.append("Unresolved scientific or operational obligations")
    return {"ready": not reasons, "reasons": reasons, "supported_contributions": [x["id"] for x in verified_contributions],
        "essential_claim_ids": sorted(essential), "covered_claim_ids": sorted(covered), "missing_essential_claim_ids": missing}
