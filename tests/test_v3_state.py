"""Small file-backed V3 fixtures. They never call native agents or run research."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline.core import Pipeline, PipelineError, file_hash
from pipeline.budgets import reserve, settle
from pipeline.research import build_graph


@pytest.fixture
def fixture(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    graph = [{"name": "evidence", "phase": "science", "dependencies": [], "reviews_required": 1},
        {"name": "result", "phase": "science", "dependencies": ["evidence"], "reviews_required": 2},
        {"name": "figure", "phase": "presentation", "dependencies": ["result"], "reviews_required": 1}]
    return Pipeline.init(project / "runs" / "fixture", project, graph,
        research_options={"direction": "Offline fixture direction", "visual_abstract": False}), project


def task(pipe, project, stage, identity, *, review=False, native_agent=None):
    """Fabricated identity fixture to exercise structural checks, not native proof."""
    manifest = pipe.load()
    task_id = identity + "-task"
    reserve(pipe, task_id, stage, kind="review" if review else "worker")
    stage_record = manifest["stages"][stage]
    receipt = {"task_id": task_id, "project_id": manifest["project_id"], "run_id": manifest["run_id"],
        "stage": stage, "actor_id": identity, "context_id": identity + "-context",
        "native_agent_id": native_agent or identity + "-agent", "status": "completed"}
    if review:
        receipt.update(artifact_version=stage_record["artifact_version"], review_packet_hash=stage_record["review_packet"]["sha256"])
    capture = {**receipt, "provider": "codex-native", "tool": "collaboration.spawn_agent",
        "created_at": "fixture-created", "completed_at": "fixture-completed",
        "spawn_output": {"fixture_only": True}, "completion_output": {"fixture_only": True}}
    path = project / (identity + "-capture.json")
    path.write_text(json.dumps(capture), encoding="utf-8")
    receipt.update(receipt_path=path.name, receipt_sha256=file_hash(path))
    pipe.register_native_task(receipt)
    settle(pipe, task_id, {"input_tokens": 1, "output_tokens": 1})
    return receipt


def produce(pipe, project, stage="evidence", text="fixture evidence"):
    previous = pipe.load()["stages"][stage].get("artifact_version", 0)
    dispatch = len(pipe.load()["research_budget"]["calls"]) + 1
    identity = stage + f"-producer-{previous + 1}-dispatch-{dispatch}"
    receipt = task(pipe, project, stage, identity)
    path = project / (stage + ".txt")
    path.write_text(text, encoding="utf-8")
    handoff = pipe.prepare_handoff(stage, [path.name], producer_id=identity,
        context_id=receipt["context_id"], evidence="Offline fixture only", native_task_id=receipt["task_id"])
    pipe.submit(stage, [path.name], producer_report=handoff)
    return path


def review(pipe, project, stage, number=1, verdict="PASS", native_agent=None):
    record = pipe.load()["stages"][stage]
    identity = stage + f"-review-v{record['artifact_version']}-{number}"
    receipt = task(pipe, project, stage, identity, review=True, native_agent=native_agent)
    manifest = pipe.load()
    path = project / (identity + ".json")
    value = {"project_id": manifest["project_id"], "run_id": manifest["run_id"],
        "stage": stage, "review_number": number, "reviewer_id": identity, "context_id": receipt["context_id"],
        "reviewer_role": "science", "native_task_id": receipt["task_id"], "artifact_hash": record["artifact_hash"],
        "artifact_version": record["artifact_version"], "review_packet_hash": record["review_packet"]["sha256"],
        "verdict": verdict, "findings": [] if verdict == "PASS" else [{"severity": "MAJOR", "issue": "Fixture rejection"}],
        "evidence": "Offline structural fixture"}
    if stage.startswith("whole_review_"):
        layout = manifest["stages"]["layout_compilation"]
        value.update(whole_paper_hash=layout["artifact_hash"], whole_paper_version=layout["artifact_version"])
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def verify(pipe, project, stage="evidence"):
    produce(pipe, project, stage)
    count = pipe.load()["stages"][stage]["reviews_required"]
    pipe.review_batch(stage, [review(pipe, project, stage, n) for n in range(1, count + 1)])


def test_new_runs_are_v3_with_future_research_budget(fixture):
    pipe, project = fixture
    manifest = pipe.load()
    assert manifest["schema_version"] == 3
    assert manifest["execution"]["mode"] == "foreground"
    assert manifest["research_budget"]["limits"]["calls"] is None


def test_legacy_mutations_are_blocked_without_migration(fixture):
    pipe, project = fixture
    value = pipe.load(); value["schema_version"] = 2
    pipe.manifest_path.write_text(json.dumps(value), encoding="utf-8")
    before = pipe.manifest_path.read_bytes()
    with pytest.raises(PipelineError, match="read-only"):
        pipe.mark_blocked("evidence", "fixture")
    assert pipe.manifest_path.read_bytes() == before
    assert "read-only" in pipe.acceptance_errors()[0]


def test_ordinary_review_auto_certifies_without_extra_call(fixture):
    pipe, project = fixture
    verify(pipe, project)
    stage = pipe.load()["stages"]["evidence"]
    assert stage["state"] == "VERIFIED"
    assert len(stage["reviews"]) == 1
    assert stage["certification"]["source"] == "passing-current-version-reviews"
    assert len(pipe.load()["research_budget"]["calls"]) == 2


def test_high_risk_review_requires_two_distinct_native_agents(fixture):
    pipe, project = fixture
    verify(pipe, project)
    produce(pipe, project, "result")
    one = review(pipe, project, "result", 1)
    with pytest.raises(PipelineError, match="Exactly 2"):
        pipe.review_batch("result", [one])
    two = review(pipe, project, "result", 2, native_agent="result-review-v1-1-agent")
    with pytest.raises(PipelineError, match="native reviewer"):
        pipe.review_batch("result", [one, two])


def test_changed_artifact_review_rejection_resume_and_old_packet(fixture):
    pipe, project = fixture
    produce(pipe, project)
    failed = review(pipe, project, "evidence", verdict="FAIL")
    pipe.review_batch("evidence", [failed])
    assert pipe.load()["stages"]["evidence"]["state"] == "REVISION_3"
    pipe.mark_interrupted("evidence", "fixture interruption")
    pipe.resume_interrupted("evidence")
    with pytest.raises(PipelineError, match="changed artifact"):
        produce(pipe, project)
    produce(pipe, project, text="Changed scientific fixture evidence")
    with pytest.raises(PipelineError, match="exact frozen"):
        pipe.review_batch("evidence", [failed])
    pipe.review_batch("evidence", [review(pipe, project, "evidence")])
    assert pipe.load()["stages"]["evidence"]["state"] == "VERIFIED"


def test_native_receipt_cannot_be_replaced_by_arbitrary_report_identity(fixture):
    pipe, project = fixture
    produce(pipe, project)
    path = review(pipe, project, "evidence")
    value = json.loads(path.read_text(encoding="utf-8")); value["reviewer_id"] = "invented"
    path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(PipelineError, match="captured native"):
        pipe.review_batch("evidence", [path])


def test_blocker_requires_changed_evidence(fixture):
    pipe, project = fixture
    source = project / "source.txt"; source.write_text("initial", encoding="utf-8")
    pipe.mark_blocked("evidence", "Fixture input missing", evidence_paths=[source.name])
    with pytest.raises(PipelineError, match="changed evidence"):
        pipe.resolve_blocker("evidence")
    with pytest.raises(PipelineError, match="did not change"):
        pipe.resolve_blocker("evidence", evidence_paths=[source.name], resolution="No actual change")
    source.write_text("repaired", encoding="utf-8")
    pipe.resolve_blocker("evidence", evidence_paths=[source.name], resolution="Underlying input repaired")
    assert not pipe.load()["unresolved_obligations"]


def test_presentation_change_preserves_science_and_science_invalidates_dependents(fixture):
    pipe, project = fixture
    verify(pipe, project); verify(pipe, project, "result"); verify(pipe, project, "figure")
    pipe.invalidate("figure", "Fixture styling", change_kind="presentation")
    assert pipe.load()["stages"]["result"]["state"] == "VERIFIED"
    pipe.invalidate("evidence", "Fixture new theory", change_kind="science")
    assert pipe.load()["stages"]["result"]["state"] == "INVALIDATED"


def test_theoretical_and_empirical_graphs_have_applicable_nodes_and_configurable_counts():
    theoretical = build_graph({"applicability": "theoretical", "main_figures": 0, "visual_abstract": False})
    assert "analysis_reproducibility" not in {s["name"] for s in theoretical}
    assert not any(s["name"].startswith("figure_") for s in theoretical)
    empirical = build_graph({"applicability": "empirical", "numerical_required": False})
    names = {s["name"] for s in empirical}
    assert "mathematics" not in names and "numerical_qualification" not in names
    assert "analysis_reproducibility" in names
    finals = [s for s in empirical if s["name"].startswith("whole_review_")]
    assert len(finals) == 3 and all(s["reviews_required"] == 1 for s in finals)


def test_core_cannot_be_ready_from_self_declared_supported_contribution(fixture):
    pipe, project = fixture
    source = project / "claim.json"; source.write_text("{}", encoding="utf-8")
    with pytest.raises(PipelineError, match="reviewed evidence"):
        pipe.record_research("contribution", {"id": "c1", "type": "negative_result", "statement": "fixture",
            "status": "supported", "claim_ids": ["claim1"], "sources": [{"path": source.name, "sha256": file_hash(source)}],
            "reason": "fixture", "evidence_stages": ["evidence"]})
    assert not pipe.core_readiness()["ready"]


def test_figure_targets_can_change_after_provenance_without_repeating_science(tmp_path):
    project = tmp_path / "target-project"; project.mkdir()
    # Explicit old graph fixture exercises historical V3 plan compatibility.
    old_options = {"direction": "Offline theorem fixture", "applicability": "theoretical", "visual_abstract": False}
    pipe = Pipeline.init(project / "runs" / "target", project, build_graph(old_options), research_options=old_options)
    verify(pipe, project, "input_provenance")
    before = pipe.load()["stages"]["input_provenance"]
    calls_before = len(pipe.load()["research_budget"]["calls"])
    pipe.revise_presentation_plan({"main_figures": 0}, "No quantitative figure needed for this fixture",
        before["artifacts"])
    m = pipe.load()
    assert m["stages"]["input_provenance"] == before
    assert not any(name.startswith("figure_") for name in m["stages"])
    assert len(m["research_budget"]["calls"]) == calls_before
    assert len([name for name in m["stages"] if name.startswith("whole_review_")]) == 3


def test_scientific_applicability_changes_require_recorded_branch(tmp_path):
    project = tmp_path / "branch-project"; project.mkdir()
    pipe = Pipeline.init(project / "runs" / "branch", project,
        research_options={"direction": "Offline fixture", "applicability": "hybrid"})
    verify(pipe, project, "input_provenance")
    with pytest.raises(PipelineError, match="scientific branch"):
        pipe.configure_research("Changed direction", "theoretical")
    evidence = pipe.load()["stages"]["input_provenance"]["artifacts"]
    pipe.record_research("branch", {"id": "theory-only", "parent": "main", "reason": "Fixture scope restriction",
        "sources": evidence, "affected_stages": ["methodology"],
        "research_options": {"applicability": "theoretical"}})
    assert "analysis_reproducibility" not in pipe.load()["stages"]
    assert pipe.load()["stages"]["input_provenance"]["state"] == "VERIFIED"
    assert len(pipe.load()["research"]["branches"]) == 1
    assert pipe.load()["research"]["analysis_required"] is False
    assert pipe.load()["research"]["numerical_required"] is False


def test_completion_rejects_missing_evidence_and_reviewed_outcome(fixture):
    pipe, project = fixture
    with pytest.raises(PipelineError, match="Final acceptance failed"):
        pipe.complete()
    assert pipe.load()["project_state"] == "RUNNING"


def test_failed_science_can_close_an_honest_reviewed_report_without_becoming_paper(fixture):
    pipe, project = fixture
    failure = project / "failure.json"
    failure.write_text(json.dumps({"status": "SUSPEND", "reason": "Fixture solver failure"}), encoding="utf-8")
    pipe.mark_blocked("evidence", "Fixture solver failure", evidence_paths=[failure.name])
    pipe.start_report("Bounded failure report", [{"path": failure.name, "sha256": file_hash(failure)}])
    assert pipe.next_action()["stage"] == "technical_report"
    verify(pipe, project, "technical_report")
    stage = pipe.load()["stages"]["technical_report"]
    source = stage["artifacts"][0]
    pipe.record_research("outcome", {"status": "UNRESOLVED", "reason": "Failure report only",
        "sources": [source], "reviewed_stage": "technical_report", "reviewed_hash": stage["artifact_hash"]})
    pipe.complete()
    assert pipe.load()["project_state"] == "REPORT_COMPLETE"
    assert pipe.load()["stages"]["evidence"]["state"] == "BLOCKED"
    assert pipe.load()["research"]["outcome"] == "UNRESOLVED"


def test_final_reviewers_cannot_reuse_one_native_agent_or_outdated_layout(tmp_path):
    project = tmp_path / "whole-paper-fixture"; project.mkdir()
    graph = [{"name": "layout_compilation", "phase": "presentation", "dependencies": []},
        *[{"name": f"whole_review_{n}", "phase": "integration", "dependencies": ["layout_compilation"]} for n in range(1, 4)]]
    pipe = Pipeline.init(project / "runs" / "finals", project, graph,
        research_options={"direction": "Fixture only", "visual_abstract": False})
    verify(pipe, project, "layout_compilation")
    assert len(pipe.load()["research_budget"]["calls"]) == 2
    assert all(pipe.load()["stages"][f"whole_review_{n}"]["state"] == "OUTPUT_READY" for n in range(1, 4))
    assert all(pipe.load()["stages"][f"whole_review_{n}"]["producer"]["mode"] == "deterministic-host-packet" for n in range(1, 4))
    first = review(pipe, project, "whole_review_1", native_agent="independent-final-agent")
    pipe.review_batch("whole_review_1", [first])
    duplicate = review(pipe, project, "whole_review_2", native_agent="independent-final-agent")
    with pytest.raises(PipelineError, match="genuinely independent"):
        pipe.review_batch("whole_review_2", [duplicate])
    pipe.invalidate("layout_compilation", "Fixture changed layout", change_kind="presentation")
    assert pipe.load()["stages"]["whole_review_1"]["state"] == "INVALIDATED"
    assert pipe.load()["stages"]["whole_review_1"]["archived_reviews"]


def test_final_failure_routes_to_changed_source_then_three_reviews(tmp_path):
    project = tmp_path / "failed-final-fixture"; project.mkdir()
    graph = [{"name": "layout_compilation", "phase": "presentation", "dependencies": []},
        *[{"name": f"whole_review_{n}", "phase": "integration", "dependencies": ["layout_compilation"]} for n in range(1, 4)]]
    pipe = Pipeline.init(project / "runs" / "finals", project, graph,
        research_options={"direction": "Fixture only", "visual_abstract": False})
    verify(pipe, project, "layout_compilation")
    pipe.review_batch("whole_review_1", [review(pipe, project, "whole_review_1", verdict="FAIL")])
    assert pipe.next_action()["action"] == "repair_final_review"
    pipe.route_final_revision("whole_review_1", ["layout_compilation"], "Repair fixture layout source")
    assert pipe.next_action()["stage"] == "layout_compilation"
    with pytest.raises(PipelineError, match="changed responsible source"):
        produce(pipe, project, "layout_compilation")
    produce(pipe, project, "layout_compilation", text="Repaired fixture layout")
    pipe.review_batch("layout_compilation", [review(pipe, project, "layout_compilation")])
    for n in range(1, 4):
        pipe.review_batch(f"whole_review_{n}", [review(pipe, project, f"whole_review_{n}")])
    assert all(pipe.load()["stages"][f"whole_review_{n}"]["state"] == "VERIFIED" for n in range(1, 4))
    assert not any(call["stage"].startswith("whole_review_") and call["kind"] == "worker" for call in pipe.load()["research_budget"]["calls"].values())


def test_configuring_a_new_study_type_derives_new_defaults(tmp_path):
    project = tmp_path / "configure-applicability"; project.mkdir()
    pipe = Pipeline.init(project / "runs" / "fixture", project)
    pipe.configure_research("Fixture pure theory", "theoretical")
    assert "analysis_reproducibility" not in pipe.load()["stages"]
    assert "numerical_qualification" not in pipe.load()["stages"]
    pipe.configure_research("Same fixture, refined direction")
    assert pipe.load()["research"]["applicability"] == "theoretical"
    pipe.configure_research("Fixture empirical", "empirical", numerical_required=False)
    assert "mathematics" not in pipe.load()["stages"]
    assert "numerical_qualification" not in pipe.load()["stages"]
    assert "analysis_reproducibility" in pipe.load()["stages"]


@pytest.mark.parametrize("tamper", ["review", "certification", "capture", "outcome_source"])
def test_honest_report_revalidates_decisions_and_sources(fixture, tamper):
    pipe, project = fixture
    failure = project / "failure.json"; failure.write_text('{"status":"SUSPEND"}', encoding="utf-8")
    pipe.start_report("Fixture scientific failure", [{"path": failure.name, "sha256": file_hash(failure)}])
    verify(pipe, project, "technical_report")
    m = pipe.load(); stage = m["stages"]["technical_report"]
    pipe.record_research("outcome", {"status": "REPORT_ONLY", "reason": "Fixture report",
        "sources": [stage["artifacts"][0]], "reviewed_stage": "technical_report", "reviewed_hash": stage["artifact_hash"]})
    if tamper == "review":
        (project / stage["reviews"][0]["report_path"]).write_text("{}", encoding="utf-8")
    elif tamper == "capture":
        receipt = m["native_tasks"][stage["reviews"][0]["native_task_id"]]
        (project / receipt["receipt_path"]).write_text("{}", encoding="utf-8")
    else:
        m = pipe.load()
        if tamper == "certification": m["stages"]["technical_report"]["certification"] = None
        else: m["research"]["outcome_record"]["sources"][0]["sha256"] = "0" * 64
        pipe.manifest_path.write_text(json.dumps(m), encoding="utf-8")
    with pytest.raises(PipelineError, match="Report-only closure failed"):
        pipe.complete()
    assert pipe.load()["project_state"] != "REPORT_COMPLETE"


def test_pure_proof_still_requires_fresh_accepted_document_build(tmp_path):
    from pipeline.reproduction import run_reproduction
    import hashlib
    project = tmp_path / "proof-build"; project.mkdir()
    tex = project / "main.tex"; tex.write_text("Pure proof fixture; no numerical claim", encoding="utf-8")
    bib = project / "refs.bib"; bib.write_text("Fixture bibliography", encoding="utf-8")
    code = project / "build.py"
    code.write_text("from pathlib import Path\nimport hashlib\npayload=Path('main.tex').read_bytes()+Path('refs.bib').read_bytes()\nPath('main.pdf').write_bytes(b'%PDF-fixture\\n'+hashlib.sha256(payload).hexdigest().encode())\n", encoding="utf-8")
    pdf = project / "main.pdf"
    pdf.write_bytes(b"%PDF-fixture\n" + hashlib.sha256(tex.read_bytes()+bib.read_bytes()).hexdigest().encode())
    spec = {"schema_version": 3, "command": [sys.executable, code.name],
        "inputs": [{"path": p.name, "sha256": file_hash(p)} for p in (tex, bib)],
        "code": [{"path": code.name, "sha256": file_hash(code)}],
        "outputs": [{"path": pdf.name, "sha256": file_hash(pdf)}]}
    path = project / "reproduction.json"; path.write_text(json.dumps(spec), encoding="utf-8")
    run_reproduction(project, path)
    manifest = {"project_dir": str(project), "research": {"supplement_required": False, "analysis_required": False}}
    contract = {"manuscript_tex": tex.name, "references_bib": bib.name, "manuscript_pdf": pdf.name}
    assert Pipeline._document_reproduction_errors(manifest, contract, "output/reproduction_validation.json") == []
    tex.write_text("A different unrebuilt theorem", encoding="utf-8")
    assert any("accepted hashed source" in error for error in Pipeline._document_reproduction_errors(manifest, contract, "output/reproduction_validation.json"))


def programme_fixture(tmp_path):
    project = tmp_path / "programme-fixture"; project.mkdir()
    graph = [{"name": "program", "phase": "science", "dependencies": []},
        {"name": "results_claims", "phase": "science", "dependencies": ["program"]},
        {"name": "manuscript_text", "phase": "presentation", "dependencies": ["results_claims"]}]
    pipe = Pipeline.init(project / "runs" / "programme", project, graph,
        research_options={"direction": "Bounded direction fixture", "applicability": "theoretical", "visual_abstract": False})
    direction = {"scope": "Bounded fixture", "materials": ["fixture"], "constraints": ["no research execution"],
        "permitted_changes": [], "exclusions": [], "success_failure_criteria": ["essential A and B"], "reason": "Fixture direction"}
    plan = {"essential_claims": ["A", "B"], "optional_claims": ["lemma"],
        "evidence_criteria": {"A": "source-linked review", "B": "source-linked review"}, "reason": "Fixture contribution plan"}
    produce(pipe, project, "program", text=json.dumps({"direction_contract": direction, "contribution_plan": plan}))
    pipe.review_batch("program", [review(pipe, project, "program")])
    program = pipe.load()["stages"]["program"]
    metadata = {"sources": [{"path": "program.txt", "sha256": file_hash(project/"program.txt")}],
        "reviewed_stage": "program", "reviewed_hash": program["artifact_hash"], "record_file": "program.txt"}
    pipe.record_research("direction_contract", {**direction, **metadata})
    pipe.record_research("contribution_plan", {**plan, **metadata})
    contributions = [{"id": "c-"+claim, "type": "restricted_claim", "statement": "Scoped fixture "+claim,
        "status": "supported", "claim_ids": [claim], "evidence_stages": ["results_claims"], "reason": "Fixture evidence"}
        for claim in ("lemma", "A", "B")]
    produce(pipe, project, "results_claims", text=json.dumps({"contributions": contributions}))
    pipe.review_batch("results_claims", [review(pipe, project, "results_claims")])
    return pipe, project, contributions, metadata


def test_optional_lemma_does_not_unlock_missing_essential_claims_or_presentation(tmp_path):
    pipe, project, contributions, metadata = programme_fixture(tmp_path)
    m = pipe.load(); m["full_research_workflow"] = True
    pipe._save(m, "fixture_core_gate_enabled", {})
    assert pipe.next_action()["action"] == "resolve_core_readiness"
    source = {"path": "results_claims.txt", "sha256": file_hash(project/"results_claims.txt")}
    def record_claim(item):
        pipe.record_research("contribution", {**item, "sources": [source], "record_file": source["path"]})
    record_claim(contributions[0])
    assert pipe.core_readiness()["missing_essential_claim_ids"] == ["A", "B"]
    with pytest.raises(PipelineError, match="Core contribution gate"):
        produce(pipe, project, "manuscript_text")
    record_claim(contributions[1])
    assert pipe.core_readiness()["missing_essential_claim_ids"] == ["B"]
    record_claim(contributions[2])
    assert pipe.core_readiness()["ready"] is True
    assert pipe.next_action()["stage"] == "manuscript_text"


def test_reviewed_record_content_cannot_be_changed_by_reusing_old_hash(tmp_path):
    pipe, project, contributions, metadata = programme_fixture(tmp_path)
    old = pipe.load()["research"]["contribution_plan"]
    changed = {**old, "essential_claims": ["lemma"], "optional_claims": ["A", "B"]}
    with pytest.raises(PipelineError, match="scientific content differs"):
        pipe.record_research("contribution_plan", changed)
    source = {"path": "results_claims.txt", "sha256": file_hash(project/"results_claims.txt")}
    with pytest.raises(PipelineError, match="scientific content differs"):
        pipe.record_research("contribution", {**contributions[0], "claim_ids": ["A", "B"],
            "sources": [source], "record_file": source["path"]})


def test_missing_contracts_blocks_investigation_and_has_report_route(tmp_path):
    project = tmp_path / "contract-gate"; project.mkdir()
    graph = [{"name": "program", "phase": "science", "dependencies": []},
        {"name": "mathematics", "phase": "science", "dependencies": ["program"]}]
    pipe = Pipeline.init(project / "runs" / "contract", project, graph,
        research_options={"direction": "Bounded fixture", "visual_abstract": False})
    verify(pipe, project, "program")
    m = pipe.load(); m["full_research_workflow"] = True
    pipe._save(m, "fixture_contract_gate_enabled", {})
    assert pipe.next_action()["action"] == "record_research_contracts"
    with pytest.raises(PipelineError, match="Reviewed research contract gate"):
        produce(pipe, project, "mathematics")
    source = pipe.load()["stages"]["program"]["artifacts"][0]
    pipe.start_report("No reviewed plan; honest report", [source])
    assert pipe.next_action()["stage"] == "technical_report"


def test_same_path_inventory_with_new_bytes_invalidates_package_attestation(fixture):
    pipe, project = fixture
    verify(pipe, project)
    contract = project / "deliverables.json"
    contract.write_text('{"manuscript_tex":"evidence.txt"}', encoding="utf-8")
    original = pipe.package_digest()
    (project/"evidence.txt").write_text("New accepted content at the same paths", encoding="utf-8")
    changed = pipe.package_digest()
    assert original and changed and original != changed
