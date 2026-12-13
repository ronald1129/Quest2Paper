"""Native Codex routing. External/API execution is retired in this installation."""
from dataclasses import dataclass
import hashlib
import json
from .core import PipelineError

RETIRED_MESSAGE = ("DeepSeek hybrid mode has been removed; this V3 installation is Codex-only. "
    "Historical hybrid runs are read-only. Use the preserved matching installation for historical inspection; "
    "continuation or migration requires explicit authorization. Do not change a frozen provider profile.")

@dataclass(frozen=True)
class WorkerRequest:
    task_id: str
    role: str
    input_hashes: dict
    output_schema: dict
    budget: dict

def profile(value=None):
    if value is None: value = {}
    if not isinstance(value, dict): raise PipelineError("execution_profile must be a mapping")
    if value.get("mode", "native_codex") != "native_codex": raise PipelineError(RETIRED_MESSAGE)
    if set(value) - {"mode"}: raise PipelineError("Codex-only execution_profile accepts mode: native_codex only; remove external provider/tool configuration")
    return {"mode": "native_codex"}

def profile_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

def frozen_profile(m):
    cfg = profile(m.get("execution_profile"))
    if m.get("execution_profile_hash") and m["execution_profile_hash"] != profile_hash(cfg):
        raise PipelineError("Frozen provider profile changed; create a new run")
    return cfg

def ensure_native(m):
    frozen_profile(m)

def route(m, stage, *, kind="worker", role=None, review_number=None):
    ensure_native(m)
    return "codex-native"

def capture_errors(m, task, capture, *, reviewer=False):
    errors=[]
    if not isinstance(capture, dict): return ["Capture must be an object"]
    for key in ("project_id", "run_id"):
        if capture.get(key) != m.get(key): errors.append("Capture belongs to another run: " + key)
    for key in ("task_id","project_id","run_id","stage","actor_id","context_id","native_agent_id"):
        if capture.get(key) != task.get(key): errors.append("Capture identity mismatch: " + key)
    reservation=m.get("research_budget",{}).get("calls",{}).get(task.get("task_id"),{})
    kind=reservation.get("kind","worker")
    expected=route(m,task.get("stage"),kind=kind,role=task.get("role"),review_number=task.get("review_number"))
    assignment=m.get("provider_assignments",{}).get(task.get("task_id"))
    if assignment and (assignment.get("provider")!=expected or assignment.get("provider")!=capture.get("provider")):
        errors.append("Captured provider disagrees with assigned task")
    provider=capture.get("provider")
    if provider != expected: errors.append("Receipt provider violates frozen task routing")
    if task.get("provider",provider) != provider: errors.append("Receipt/capture provider mismatch")
    if capture.get("tool")!="collaboration.spawn_agent" or not capture.get("spawn_output") or not capture.get("completion_output"):
        errors.append("Original native dispatch and completion evidence required")
    if not capture.get("created_at") or not capture.get("completed_at"):
        errors.append("Dispatch and completion timestamps required")
    if reviewer or kind=="review":
        for key in ("artifact_version","review_packet_hash"):
            if not task.get(key) or capture.get(key)!=task[key]: errors.append("Reviewed packet binding missing: "+key)
    return errors

class NativeCodex:
    name="native-codex"
    def dispatch(self,request):
        return {"state":"HOST_DISPATCH_REQUIRED","provider":self.name,"task_id":request.task_id}

class DisabledExternalWorker:
    def dispatch(self,request):
        raise PipelineError("External/API adapters are disabled; V3 is Codex-only")

def resolve(config=None):
    config=config or {}
    if config.get("provider","native-codex")=="native-codex": return NativeCodex()
    return DisabledExternalWorker()

def readiness(m, *, live=False):
    cfg=frozen_profile(m)
    return {"execution_profile":cfg,"live_check":"NOT_PERFORMED","errors":[],"state":"NATIVE_HOST_REQUIRED"}
