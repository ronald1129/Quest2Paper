import json
import hashlib
import zipfile
import pytest
from scripts.check_release import issues, collect, package, LOCK


@pytest.mark.parametrize("sample", [
    "abc" + "@" + "example.org",
    "sk-" + "x"*32,
    "-----BEGIN " + "PRIVATE KEY" + "-----",
    "password" + " = " + "x"*15,
    "/Use" + "rs/" + "person/private",
    "https://" + "user" + ":pass" + "@example.org",
    "plain" + chr(0x202e),
])
def test_private_values_are_flagged_without_echo(sample):
    labels = issues(sample.encode())
    assert labels and sample not in str(labels)


@pytest.fixture
def source(tmp_path):
    root = tmp_path / "src"
    root.mkdir()
    (root / "README.md").write_bytes(b"public")
    lock = {"README.md": hashlib.sha256(b"public").hexdigest()}
    (root / LOCK).write_bytes((json.dumps(lock, indent=2, sort_keys=True)+"\n").encode())
    return root


def test_unknown_file_blocks_even_if_ignored(source):
    (source / ".env").write_text("fixture")
    with pytest.raises(ValueError):
        collect(source)


def test_reviewed_file_changed(source):
    (source / "README.md").write_text("changed")
    with pytest.raises(ValueError):
        collect(source)


def test_link_rejected(source):
    try:
        (source / "other").symlink_to(source / "README.md")
    except OSError:
        pytest.skip("Local system cannot create symlinks")
    with pytest.raises(ValueError):
        collect(source)


def test_archive_is_repeatable_and_excludes_history(source, tmp_path):
    (source / ".git").mkdir()
    (source / ".git/config").write_text("private")
    a, b = tmp_path / "a.zip", tmp_path / "b.zip"
    for destination in [a, b]:
        package(collect(source), destination)
    assert a.read_bytes() == b.read_bytes()
    with zipfile.ZipFile(a) as archive:
        assert len(archive.infolist()) == 2
        assert all(not i.extra and not i.comment and ".git" not in i.filename for i in archive.infolist())
    with pytest.raises(FileExistsError):
        package(collect(source), a)


def test_missing_skill_still_blocks(monkeypatch, tmp_path):
    from pipeline.skills import PipelineError, select
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    with pytest.raises(PipelineError):
        select("literature")
