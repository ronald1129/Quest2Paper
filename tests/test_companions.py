import io
import pytest
from pipeline import companions as c
from pipeline.skills import select

@pytest.fixture
def fresh(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    calls = []
    monkeypatch.setattr(c, "install", calls.append)
    return calls

@pytest.mark.parametrize("interactive,answers,expected", [
    (False, "yes\nyes\nyes\n", []), (True, "\nno\n", []),
    (True, "yes\nno\ny\n", ["k-dense","redraw"])])
def test_consent(fresh, monkeypatch, interactive, answers, expected):
    stream = io.StringIO(answers)
    stream.isatty = lambda: interactive
    monkeypatch.setattr(c.sys, "stdin", stream)
    c.offer(io.StringIO())
    assert fresh == expected

def test_lookup(fresh):
    dest = c.destination("k-dense")/"skills/sympy/SKILL.md"
    dest.parent.mkdir(parents=True)
    dest.write_text("test")
    assert "sympy" not in c.missing()["k-dense"]
    assert select("mathematics")[0]["path"] == str(dest.resolve())

@pytest.mark.parametrize("key", ["../evil", "/bad", "a/.git/HEAD", "C:/bad", "a\\b"])
def test_bad_path(key):
    with pytest.raises(ValueError):
        c.checked_path(key)

def test_no_overwrite(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "destination", lambda key: tmp_path)
    with pytest.raises(ValueError, match="preserved"):
        c.install("nature")

def test_local_pinned_install(tmp_path, monkeypatch):
    import subprocess
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    source = tmp_path/"source"
    source.mkdir()
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=source).decode().strip()
    git("init", "-q")
    for n in (*c.SOURCES["nature"][2], "unused"):
        p = source/"skills"/n/"SKILL.md"
        p.parent.mkdir(parents=True)
        p.write_text("fixture")
    git("add", "skills")
    git("-c","user.name=Test","-c","user.email=fixture","-c","commit.gpgsign=false","commit","-qm","fixture")
    monkeypatch.setitem(c.SOURCES, "nature", ("fixture",git("rev-parse","HEAD"),c.SOURCES["nature"][2]))
    original = subprocess.run
    def offline(cmd, **kw):
        cmd = [str(source) if arg == "https://github.com/fixture.git" else arg for arg in cmd]
        assert all("https:" not in arg for arg in cmd)
        return original(cmd, **kw)
    monkeypatch.setattr(subprocess, "run", offline)
    c.install("nature")
    assert "nature" not in c.missing()
    assert not (c.destination("nature")/"skills/unused").exists()
    assert (c.destination("nature")/"RPP_SOURCE.json").is_file()
