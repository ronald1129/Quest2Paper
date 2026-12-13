from pathlib import Path
import sys

# Component tests are callable from either the workspace or portable skill root.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

# Only the test process gets these inert marker files. Production lookup is unchanged.
def pytest_addoption(parser):
    parser.addoption("--installed-skills", action="store_true", help="Use real companion skill files for routing tests")


import pytest


@pytest.fixture(scope="session", autouse=True)
def offline_skills(request, tmp_path_factory):
    if request.config.getoption("--installed-skills"):
        yield
        return
    from pipeline import skills
    base = tmp_path_factory.mktemp("fixture-skills")
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("HOME", str(base))
        patch.setenv("USERPROFILE", str(base))
        for task, defaults in skills.TASK_SKILLS.items():
            for source in defaults:
                if source.startswith("skills/"):
                    continue
                name = Path(source).parent.name
                path = base / ".codex/skills" / name / "SKILL.md"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("Test fixture only. " + name)
                if Path(source).is_absolute():
                    patch.setitem(skills.TASK_SKILLS, task, [str(path)])
        image = base / ".codex/skills/.system/imagegen/SKILL.md"
        image.parent.mkdir(parents=True, exist_ok=True)
        image.write_text("Test fixture only. imagegen")
        yield
