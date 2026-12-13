from pathlib import Path
import os
from unittest.mock import patch

import pytest
from PIL import Image
from pypdf import PdfReader

from pipeline.core import PipelineError
from pipeline.rendering import export_svg
from pipeline.visual_abstract import verify_redraw
from pipeline.companions import SOURCES
from examples.eeg_leakage import audit


def test_participant_split():
    result = audit()
    assert result["window"] == {"shared_people": 80, "correct": 80, "windows": 80}
    assert result["participant"]["shared_people"] == 0
    assert result["participant"]["windows"] == 80
    assert result["participant"]["correct"] < 80


def test_bundled_reconstruction(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert set(SOURCES) == {"nature", "k-dense"}
    root = Path(verify_redraw()["root"])
    assert root.name == "quest2paper-svg"
    (tmp_path / "SKILL.md").write_bytes((root / "SKILL.md").read_bytes() + b"!")
    with pytest.raises(PipelineError, match="changed"):
        verify_redraw(tmp_path)


def test_publication_render(tmp_path):
    source = tmp_path / "sample.svg"
    source.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="144" height="72">'
                      '<rect width="40" height="40" fill="#ff0000"/>'
                      '<text x="52" y="40" font-family="DejaVu Sans">EEG</text></svg>')
    with patch.dict(os.environ):
        output = export_svg(tmp_path, source.name, width_in=2, height_in=1)
    page = PdfReader(output["pdf"]).pages[0]
    assert "EEG" in page.extract_text()
    assert (page.mediabox.width, page.mediabox.height) == (144, 72)
    with Image.open(output["png"]) as image:
        assert image.size == (600, 300)
        assert image.info["dpi"] == pytest.approx((300, 300), abs=.1)
        assert image.convert("RGB").getpixel((30, 30)) == (255, 0, 0)
