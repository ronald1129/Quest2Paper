"""Bounded fixtures for status, qualification, recovery and fresh reproduction."""
from contextlib import nullcontext
from copy import deepcopy
import json
import hashlib
from pathlib import Path
import sys

import pytest

from pipeline.core import PipelineError, file_hash
from pipeline.numerics import (QUALIFICATION_KINDS, execute_qualified_case, merge_receipt,
    qualification_errors, qualify_solver, run_qualified_cases, scientific_stop,
    status_packet, structured_failure, command_args, _write, clean_workspace)
from pipeline.recovery import checkpoint_progress, failure, issue_identity, progress, schedule_acceptance_repair
from pipeline.reproduction import reproduction_errors, run_reproduction, reproduction_environment


def test_nested_reproduction_uses_its_own_input_output_roots(tmp_path, monkeypatch):
    parent = tmp_path/'outer'; parent.mkdir()
    for key in ('INPUT_ROOT', 'OUTPUT_ROOT', 'TASK_ROOT'):
        monkeypatch.setenv(key, str(parent))
    project=tmp_path/'project'; project.mkdir()
    source=project/'verify.py'
    source.write_text('''import os,json
from pathlib import Path
assert Path(os.environ['INPUT_ROOT']).resolve()==Path.cwd().resolve()
assert Path(os.environ['TASK_ROOT']).resolve()==Path.cwd().resolve()
assert (Path(os.environ['INPUT_ROOT'])/'data.txt').read_text()=='fixture'
(Path(os.environ['OUTPUT_ROOT'])/'result.json').write_text(json.dumps({'value':42}))
''')
    data=project/'data.txt'; data.write_text('fixture')
    spec=project/'spec.json'
    spec.write_text(json.dumps({'schema_version':3,'command':[sys.executable,'verify.py'],
        'code':[{'path':'verify.py','sha256':hashlib.sha256(source.read_bytes()).hexdigest()}],
        'inputs':[{'path':'data.txt','sha256':hashlib.sha256(data.read_bytes()).hexdigest()}],
        'outputs':[{'path':'result.json','expectations':[{'path':'value','expected':42}]}]}))
    result=run_reproduction(project,spec)
    assert result['state']=='PASS'
    assert not list(parent.iterdir())
    assert not (project/'result.json').exists()
    assert not reproduction_errors(project)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def hashed(path, root):
    return {"path": path.relative_to(root).as_posix(), "sha256": file_hash(path)}


def qualification_fixture(root):
    code = root / "solver.py"
    code.write_text("""import json, math, pathlib, sys
n=float(sys.argv[1]); target=pathlib.Path(sys.argv[2])
def solve(steps):
    value=max(1.0,n)
    for _ in range(steps): value=(value+n/value)/2
    return value
if n<0: result={'domain_rejected':True}
else:
    coarse=solve(2); refined=solve(12)
    result={'value':refined,'square':refined*refined,
            'coarse_error':abs(coarse-math.sqrt(n)),
            'refined_error':abs(refined-math.sqrt(n)),
            'residual':abs(refined*refined-n),'converged':abs(refined*refined-n)<1e-10}
target.write_text(json.dumps(result))
""", encoding="utf-8")
    cases = []
    kinds = sorted(QUALIFICATION_KINDS) + ["representative"]
    for index, kind in enumerate(kinds):
        number = -1 if kind == "domain_boundary" else 9 if index == len(kinds)-1 else 4
        expected = {"path": "domain_rejected", "expected": True} if number < 0 else {"path": "value", "expected": number**0.5, "atol": 1e-10}
        case = {"id": str(index), "kind": kind, "command": [sys.executable, "solver.py", str(number), f"result{index}.json"],
            "output": f"result{index}.json", "expectations": [expected]}
        if kind == "fidelity_refinement":
            case["refinement"] = {"coarse_error": "coarse_error", "refined_error": "refined_error", "max_refined_error": 1e-10}
        if kind == "convergence":
            case["convergence"] = {"residual": "residual", "converged": "converged", "tolerance": 1e-10}
        cases.append(case)
    spec = {"schema_version": 3, "solver_id": "fixture-newton", "reviewed_by": "independent-fixture-reviewer",
        "oracle": {"kind": "analytic", "reference": "Positive square root of 4 and 9", "producer_id": "fixture-author"},
        "code": [hashed(code, root)], "inputs": [], "cases": cases}
    return write_json(root / "qualification.json", spec), spec


def reproduction_fixture(root, script=None):
    input_path = write_json(root / "input.json", {"value": 4})
    code = root / "reproduce.py"
    code.write_text(script or "import json,pathlib\nv=json.loads(pathlib.Path('input.json').read_text())\npathlib.Path('output/result.json').write_text(json.dumps({'answer':v['value']*2}))\n", encoding="utf-8")
    spec = {"schema_version": 3, "command": [sys.executable, "reproduce.py"],
        "inputs": [hashed(input_path, root)], "code": [hashed(code, root)],
        "outputs": [{"path": "output/result.json", "expectations": [{"path": "answer", "expected": 8, "atol": 1e-12}]}]}
    return write_json(root / "reproduction.json", spec), spec


def test_artifact_receipt_cannot_hide_scientific_failure():
    packet = status_packet("SUSPEND", "SUCCEEDED", "VERIFIED")
    archived = merge_receipt(packet, {"status": "ARCHIVE_VERIFIED", "scientific": {"status": "COMPLETE"}})
    assert archived["scientific"]["status"] == "SUSPEND"
    assert archived["artifact"]["receipt"]["status"] == "ARCHIVE_VERIFIED"
    assert scientific_stop(archived)
    failed_archive = merge_receipt(status_packet("COMPLETE", "SUCCEEDED", "PENDING"), {"artifact_status": "FAILED"})
    assert scientific_stop(failed_archive)
    assert failed_archive["scientific"]["status"] == "COMPLETE"


def test_failures_preserve_solver_state_and_nonfinite_diagnostic():
    exc = RuntimeError("LINE_SEARCH_FAILED")
    exc.diagnostics = {"iteration": 17, "gradient": float("nan"), "tolerance": 1e-8, "last_state": [1, 2]}
    result = structured_failure(exc)
    assert result["iteration"] == 17
    assert result["diagnostics"]["gradient"]["nonfinite"] == "nan"
    assert result["diagnostics"]["gradient"]["type"] == "float"
    assert result["last_state"] == [1, 2]
    assert "LINE_SEARCH_FAILED" in result["traceback"]


def test_nonfinite_float_subclasses_survive_strict_json_preservation(tmp_path):
    class DiagnosticFloat(float):
        pass
    path = tmp_path / "failure.json"
    _write(path, {"diagnostics": [DiagnosticFloat("nan"), DiagnosticFloat("inf"), float("-inf")]})
    record = json.loads(path.read_text())
    assert [x["nonfinite"] for x in record["diagnostics"]] == ["nan", "inf", "-inf"]
    assert all(x["reason"] == "Non-finite numerical diagnostic" for x in record["diagnostics"])


def test_compact_execution_paths_and_exclusive_atomic_temporary_files(tmp_path, monkeypatch):
    # Exercise the length-sensitive names without executing a numerical case.
    from pipeline import numerics
    class Identity:
        hex = "1" * 32
    identities = iter([Identity(), Identity()])
    monkeypatch.setattr(numerics.uuid, "uuid4", lambda: next(identities))
    work = clean_workspace(tmp_path, [], "qualification")
    assert work.relative_to(tmp_path).as_posix() == ".runtime/q/1111111111111111/work"
    with pytest.raises(FileExistsError):
        clean_workspace(tmp_path, [], "qualification")
    class NextIdentity:
        def __init__(self, character): self.hex = character * 32
    monkeypatch.setattr(numerics.uuid, "uuid4", iter([NextIdentity("a"), NextIdentity("b")]).__next__)
    occupied = work / ".w-aaaaaaaaaaaaaaaa.tmp"
    occupied.write_text("Existing temporary evidence")
    destination = work / ("long-report-name-" + "x" * 30 + ".json")
    _write(destination, {"state": "PRESERVED"})
    assert occupied.read_text() == "Existing temporary evidence"
    assert json.loads(destination.read_text())["state"] == "PRESERVED"
    assert not (work / ".w-bbbbbbbbbbbbbbbb.tmp").exists()


@pytest.mark.parametrize("argument", ["../main.tex", "../references.bib", "../data", "--output=../build",
    "-output-directory=../build", r"..\plain", r"--source=C:\external\main.tex", "--input=/external/paper.tex"])
def test_command_boundary_rejects_every_extension_and_embedded_path(tmp_path, argument):
    with pytest.raises(PipelineError, match="traverses|external"):
        command_args([sys.executable, argument], tmp_path)
    assert command_args(["pdflatex", "main.tex", "-output-directory=build"], tmp_path)


def test_reproduction_deterministic_controls_are_recorded(tmp_path):
    environment, controls = reproduction_environment(tmp_path, {"seed": 42, "source_date_epoch": 1700000000})
    assert controls["SOURCE_DATE_EPOCH"] == "1700000000"
    assert controls["PYTHONHASHSEED"] == "42"
    assert controls["TZ"] == "UTC"
    assert environment["FORCE_SOURCE_DATE"] == "1"
    with pytest.raises(PipelineError, match="Unsupported"):
        reproduction_environment(tmp_path, {"environment": {"PATH": "unreviewed"}})


def test_qualification_gates_expensive_solver_and_stops_parent(tmp_path):
    calls = []
    with pytest.raises(PipelineError, match="qualification gate"):
        execute_qualified_case(lambda: calls.append(1), project=tmp_path, case_id="unqualified")
    assert calls == []
    spec, _ = qualification_fixture(tmp_path)
    assert qualify_solver(tmp_path, spec)["state"] == "PASS"
    assert qualification_errors(tmp_path) == []
    def operation(case):
        calls.append(case)
        if case == 1:
            raise RuntimeError("CENTER_ITERATION_BUDGET")
        return case
    results = run_qualified_cases([0, 1, 2], operation, project=tmp_path, preserve=lambda packet: {"status": "ARCHIVE_VERIFIED"})
    assert calls == [0, 1]
    assert results[-1]["scientific"]["status"] == "SUSPEND"
    def mutating_archive(packet):
        packet["scientific"]["status"] = "COMPLETE"
        packet["computational"]["status"] = "SUCCEEDED"
        return {"status": "ARCHIVE_VERIFIED"}
    failed = run_qualified_cases([1, 2], operation, project=tmp_path, preserve=mutating_archive)
    assert len(failed) == 1 and failed[0]["scientific"]["status"] == "SUSPEND"


def test_qualification_rejects_missing_cases_and_changed_code(tmp_path):
    spec_path, spec = qualification_fixture(tmp_path)
    spec["cases"] = [x for x in spec["cases"] if x["kind"] != "domain_boundary"]
    write_json(spec_path, spec)
    with pytest.raises(PipelineError, match="cover oracle"):
        qualify_solver(tmp_path, spec_path)
    spec_path, _ = qualification_fixture(tmp_path)
    qualify_solver(tmp_path, spec_path)
    (tmp_path / "solver.py").write_text("print('changed')")
    assert any("hash mismatch" in x for x in qualification_errors(tmp_path))


def test_legacy_status_and_row_identity_cannot_be_promoted(tmp_path):
    spec, _ = qualification_fixture(tmp_path)
    qualify_solver(tmp_path, spec)
    packet = execute_qualified_case(lambda: {"status": "SUSPEND"}, project=tmp_path, case_id="legacy")
    assert scientific_stop(packet)
    results = run_qualified_cases([{"secret_row": 3}], lambda case: 4, project=tmp_path,
        preserve=lambda packet: {"status": "ARCHIVE_VERIFIED"})
    assert results[0]["case_id"] == "case-0"
    assert "secret_row" not in json.dumps(results)
    def broken_archive(packet):
        raise OSError("Archive disk unavailable")
    failed = run_qualified_cases([1, 2], lambda case: case, project=tmp_path, preserve=broken_archive)
    assert len(failed) == 1 and failed[0]["artifact"]["status"] == "FAILED"
    assert failed[0]["diagnostics"]["preservation_failure"]["type"] == "OSError"


def test_qualification_failed_comparison_preserves_diagnostic_record(tmp_path):
    path, spec = qualification_fixture(tmp_path)
    spec["cases"][0]["expectations"][0]["expected"] = 999
    write_json(path, spec)
    result = qualify_solver(tmp_path, path)
    assert result["state"] == "FAIL"
    record = json.loads(Path(result["record"]).read_text())
    assert record["cases"][0]["checks"][0]["pass"] is False
    assert qualification_errors(tmp_path)


def test_qualification_spec_race_fails_and_preserves_original(tmp_path, monkeypatch):
    from pipeline import numerics
    path, _ = qualification_fixture(tmp_path)
    initial_hash = file_hash(path)
    original_run = numerics.subprocess.run
    calls = []
    def racing_run(*args, **kwargs):
        result = original_run(*args, **kwargs)
        calls.append(1)
        path.write_text('{"changed_after_dispatch":true}')
        return result
    monkeypatch.setattr(numerics.subprocess, "run", racing_run)
    result = qualify_solver(tmp_path, path)
    record = json.loads(Path(result["record"]).read_text())
    assert result["state"] == "FAIL" and len(calls) == 1
    assert record["spec_sha256"] == initial_hash
    assert file_hash(tmp_path / record["spec_snapshot"]) == initial_hash
    assert record["spec_after_sha256"] != initial_hash


def test_fresh_reproduction_executes_despite_preexisting_result(tmp_path):
    spec, _ = reproduction_fixture(tmp_path)
    write_json(tmp_path / "output/result.json", {"answer": -123})
    result = run_reproduction(tmp_path, spec)
    assert result["state"] == "PASS"
    assert reproduction_errors(tmp_path) == []
    assert json.loads((tmp_path / "output/result.json").read_text())["answer"] == -123
    record = json.loads(Path(result["record"]).read_text())
    assert record["fresh_workspace"] is True
    assert record["outputs_absent_before"] == ["output/result.json"]
    assert record["executed_output_inventory"][0]["path"] == "output/result.json"
    (tmp_path / "reproduce.py").write_text("print('changed')")
    assert reproduction_errors(tmp_path)


def test_exit_zero_preexisting_output_never_passes(tmp_path):
    spec, _ = reproduction_fixture(tmp_path, "print('No output generated')\n")
    write_json(tmp_path / "output/result.json", {"answer": 8})
    with pytest.raises(PipelineError, match="Fresh reproduction failed"):
        run_reproduction(tmp_path, spec)
    record = json.loads((tmp_path / "output/reproduction_validation.json").read_text())
    assert record["exit_code"] == 0 and record["state"] == "FAIL"
    assert record["outputs"] == []


def test_reproduction_numeric_mismatch_and_input_mutation_fail(tmp_path):
    spec, value = reproduction_fixture(tmp_path)
    value["outputs"][0]["expectations"][0]["expected"] = 9
    write_json(spec, value)
    with pytest.raises(PipelineError, match="Fresh reproduction failed"):
        run_reproduction(tmp_path, spec)
    spec, _ = reproduction_fixture(tmp_path, "import pathlib\npathlib.Path('input.json').write_text('{}')\npathlib.Path('output/result.json').write_text('{\"answer\":8}')\n")
    with pytest.raises(PipelineError, match="Fresh reproduction failed"):
        run_reproduction(tmp_path, spec)
    record = json.loads((tmp_path / "output/reproduction_validation.json").read_text())
    assert record["changed_inputs_or_code"] == ["input.json"]


def test_reproduction_spec_race_is_not_late_rehashed_success(tmp_path, monkeypatch):
    from pipeline import reproduction
    path, _ = reproduction_fixture(tmp_path)
    initial_hash = file_hash(path)
    original_run = reproduction.subprocess.run
    def racing_run(*args, **kwargs):
        result = original_run(*args, **kwargs)
        path.write_text('{"changed_after_dispatch":true}')
        return result
    monkeypatch.setattr(reproduction.subprocess, "run", racing_run)
    with pytest.raises(PipelineError, match="Fresh reproduction failed"):
        run_reproduction(tmp_path, path)
    record = json.loads((tmp_path / "output/reproduction_validation.json").read_text())
    assert record["state"] == "FAIL" and record["spec_changed_during_execution"] is True
    assert record["spec_sha256"] == initial_hash
    assert file_hash(tmp_path / record["spec_snapshot"]) == initial_hash


class Pipe:
    def __init__(self):
        self.m = {"schema_version": 3, "runtime": {}, "status": "RUNNING", "order": ["analysis"],
            "research_budget": {"limits": {"issue_attempts": 3}}, "unresolved_obligations": [],
            "stages": {"analysis": {"state": "RUNNING", "artifact_hash": "abc", "version": 1,
                "artifacts": [], "reviews": [], "certification": None}}}
    def _lock(self): return nullcontext()
    def load(self): return deepcopy(self.m)
    def _save(self, m, event, payload): self.m = deepcopy(m)


def test_stable_issue_attempts_survive_metadata_and_progress():
    pipe = Pipe()
    first = failure(pipe, "analysis", "SOLVER_FAILED at iteration 10", 1)
    before = pipe.load()
    pipe.m["stages"]["analysis"]["version"] += 1
    pipe.m["stages"]["analysis"]["updated_at"] = "later"
    assert not progress(before, pipe.load())
    checkpoint_progress(pipe)
    second = failure(pipe, "analysis", "SOLVER_FAILED at iteration 20", 1)
    assert first["issue_id"] == second["issue_id"]
    assert second["state"] == "RECOVERING"
    checkpoint_progress(pipe)
    final = failure(pipe, "analysis", "SOLVER_FAILED at iteration 30", 1)
    assert final["state"] == "BLOCKED"
    assert pipe.m["stages"]["analysis"]["state"] == "BLOCKED"
    assert len(pipe.m["unresolved_obligations"]) == 1
    assert pipe.m["runtime"]["issues"][first["issue_id"]]["attempts"] == 3


def test_changed_evidence_does_not_replenish_cumulative_issue_budget():
    pipe = Pipe()
    first = failure(pipe, "analysis", {"code": "NO_CONVERGENCE", "component": "center", "iteration": 10}, 0)
    pipe.m["stages"]["analysis"]["artifact_hash"] = "def"
    checkpoint_progress(pipe)
    assert pipe.m["runtime"]["recovery"] is None
    next_failure = failure(pipe, "analysis", {"code": "NO_CONVERGENCE", "component": "center", "iteration": 20}, 0)
    assert next_failure["attempts"] == 2 and next_failure["issue_id"] == first["issue_id"]


def test_acceptance_block_is_durable():
    pipe = Pipe()
    result = schedule_acceptance_repair(pipe, ["analysis: frozen configuration changed"])
    assert result["state"] == "BLOCKED"
    assert pipe.m["status"] == "BLOCKED"
    assert pipe.m["stages"]["analysis"]["state"] == "BLOCKED"
