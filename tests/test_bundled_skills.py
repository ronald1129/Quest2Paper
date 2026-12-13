import shutil
from pathlib import Path
import pytest
from pipeline.skills import ROOT, PipelineError, select, verify_bundle
from pipeline.figure_design import verify_figure_design


def test_clean_home_uses_both_bundles(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    for stage, name in [("final_humanization", "humanize-scientific-writing"),
                        ("visual_abstract_concept", "ai-figure-design")]:
        skill, = select(stage, generator="ai-figure-design")
        assert Path(skill["path"]) == ROOT / "skills" / name / "SKILL.md"
        assert skill["name"] == name
    assert Path(verify_figure_design()["root"]) == ROOT / "skills/ai-figure-design"
    assert not (tmp_path / ".codex").exists()


@pytest.mark.parametrize("name,helper", [
    ("humanize-scientific-writing", "references/source/words_catalogue.json"),
    ("ai-figure-design", "scripts/search_references.py")])
def test_changed_support_files_are_rejected(name, helper, tmp_path):
    copy = shutil.copytree(ROOT / "skills" / name, tmp_path / name)
    verify_bundle(name, copy)
    (copy / helper).write_text("changed")
    with pytest.raises(PipelineError, match="missing or changed"):
        verify_bundle(name, copy)
