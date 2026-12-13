"""Bounded control fixtures, no models, research data or full paper run."""
from contextlib import nullcontext
import copy
import json
from pathlib import Path
import sys
import pytest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pipeline.core import PipelineError
from pipeline import budgets

class MemoryPipe:
    def __init__(self,config=None):
        self.m={"schema_version":3,"control":{},"stages":{"method":{"state":"PENDING"}},"events":[]}
        budgets.initialize(self.m,config)
    def _lock(self): return nullcontext()
    def load(self): return copy.deepcopy(self.m)
    def _stage(self,m,name): return m["stages"][name]
    def _save(self,m,event,detail): m["events"].append(event); self.m=m

def test_budget_reservation_survives_resume_and_unknown_usage():
    p=MemoryPipe({"calls":2})
    budgets.reserve(p,"one","method")
    budgets.reserve(p,"one","method")
    budgets.settle(p,"one")
    budgets.reserve(p,"two","method")
    with pytest.raises(PipelineError,match="exhausted"): budgets.reserve(p,"three","method")
    assert len(p.m["research_budget"]["calls"])==2
    assert budgets.check(p.m)["usage"]["unreported_calls"]==1

def test_token_accounting_does_not_double_count_reasoning_or_cache():
    p=MemoryPipe({"tokens":120})
    budgets.reserve(p,"one","method")
    usage={"input_tokens":100,"cached_input_tokens":80,"output_tokens":20,"reasoning_tokens":10}
    budgets.settle(p,"one",usage)
    budgets.settle(p,"one",usage)
    assert budgets.check(p.m)["total_reported_tokens"]==120
    assert budgets.check(p.m)["state"]=="RESOURCE_LIMIT"

def test_unknown_usage_can_block_when_requested():
    p=MemoryPipe({"tokens":100,"unknown_usage_policy":"block"})
    budgets.reserve(p,"one","method"); budgets.settle(p,"one")
    with pytest.raises(PipelineError,match="missing"): budgets.reserve(p,"two","method")

def test_extension_retains_consumed_calls_and_requires_authorization():
    p=MemoryPipe({"calls":1})
    budgets.reserve(p,"one","method")
    with pytest.raises(PipelineError): budgets.extend(p,{"calls":2},"")
    budgets.extend(p,{"calls":2},"Human request receipt")
    budgets.reserve(p,"two","method")
    assert len(p.m["research_budget"]["calls"])==2

def test_provider_seam_cannot_spend_or_call_network():
    from pipeline.providers import resolve,WorkerRequest
    request=WorkerRequest("task","writer",{}, {}, {})
    assert resolve().dispatch(request)["state"]=="HOST_DISPATCH_REQUIRED"
    with pytest.raises(PipelineError,match="disabled"): resolve({"provider":"external"}).dispatch(request)

def test_skills_are_selected_for_task_and_hashed():
    from pipeline.skills import select
    chosen=select("literature")
    assert 0<len(chosen)<5
    assert all(len(p["sha256"])==64 for p in chosen)
    assert select("unrelated_stage")==[]

def test_citation_passage_tampering_fails(tmp_path):
    from pipeline.citations import validate_ledger
    from pipeline.isolation import sha
    passage=tmp_path/"passage.txt"; passage.write_text("Original accessible cited passage")
    review=tmp_path/"review.json"; review.write_text(json.dumps({"verdict":"PASS","citation_ids":["p1"]}))
    ledger=tmp_path/"ledger.json"; ledger.write_text(json.dumps({"papers":[{"id":"p1","title":"Source", "authors":["A"],"year":2026,"source_url":"https://example.org/p1",
        "passages":[{"path":"passage.txt","sha256":sha(passage),"locator":"section 2","claim_ids":["c1"]}],
        "verification":{"status":"PASS","review_report":"review.json","review_sha256":sha(review)}}]}))
    assert validate_ledger(tmp_path,"ledger.json")==[]
    passage.write_text("Changed")
    assert any("changed" in e for e in validate_ledger(tmp_path,"ledger.json"))

def test_bounded_subprocess_cancels_and_retains_output(tmp_path):
    from pipeline.supervisor import run_bounded_process
    import os
    result=run_bounded_process([sys.executable,"-u","-c","import time; print('started',flush=True); time.sleep(30)"],"",tmp_path,os.environ.copy(),1,lambda:{})
    assert result["stop_reason"]=="timeout"
    assert "started" in result["stdout"]

def test_foreground_supervisor_never_calls_model_process(monkeypatch,tmp_path):
    from pipeline import supervisor,foreground
    class Fake:
        def __init__(self,*args): pass
        def load(self): return {"schema_version":3,"execution":{"mode":"foreground"}}
    monkeypatch.setattr(supervisor,"Pipeline",Fake)
    monkeypatch.setattr(foreground,"packet",lambda p:{"mode":"foreground","tasks":[]})
    monkeypatch.setattr(supervisor.subprocess,"Popen",lambda *a,**k:pytest.fail("Model subprocess launched"))
    assert supervisor.supervise(tmp_path,Path("launcher.py"))["mode"]=="foreground"
