"""Independent operation review regressions; no model or research execution."""
from contextlib import nullcontext
from copy import deepcopy
import time

import pytest

from pipeline import budgets
from pipeline.core import PipelineError


class MemoryPipe:
    def __init__(self, config=None):
        self.m = {"schema_version": 3, "control": {}, "stages": {"method": {"state": "PENDING"}}}
        budgets.initialize(self.m, config)
    def _lock(self): return nullcontext()
    def load(self): return deepcopy(self.m)
    def _stage(self, manifest, name): return manifest["stages"][name]
    def _save(self, manifest, event, detail): self.m = deepcopy(manifest)


def test_settled_reservation_cannot_authorize_another_dispatch():
    pipe = MemoryPipe()
    budgets.reserve(pipe, "same-id", "method")
    budgets.settle(pipe, "same-id")
    with pytest.raises(PipelineError, match="settled|SETTLED|consumed|dispatch|completed"):
        budgets.reserve(pipe, "same-id", "method")
    assert len(pipe.m["research_budget"]["calls"]) == 1


def test_reserved_call_rechecks_elapsed_wall_budget():
    pipe = MemoryPipe({"wall_seconds": 5})
    budgets.reserve(pipe, "pending-id", "method")
    pipe.m["research_budget"]["started_at"] = time.time() - 10
    with pytest.raises(PipelineError, match="wall|exhausted|budget"):
        budgets.reserve(pipe, "pending-id", "method")


def test_malformed_intake_fields_produce_errors_not_traceback(tmp_path, monkeypatch):
    from pipeline.preflight import validate_v3
    from scripts import install_agents
    monkeypatch.setattr(install_agents, "validate_source", lambda: {})
    value = {"title": "Fixture", "research_direction": "Mathematical fixture", "study_type": "theoretical",
        "data": None, "additional_material": [], "rights": None, "instructions": None}
    result = validate_v3(tmp_path, tmp_path / "project.yaml", value)
    assert result["ok"] is False
    assert result["errors"]
