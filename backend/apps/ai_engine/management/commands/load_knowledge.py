from django.core.management.base import BaseCommand
from django.db import transaction

from apps.ai_engine.models import RedFlagRule
from apps.ai_engine.services.knowledge import load_json
from apps.medical_guidelines.models import Condition, ConditionSymptom, FirstAidProtocol, MedicalGuideline
from apps.screenings.models import ScreeningQuestion
from apps.symptoms.models import Symptom

CONTEXT_QUESTIONS = [
    {"code": "ctx-duration", "text": "How long have you had these symptoms?", "kind": "choice", "order": 1,
     "options": [{"value": "less_than_day", "label": "Less than a day"}, {"value": "1_3_days", "label": "1 to 3 days"},
                 {"value": "4_7_days", "label": "4 to 7 days"}, {"value": "more_than_week", "label": "More than a week"}]},
    {"code": "ctx-severity", "text": "How bad do you feel right now?", "kind": "choice", "order": 2,
     "options": [{"value": "mild", "label": "Mild: I can carry on as normal"}, {"value": "moderate", "label": "Moderate: it's affecting my day"},
                 {"value": "severe", "label": "Severe: I can barely function"}]},
    {"code": "ctx-temperature", "text": "If you measured your temperature, what was it?", "kind": "number", "order": 3,
     "help_text": "In °C. Leave blank if you didn't measure it.", "min_value": 34, "max_value": 43},
    {"code": "ctx-pregnancy", "text": "Is there any chance you could be pregnant?", "kind": "yes_no", "order": 4},
]


class Command(BaseCommand):
    help = "Load or update symptoms, conditions, guidelines, warning-sign rules and questions from the knowledge files."

    @transaction.atomic
    def handle(self, *args, **options):
        symptoms = load_json("symptoms.json")
        for item in symptoms:
            symptom, _ = Symptom.objects.update_or_create(
                code=item["code"],
                defaults={
                    "name": item["name"], "description": item.get("description", ""), "category": item["category"],
                    "synonyms": item.get("synonyms", []), "probe_question": item["probe"],
                    "is_red_flag": item.get("red_flag", False), "applies_to_sex": item.get("sex", ""), "is_active": True,
                },
            )
            ScreeningQuestion.objects.update_or_create(
                code=f"sym-{symptom.code}",
                defaults={
                    "text": item["probe"], "kind": ScreeningQuestion.Kind.YES_NO, "symptom": symptom,
                    "purpose": ScreeningQuestion.Purpose.SAFETY if item.get("red_flag") else ScreeningQuestion.Purpose.DISCRIMINATIVE,
                    "order": 50 if item.get("red_flag") else 100, "is_active": True,
                },
            )
        by_code = {s.code: s for s in Symptom.objects.all()}

        for q in CONTEXT_QUESTIONS:
            ScreeningQuestion.objects.update_or_create(
                code=q["code"],
                defaults={"text": q["text"], "kind": q["kind"], "options": q.get("options", []), "purpose": ScreeningQuestion.Purpose.CONTEXT,
                          "order": q["order"], "help_text": q.get("help_text", ""), "min_value": q.get("min_value"), "max_value": q.get("max_value")},
            )

        conditions = load_json("conditions.json")
        for item in conditions:
            condition, _ = Condition.objects.update_or_create(
                code=item["code"],
                defaults={
                    "name": item["name"], "category": item["category"], "summary": item["summary"],
                    "baseline_urgency": item["baseline_urgency"], "relative_prevalence": item.get("relative_prevalence", 1.0), "typical_duration_min_days": item["duration_days"][0],
                    "typical_duration_max_days": item["duration_days"][1], "applies_to_sex": item.get("sex", ""), "is_active": True,
                    "first_aid": item.get("first_aid", []),
                },
            )
            ConditionSymptom.objects.filter(condition=condition).exclude(symptom__code__in=item["symptoms"].keys()).delete()
            for code, likelihood in item["symptoms"].items():
                ConditionSymptom.objects.update_or_create(condition=condition, symptom=by_code[code], defaults={"likelihood": likelihood})

            sources = item.get("sources", [])
            first = sources[0] if sources else {"name": "", "url": ""}
            for kind, steps, title in (
                ("self_care", item.get("self_care", []), f"What you can do: {item['name']}"),
                ("avoid", item.get("avoid", []), f"What to avoid: {item['name']}"),
                ("seek_care", item.get("seek_care", []), f"When to get help: {item['name']}"),
            ):
                guideline, created = MedicalGuideline.objects.get_or_create(
                    code=f"{item['code']}-{kind.replace('_', '-')}",
                    defaults={"title": title, "kind": kind, "condition": condition, "steps": steps,
                              "source_name": first["name"], "source_url": first["url"], "references": sources},
                )
                if not created and guideline.review_status == "pending":
                    # Only overwrite text that hasn't been signed off by a clinician yet.
                    guideline.steps, guideline.references = steps, sources
                    guideline.source_name, guideline.source_url = first["name"], first["url"]
                    guideline.save()

        for item in load_json("education.json"):
            MedicalGuideline.objects.update_or_create(
                code=item["code"],
                defaults={"title": item["title"], "kind": "education", "summary": item["summary"], "steps": item["steps"],
                          "tags": item.get("tags", []), "source_name": item["source_name"], "source_url": item["source_url"]},
            )

        protocols = load_json("first_aid.json")
        for item in protocols:
            protocol, created = FirstAidProtocol.objects.get_or_create(
                code=item["code"],
                defaults={"title": item["title"], "severity": item["severity"], "summary": item["summary"]},
            )
            if created or protocol.review_status == "pending":
                for field in ("title", "severity", "summary", "steps", "do_not", "get_help", "keywords", "medicines", "order"):
                    setattr(protocol, field, item[field])
                protocol.tool = item.get("tool", "")
                protocol.source_name, protocol.source_url = item["source"]["name"], item["source"]["url"]
                protocol.save()

        drafts = 0
        from apps.medical_guidelines.models import FirstAidTranslation

        for lang, file in (("pcm", "translations_pcm.json"), ("yo", "translations_yo.json")):
            try:
                items = load_json(file)
            except FileNotFoundError:
                continue
            for item in items:
                protocol = FirstAidProtocol.objects.filter(code=item["code"]).first()
                if protocol is None:
                    continue
                # Drafts only seed an empty slot. Anything edited or approved in the dashboard is left alone.
                _, created = FirstAidTranslation.objects.get_or_create(
                    protocol=protocol, language=lang,
                    defaults={k: item.get(k, [] if k != "summary" else "") for k in ("title", "summary", "steps", "do_not", "get_help")},
                )
                drafts += created

        rules = load_json("red_flags.json")
        for item in rules:
            rule, created = RedFlagRule.objects.get_or_create(
                code=item["code"],
                defaults={"title": item["title"], "level": item["level"], "kind": item.get("kind", "medical"), "logic": item["logic"],
                          "message": item["message"], "actions": item["actions"], "source": item["source"]},
            )
            rule.first_aid = item.get("first_aid", [])
            if not created and rule.review_status == "pending":
                for field in ("title", "level", "logic", "message", "actions", "source"):
                    setattr(rule, field, item[field])
                rule.kind = item.get("kind", "medical")
            rule.save()

        self.stdout.write(self.style.SUCCESS(
            f"Loaded {len(symptoms)} symptoms, {len(conditions)} conditions, {len(rules)} warning-sign rules, {len(protocols)} first-aid guides."
        ))
