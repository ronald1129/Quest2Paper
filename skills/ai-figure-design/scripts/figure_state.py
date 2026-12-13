"""Project-local graphical-abstract records. Standard library only; no inference API."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import uuid

sys.dont_write_bytecode = True

SKILL = Path(__file__).resolve().parents[1]
ROLES = {"science", "clarity", "visual"}
DESIGN_CHECKS = {"scientific_specificity", "claim_fidelity", "reference_inspection", "object_specification", "relationship_meaning", "label_readability", "composition_hierarchy", "redraw_feasibility"}

def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()

def inside(path, root):
    path, root = Path(path).resolve(), Path(root).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"Path escapes project: {path}")
    return path

def write_json(path, data):
    temp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    temp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(temp, path)

class Run:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.base = self.root / "figures" / "graphical_abstract"
        self.file = self.base / "manifest.json"
        if self.root.is_relative_to(SKILL) or SKILL.is_relative_to(self.root):
            raise ValueError("Project must be separate from installed skill")
        if SKILL.parent.name == "skills" and self.root.is_relative_to(SKILL.parent):
            raise ValueError("Project must be outside every installed skill")
        inside(self.base, self.root)

    @contextlib.contextmanager
    def locked(self):
        self.base.mkdir(parents=True, exist_ok=True)
        lock = inside(self.base / ".state.lock", self.root)
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            raise ValueError("Run lock held; do not start a duplicate mutation")
        try:
            with os.fdopen(fd, "w") as stream:
                stream.write(str(os.getpid()))
            yield
        finally:
            lock.unlink(missing_ok=True)

    def load(self):
        inside(self.file, self.root)
        state = json.loads(self.file.read_text(encoding="utf-8"))
        if state["project_root"] != str(self.root):
            raise ValueError("Project identity/root mismatch")
        return state

    def save(self, state):
        inside(self.file, self.root)
        write_json(self.file, state)

    def identify(self, report, state):
        for key in ("project_id", "run_id"):
            if report.get(key) != state[key]:
                raise ValueError(f"Report {key} mismatch")

    def initialize(self, paper, config=None):
        with self.locked():
            if self.file.exists():
                state = self.load()
                if digest(paper) != state["source_paper"]["sha256"]:
                    raise ValueError("Existing run belongs to another source version")
                return state
            settings = json.loads(inside(config, self.root).read_text(encoding="utf-8")) if config else {}
            project_identity = inside(self.root / ".ai-figure-project.json", self.root)
            if project_identity.exists():
                project_id = json.loads(project_identity.read_text())["project_id"]
            else:
                project_id = settings.get("project_id", str(uuid.uuid4()))
                write_json(project_identity, {"project_id": project_id})
            if settings.get("project_id", project_id) != project_id:
                raise ValueError("Configuration project identity mismatch")
            for name in ("inputs", "references", "planning", "prompts", "candidates", "reviews", "approved", "redraw"):
                inside(self.base / name, self.root).mkdir(exist_ok=True)
            source = inside(self.base / "inputs" / ("paper" + Path(paper).suffix), self.root)
            shutil.copy2(paper, source)
            state = {"schema_version": 1, "project_id": project_id, "run_id": settings.get("run_id", str(uuid.uuid4())),
                     "project_root": str(self.root), "source_paper": {"path": str(source.relative_to(self.root)), "sha256": digest(source)},
                     "budgets": {"initial": 4, "revised": 4}, "reservations": [], "artifacts": {},
                     "current": None, "reviews": [], "certifications": [], "status": "INITIALIZED"}
            state["configuration"] = settings
            state["skill_sha256"] = digest(SKILL / "SKILL.md")
            self.save(state)
            return state

    def reserve(self, phase, prompt, references):
        with self.locked():
            state = self.load()
            if phase not in state["budgets"]:
                raise ValueError("Unknown generation phase")
            if sum(r["phase"] == phase for r in state["reservations"]) >= state["budgets"][phase]:
                raise ValueError("Generation budget exhausted; record blocker")
            p = inside(prompt, self.root)
            check = self.base / "planning" / "design_check.json"
            if not check.is_file():
                raise ValueError("Pre-generation design check required")
            checked = json.loads(check.read_text(encoding="utf-8"))
            self.identify(checked, state)
            if checked.get("prompt_sha256") != digest(p):
                raise ValueError("Design check belongs to another prompt")
            checks = checked.get("checks", {})
            if set(checks) != DESIGN_CHECKS or any(not isinstance(v, dict) or v.get("pass") is not True or not v.get("evidence") for v in checks.values()):
                raise ValueError("Every pre-generation check needs passing evidence")
            if checked.get("reviewer_id") == checked.get("producer_id") or checked.get("context_id") == checked.get("producer_context_id"):
                raise ValueError("Design checker must be independent")
            for key in ("reviewer_id", "producer_id", "context_id", "producer_context_id"):
                if not checked.get(key):
                    raise ValueError("Design check missing context/identity")
            if phase == "revised" and not (self.base / "planning" / "revised_brief.md").is_file():
                raise ValueError("Revised phase needs a recorded revised brief")
            record = {"id": str(uuid.uuid4()), "phase": phase, "prompt_path": str(p.relative_to(self.root)),
                      "prompt_sha256": digest(p), "design_check_sha256": digest(check), "references": [], "status": "RESERVED"}
            snapshot = inside(self.base / "prompts" / (record["id"] + ".design-check.json"), self.root)
            shutil.copy2(check, snapshot)
            record["design_check_path"] = str(snapshot.relative_to(self.root))
            record["dependencies"] = []
            for name in ("scientific_packet.json", "selected_composition.json", "style_spec.json", "labels.json"):
                dependency = inside(self.base / "planning" / name, self.root)
                self.identify(json.loads(dependency.read_text(encoding="utf-8")), state)
                record["dependencies"].append({"path": str(dependency.relative_to(self.root)), "sha256": digest(dependency)})
            for ref in references:
                r = inside(ref, self.root)
                record["references"].append({"path": str(r.relative_to(self.root)), "sha256": digest(r)})
            state["reservations"].append(record)
            self.save(state)
            return record

    def fail_reservation(self, reservation, diagnosis):
        with self.locked():
            state = self.load()
            record = next((r for r in state["reservations"] if r["id"] == reservation), None)
            if not record or record["status"] != "RESERVED" or not diagnosis.strip():
                raise ValueError("Unconsumed reservation and diagnosis required")
            record.update(status="FAILED", diagnosis=diagnosis)
            self.save(state)
            return record

    def reserve_redraw(self, reference_hash):
        with self.locked():
            state = self.validate()
            if reference_hash != state["current"]:
                raise ValueError("Redraw must use currently certified reference")
            attempts = state.setdefault("redraw_reservations", [])
            if sum(r["reference_sha256"] == reference_hash for r in attempts) >= 3:
                raise ValueError("Three reconstruction attempts per reference exhausted")
            attempt = {"id": str(uuid.uuid4()), "reference_sha256": reference_hash, "status": "RESERVED"}
            attempts.append(attempt)
            self.save(state)
            return attempt

    def submit(self, reservation, image, producer_id, context_id, receipt):
        with self.locked():
            state = self.load()
            record = next((r for r in state["reservations"] if r["id"] == reservation), None)
            if not record or record["status"] != "RESERVED":
                raise ValueError("Missing or already consumed reservation")
            if digest(inside(self.root / record["prompt_path"], self.root)) != record["prompt_sha256"]:
                raise ValueError("Reserved prompt changed")
            if digest(inside(self.root / record["design_check_path"], self.root)) != record["design_check_sha256"]:
                raise ValueError("Reserved design check changed")
            for ref in record["references"]:
                if digest(inside(self.root / ref["path"], self.root)) != ref["sha256"]:
                    raise ValueError("Reserved reference changed")
            for dep in record["dependencies"]:
                if digest(inside(self.root / dep["path"], self.root)) != dep["sha256"]:
                    raise ValueError("Scientific/design dependencies changed after reservation")
            tool_receipt = inside(receipt, self.root)
            evidence = json.loads(tool_receipt.read_text(encoding="utf-8"))
            self.identify(evidence, state)
            from check_json import validate as validate_contract
            schema = json.loads((SKILL / "schemas" / "generation-record.schema.json").read_text(encoding="utf-8"))
            errors = validate_contract(evidence, schema)
            if errors:
                raise ValueError("Incomplete generation record: " + "; ".join(errors))
            actual_prompt = evidence["actual_request"].get("prompt")
            reserved_prompt = (self.root / record["prompt_path"]).read_bytes().decode("utf-8")
            normalize_newlines = lambda text: text.replace("\r\n", "\n").replace("\r", "\n")
            if not isinstance(actual_prompt, str) or normalize_newlines(actual_prompt) != normalize_newlines(reserved_prompt):
                raise ValueError("Actual native prompt differs from reserved prompt")
            actual_prompt_hash = hashlib.sha256(actual_prompt.encode("utf-8")).hexdigest()
            if evidence.get("actual_request_prompt_sha256", actual_prompt_hash) != actual_prompt_hash:
                raise ValueError("Actual native prompt hash mismatch")
            if evidence.get("reservation_id") != reservation or evidence.get("prompt_sha256") != record["prompt_sha256"] or evidence.get("tool") != "native_image_generation":
                raise ValueError("Native image receipt mismatch")
            if not evidence.get("tool_call_evidence") or evidence.get("renderer_reference_hashes") != [r["sha256"] for r in record["references"]]:
                raise ValueError("Native tool evidence and exact renderer reference list required")
            target = inside(image, self.root)
            image_hash = digest(target)
            if evidence["copied_image_sha256"] != image_hash:
                raise ValueError("Native receipt image hash mismatch")
            if image_hash in state["artifacts"]:
                raise ValueError("Candidate bytes already registered; preserve original version or generate a distinct corrected candidate")
            # Content-addressed copy prevents later candidate replacement from changing approved inputs.
            dest = self.base / "candidates" / (image_hash + target.suffix)
            inside(dest, self.root)
            if not dest.exists():
                shutil.copy2(target, dest)
            artifact = {"path": str(dest.relative_to(self.root)), "sha256": image_hash,
                        "producer_id": producer_id, "context_id": context_id, "reservation_id": reservation,
                        "dependencies": record["dependencies"], "receipt_path": str(tool_receipt.relative_to(self.root)), "receipt_sha256": digest(tool_receipt),
                        "actual_request_prompt_sha256": actual_prompt_hash,
                        "prompt_newlines_normalized": actual_prompt != reserved_prompt}
            state["artifacts"][image_hash] = artifact
            state["current"] = image_hash
            state["status"] = "REVIEW_PENDING"
            record["status"] = "SUBMITTED"
            self.save(state)
            return artifact

    def review(self, report_file, certification=False):
        with self.locked():
            state = self.load()
            report_path = inside(report_file, self.root)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.identify(report, state)
            required = ("artifact_sha256", "reviewer_id", "context_id", "verdict", "evidence", "defects")
            if any(key not in report for key in required) or not report["evidence"] or not isinstance(report["defects"], list):
                raise ValueError("Incomplete review report")
            if report["verdict"] not in ("PASS", "FAIL"):
                raise ValueError("Invalid verdict")
            if not isinstance(report["reviewer_id"], str) or not report["reviewer_id"].strip() or not isinstance(report["context_id"], str) or not report["context_id"].strip():
                raise ValueError("Real reviewer identity and context required")
            if report["verdict"] == "PASS" and report["defects"]:
                raise ValueError("PASS cannot contain unresolved defects")
            current = state["current"]
            if report["artifact_sha256"] != current:
                raise ValueError("Stale artifact review")
            artifact = state["artifacts"][current]
            if report["reviewer_id"] == artifact["producer_id"] or report["context_id"] == artifact["context_id"]:
                raise ValueError("Producer cannot review own work")
            if certification:
                accepted = self.accepted_reviews(state)
                if len(accepted) != 3 or any(report[k] == r[k] for r in accepted for k in ("reviewer_id", "context_id")):
                    raise ValueError("Certification requires three reviews and a distinct certifier")
                collection = "certifications"
            else:
                if report.get("role") not in ROLES:
                    raise ValueError("Review role must be science, clarity or visual")
                collection = "reviews"
            archived = inside(self.base / "reviews" / (str(uuid.uuid4()) + ".json"), self.root)
            shutil.copy2(report_path, archived)
            state[collection].append({**report, "report_path": str(archived.relative_to(self.root)), "report_sha256": digest(archived)})
            self.save(state)
            return report

    def accepted_reviews(self, state):
        chosen = {}
        for review in state["reviews"]:
            if review["artifact_sha256"] == state["current"]:
                chosen[review["role"]] = review
        reports = list(chosen.values())
        if len(reports) != 3 or any(r["verdict"] != "PASS" or r["defects"] for r in reports):
            return []
        if len({r["reviewer_id"] for r in reports}) != 3 or len({r["context_id"] for r in reports}) != 3:
            return []
        return reports

    def validate(self):
        state = self.load()
        if not state["current"]:
            raise ValueError("No current candidate")
        for artifact in [state["source_paper"], *state["artifacts"].values()]:
            if digest(inside(self.root / artifact["path"], self.root)) != artifact["sha256"]:
                raise ValueError("Artifact integrity failure")
        artifact = state["artifacts"][state["current"]]
        for dependency in artifact["dependencies"]:
            if digest(inside(self.root / dependency["path"], self.root)) != dependency["sha256"]:
                raise ValueError("Current scientific/design dependencies changed; new image/reviews required")
            self.identify(json.loads((self.root / dependency["path"]).read_text(encoding="utf-8")), state)
        if digest(inside(self.root / artifact["receipt_path"], self.root)) != artifact["receipt_sha256"]:
            raise ValueError("Native tool receipt integrity failure")
        for r in state["reviews"] + state["certifications"]:
            if digest(inside(self.root / r["report_path"], self.root)) != r["report_sha256"]:
                raise ValueError("Review report integrity failure")
        if len(self.accepted_reviews(state)) != 3:
            raise ValueError("Three independent current-version PASS reviews required")
        certs = [c for c in state["certifications"] if c["artifact_sha256"] == state["current"]]
        if not certs or certs[-1]["verdict"] != "PASS" or certs[-1]["defects"]:
            raise ValueError("Current independent certification required")
        accepted = self.accepted_reviews(state)
        if any(certs[-1][k] == r[k] for r in accepted for k in ("reviewer_id", "context_id")):
            raise ValueError("Certifier independence changed")
        return state

    def handoff(self):
        with self.locked():
            state = self.validate()
            files = ["planning/scientific_packet.json", "planning/selected_composition.json", "planning/style_spec.json", "planning/labels.json"]
            inputs = []
            for relative in files:
                p = inside(self.base / relative, self.root)
                inputs.append({"path": str(p.relative_to(self.root)), "sha256": digest(p)})
            packet = {"project_id": state["project_id"], "run_id": state["run_id"], "approved_image": state["artifacts"][state["current"]],
                      "inputs": inputs, "output_directory": str((self.base / "redraw").relative_to(self.root)),
                      "required_exports": ["editable SVG", "vector PDF", "PNG >=300 dpi", "regeneration source"],
                      "status": "RASTER_CERTIFIED_REDRAW_PENDING"}
            write_json(inside(self.base / "approved" / "redraw_handoff.json", self.root), packet)
            state["status"] = packet["status"]
            self.save(state)
            return packet

def install_agents(project):
    root = Path(project).resolve()
    Run(root)
    destination = inside(root / ".codex" / "agents", root)
    destination.mkdir(parents=True, exist_ok=True)
    sources = list((SKILL / "agents").glob("afd_*.toml"))
    for p in sources:
        inside(destination / p.name, root)
    conflicts = [str(destination / p.name) for p in sources if (destination / p.name).exists() and digest(p) != digest(destination / p.name)]
    if conflicts:
        raise ValueError("Customized agent definitions preserved: " + ", ".join(conflicts))
    for p in sources:
        shutil.copy2(p, destination / p.name)
    return {"installed": [str(destination / p.name) for p in sources], "native_discovery": "UNVERIFIED until actual spawn"}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init"); init.add_argument("--paper", required=True); init.add_argument("--config")
    reserve = sub.add_parser("reserve"); reserve.add_argument("--phase", choices=["initial", "revised"], default="initial"); reserve.add_argument("--prompt", required=True); reserve.add_argument("--reference", action="append", default=[])
    submit = sub.add_parser("submit"); submit.add_argument("--reservation", required=True); submit.add_argument("--image", required=True); submit.add_argument("--producer-id", required=True); submit.add_argument("--context-id", required=True); submit.add_argument("--receipt", required=True)
    review = sub.add_parser("review"); review.add_argument("--report", required=True); review.add_argument("--certification", action="store_true")
    failed = sub.add_parser("fail-reservation"); failed.add_argument("--reservation", required=True); failed.add_argument("--diagnosis", required=True)
    redraw = sub.add_parser("reserve-redraw"); redraw.add_argument("--reference-hash", required=True)
    for command in ("status", "validate", "handoff", "install-agents", "preflight"):
        sub.add_parser(command)
    args = parser.parse_args()
    try:
        run = Run(args.project)
        if args.command == "init": result = run.initialize(args.paper, args.config)
        elif args.command == "reserve": result = run.reserve(args.phase, args.prompt, args.reference)
        elif args.command == "submit": result = run.submit(args.reservation, args.image, args.producer_id, args.context_id, args.receipt)
        elif args.command == "review": result = run.review(args.report, args.certification)
        elif args.command == "fail-reservation": result = run.fail_reservation(args.reservation, args.diagnosis)
        elif args.command == "reserve-redraw": result = run.reserve_redraw(args.reference_hash)
        elif args.command == "validate": result = run.validate()
        elif args.command == "handoff": result = run.handoff()
        elif args.command == "install-agents": result = install_agents(args.project)
        elif args.command == "preflight":
            state = run.load()
            result = {"source_integrity": digest(inside(run.root / state["source_paper"]["path"], run.root)) == state["source_paper"]["sha256"], "native_image_tool": "UNVERIFIED: coordinator must inspect actual available tools", "native_agent_spawn": "UNVERIFIED until actual delegation", "redraw_skill": "UNVERIFIED: coordinator must inspect selected installation", "renderers": {name: shutil.which(name) for name in ("pdflatex", "inkscape", "python")}}
        else: result = run.load()
        print(json.dumps(result, indent=2))
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as error:
        print(json.dumps({"error": str(error)}), file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
