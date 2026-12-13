"""Unlimited defaults preserve accounting, explicit limits and stop controls."""
from contextlib import nullcontext
from copy import deepcopy

import pytest

from pipeline import budgets, visual_abstract
from pipeline.core import PipelineError


class MemoryPipe:
    def __init__(self, config=None):
        self.m = {"schema_version": 3, "control": {}, "stages": {"method": {"state": "PENDING"}}}
        self.events = []
        budgets.initialize(self.m, config)

    def _lock(self): return nullcontext()
    def load(self): return deepcopy(self.m)
    def _stage(self, m, stage): return m["stages"][stage]
    def _save(self, m, event, detail):
        self.m = deepcopy(m)
        self.events.append((event, deepcopy(detail)))


@pytest.mark.parametrize("key", budgets.LIMIT_KEYS)
def test_each_default_limit_is_unlimited_and_validates(key):
    assert budgets.initialize({})["limits"][key] is None
    assert budgets.initialize({}, {key: None})["limits"][key] is None
    assert budgets.initialize({}, {key: 1})["limits"][key] == 1
    for bad in (0, -1, True, 1.2, "10"):
        with pytest.raises(PipelineError):
            budgets.initialize({}, {key: bad})


def test_accounting_continues_past_old_defaults():
    pipe = MemoryPipe()
    for number in range(125):
        task = str(number)
        budgets.reserve(pipe, task, "method")
        budgets.settle(pipe, task, {"input_tokens": 100000, "output_tokens": 50000} if number else None)
    pipe.m["research_budget"]["started_at"] = 1
    status = budgets.check(pipe.m, stage="method", now=1000000)
    assert status["state"] == "READY"
    assert status["calls_used"] == 125
    assert status["total_reported_tokens"] == 124 * 150000
    assert status["usage"]["unreported_calls"] == 1
    assert status["warnings"] == []
    assert status["token_enforcement"] == "UNLIMITED"


@pytest.mark.parametrize("key", budgets.LIMIT_KEYS)
def test_authorized_removal_preserves_counters_and_cannot_restore_cap(key):
    pipe = MemoryPipe({key: 1})
    budgets.reserve(pipe, "one", "method")
    before = deepcopy(pipe.m["research_budget"]["calls"])
    with pytest.raises(PipelineError):
        budgets.extend(pipe, {key: None}, "")
    budgets.extend(pipe, {key: None}, "User authorized removal")
    assert pipe.m["research_budget"]["calls"] == before
    assert pipe.m["research_budget"]["limits"][key] is None
    assert pipe.m["research_budget"]["extensions"][-1]["changes"] == {key: None}
    with pytest.raises(PipelineError):
        budgets.extend(pipe, {key: 10}, "Accidental restriction")


@pytest.mark.parametrize("key", ("calls", "stage_calls"))
def test_explicit_call_limits_still_apply(key):
    pipe = MemoryPipe({key: 1})
    budgets.reserve(pipe, "one", "method")
    with pytest.raises(PipelineError, match="exhausted"):
        budgets.reserve(pipe, "two", "method")


def visual_pipe(monkeypatch, config=None, legacy=False):
    pipe = MemoryPipe(config)
    if legacy:
        pipe.m["schema_version"] = 2
    pipe.m["stages"]["visual_abstract_concept"] = {"state": "PENDING", "artifacts": []}
    pipe.m["visual_abstract"] = {"generation_attempts": [], "reconstruction_attempts": [],
        "packet_hash": "packet", "draft_hash": "draft", "handoffs": {"writer": {"sha256": "prompt"}}}
    monkeypatch.setattr(visual_abstract, "current_packet", lambda m: (m["visual_abstract"], {}))
    return pipe


@pytest.mark.parametrize("kind,count", [("generation", 13), ("reconstruction", 7)])
def test_visual_unlimited_retries_are_recorded(monkeypatch, kind, count):
    pipe = visual_pipe(monkeypatch)
    if kind == "reconstruction":
        pipe.m["stages"]["visual_abstract_concept"].update(state="VERIFIED", certification={"approved": True})
        pipe.m["visual_abstract"]["current_candidate"] = {"sha256": "reference"}
    for i in range(count):
        item = visual_abstract.reserve(pipe, kind)
        assert visual_abstract.reserve(pipe, kind) == item
        pipe.m["visual_abstract"][kind + "_attempts"][-1]["status"] = "FAILED"
    assert len(pipe.m["visual_abstract"][kind + "_attempts"]) == count
    assert len(pipe.events) == count
    if kind == "generation":
        assert item["diagnostics"]


@pytest.mark.parametrize("legacy", [False, True])
@pytest.mark.parametrize("kind,cap", [("generation", 8), ("reconstruction", 3)])
def test_visual_explicit_and_legacy_caps_survive(monkeypatch, legacy, kind, cap):
    pipe = visual_pipe(monkeypatch, {"visual_" + kind + "_attempts": cap}, legacy)
    workflow = pipe.m["visual_abstract"]
    workflow[kind + "_attempts"] = [{"status": "FAILED", "reference_sha256": "reference"} for _ in range(cap)]
    if kind == "reconstruction":
        pipe.m["stages"]["visual_abstract_concept"].update(state="VERIFIED", certification={"approved": True})
        workflow["current_candidate"] = {"sha256": "reference"}
    with pytest.raises(PipelineError, match="consumed"):
        visual_abstract.reserve(pipe, kind)


@pytest.mark.parametrize("flag", ["paused", "cancelled"])
def test_unlimited_runs_still_obey_stop_controls(monkeypatch, flag):
    pipe = visual_pipe(monkeypatch)
    pipe.m["control"][flag] = True
    with pytest.raises(PipelineError, match="paused or cancelled"):
        budgets.reserve(pipe, "one", "method")
    with pytest.raises(PipelineError, match="paused or cancelled"):
        visual_abstract.reserve(pipe, "generation")
    assert not pipe.events


def test_issue_diagnosis_and_acceptance_repairs_have_no_default_count_cap():
    from pipeline import recovery
    pipe = MemoryPipe()
    pipe.m["order"] = ["method"]
    pipe.m["stages"]["method"].update(artifacts=[], reviews=[], certification=None)
    pipe._invalidate_descendants = lambda m, stage: None
    for number in range(12):
        result = recovery.failure(pipe, "method", "solver failed", 1)
        assert result["state"] != "BLOCKED"
        result = recovery.schedule_acceptance_repair(pipe, ["method: missing figure label"])
        assert result["state"] == "REPAIR_SCHEDULED"
    issue = next(iter(pipe.m["runtime"]["issues"].values()))
    assert issue["attempts"] == 12
    assert issue["state"] == "DIAGNOSIS_REQUIRED"
    assert list(pipe.m["acceptance_repair_counts"].values()) == [12]
    result = recovery.schedule_acceptance_repair(pipe, ["method: frozen configuration changed"])
    assert result["state"] == "BLOCKED"
