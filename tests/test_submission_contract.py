"""Submission contract fixtures; no scientific or native-agent run."""
import json
from pathlib import Path
import pytest
from pipeline.core import Pipeline, PipelineError, file_hash
from pipeline.research import build_graph
from pipeline.submission import new_options, validate_options, humanization_errors, submission_errors, acceptance_errors


def test_full_init_requires_v2_outputs_and_order(tmp_path):
    pipe = Pipeline.init(tmp_path / "runs/main", tmp_path, research_options={"applicability": "theoretical"})
    m = pipe.load()
    assert m["research"]["submission_contract_version"] == 1
    assert m["research"]["main_figures"] == 6
    assert m["research"]["supplementary_figures"] == 5
    assert "final_humanization" in m["stages"]["visual_abstract_concept"]["dependencies"]
    assert m["stages"]["final_humanization"]["reviews_required"] == 2
    assert m["stages"]["submission_package"]["dependencies"] == ["final_audit"]
    assert all(m["research_budget"]["limits"][k] is None for k in ("calls", "wall_seconds", "issue_attempts", "tokens"))


@pytest.mark.parametrize("changes", [{"visual_abstract": False}, {"supplement_required": False}, {"main_figures": 0}, {"supplementary_figures": 2}])
def test_cannot_drop_outputs_at_init_or_revision(tmp_path, changes):
    with pytest.raises(PipelineError, match="requires"):
        Pipeline.init(tmp_path / "bad", tmp_path, research_options=changes)
    pipe = Pipeline.init(tmp_path / "good", tmp_path)
    source = tmp_path / "plan.json"; source.write_text("{}")
    with pytest.raises(PipelineError, match="requires"):
        pipe.revise_presentation_plan(changes, "reduce", [{"path": source.name, "sha256": file_hash(source)}])


def test_unchanged_plan_does_not_invalidate_accepted_work(tmp_path):
    pipe = Pipeline.init(tmp_path / "run", tmp_path)
    m = pipe.load(); m["stages"]["manuscript_text"]["state"] = "VERIFIED"
    pipe._save(m, "fixture", {})
    source = tmp_path / "plan.json"; source.write_text("{}")
    before = pipe.load()["stages"]
    pipe.revise_presentation_plan({"main_figures": 6}, "same settings", [{"path": source.name, "sha256": file_hash(source)}])
    assert pipe.load()["stages"] == before


def test_historical_graph_not_retroactively_expanded():
    graph = build_graph({"visual_abstract": False, "main_figures": 1})
    assert not {"final_humanization", "submission_package", "visual_abstract"} & {n["name"] for n in graph}


def test_humanization_freezes_original_edit_diff_and_semantics(tmp_path):
    m = {"project_dir": str(tmp_path), "stages": {"draft_approval": {"artifact_hash": "approved", "state": "VERIFIED"}}}
    records = []; paths = ["output/final-humanization.json"]
    for scope in ("main", "supplement", "captions"):
        row = {"scope": scope, "semantic_checks": dict.fromkeys(("quantities", "equations", "assumptions", "claim_strength", "negative_results"), True)}
        for part in ("original", "edited", "diff"):
            name = scope + "-" + part + ".txt"; path = tmp_path / name; path.write_text(scope + part)
            row[part] = {"path": name, "sha256": file_hash(path)}; paths.append(name)
        records.append(row)
    out = tmp_path / paths[0]; out.parent.mkdir()
    out.write_text(json.dumps({"status": "PASS", "draft_approval_hash": "approved", "documents": records}))
    inventory = {"main": records[0]["original"], "supplement": records[1]["original"],
                 "captions": {**{f"figure_{n}": records[2]["original"] for n in range(1,7)}, **{f"figure_s{n}": records[2]["original"] for n in range(1,6)}}}
    for name, original in [("manuscript_text", records[0]["original"]), ("supplement", records[1]["original"]), *inventory["captions"].items()]:
        m["stages"][name] = {"state": "VERIFIED", "artifacts": [original]}
    draft = tmp_path / "output/draft-content.json"; draft.write_text(json.dumps(inventory))
    m["stages"]["draft_approval"]["artifacts"] = [{"path": "output/draft-content.json", "sha256": file_hash(draft)}]
    assert humanization_errors(m, paths) == []
    (tmp_path / records[0]["edited"]["path"]).write_text("unreviewed change")
    assert any("changed" in e for e in humanization_errors(m, paths))


def test_required_skill_not_satisfied_by_empty_metadata(tmp_path):
    m = {"project_dir": str(tmp_path), "stages": {}}
    assert any("provenance" in e for e in submission_errors(m, "visual_abstract_concept", [], {}))


def test_missing_package_cannot_complete(tmp_path):
    pipe = Pipeline.init(tmp_path / "run", tmp_path)
    with pytest.raises(PipelineError, match="Final acceptance failed"):
        pipe.complete()
    assert pipe.load()["project_state"] != "COMPLETE"


def test_submission_digest_excludes_its_own_attestation_artifact(tmp_path):
    pipe = Pipeline.init(tmp_path / "run", tmp_path)
    (tmp_path / "deliverables.json").write_text("{}")
    first = pipe.package_digest()
    declaration = tmp_path / "declaration.txt"; declaration.write_text(first)
    m = pipe.load(); stage = m["stages"]["submission_package"]
    stage.update(state="VERIFIED", artifacts=[{"path": declaration.name, "sha256": file_hash(declaration)}], artifact_hash="fixture", artifact_version=1)
    pipe._save(m, "fixture", {})
    assert pipe.package_digest() == first


@pytest.mark.parametrize("settings", [{"submission_contract_version": 0}, {"visual_abstract": False}, {"main_figures": 3}])
def test_configuration_cannot_downgrade_contract(tmp_path, settings):
    pipe = Pipeline.init(tmp_path / "run", tmp_path)
    before = pipe.load()
    with pytest.raises(PipelineError):
        pipe.configure_research("direction", **settings)
    assert pipe.load() == before


def test_humanization_cannot_substitute_unapproved_originals(tmp_path):
    from pipeline.submission import approved_sources
    original = tmp_path / "arbitrary.tex"; original.write_text("unapproved")
    record = {"path": original.name, "sha256": file_hash(original)}
    path = tmp_path / "output/draft-content.json"; path.parent.mkdir()
    path.write_text(json.dumps({"main": record, "supplement": record, "captions": {**{f"figure_{n}": record for n in range(1,7)}, **{f"figure_s{n}": record for n in range(1,6)}}}))
    m = {"project_dir": str(tmp_path), "stages": {"draft_approval": {"artifacts": [{"path": "output/draft-content.json", "sha256": file_hash(path)}]}}}
    with pytest.raises(ValueError, match="not a verified"):
        approved_sources(m)



def test_submission_archive_and_final_source_binding(tmp_path):
    """Small byte fixtures validate contract plumbing, not paper quality."""
    import zipfile
    from pipeline.submission import SKILLS
    m = {"project_dir": str(tmp_path), "research": new_options(), "stages": {}, "skill_use": []}
    def make(name, content="fixture"):
        p = tmp_path / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(content)
        return {"path": name, "sha256": file_hash(p)}
    def write_json(name, value):
        return make(name, json.dumps(value))
    originals = {"main": make("original/main.tex"), "supplement": make("original/supplement.tex")}
    captions = {**{f"figure_{n}": make(f"captions/{n}.tex") for n in range(1,7)},
                **{f"figure_s{n}": make(f"captions/s{n}.tex") for n in range(1,6)}}
    for name, record in [("manuscript_text", originals["main"]), ("supplement", originals["supplement"]), *captions.items()]:
        m["stages"][name] = {"state": "VERIFIED", "artifacts": [record]}
    approved = write_json("output/draft-content.json", {**originals, "captions": captions})
    m["stages"]["draft_approval"] = {"state": "VERIFIED", "artifact_hash": "approved", "artifacts": [approved]}
    documents = []; human_paths = []
    for scope, original in [("main", originals["main"]), ("supplement", originals["supplement"]), *(("captions", c) for c in captions.values())]:
        edited = make("edited/" + original["path"])
        diff = make("diff/" + original["path"], "unchanged scientific contents")
        documents.append({"scope": scope, "original": original, "edited": edited, "diff": diff,
            "semantic_checks": dict.fromkeys(("quantities","equations","assumptions","claim_strength","negative_results"),True)})
        human_paths.extend([original, edited, diff])
    human_paths.append(write_json("output/final-humanization.json", {"status":"PASS","draft_approval_hash":"approved","documents":documents}))
    for stage, skill in SKILLS.items():
        task = stage + "-fixture"
        m["stages"][stage] = {"producer":{"native_task_id":task}, "artifacts": human_paths if stage=="final_humanization" else []}
        source = make("skills/" + skill + "/SKILL.md")
        m["skill_use"].append({"stage":stage,"native_task_id":task,"skills":[{"name":skill,"path":str(tmp_path/source["path"]),"sha256":source["sha256"]}]})
    contract = {"manuscript_tex":documents[0]["edited"]["path"],"supplement_tex":documents[1]["edited"]["path"],
                "manuscript_pdf":make("main.pdf")["path"],"supplement_pdf":make("supp.pdf")["path"],"references_bib":make("refs.bib")["path"],
                "reproducibility_code":[make("code/build.py")["path"]], "main_figures":[], "supplementary_figures":[]}
    for group, count in (("main_figures",6),("supplementary_figures",5)):
        for n in range(count):
            contract[group].append({k:make(f"figures/{group}/{n}.{k}")["path"] for k in ("pdf","svg","png","source")})
    contract["visual_abstract"] = {k:make("ga/"+k)["path"] for k in ("pdf","svg","png","source")}
    write_json("deliverables.json", contract)
    required = [contract[k] for k in ("manuscript_tex","supplement_tex","manuscript_pdf","supplement_pdf","references_bib")]+contract["reproducibility_code"]
    required += [v for group in ("main_figures","supplementary_figures") for f in contract[group] for v in f.values()]
    required += list(contract["visual_abstract"].values())
    zpath=tmp_path/"package.zip"
    with zipfile.ZipFile(zpath,"w") as z:
        for name in required: z.write(tmp_path/name,name)
    archive={"path":"package.zip","sha256":file_hash(zpath)}
    inspection=make("output/inspection.txt","fixture: not a real visual inspection")
    report=write_json("output/submission-production.json", {"status":"PASS","style":{"profile":"V2","columns":2,"body_font":"Latin Modern Roman","body_size_pt":10,"paper_size":"US Letter","link_color":"#CD005C","all_pages_inspected":True,"graphical_abstract_in_abstract_box":True},
        "documents":{k:{"path":contract[k],"sha256":file_hash(tmp_path/contract[k])} for k in ("manuscript_tex","supplement_tex","manuscript_pdf","supplement_pdf")},"page_inspection":inspection,"archive":archive})
    m["stages"]["submission_package"]={"artifacts":[report,inspection,archive]}
    assert acceptance_errors(m) == []
    # Replacing the archive and updating its public hash cannot hide omitted sources.
    with zipfile.ZipFile(zpath,"w") as z: z.writestr("unrelated.txt","fixture")
    archive["sha256"]=file_hash(zpath)
    value=json.loads((tmp_path/report["path"]).read_text()); value["archive"]=archive
    report.update(write_json(report["path"],value))
    assert any("Submission production" in e for e in acceptance_errors(m))



def test_skills_follow_late_editorial_and_visual_order():
    from pipeline.skills import select
    assert "humanize-scientific-writing" not in {s["name"] for s in select("manuscript_text")}
    assert "humanize-scientific-writing" in {s["name"] for s in select("final_humanization")}
    assert "imagegen" in {s["name"] for s in select("visual_abstract_concept")}
    assert "scientific-svg-redraw" in {s["name"] for s in select("visual_abstract")}
