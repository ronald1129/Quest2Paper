"""Small operational integration fixtures; no research or native model calls."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from pipeline.core import Pipeline, PipelineError
from pipeline.isolation import sha
from pipeline.visual_abstract import stage_submission_errors

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts/run_pipeline.py"


def invoke(run, *args):
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run([sys.executable, str(CLI), "--run", str(run), *map(str,args)],
        capture_output=True, text=True, timeout=30, env=env)


def test_theory_cli_intake_preview_status_and_idempotence(tmp_path):
    import yaml
    project = tmp_path / "operational-fixture"
    project.mkdir()
    config = project / "project.yaml"
    config.write_text(yaml.safe_dump({"title":"Offline intake fixture",
        "research_direction":"Inspect structural proof workflow contracts without conducting research",
        "study_type":"theoretical", "data":[], "target_journal":None,
        "instructions":{"main_figures":6,"supplementary_figures":5,"supplement_required":True,
            "literature_target":0,"core_papers_to_examine":0,"visual_abstract":{"enabled":True}},
        "execution":{"mode":"foreground"}, "research_budget":{"calls":5}}), encoding="utf-8")
    run = project / "runs/intake"
    created = invoke(run,"init","--project",project,"--config",config)
    assert created.returncode == 0, created.stderr+created.stdout
    m = json.loads((run/"manifest.json").read_text())
    assert m["schema_version"] == 3
    assert m["execution"]["mode"] == "foreground"
    assert "analysis_reproducibility" not in m["stages"]
    assert "numerical_qualification" not in m["stages"]
    assert "supplement" in m["stages"]
    assert "final_humanization" in m["stages"]
    assert "submission_package" in m["stages"]
    before = sha(run/"manifest.json")
    duplicate = invoke(run,"init","--project",project,"--config",config)
    assert duplicate.returncode == 1
    assert sha(run/"manifest.json") == before
    preview = invoke(run,"dispatch","--preview")
    assert preview.returncode == 0, preview.stderr
    assert json.loads(preview.stdout)["mode"] == "foreground"
    assert json.loads((run/"manifest.json").read_text())["research_budget"]["calls"] == {}
    status = invoke(run,"status")
    assert status.returncode == 0, status.stderr
    data = json.loads(status.stdout)
    assert data["journal_readiness"]["submission_ready"] is False
    assert data["model_activity"] == "NO_ACTIVE_TASK_RECORDED"
    assert invoke(run,"journal-readiness").returncode == 0


@pytest.mark.parametrize("command",["qualify","reproduce","export-svg"])
def test_legacy_guard_precedes_any_execution(tmp_path,command):
    run = tmp_path / "legacy"
    run.mkdir()
    manifest = run / "manifest.json"
    manifest.write_text(json.dumps({"schema_version":2,"project_dir":str(tmp_path)}))
    before = sha(manifest)
    args = ("--source","never-read.svg","--width-in","1","--height-in","1") if command=="export-svg" else ("--spec","never-read.json")
    result = invoke(run,command,*args)
    assert result.returncode == 1
    assert "Historical runs are read-only" in result.stderr
    assert sha(manifest) == before
    assert not (tmp_path/".runtime").exists()


def draft(tmp_path, supplement=False, figures=0):
    for name,text in {"main.tex":"\\documentclass{article}", "main.pdf":"%PDF-fixture", "refs.bib":"% bibliography fixture"}.items():
        (tmp_path/name).write_text(text)
    value={"visual_abstract_present":False,"manuscript_tex":"main.tex","manuscript_pdf":"main.pdf",
        "references_bib":"refs.bib","main_figures":[],"supplementary_figures":[]}
    if supplement:
        (tmp_path/"supp.tex").write_text("fixture source")
        (tmp_path/"supp.pdf").write_text("%PDF-fixture")
        value.update(supplement_tex="supp.tex",supplement_pdf="supp.pdf")
    for n in range(figures):
        fig={}
        for kind in ("pdf","svg","png","source","caption"):
            name=f"fig{n}.{kind}"
            (tmp_path/name).write_text("fixture")
            fig[kind]=name
        value["main_figures"].append(fig)
    path=tmp_path/"draft_snapshot.json"
    path.write_text(json.dumps(value))
    return [p.name for p in tmp_path.iterdir() if p.is_file()]


def test_zero_figure_optional_supplement_draft(tmp_path):
    paths=draft(tmp_path)
    m={"schema_version":3,"project_dir":str(tmp_path),"research":{"main_figures":0,"supplementary_figures":0,"supplement_required":False}}
    assert stage_submission_errors(m,"draft_layout_compilation",paths)==[]
    m["research"]["supplement_required"]=True
    with pytest.raises((ValueError,PipelineError)):
        stage_submission_errors(m,"draft_layout_compilation",paths)


def test_draft_uses_declared_figure_inventory(tmp_path):
    paths=draft(tmp_path,figures=1)
    m={"schema_version":3,"project_dir":str(tmp_path),"research":{"main_figures":1,"supplementary_figures":0,"supplement_required":False}}
    assert stage_submission_errors(m,"draft_layout_compilation",paths)==[]
    m["research"]["main_figures"]=2
    assert stage_submission_errors(m,"draft_layout_compilation",paths)


def test_optional_supplement_package_is_fresh_and_idempotent(tmp_path):
    from pypdf import PdfWriter
    from pipeline.combined_package import build
    (tmp_path/"main.tex").write_text("% Offline packaging fixture, not a manuscript")
    writer=PdfWriter(); writer.add_blank_page(width=100,height=100)
    with (tmp_path/"main.pdf").open("wb") as stream: writer.write(stream)
    contract={"manuscript_tex":"main.tex","manuscript_pdf":"main.pdf"}
    report=build(tmp_path,"package-fixture",contract)
    assert report["page_counts"]=={"manuscript":1,"supplement":0,"combined":1}
    assert len(report["outputs"])==3
    assert build(tmp_path,"package-fixture",contract)==report
    (tmp_path/report["outputs"][0]["path"]).write_text("tampered")
    with pytest.raises(ValueError,match="changed"): build(tmp_path,"package-fixture",contract)


def test_math_review_roles_have_complementary_domains(monkeypatch,tmp_path):
    from pipeline import foreground,isolation
    from pipeline import budgets
    m={"schema_version":3,"project_id":"fixture","run_id":"fixture","project_dir":str(tmp_path),"full_research_workflow":False,
       "execution":{"mode":"foreground"},"control":{},"research":{},
       "stages":{"mathematics":{"state":"OUTPUT_READY","dependencies":[],"reviews_required":2,
          "artifact_hash":"fixture-hash","artifacts":[],"review_packet":{}}}}
    budgets.initialize(m)
    class Fake:
        root=tmp_path
        def load(self): return m
        def next_action(self): return {"stage":"mathematics","action":"review_batch"}
        def _current_artifacts(self,*a): return True
    monkeypatch.setattr(isolation,"isolation_errors",lambda *a:[])
    packet=foreground.packet(Fake(),reserve=False)
    assert len({t["role"] for t in packet["tasks"]})==2
    assert len({t["review_domain"] for t in packet["tasks"]})==2


def test_explicit_parallel_packet_only_allows_ready_owned_stage(monkeypatch,tmp_path):
    from pipeline import foreground,isolation
    from pipeline import budgets
    from contextlib import nullcontext
    from copy import deepcopy
    m={"schema_version":3,"project_id":"fixture","run_id":"fixture","project_dir":str(tmp_path),
       "project_state":"RUNNING","full_research_workflow":False,
       "execution":{"mode":"foreground","max_parallel_stages":2},"control":{},"research":{},
       "order":["one","two","unready"],"stages":{}}
    for stage,deps in (("one",[]),("two",[]),("unready",["one"])):
        m["stages"][stage]={"state":"PENDING","dependencies":deps,"reviews_required":1,
            "phase":"science","artifact_hash":None,"artifacts":[],"review_packet":None}
    budgets.initialize(m)
    class Fake:
        root=tmp_path
        _next=staticmethod(Pipeline._next)
        def load(self): return deepcopy(m)
        def next_action(self): return self._next(m)
        def _stage(self,manifest,name): return manifest["stages"][name]
        def _lock(self): return nullcontext()
        def _save(self,value,*args): m.update(value)
    monkeypatch.setattr(isolation,"isolation_errors",lambda *a:[])
    p=Fake()
    two=foreground.packet(p,stage="two")
    one=foreground.packet(p,stage="one")
    assert two["next_action"]["stage"]=="two"
    assert foreground.packet(p,stage="two")["tasks"]==two["tasks"]
    assert len(m["research_budget"]["calls"])==2
    with pytest.raises(PipelineError,match="not ready"): foreground.packet(p,stage="unready")
    m["workers"]={"active":{"stage":"one","state":"RUNNING"}}
    m["execution"]["max_parallel_stages"]=1
    with pytest.raises(PipelineError,match="parallel stage budget"): foreground.packet(p,stage="two")


def test_changed_evidence_blocks_before_any_model_reservation(tmp_path):
    from pipeline.foreground import packet
    from test_v3_state import verify
    project=tmp_path/"changed-evidence-fixture"; project.mkdir()
    graph=[{"name":"evidence","phase":"science","dependencies":[],"reviews_required":1},
        {"name":"figure","phase":"presentation","dependencies":["evidence"],"reviews_required":1}]
    pipe=Pipeline.init(project/"runs/fixture",project,graph,
        research_options={"direction":"Offline fixture","visual_abstract":False})
    verify(pipe,project)
    (project/"evidence.txt").write_text("Changed after current independent fixture review")
    charged=len(pipe.load()["research_budget"]["calls"])
    result=packet(pipe)
    assert result["state"]=="BLOCKED"
    assert pipe.load()["stages"]["figure"]["state"]=="BLOCKED"
    assert len(pipe.load()["research_budget"]["calls"])==charged
