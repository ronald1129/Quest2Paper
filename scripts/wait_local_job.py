"""Run one already-authorized V3 numerical command in the foreground."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline.budgets import dispatch_check
from pipeline.isolation import contained, validate_roots


def seconds(raw):
    value = float(raw)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("expected positive finite seconds")
    return value


def progress(project, path):
    if path is None:
        return None
    try:
        with contained(project, path, exists=True).open("rb") as stream:
            raw = stream.read(4097)
        if len(raw) <= 4096:
            step = json.loads(raw)["step"]
            if type(step) is int and step >= 0:
                return step
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def launch(argv, project, log):
    if os.name != "nt":
        return subprocess.Popen(argv, cwd=project, stdin=subprocess.DEVNULL, stdout=log,
                                stderr=subprocess.STDOUT, start_new_session=True), None
    from local_job_windows import OwnedJob
    # Gate execution until the kernel owns the entire child tree. Closing the
    # job handle also cleans up the tree if the runner is forcibly interrupted.
    proc = subprocess.Popen([sys.executable, "-B", __file__, "--_child"], cwd=project,
                            stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT)
    group = None
    try:
        group = OwnedJob(int(proc._handle))
        proc.stdin.write(json.dumps(argv).encode())
        proc.stdin.close()
        return proc, group
    except BaseException:
        if group:
            group.close()
        proc.kill()
        proc.wait()
        raise


def stop(proc, group):
    # A descendant may still be alive even when its parent has just exited.
    if group:
        group.terminate()
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    proc.wait(timeout=10)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, type=Path)
    parser.add_argument("--task", required=True, help="current producer reservation ID")
    parser.add_argument("--job", default="main", help="stable job name within this reservation")
    parser.add_argument("--estimate-seconds", type=seconds)
    parser.add_argument("--cancel-job", action="store_true")
    parser.add_argument("--check-seconds", type=seconds, help="first and subsequent progress interval")
    parser.add_argument("--progress", help="project-relative JSON file containing an integer step")
    parser.add_argument("argv", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if not args.cancel_job and (args.estimate_seconds is None or len(args.argv) < 2 or args.argv[0] != "--"):
        parser.error("supply -- followed by the authorized command and its arguments")
    run = args.run.resolve()
    manifest = run / "manifest.json"
    def load():
        return json.loads(manifest.read_bytes())
    m = load()
    project = validate_roots(m["project_dir"], run)
    call = m["research_budget"]["calls"].get(args.task, {})
    if (m.get("schema_version") != 3 or m["execution"].get("mode") != "foreground"
            or call.get("kind") != "worker"
            or call.get("stage") not in ("numerical_qualification","analysis_reproducibility","results_claims")):
        parser.error("requires a V3 foreground numerical producer reservation")
    identity = hashlib.sha256(json.dumps([args.task,args.job]).encode()).hexdigest()
    directory = contained(run, Path("local-jobs") / identity)
    if args.cancel_job:
        if args.argv or not directory.is_dir():
            parser.error("expected an existing job and no command")
        contained(directory,"cancel.request").touch()
        print("Cancellation requested; confirm terminal event before reporting termination.")
        return 0
    dispatch_check(m, [args.task])
    if any(m["control"].get(key) for key in ("paused", "cancelled")):
        parser.error("run is paused or cancelled")
    if args.progress:
        contained(project, args.progress)
    directory.mkdir(parents=True, exist_ok=False)
    def event(state, notify=True, **detail):
        line = json.dumps(dict(state=state,time=time.time(), **detail))
        with (directory / "events.jsonl").open("a", encoding="utf8") as f:
            f.write(line+"\n")
        if notify:
            print(line,flush=True)
    interval = args.check_seconds or args.estimate_seconds + 60
    baseline = progress(project,args.progress)
    last_alert = None
    start = time.monotonic()
    deadline = start + interval
    stamp = None
    with (directory / "child.log").open("xb") as log:
        try:
            proc, group = launch(args.argv[1:], project, log)
        except OSError as exc:
            event("LAUNCH_FAILED", error=str(exc))
            return 1
        try:
            event("STARTED", False, pid=proc.pid, task=args.task, job=args.job)
            while True:
                try:
                    code = proc.wait(timeout=min(1,max(0,deadline-time.monotonic())))
                except subprocess.TimeoutExpired:
                    pass
                else:
                    event("EXITED", exit_code=code, elapsed_seconds=time.monotonic()-start)
                    return 0 if code==0 else 1
                stat = manifest.stat()
                version = (stat.st_mtime_ns,stat.st_size)
                if version != stamp:
                    m = load()
                    stamp = version
                flags = m["control"]
                cancelled = flags.get("cancelled") or (directory/"cancel.request").exists()
                if cancelled or flags.get("paused"):
                    stop(proc, group)
                    event("CANCELLED" if cancelled else "PAUSED",
                          exit_code=proc.returncode)
                    return 2
                dispatch_check(m,[args.task])
                if time.monotonic() >= deadline:
                    step = progress(project,args.progress)
                    healthy = step is not None and step > (baseline if baseline is not None else 0)
                    reason = "progress unavailable" if step is None else "step did not advance"
                    if healthy:
                        event("PROGRESS",False,step=step)
                        last_alert=None
                    elif reason != last_alert:
                        event("NEEDS_ATTENTION",reason=reason,step=step,pid=proc.pid)
                        last_alert=reason
                    if step is not None:
                        baseline=step
                    deadline=time.monotonic()+interval
        except (KeyboardInterrupt, Exception) as exc:
            stop(proc, group)
            event("INTERRUPTED", reason=type(exc).__name__+": "+str(exc),exit_code=proc.returncode)
            return 2
        finally:
            if group:
                group.close()


if __name__=="__main__":
    if sys.argv[1:] == ["--_child"]:
        # stdin is the one-use startup gate, never a shell command.
        argv = json.loads(sys.stdin.buffer.read())
        sys.exit(subprocess.call(argv, stdin=subprocess.DEVNULL))
    sys.exit(main())
