from apps.ai_engine.services import engine
from apps.ai_engine.services.emergency import evaluate_rules, highest_level
from apps.ai_engine.services.extraction import extract_symptoms, search_symptoms
from apps.ai_engine.services.knowledge import get_snapshot, load_json
from apps.ai_engine.services.questions import information_gain
from apps.core.testing import EngineTestCase


class WarningSignRuleTests(EngineTestCase):
    train_model = False

    def test_every_emergency_vignette(self):
        snap = get_snapshot(force=True)
        for case in load_json("vignettes.json")["emergency"]:
            with self.subTest(case=case["id"]):
                level = highest_level(evaluate_rules(snap.rules, case["present"], case["context"]))
                self.assertEqual(level, case["expected"])

    def test_pregnancy_rule_needs_pregnancy(self):
        snap = get_snapshot(force=True)
        self.assertIsNone(highest_level(evaluate_rules(snap.rules, ["vaginal_bleeding"], {"is_pregnant": False})))
        self.assertEqual(highest_level(evaluate_rules(snap.rules, ["vaginal_bleeding"], {"is_pregnant": True})), "emergency")


class ExtractionTests(EngineTestCase):
    train_model = False

    def test_pidgin_and_nigerian_english(self):
        found = extract_symptoms("my head dey pain me and I get running stomach, catarrh too")
        self.assertTrue(found["headache"])
        self.assertTrue(found["diarrhoea"])
        self.assertTrue(found["runny_nose"])

    def test_negation(self):
        found = extract_symptoms("I have a cough but no fever, and I don't have a headache")
        self.assertTrue(found["cough"])
        self.assertFalse(found["fever"])
        self.assertFalse(found["headache"])

    def test_misspellings(self):
        found = extract_symptoms("diarea and vommiting since morning")
        self.assertTrue(found.get("diarrhoea"))
        self.assertTrue(found.get("vomiting"))

    def test_search(self):
        self.assertEqual(search_symptoms("swollen feet")[0], "leg_swelling")
        self.assertIn("fever", search_symptoms("body hot"))


class QuestionSelectionTests(EngineTestCase):
    train_model = False

    def test_safety_questions_come_first_for_fever(self):
        codes = engine.next_questions({"fever": True, "headache": True}, {"severity": "moderate", "duration": "1_3_days"}, [], 1)
        self.assertIn("stiff_neck", codes[:4])
        self.assertIn("unusual_bleeding", codes)

    def test_information_gain_prefers_discriminating_symptoms(self):
        snap = get_snapshot(force=True)
        dist = {"malaria": 0.5, "common_cold": 0.5}
        self.assertGreater(information_gain(dist, snap, "runny_nose"), information_gain(dist, snap, "fatigue"))


class AssessmentTests(EngineTestCase):
    def ctx(self, **kw):
        return {"duration": "1_3_days", "severity": "moderate", **kw}

    def test_emergency_short_circuits_model(self):
        out = engine.assess({"fever": True, "stiff_neck": True}, self.ctx())
        self.assertEqual(out["outcome"], "emergency")
        self.assertEqual(out["urgency"], "emergency")

    def test_single_symptom_is_insufficient(self):
        out = engine.assess({"fatigue": True}, self.ctx())
        self.assertEqual(out["outcome"], "insufficient")

    def test_malaria_pattern(self):
        known = {"fever": True, "chills": True, "headache": True, "body_aches": True, "cough": False, "runny_nose": False, "sore_throat": False}
        out = engine.assess(known, self.ctx())
        self.assertEqual(out["outcome"], "assessment")
        top = [i for i in out["indicators"] if i["kind"] == "condition_match"][0]
        self.assertEqual(top["condition_code"], "malaria")
        self.assertTrue(out["sources"])

    def test_sex_specific_conditions_are_excluded(self):
        known = {"menstrual_cramps": True, "lower_abdominal_pain": True}
        out = engine.assess(known, self.ctx(sex="male"))
        codes = [i.get("condition_code") for i in out["indicators"]]
        self.assertNotIn("dysmenorrhoea", codes)

    def test_risk_factors_raise_urgency(self):
        known = {"runny_nose": True, "sneezing": True, "sore_throat": True, "fever": False}
        normal = engine.assess(known, self.ctx())
        sickle = engine.assess(known, self.ctx(genotype="SS"))
        self.assertEqual(normal["urgency"], "self_care")
        self.assertEqual(sickle["urgency"], "see_soon")

    def test_urgent_warning_sign_raises_urgency(self):
        known = {"fever": True, "headache": True, "chills": True}
        out = engine.assess(known, self.ctx(temperature_c=40.0))
        self.assertEqual(out["urgency"], "urgent")
        self.assertTrue(any(i["kind"] == "warning_sign" for i in out["indicators"]))
