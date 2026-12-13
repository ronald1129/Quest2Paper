"""Offline scheduler fixtures; capture files below are not real native evidence."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline import budgets, foreground, status
from pipeline.core import Pipeline, PipelineError, file_hash


@pytest.fixture
def pipe(tmp_path, monkeypatch):
    # Concurrent source edits are outside these scheduler fixtures' scope.
    from pipeline import isolation
    monkeypatch.setattr(isolation, "isolation_errors", lambda *args: [])
    graph = [{"name": name, "phase": "science", "dependencies": deps,
              "reviews_required": 1} for name, deps in
             (("one", []), ("two", []), ("dependent", ["one"]))]
    return Pipeline.init(tmp_path / "run", tmp_path, graph,
                         research_options={"direction": "Offline scheduler fixture"})


def running(pipe):
    budgets.reserve(pipe, "fixture-task", "one")
    status.record_task(pipe, "one", "fixture-task", "fixture-agent", "fixture-context",
                       "RUNNING", "Offline dispatch fixture")


def completion(pipe):
    m = pipe.load()
    receipt = {"task_id": "fixture-task", "stage": "one", "project_id": m["project_id"],
               "run_id": m["run_id"], "actor_id": "fixture-actor",
               "native_agent_id": "fixture-agent", "context_id": "fixture-context",
               "status": "completed"}
    capture = {**receipt, "provider": "codex-native", "tool": "collaboration.spawn_agent",
               "created_at": "fixture-start", "completed_at": "fixture-end",
               "spawn_output": {"fixture_only": True}, "completion_output": {"fixture_only": True}}
    path = Path(m["project_dir"]) / "offline-capture.json"
    path.write_text(json.dumps(capture), encoding="utf-8")
    receipt.update(receipt_path=path.name, receipt_sha256=file_hash(path))
    pipe.register_native_task(receipt)
    return path


def test_valid_completion_releases_parallel_capacity_before_dispatch(pipe):
    running(pipe)
    completion(pipe)
    m = pipe.load()
    m["execution"]["max_parallel_stages"] = 1
    pipe._save(m, "offline_fixture", {})
    packet = foreground.packet(pipe, stage="two")
    assert packet["next_action"]["stage"] == "two"
    m = pipe.load()
    assert m["workers"]["fixture-task"]["state"] == "DONE"
    assert m["stages"]["one"]["state"] == "PENDING"
    assert m["research_budget"]["calls"]["fixture-task"]["state"] == "RESERVED"


@pytest.mark.parametrize("fault", ["missing", "tampered", "identity"])
def test_unproven_completion_keeps_worker_active(pipe, fault):
    running(pipe)
    if fault != "missing":
        path = completion(pipe)
        if fault == "tampered":
            path.write_text("{}", encoding="utf-8")
        else:
            m = pipe.load()
            m["workers"]["fixture-task"]["agent_id"] = "different-agent"
            pipe._save(m, "offline_fixture", {})
    status.reconcile_tasks(pipe)
    assert pipe.load()["workers"]["fixture-task"]["state"] == "UNCONFIRMED"
    with pytest.raises(PipelineError, match="active native task"):
        foreground.packet(pipe, stage="one")


def test_independent_selection_preserves_dependencies_and_active_ownership(pipe):
    running(pipe)
    packet = foreground.packet(pipe, stage="two")
    assert packet["next_action"]["stage"] == "two"
    with pytest.raises(PipelineError, match="not ready"):
        foreground.packet(pipe, stage="dependent")
    with pytest.raises(PipelineError, match="active native task"):
        foreground.packet(pipe, task_id="new-duplicate")


def test_reconciliation_is_idempotent_without_inventing_workers(pipe):
    running(pipe)
    completion(pipe)
    assert status.release_completed_tasks(pipe) == ["fixture-task"]
    assert status.release_completed_tasks(pipe) == []
    m = pipe.load()
    m["workers"] = {}
    pipe._save(m, "offline_fixture", {})
    assert status.release_completed_tasks(pipe) == []
    assert pipe.load()["workers"] == {}


@pytest.mark.parametrize("stage,role", [("final_humanization", "rpp_v3_manuscript"),
                                      ("submission_package", "rpp_v3_latex")])
def test_submission_stage_roles(stage, role):
    assert foreground.producer_role(stage) == role


@pytest.mark.parametrize("stage,role,domain", [
    ("whole_review_1", "rpp_v3_science_reviewer", "scientific_validity"),
    ("whole_review_2", "rpp_v3_math_reviewer", "mathematical_correctness"),
    ("whole_review_3", "rpp_v3_repro_reviewer", "evidence_and_reproducibility")])
def test_final_review_domain_matches_role(pipe, monkeypatch, stage, role, domain):
    m = pipe.load()
    m["stages"] = {stage: {**m["stages"]["one"], "state": "OUTPUT_READY", "reviews_required": 1}}
    m["order"] = [stage]
    pipe._save(m, "offline_fixture", {})
    packet = foreground.packet(pipe, reserve=False)
    assert packet["tasks"][0]["role"] == role
    assert packet["tasks"][0]["review_domain"] == domain
    assert len(packet["tasks"]) == 1

