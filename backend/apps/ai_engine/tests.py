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


class EmergencyContextTests(EngineTestCase):
    def test_emergency_result_still_lists_likely_patterns(self):
        known = {"headache": True, "vomiting": True, "diarrhoea": True, "severe_sudden_headache": True, "fever": False}
        out = engine.assess(known, {"duration": "1_3_days", "severity": "moderate"})
        self.assertEqual(out["outcome"], "emergency")
        self.assertTrue(any(i["kind"] == "condition_match" for i in out["indicators"]))

    def test_emergency_line_is_configurable(self):
        from django.test import override_settings

        from apps.ai_engine.services.knowledge import get_snapshot
        from apps.core.contacts import fill

        with override_settings(EMERGENCY_LINE_NAME="UNIMED Health Line", EMERGENCY_LINE_PHONE="0800 000 0000"):
            self.assertEqual(fill("Call {EMERGENCY} now."), "Call UNIMED Health Line on 0800 000 0000 now.")
            rules = get_snapshot(force=True).rules
            self.assertFalse(any("{EMERGENCY}" in a or "112" in a for r in rules for a in r["actions"]))
        res = self.client.get("/api/health/config/").json()
        self.assertIn("emergency_line", res)


class MissingModelTests(EngineTestCase):
    def test_missing_artifact_falls_back_instead_of_crashing(self):
        from apps.ai_engine.models import AIModelVersion
        from apps.ai_engine.services.model import _load

        AIModelVersion.objects.filter(is_active=True).update(artifact_path="does-not-exist.joblib")
        _load.cache_clear()
        out = engine.assess({"fever": True, "chills": True, "headache": True}, {"duration": "1_3_days", "severity": "moderate"})
        self.assertEqual(out["trace"]["scoring"], "knowledge_base_fallback")
        self.assertEqual(out["outcome"], "assessment")


class FirstAidTests(EngineTestCase):
    def ctx(self, **kw):
        return {"duration": "1_3_days", "severity": "moderate", **kw}

    def meds(self, out):
        return {m["code"]: m for m in out["first_aid"]["medicines"]}

    def test_every_result_has_symptom_relief(self):
        out = engine.assess({"headache": True, "fever": True, "chills": True}, self.ctx())
        relief = {r["symptom"] for r in out["first_aid"]["symptom_relief"]}
        self.assertTrue({"headache", "fever"} <= relief)
        self.assertTrue(self.meds(out)["paracetamol"]["safe"])
        self.assertIn("dose", self.meds(out)["paracetamol"])

    def test_insufficient_result_still_gives_relief(self):
        out = engine.assess({"fatigue": True}, self.ctx())
        self.assertEqual(out["outcome"], "insufficient")
        self.assertTrue(out["first_aid"]["symptom_relief"])

    def test_pregnancy_and_allergy_block_medicines_with_reasons(self):
        out = engine.assess({"headache": True, "fever": True, "chills": True}, self.ctx(is_pregnant=True, _allergies="paracetamol"))
        meds = self.meds(out)
        self.assertFalse(meds["ibuprofen"]["safe"])
        self.assertFalse(meds["paracetamol"]["safe"])
        self.assertNotIn("dose", meds["ibuprofen"])
        self.assertTrue(meds["ibuprofen"]["reasons"])
        self.assertTrue(out["first_aid"]["medicine_note"], (out["outcome"], [(m["code"], m["safe"]) for m in out["first_aid"]["medicines"]], [g["code"] for g in out["first_aid"]["guides"]]))

    def test_bleeding_blocks_ibuprofen(self):
        out = engine.assess({"fever": True, "unusual_bleeding": True, "body_aches": True}, self.ctx())
        self.assertEqual(out["outcome"], "emergency")
        codes = [g["code"] for g in out["first_aid"]["guides"]]
        self.assertEqual(codes[0], "infection_precautions")
        self.assertNotIn("ibuprofen", self.meds(out))

    def test_heart_attack_gives_cpr_and_aspirin_guidance(self):
        out = engine.assess({"chest_pain": True, "crushing_chest_pain": True, "sweating": True}, self.ctx())
        codes = [g["code"] for g in out["first_aid"]["guides"]]
        self.assertEqual(codes[:2], ["heart_attack", "cpr"])
        self.assertTrue(self.meds(out)["aspirin_heart"]["safe"])

    def test_plain_chest_pain_does_not_suggest_heart_attack_aspirin(self):
        out = engine.assess({"chest_pain": True, "fever": True, "crushing_chest_pain": False, "shortness_of_breath": False}, self.ctx())
        self.assertNotIn("heart_attack", [g["code"] for g in out["first_aid"]["guides"]])
        self.assertNotIn("aspirin_heart", self.meds(out))
        self.assertEqual(out["urgency"], "urgent")

    def test_aspirin_only_with_heart_attack_guide(self):
        out = engine.assess({"headache": True, "fever": True}, self.ctx())
        self.assertNotIn("aspirin_heart", self.meds(out))

    def test_emergency_line_filled_in_guides(self):
        out = engine.assess({"chest_pain": True, "crushing_chest_pain": True}, self.ctx())
        text = " ".join(s for g in out["first_aid"]["guides"] for s in g["steps"])
        self.assertNotIn("{EMERGENCY}", text)
        self.assertIn("UNIMED Health Line", text)

    def test_public_first_aid_api(self):
        listing = self.client.get("/api/health/first-aid/").json()
        self.assertGreaterEqual(len(listing), 30)
        cpr = self.client.get("/api/health/first-aid/cpr/").json()
        self.assertEqual(cpr["tool"], "cpr_metronome")
        burns = self.client.get("/api/health/first-aid/burns/").json()
        self.assertTrue(any(m["code"] == "paracetamol" for m in burns["medicines"]))


class OfflineBundleTests(EngineTestCase):
    train_model = False

    def test_full_guide_bundle_matches_individual_guides(self):
        bundle = self.client.get("/api/health/first-aid/?full=1").json()
        self.assertGreaterEqual(len(bundle), 30)
        single = self.client.get("/api/health/first-aid/burns/").json()
        bundled = next(g for g in bundle if g["code"] == "burns")
        self.assertEqual(bundled["translations"], {})
        self.assertEqual(bundled, single)

    def test_approved_translation_travels_with_the_guide(self):
        from apps.medical_guidelines.models import FirstAidProtocol, FirstAidTranslation

        p = FirstAidProtocol.objects.get(code="burns")
        FirstAidTranslation.objects.update_or_create(protocol=p, language="pcm", defaults={"title": "Burn", "steps": ["Pour cool water"], "status": "draft"})
        self.assertEqual(self.client.get("/api/health/first-aid/burns/").json()["translations"], {})
        FirstAidTranslation.objects.filter(protocol=p).update(status="approved", translator="A", clinician="B")
        data = self.client.get("/api/health/first-aid/burns/").json()
        self.assertEqual(data["translations"]["pcm"]["steps"], ["Pour cool water"])
        self.assertEqual(data["language"], "en")
        self.assertEqual(self.client.get("/api/health/first-aid/burns/?lang=pcm").json()["title"], "Burn")

    def test_offline_pages_and_their_scripts_are_precached(self):
        import re
        from pathlib import Path

        from django.conf import settings

        root = Path(settings.BASE_DIR).parent / "frontend"
        sw = (root / "sw.js").read_text()
        precache = set(re.findall(r'"(/[^"]*)"', sw.split("const PRECACHE")[1].split("];")[0]))

        def deps(path, seen):
            if path in seen:
                return
            seen.add(path)
            for rel in re.findall(r'^import [^;]*?from "([^"]+)";', path.read_text(), re.M):
                deps((path.parent / rel).resolve(), seen)

        seen = set()
        for page in ["public", "first-aid", "first-aid-guide", "sos", "medical-id", "care"]:
            deps((root / "assets/js/pages" / f"{page}.js").resolve(), seen)
        for f in seen:
            self.assertIn("/" + f.relative_to(root.resolve()).as_posix(), precache)
        for page in ["/first-aid/", "/sos/", "/medical-id/", "/care/"]:
            self.assertIn(page, precache)

    def test_service_worker_never_caches_private_api(self):
        from django.conf import settings

        sw = (settings.FRONTEND_DIR / "sw.js").read_text()
        self.assertIn("/api/health/first-aid/", sw)
        for private in ("/api/screenings", "/api/users", "/api/referrals", "/api/admin"):
            self.assertNotIn(private, sw)
