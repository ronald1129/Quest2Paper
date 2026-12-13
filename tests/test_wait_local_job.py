"""Short local integration fixtures. No agent, paper, or network required."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pipeline import budgets


@pytest.fixture
def job(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    manifest = dict(schema_version=3, project_dir=str(tmp_path), control={},
                    execution={"mode":"foreground"})
    budget = budgets.initialize(manifest)
    budget["calls"]["owned"] = dict(kind="worker",stage="analysis_reproducibility",state="RESERVED")
    (run/"manifest.json").write_text(json.dumps(manifest))
    return [sys.executable,"-B",str(ROOT/"scripts/wait_local_job.py"),
            "--run",str(run),"--task","owned"],run


def launch(cmd,code,*options):
    return subprocess.Popen([*cmd,"--estimate-seconds","1",*options,"--",
                             sys.executable,"-c",code],stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,text=True)


def finish(p):
    out,err=p.communicate(timeout=12)
    return [json.loads(line) for line in out.splitlines()],err


@pytest.mark.parametrize("rc",[0,17])
def test_early_exit_and_duplicate(job,rc):
    cmd,run=job
    p=launch(cmd,f"raise SystemExit({rc})")
    events,err=finish(p)
    assert events[-1]["exit_code"]==rc and p.returncode==int(bool(rc)),err
    duplicate=launch(cmd,"raise SystemExit(9)")
    finish(duplicate)
    assert duplicate.returncode!=0 and len(list((run/"local-jobs").iterdir()))==1


def test_healthy_extension_and_alert(job):
    cmd,run=job
    code="from pathlib import Path;import time;Path('step.json').write_text('{\"step\":1}');time.sleep(1.45)"
    events,err=finish(launch(cmd,code,"--progress","step.json","--check-seconds","0.35"))
    assert [e["state"] for e in events]==["NEEDS_ATTENTION","EXITED"],err
    log=next(run.glob("local-jobs/*/events.jsonl")).read_text()
    assert '"PROGRESS"' in log


@pytest.mark.parametrize("how",["job","pause","cancel"])
def test_control(job,how):
    cmd,run=job
    grandchild="import time;from pathlib import Path;time.sleep(3);Path('orphan').touch()"
    code=f"import subprocess,sys,time;from pathlib import Path;subprocess.Popen([sys.executable,'-c',{grandchild!r}]);Path('ready').touch();time.sleep(8)"
    p=launch(cmd,code)
    try:
        deadline=time.monotonic()+4
        while not (run.parent/"ready").exists() and time.monotonic()<deadline:
            time.sleep(.05)
        assert (run.parent/"ready").exists()
        requested=time.monotonic()
        if how=="job":
            subprocess.run([*cmd,"--cancel-job"],check=True,capture_output=True)
        else:
            path=run/"manifest.json"
            m=json.loads(path.read_text())
            m["control"]["paused" if how=="pause" else "cancelled"]=True
            temp=path.with_suffix(".tmp")
            temp.write_text(json.dumps(m))
            os.replace(temp,path)
        events,err=finish(p)
        assert time.monotonic()-requested<3 and events[-1]["exit_code"]!=0
        time.sleep(3)
        assert not (run.parent/"orphan").exists()
        assert p.returncode==2 and events[-1]["state"]==("PAUSED" if how=="pause" else "CANCELLED"),err
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
