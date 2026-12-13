import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import catalogue_checks as cc


class CatalogueChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.original = self.root / "original.txt"
        self.revised = self.root / "revised.txt"

    def prepare(self, original, revised):
        self.original.write_text(original, encoding="utf-8")
        self.revised.write_text(revised, encoding="utf-8")
        before, after = cc.screen(self.original), cc.screen(self.revised)
        decisions = {side: [{"match_id": c["match_id"], "decision": "retained",
                              "reason": "Appropriate technical use in this fixture."}
                             for c in receipt["candidates"]]
                     for side, receipt in (("before", before), ("after", after))}
        decisions["structural_review"] = {"performed": True,
                                          "scientific_meaning_preserved": True,
                                          "notes": "Checked scope, uncertainty, structure and mathematical meaning."}
        return before, after, decisions

    def check(self, b, a, d):
        return cc.verify(self.original, self.revised, b, a, d)

    def test_technical_hit_may_remain(self):
        text = "A pivotal quantity has a distribution independent of the parameter."
        b, a, d = self.prepare(text, text)
        self.assertIn("pivotal", [x["name"] for x in b["candidates"]])
        self.assertTrue(self.check(b, a, d)["ok"])

    def test_screen_does_not_rewrite_and_excludes_math_code(self):
        text = "We delve into a tapestry. `delve` $pivotal$ \\cite{tapestry}."
        self.original.write_text(text, encoding="utf-8")
        before = self.original.read_bytes()
        cc.write_screen(self.original, self.root / "scan")
        receipt = cc.rt.load(self.root / "scan/receipt.json")
        self.assertEqual(self.original.read_bytes(), before)
        self.assertEqual([x["span"] for x in receipt["candidates"] if x["kind"] == "lexical"],
                         ["delve", "tapestry"])

    def test_stale_input_and_catalogue_rejected(self):
        b, a, d = self.prepare("We delve.", "We examine.")
        self.original.write_text("We delve further.", encoding="utf-8")
        self.assertFalse(self.check(b, a, d)["ok"])
        b = cc.screen(self.original)
        b["sources"]["references/source/words_catalogue.json"] = "0" * 64
        self.assertFalse(self.check(b, a, d)["ok"])

    def test_missing_duplicate_unknown_decisions_fail(self):
        for mutate in (lambda d: d["before"].clear(),
                       lambda d: d["before"].append(dict(d["before"][0])),
                       lambda d: d["after"][0].update(match_id="invented")):
            b, a, d = self.prepare("We delve.", "We delve.")
            mutate(d)
            self.assertFalse(self.check(b, a, d)["ok"])

    def test_new_final_hit_requires_review(self):
        b, a, d = self.prepare("We examine.", "We delve.")
        d["after"] = []
        self.assertFalse(self.check(b, a, d)["ok"])

    def test_numbers_math_citations_and_protected_spans_fail(self):
        original = r"At 0.20, $x=2$ was reported \\cite{a}. Association only."
        for revised in (original.replace("0.20", "0.30"), original.replace("x=2", "x=3"),
                        original.replace("cite{a}", "cite{b}")):
            b, a, d = self.prepare(original, revised)
            self.assertFalse(self.check(b, a, d)["ok"])
        self.original.write_text(original, encoding="utf-8")
        self.revised.write_text(original.replace("Association only", "Causal effect"), encoding="utf-8")
        protected = ["Association only"]
        b, a = cc.screen(self.original, protected), cc.screen(self.revised, protected)
        self.assertFalse(cc.verify(self.original, self.revised, b, a, d, protected)["ok"])

    def test_manual_review_required_even_without_hits(self):
        b, a, d = self.prepare("We fit the model.", "We fit the model.")
        d["structural_review"] = {}
        self.assertFalse(self.check(b, a, d)["ok"])

    def test_percentage_does_not_hide_following_prose_with_latex(self):
        text = r"The 95% interval includes zero. These findings underscore an association \\cite{demo}."
        b, a, d = self.prepare(text, text)
        self.assertIn("underscore", [c["name"] for c in b["candidates"]])
        self.assertIn("P22", [c["name"] for c in b["candidates"]])
        self.assertTrue(self.check(b, a, d)["ok"])

    def test_unresolved_is_visible(self):
        b, a, d = self.prepare("We delve.", "We delve.")
        d["after"][0].update(decision="unresolved", question="What action does delve denote here?")
        self.assertEqual(self.check(b, a, d)["status"], "PASS_WITH_UNRESOLVED")


if __name__ == "__main__":
    unittest.main()
