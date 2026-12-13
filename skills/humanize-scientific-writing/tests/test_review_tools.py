import copy
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("review_tools", ROOT / "scripts" / "review_tools.py")
tools = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tools)
FIXTURES = json.loads((ROOT / "tests" / "fixtures.json").read_text(encoding="utf-8"))


class ReviewTests(unittest.TestCase):
    def test_fixture_invariants(self):
        for case in FIXTURES:
            with self.subTest(case=case["id"]):
                result = tools.compare(case["original"], case["revised"], case["protected"])
                self.assertTrue(result["token_checks_passed"], result)
                if case["decision"] == "keep":
                    self.assertEqual(case["original"], case["revised"])
                else:
                    self.assertNotEqual(case["original"], case["revised"])

    def test_numeric_corruption_detected(self):
        case = FIXTURES[1]
        result = tools.compare(case["original"], case["revised"].replace("-0.31", "0.31"))
        self.assertFalse(result["token_checks_passed"])

    def test_assumption_deletion_detected(self):
        case = next(x for x in FIXTURES if x["id"] == "mathematical-assumptions")
        self.assertFalse(tools.compare(case["original"], case["revised"].replace("A is symmetric", "A is general"), case["protected"])["token_checks_passed"])

    def test_latex_corruption_detected(self):
        case = next(x for x in FIXTURES if x["id"] == "latex")
        for old, new in (("Smith2024", "Jones2024"), ("eq:loss", "eq:other"), ("^{n}", "^{m}")):
            with self.subTest(old=old):
                self.assertFalse(tools.compare(case["original"], case["revised"].replace(old, new))["token_checks_passed"])

    def test_interpretation_deletion_detected_when_protected(self):
        case = next(x for x in FIXTURES if x["id"] == "discussion-extrapolation")
        shortened = case["revised"].split(" If ")[0]
        self.assertFalse(tools.compare(case["original"], shortened, case["protected"])["token_checks_passed"])

    def test_token_pass_is_not_semantic_proof(self):
        result = tools.compare("X was associated with Y.", "X caused Y.")
        self.assertTrue(result["token_checks_passed"])
        self.assertTrue(result["semantic_review_required"])

    def test_nonprose_mask_and_offsets(self):
        text = 'delve\n```python\ndelve\n```\n> delve\n`delve` $delve$ \\citep{delve}\n# References\ndelve'
        hits = [x for x in tools.diagnose(text)["lexical_hits"] if x["term"] == "delve"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["start"], 0)
        self.assertEqual(hits[0]["line"], 1)
        self.assertEqual(len(tools.mask(text)), len(text))

    def test_technical_and_fixed_names(self):
        text = "The complex potential is analytic. Robust PCA is the model."
        result = tools.diagnose(text, ["Robust PCA"])
        self.assertTrue(any(x["term"] == "potential" for x in result["lexical_hits"]))
        self.assertTrue(all(x["automatic_replacement"] is False for x in result["lexical_hits"]))
        self.assertFalse(any(x["span"] == "Robust" for x in result["lexical_hits"]))

    def test_anomaly_excluded(self):
        self.assertFalse(any(x["term"] == "captive complexity" for x in tools.diagnose("captive complexity")["lexical_hits"]))

    def test_archive_not_a_trigger_source(self):
        self.assertFalse(any(x["term"] == "aceis" for x in tools.diagnose("aceis")["lexical_hits"]))

    def test_original_source_hashes(self):
        source = ROOT / "references" / "source"
        manifest = tools.load(source / "manifest.json")
        for item in manifest["files"]:
            with self.subTest(file=item["name"]):
                content = (source / item["name"]).read_bytes()
                self.assertEqual(len(content), item["bytes"])
                self.assertEqual(hashlib.sha256(content).hexdigest(), item["sha256"])
        self.assertEqual(len(tools.load(source / "words_catalogue.json")["entries"]), 185)
        self.assertEqual(len(tools.load(source / "patterns_catalogue.json")), 32)
        with (source / "kobak_900_historical_excess_words.csv").open(encoding="utf-8", newline="") as stream:
            self.assertEqual(len(list(csv.DictReader(stream))), 900)

    def test_demo_audit_and_completion(self):
        audit = tools.load(ROOT / "examples" / "demo-audit.json")
        self.assertTrue(tools.check_audit(audit)["valid"])
        for mutate in (lambda x: x["workflow"].pop(),
                       lambda x: x["workflow"].reverse(),
                       lambda x: x["changes"][0].update(evidence_class="AI probability"),
                       lambda x: x["changes"][0].update(scientific_question="Was this causal?")):
            corrupt = copy.deepcopy(audit)
            mutate(corrupt)
            self.assertFalse(tools.check_audit(corrupt)["valid"])

    def test_bad_audit_inputs(self):
        for malformed in (None, [], {}, {"changes": [42]}, {"passes": [None, None, None]}):
            self.assertFalse(tools.check_audit(malformed)["valid"])

    def test_absent_protection_is_reported(self):
        self.assertFalse(tools.compare("Sample text", "Sample text", ["not supplied"])["token_checks_passed"])

    def test_actual_delivery_against_audit(self):
        audit = tools.load(ROOT / "examples" / "demo-audit.json")
        original = (ROOT / "examples" / "demo-original.md").read_text(encoding="utf-8")
        revised = (ROOT / "examples" / "demo-revised.md").read_text(encoding="utf-8")
        self.assertTrue(tools.check_audit(audit, original, revised)["valid"])
        self.assertFalse(tools.check_audit(audit, original, revised.replace("48", "49"))["valid"])
        bad = copy.deepcopy(audit)
        bad["changes"][0]["revised_span"] = "A revision that was never delivered."
        self.assertFalse(tools.check_audit(bad, original, revised)["valid"])

    def test_synthetic_protected_values(self):
        original = "The sample contained 28 observations."
        self.assertTrue(tools.compare(original, original, ["28"])["token_checks_passed"])
        self.assertFalse(tools.compare(original, original.replace("28", "26"), ["28"])["token_checks_passed"])

    def test_quantitative_inventory_preserved(self):
        data = tools.load(ROOT / "references" / "source" / "quantitative_lexical_evidence.json")
        for name, count in (("juzek_21_surface_forms", 21), ("kousha_12_families", 12),
                            ("miletic_80_single_word_contrasts", 80), ("miletic_80_5gram_contrasts", 80),
                            ("reinhart_20_GPT_word_model_pairs", 20)):
            self.assertEqual(len(data[name]), count)
        self.assertEqual({x["direction"] for x in data["miletic_80_single_word_contrasts"]}, {"increase", "decrease"})

    def test_final_verification_and_author_review(self):
        audit = tools.load(ROOT / "examples" / "demo-audit.json")
        audit["verification"]["scientific_fidelity"] = "fail"
        self.assertFalse(tools.check_audit(audit)["valid"])
        audit["verification"]["scientific_fidelity"] = "author_review"
        self.assertFalse(tools.check_audit(audit)["valid"])
        audit["unresolved_issues"] = [{"question": "Confirm the sampling design", "disposition": "Retained pending author review"}]
        self.assertTrue(tools.check_audit(audit)["valid"])

    def test_legacy_audit_compatibility(self):
        audit = tools.load(ROOT / "examples" / "demo-audit.json")
        audit.pop("workflow")
        audit.pop("verification")
        audit["passes"] = [{"name": name, "status": "complete", "rechecked": True} for name in tools.PASSES]
        self.assertTrue(tools.check_audit(audit)["valid"])
        self.assertEqual(tools.check_audit(audit)["audit_format"], "legacy_three_passes")
        audit["workflow"] = [{"name": name, "status": "complete"} for name in tools.STAGES]
        self.assertFalse(tools.check_audit(audit)["valid"])

    def test_editorial_cues_not_empirical(self):
        text = "Here's the thing: studies show robust estimators work."
        result = tools.diagnose(text)
        self.assertEqual({x["id"] for x in result["editorial_cues"]}, {"N01", "N06"})
        self.assertTrue(all(x["evidence_class"] == "editorial_heuristic" and not x["source_ids"] for x in result["editorial_cues"]))
        self.assertFalse(tools.diagnose('`studies show` $studies show$')["editorial_cues"])
        audit = tools.load(ROOT / "examples" / "demo-audit.json")
        audit["changes"][0].update(pattern_ids=["N01"], evidence_class="editorial_heuristic", source_ids=[])
        self.assertTrue(tools.check_audit(audit)["valid"])
        audit["changes"][0].update(evidence_class="measured_tendency", source_ids=["S06"])
        self.assertFalse(tools.check_audit(audit)["valid"])

    def test_combined_scientific_exceptions(self):
        cases = tools.load(ROOT / "tests" / "combined-fixtures.json")
        for case in cases:
            with self.subTest(case=case["id"]):
                self.assertTrue(tools.compare(case["original"], case["revised"], case["protected"])["token_checks_passed"])
                if case["decision"] != "edit":
                    self.assertEqual(case["original"], case["revised"])
                else:
                    self.assertNotEqual(case["original"], case["revised"])
        # A heuristic can locate a valid conclusion without declaring it a defect.
        conclusion = next(c for c in cases if c["id"] == "necessary-conclusion")
        self.assertEqual(tools.diagnose(conclusion["original"])["editorial_cues"][0]["id"], "N10")

    def test_semantic_ledger_is_not_a_literal_lock(self):
        audit = tools.load(ROOT / "examples" / "demo-audit.json")
        original = (ROOT / "examples" / "demo-original.md").read_text(encoding="utf-8")
        revised = (ROOT / "examples" / "demo-revised.md").read_text(encoding="utf-8")
        audit["protected_content"].append({"category": "uncertainty", "span": "This association may reflect unmeasured workload", "commitment": "Keep the possible confounding interpretation", "mode": "semantic"})
        self.assertTrue(tools.check_audit(audit, original, revised)["valid"])
        self.assertTrue(tools.check_audit(audit, original, revised)["semantic_review_required"])
        audit["protected_content"][-1]["span"] = "not in the source"
        self.assertFalse(tools.check_audit(audit, original, revised)["valid"])

    def test_question_must_match_its_issue(self):
        audit = tools.load(ROOT / "examples" / "demo-audit.json")
        audit["changes"][0]["scientific_question"] = "Confirm causal status"
        audit["unresolved_issues"] = [{"question": "Confirm sample size", "disposition": "Retain original"}]
        self.assertFalse(tools.check_audit(audit)["valid"])
        audit["unresolved_issues"][0]["question"] = "Confirm causal status"
        self.assertTrue(tools.check_audit(audit)["valid"])

    def test_malformed_field_values_fail_without_crashing(self):
        audit = tools.load(ROOT / "examples" / "demo-audit.json")
        for mutate in (lambda x: x["changes"][0].update(evidence_class=[]),
                       lambda x: x["protected_content"][0].update(span=42),
                       lambda x: x["protected_content"][0].update(mode="skip"),
                       lambda x: x.update(unresolved_issues=[{}])):
            bad = copy.deepcopy(audit)
            mutate(bad)
            self.assertFalse(tools.check_audit(bad)["valid"])

    def test_replay_detects_unlogged_punctuation(self):
        original = "It is important to note that, in 48 participants, we observed an association."
        revised = "In 48 participants, we observed an association."
        bad = [{"original_span": "It is important to note that", "revised_span": ""}]
        self.assertFalse(tools.replay_changes(original, revised, bad)["patch_coverage_passed"])
        good = [{"original_span": "It is important to note that, in", "revised_span": "In"}]
        self.assertTrue(tools.replay_changes(original, revised, good)["patch_coverage_passed"])

    def test_replay_rejects_ambiguous_overlapping_and_unchanged_edits(self):
        for original, revised, changes in (
            ("A A", "B A", [{"original_span": "A", "revised_span": "B"}]),
            ("ABC", "XYZ", [{"original_span": "AB", "revised_span": "X"}, {"original_span": "BC", "revised_span": "Z"}]),
            ("ABC", "ABC", [{"original_span": "ABC", "revised_span": "ABC"}]),
            ("ABC", "XBC", [])):
            self.assertFalse(tools.replay_changes(original, revised, changes)["patch_coverage_passed"])

    def test_derived_edits_replay_insertions_deletions_and_repeated_spans(self):
        for original, revised in (("A A", "A B"), ("", "new text"), ("ABC", ""),
                                  ("abc\nabc\n", "abc\nXYZ\n"), ("A", "A"),
                                  ("It is important to note that, in 48 participants.", "In 48 participants.")):
            with self.subTest(original=original):
                edits = tools.build_edits(original, revised)
                self.assertTrue(tools.replay_changes(original, revised, edits["changes"])["patch_coverage_passed"])
                self.assertTrue(edits["requires_editorial_reasons"])

    def test_offset_corruption_rejected(self):
        changes = tools.build_edits("A A", "A B")["changes"]
        changes[0]["start"] = 0
        self.assertFalse(tools.replay_changes("A A", "A B", changes)["patch_coverage_passed"])


if __name__ == "__main__":
    unittest.main()
