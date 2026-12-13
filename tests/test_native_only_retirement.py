"""Offline native-routing/retirement checks; no real model or paper invocation."""
import copy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from pipeline.core import Pipeline, PipelineError
from pipeline.providers import profile, profile_hash, frozen_profile, route, resolve, WorkerRequest, capture_errors

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT/'scripts/run_pipeline.py'

def invoke(run, *args):
    return subprocess.run([sys.executable, '-B', str(CLI), '--run', str(run), *map(str,args)],
        capture_output=True, text=True, timeout=30, env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'})

def fixture(tmp_path):
    project=tmp_path/'fixture'; project.mkdir()
    graph=[{'name':'evidence','phase':'science','dependencies':[],'reviews_required':1}]
    pipe=Pipeline.init(project/'runs/check',project,graph,research_options={'direction':'Offline control fixture','visual_abstract':False})
    return pipe, project

def historical_fixture(tmp_path):
    pipe, project=fixture(tmp_path)
    manifest=pipe.load()
    manifest['execution_profile']={'mode':'deepseek_hybrid','deepseek':{'model':'fixture-only'}}
    manifest['execution_profile_hash']=profile_hash(manifest['execution_profile'])
    pipe.manifest_path.write_text(json.dumps(manifest),encoding='utf-8')
    return pipe,project

def all_bytes(root):
    return {p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file()}

@pytest.mark.parametrize('value',[None,{}, {'mode':'native_codex'}])
def test_only_native_profile_accepted(value):
    assert profile(value)=={'mode':'native_codex'}

@pytest.mark.parametrize('value',[{'mode':'deepseek_hybrid'}, {'mode':'other'}, {'deepseek':{}}, {'tools':{}}, [], False, {'mode':'native_codex','deepseek':{'model':'x'}}])
def test_external_or_malformed_profiles_rejected(value):
    with pytest.raises(PipelineError): profile(value)

@pytest.mark.parametrize('stage',['methodology','mathematics','figure_1','visual_abstract_concept','visual_abstract','whole_review_2'])
@pytest.mark.parametrize('kind',['worker','review','coordinator'])
def test_every_task_routes_to_codex(stage,kind):
    assert route({'execution_profile':{'mode':'native_codex'}},stage,kind=kind)=='codex-native'

def test_frozen_profile_tampering_still_rejected():
    with pytest.raises(PipelineError,match='Frozen provider profile changed'):
        frozen_profile({'execution_profile':{'mode':'native_codex'},'execution_profile_hash':'wrong'})

@pytest.mark.parametrize('provider',['deepseek-api','external','local'])
def test_external_resolution_never_returns_client(provider):
    with pytest.raises(PipelineError,match='disabled'):
        resolve({'provider':provider}).dispatch(WorkerRequest('x','writer',{}, {}, {}))

@pytest.mark.parametrize('command',['api-run','coordinate','api-reconcile','host-execute'])
def test_removed_cli_commands_reject_without_any_writes(tmp_path,command):
    run=tmp_path/'nonexistent/run'
    result=invoke(run,command)
    assert result.returncode==2
    assert 'invalid choice' in result.stderr
    assert not run.exists()

def test_bad_profile_cli_init_has_no_project_side_effects(tmp_path):
    project=tmp_path/'project'; project.mkdir()
    config=project/'project.yaml'
    config.write_text('title: offline\nexecution_profile:\n  mode: deepseek_hybrid\n',encoding='utf-8')
    before=all_bytes(project)
    result=invoke(project/'runs/new','init','--project',project,'--config',config)
    assert result.returncode==1 and 'Codex-only' in result.stderr
    assert all_bytes(project)==before
    assert not (project/'runs').exists() and not (project/'.codex').exists()

def test_bad_profile_direct_init_has_no_side_effects(tmp_path):
    project=tmp_path/'project'; project.mkdir()
    with pytest.raises(PipelineError,match='Codex-only'):
        Pipeline.init(project/'runs/new',project,provider_options={'mode':'deepseek_hybrid'})
    assert not list(project.iterdir())

@pytest.mark.parametrize('command',[('continue',),('dispatch','--preview'),('readiness',),('qualify','--spec','never.json'),('reproduce','--spec','never.json'),('provider-check','--live')])
def test_historical_hybrid_cli_is_read_only(tmp_path,command):
    pipe,project=historical_fixture(tmp_path)
    before=all_bytes(project)
    result=invoke(pipe.root,*command)
    assert result.returncode==1 and 'Codex-only' in result.stderr
    assert all_bytes(project)==before

def test_historical_direct_load_and_next_are_read_only(tmp_path):
    pipe,project=historical_fixture(tmp_path)
    before=all_bytes(project)
    assert pipe.load()['execution_profile']['mode']=='deepseek_hybrid'
    result=invoke(pipe.root,'next')
    assert result.returncode==0
    assert all_bytes(project)==before
    with pytest.raises(PipelineError,match='read-only'):
        pipe.mark_blocked('evidence','should never persist')
    assert all_bytes(project)==before

def test_retired_engines_are_not_importable():
    for name in ('deepseek','deepseek_transport','hybrid','api_tools','api_validation','host_execution','container_execution'):
        assert importlib.util.find_spec('pipeline.'+name) is None
    assert not (ROOT/'scripts/with_credentials.py').exists()
    assert not list((ROOT/'paper_input').glob('*deepseek*'))

def test_native_dispatch_needs_no_api_or_docker(tmp_path,monkeypatch):
    from pipeline.foreground import packet
    monkeypatch.delenv('DEEPSEEK_API_KEY',raising=False)
    pipe,project=fixture(tmp_path)
    value=packet(pipe,reserve=False)
    assert value['execution_profile']=={'mode':'native_codex'}
    assert all(t['provider']=='codex-native' for t in value['tasks'])
    assert all('provider_config' not in t and 'tool_config' not in t for t in value['tasks'])
    assert not any('deepseek' in key for key in sys.modules if key.startswith('pipeline.'))

def test_native_receipts_still_require_genuine_host_fields():
    m={'project_id':'p','run_id':'r','execution_profile':{'mode':'native_codex'}}
    task={'task_id':'t','project_id':'p','run_id':'r','stage':'evidence','actor_id':'a','context_id':'c','native_agent_id':'n'}
    capture={**task,'provider':'deepseek-api','tool':'deepseek.chat.completions','created_at':'fixture','completed_at':'fixture'}
    errors=capture_errors(m,task,capture)
    assert any('routing' in e for e in errors)
    assert any('Original native' in e for e in errors)

def test_paper_contract_not_reduced():
    from pipeline.research import build_graph
    from pipeline.submission import new_options
    graph=build_graph(new_options({}))
    names={s['name'] for s in graph}
    assert {f'figure_{i}' for i in range(1,7)} <= names
    assert {f'figure_s{i}' for i in range(1,6)} <= names
    assert {'final_humanization','visual_abstract_concept','visual_abstract','final_audit','submission_package'} <= names
    assert {f'whole_review_{i}' for i in range(1,4)} <= names
