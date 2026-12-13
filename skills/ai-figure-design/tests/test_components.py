"""Disposable component fixtures, never native-model or manuscript execution."""
import json
from pathlib import Path
import sys
import tempfile
import struct
import unittest
import zlib

sys.dont_write_bytecode = True

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from figure_state import Run, digest, DESIGN_CHECKS, install_agents, SKILL
from check_json import validate as check_schema
from validate_exports import validate as validate_exports, bundle_hash

class ComponentTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve() / "paper"
        self.root.mkdir()
        self.paper = Path(self.tmp.name) / "input.pdf"
        self.paper.write_bytes(b"synthetic source fixture, not a manuscript")
        self.run = Run(self.root)
        self.state = self.run.initialize(self.paper)
        for name in ("scientific_packet.json", "selected_composition.json", "style_spec.json", "labels.json"):
            (self.run.base / "planning" / name).write_text(json.dumps({"project_id": self.state["project_id"], "run_id": self.state["run_id"]}))
        self.prompt = self.run.base / "prompts" / "g01.md"
        self.prompt.write_text("synthetic component prompt")
        self.design()

    def tearDown(self):
        self.tmp.cleanup()

    def design(self):
        report = {"project_id": self.state["project_id"], "run_id": self.state["run_id"],
                  "producer_id": "planner", "producer_context_id": "planner-context", "reviewer_id": "design-checker",
                  "context_id": "design-check-context", "prompt_sha256": digest(self.prompt),
                  "checks": {key: {"pass": True, "evidence": "SYNTHETIC FIXTURE ONLY"} for key in DESIGN_CHECKS}}
        (self.run.base / "planning" / "design_check.json").write_text(json.dumps(report))

    def candidate(self):
        reservation = self.run.reserve("initial", self.prompt, [])
        image = self.run.base / "inputs" / "fixture.png"
        image.write_bytes(b"not an actual image; state component fixture only")
        receipt = self.run.base / "prompts" / (reservation["id"] + ".receipt.json")
        receipt.write_text(json.dumps({"project_id": self.state["project_id"], "run_id": self.state["run_id"],
                                      "reservation_id": reservation["id"], "prompt_sha256": digest(self.prompt),
                                      "tool": "native_image_generation", "tool_call_evidence": "SYNTHETIC COMPONENT FIXTURE ONLY",
                                      "renderer_reference_hashes": [], "actual_request": {"prompt": self.prompt.read_text()},
                                      "source_output": "SYNTHETIC FIXTURE", "copied_image_sha256": digest(image)}))
        return self.run.submit(reservation["id"], image, "producer", "producer-context", receipt)

    def report(self, role, sha, verdict="PASS", reviewer=None, context=None):
        value = {"project_id": self.state["project_id"], "run_id": self.state["run_id"], "artifact_sha256": sha,
                 "reviewer_id": reviewer or role + "-reviewer", "context_id": context or role + "-context",
                 "verdict": verdict, "evidence": "SYNTHETIC FIXTURE, NOT NATIVE REVIEW", "defects": [], "role": role}
        p = self.run.base / "reviews" / (role + ".fixture.json")
        p.write_text(json.dumps(value))
        return p

    def accepted(self):
        candidate = self.candidate()
        for role in ("science", "clarity", "visual"):
            self.run.review(self.report(role, candidate["sha256"]))
        self.run.review(self.report("certificate", candidate["sha256"]), certification=True)
        return candidate

    def test_reinitialize_preserves_identity_and_budget(self):
        self.run.reserve("initial", self.prompt, [])
        same = self.run.initialize(self.paper)
        self.assertEqual(same["run_id"], self.state["run_id"])
        self.assertEqual(len(same["reservations"]), 1)

    def test_foreign_scientific_packet_rejected(self):
        path = self.run.base / "planning" / "scientific_packet.json"
        obj = json.loads(path.read_text()); obj["project_id"] = "foreign-project"
        path.write_text(json.dumps(obj))
        with self.assertRaises(ValueError): self.run.reserve("initial", self.prompt, [])

    @unittest.skipUnless(SKILL.parent.name == "skills", "Installed skill-root boundary applies after installation")
    def test_other_installed_skill_project_rejected(self):
        with self.assertRaises(ValueError): Run(SKILL.parent / "other-skill" / "paper-output")

    def test_incomplete_generation_receipt_rejected(self):
        reservation = self.run.reserve("initial", self.prompt, [])
        image = self.run.base / "inputs" / "fixture.png"; image.write_bytes(b"fixture")
        receipt = self.run.base / "prompts" / "incomplete.json"
        receipt.write_text(json.dumps({"project_id": self.state["project_id"], "run_id": self.state["run_id"]}))
        with self.assertRaises(ValueError): self.run.submit(reservation["id"], image, "producer", "context", receipt)

    def test_generation_budget_survives_restart(self):
        for _ in range(4): self.run.reserve("initial", self.prompt, [])
        with self.assertRaises(ValueError): Run(self.root).reserve("initial", self.prompt, [])

    def test_failed_attempt_is_not_refunded(self):
        r = self.run.reserve("initial", self.prompt, [])
        self.run.fail_reservation(r["id"], "fixture service failure")
        self.assertEqual(len(self.run.load()["reservations"]), 1)

    def test_revised_brief_required(self):
        with self.assertRaises(ValueError): self.run.reserve("revised", self.prompt, [])

    def test_path_escape_rejected(self):
        outside = Path(self.tmp.name) / "outside.md"; outside.write_text("outside")
        with self.assertRaises(ValueError): self.run.reserve("initial", outside, [])

    def test_duplicate_lock(self):
        with self.run.locked():
            with self.assertRaises(ValueError): self.run.reserve("initial", self.prompt, [])

    def test_missing_design_check_rejected(self):
        (self.run.base / "planning" / "design_check.json").unlink()
        with self.assertRaises(ValueError): self.run.reserve("initial", self.prompt, [])

    def test_producer_cannot_review(self):
        c = self.candidate()
        with self.assertRaises(ValueError): self.run.review(self.report("science", c["sha256"], reviewer="producer"))

    def test_cross_project_review_rejected(self):
        c = self.candidate(); p = self.report("science", c["sha256"])
        obj = json.loads(p.read_text()); obj["project_id"] = "other-project"; p.write_text(json.dumps(obj))
        with self.assertRaises(ValueError): self.run.review(p)

    def test_stale_review_rejected(self):
        self.candidate()
        with self.assertRaises(ValueError): self.run.review(self.report("science", "0" * 64))

    def test_current_reviews_and_certification_accept(self):
        c = self.accepted()
        self.assertEqual(self.run.validate()["current"], c["sha256"])
        self.assertEqual(self.run.handoff()["status"], "RASTER_CERTIFIED_REDRAW_PENDING")

    def test_certifier_must_be_distinct(self):
        c = self.candidate()
        for role in ("science", "clarity", "visual"): self.run.review(self.report(role, c["sha256"]))
        with self.assertRaises(ValueError): self.run.review(self.report("certificate", c["sha256"], reviewer="science-reviewer"), certification=True)

    def test_dependency_change_invalidates_approval(self):
        self.accepted()
        (self.run.base / "planning" / "scientific_packet.json").write_text('{"changed":true}')
        with self.assertRaises(ValueError): self.run.validate()

    def test_later_failure_supersedes_pass(self):
        c = self.accepted()
        self.run.review(self.report("science", c["sha256"], "FAIL"))
        with self.assertRaises(ValueError): self.run.validate()

    def test_immutable_hash_detects_artifact_tampering(self):
        c = self.accepted()
        (self.root / c["path"]).write_bytes(b"changed")
        with self.assertRaises(ValueError): self.run.validate()

    def test_three_redraw_attempts_per_reference(self):
        c = self.accepted()
        for _ in range(3): self.run.reserve_redraw(c["sha256"])
        with self.assertRaises(ValueError): Run(self.root).reserve_redraw(c["sha256"])

    def test_custom_agent_not_overwritten(self):
        installed = install_agents(self.root)
        p = Path(installed["installed"][0]); p.write_text("custom definition")
        with self.assertRaises(ValueError): install_agents(self.root)
        self.assertEqual(p.read_text(), "custom definition")

    def test_schema_type_required_and_hash(self):
        schema = json.loads((Path(__file__).resolve().parents[1] / "schemas" / "review-report.schema.json").read_text())
        self.assertTrue(check_schema({}, schema))
        obj = json.loads(self.report("science", "a" * 64).read_text())
        self.assertFalse(check_schema(obj, schema))
        obj["artifact_sha256"] = "bad"; self.assertTrue(check_schema(obj, schema))

    def export_fixture(self):
        raster = self.accepted()
        base = self.run.base / "redraw"
        files = {
            "svg": ('fixture.svg', b'<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="10mm"><text x="1" y="5">Fixture</text><path d="M0 0L1 1"/></svg>'),
            "pdf": ('fixture.pdf', b'%PDF-1.4\n1 0 obj << /Type /Page >> endobj\n%%EOF\n'),
            "source": ('fixture.py', b'# COMPONENT FIXTURE ONLY\n'),
            "regeneration": ('regenerate.md', b'Synthetic component fixture; not actual scientific artwork.\n')}
        def chunk(kind, data):
            return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
        png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 120, 120, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress((b'\0' + b'\xff' * 360) * 120)) + chunk(b'IEND', b'')
        files['png'] = ('fixture.png', png)
        exports = {}
        for key, (name, data) in files.items():
            p = base / name; p.write_bytes(data)
            exports[key] = {'path': str(p.relative_to(self.root)), 'sha256': digest(p)}
        dims = {'width': 10, 'height': 10}
        hashed = bundle_hash(exports, dims, raster['sha256'])
        reviews = []
        for role in ('science', 'clarity', 'visual'):
            p = self.report(role, hashed)
            reviews.append({'path': str(p.relative_to(self.root)), 'sha256': digest(p)})
        cert = self.report('certification', hashed)
        inspection = base / 'inspection.json'; inspection.write_text(json.dumps({'project_id': self.state['project_id'], 'run_id': self.state['run_id'], 'artifact_sha256': hashed, 'evidence': 'SYNTHETIC VALIDATOR FIXTURE; not native font/pixel evidence'}))
        evidence = {'path': str(inspection.relative_to(self.root)), 'sha256': digest(inspection), 'evidence': 'SYNTHETIC'}
        manifest = {'project_id': self.state['project_id'], 'run_id': self.state['run_id'], 'parent_raster_sha256': raster['sha256'], 'exports': exports, 'dimensions_mm': dims,
                    'producer_id': 'artist', 'context_id': 'artist-context', 'bundle_sha256': hashed, 'reviews': reviews,
                    'certification': {'path': str(cert.relative_to(self.root)), 'sha256': digest(cert)},
                    'visual_inspection': evidence, 'font_embedding_inspection': evidence, 'pdf_dimensions_inspection': evidence}
        path = base / 'export_manifest.json'; path.write_text(json.dumps(manifest))
        return path, manifest

    def test_export_acceptance_component_fixture(self):
        p, _ = self.export_fixture()
        self.assertEqual(validate_exports(self.root, p)['status'], 'EDITABLE_BUNDLE_ACCEPTED')

    def test_export_stale_inspection_rejected(self):
        p, obj = self.export_fixture()
        inspection = self.root / obj['visual_inspection']['path']
        report = json.loads(inspection.read_text()); report['artifact_sha256'] = '0' * 64
        inspection.write_text(json.dumps(report))
        for key in ('visual_inspection', 'font_embedding_inspection', 'pdf_dimensions_inspection'):
            obj[key]['sha256'] = digest(inspection)
        p.write_text(json.dumps(obj))
        with self.assertRaises(ValueError): validate_exports(self.root, p)

    def test_prompt_newline_portability(self):
        for original in (b'purpose\nobjects\n', b'purpose\r\nobjects\r\n', b'purpose\robjects\r'):
            for normalized in (False, True):
                with self.subTest(original=original, normalized=normalized):
                    self.prompt.write_bytes(original); self.design()
                    reservation = self.run.reserve('initial' if len(self.run.load()['reservations']) < 4 else 'revised', self.prompt, [])
                    image = self.run.base / 'inputs' / 'newline.png'; image.write_bytes(reservation['id'].encode())
                    prompt = self.prompt.read_text() if normalized else original.decode('utf-8')
                    receipt = self.run.base / 'prompts' / 'newline.receipt.json'
                    receipt.write_text(json.dumps({'project_id': self.state['project_id'], 'run_id': self.state['run_id'], 'reservation_id': reservation['id'], 'prompt_sha256': digest(self.prompt), 'tool': 'native_image_generation', 'tool_call_evidence': 'SYNTHETIC', 'renderer_reference_hashes': [], 'actual_request': {'prompt': prompt}, 'source_output': 'SYNTHETIC', 'copied_image_sha256': digest(image)}))
                    artifact = self.run.submit(reservation['id'], image, 'producer', 'context', receipt)
                    self.assertEqual(artifact['prompt_newlines_normalized'], prompt != original.decode('utf-8'))
                    (self.run.base / 'planning' / 'revised_brief.md').write_text('SYNTHETIC')

    def test_prompt_substantive_change_rejected(self):
        reservation = self.run.reserve('initial', self.prompt, [])
        image = self.run.base / 'inputs' / 'edited.png'; image.write_bytes(b'fixture')
        receipt = self.run.base / 'prompts' / 'edited.receipt.json'
        receipt.write_text(json.dumps({'project_id': self.state['project_id'], 'run_id': self.state['run_id'], 'reservation_id': reservation['id'], 'prompt_sha256': digest(self.prompt), 'tool': 'native_image_generation', 'tool_call_evidence': 'SYNTHETIC', 'renderer_reference_hashes': [], 'actual_request': {'prompt': self.prompt.read_text() + ' extra'}, 'source_output': 'SYNTHETIC', 'copied_image_sha256': digest(image)}))
        with self.assertRaises(ValueError): self.run.submit(reservation['id'], image, 'producer', 'context', receipt)

    def test_export_dimensions_invalidate_review_hash(self):
        p, obj = self.export_fixture(); obj['dimensions_mm']['width'] = 11; p.write_text(json.dumps(obj))
        with self.assertRaises(ValueError): validate_exports(self.root, p)

    def test_export_parent_screenshot_rejected(self):
        p, obj = self.export_fixture()
        svg = self.root / obj['exports']['svg']['path']
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10mm" height="10mm"><image href="data:image/png;base64,AAAA"/><text x="1" y="5">Label</text></svg>')
        obj['exports']['svg']['sha256'] = digest(svg); p.write_text(json.dumps(obj))
        with self.assertRaises(ValueError): validate_exports(self.root, p)

    def test_export_script_rejected(self):
        p, obj = self.export_fixture(); svg = self.root / obj['exports']['svg']['path']
        svg.write_text('<svg width="10mm" height="10mm"><script>bad()</script><text>Fixture</text></svg>')
        obj['exports']['svg']['sha256'] = digest(svg); p.write_text(json.dumps(obj))
        with self.assertRaises(ValueError): validate_exports(self.root, p)

if __name__ == "__main__":
    unittest.main()
