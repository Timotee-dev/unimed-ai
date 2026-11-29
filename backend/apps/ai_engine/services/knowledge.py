"""
Read-only snapshot of the clinical knowledge base held in the database.

The engine works from a snapshot so one screening never sees a half-updated
knowledge base, and so we don't query the same tables on every question.
"""
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock

from apps.core.contacts import fill

KNOWLEDGE_DIR = Path(__file__).resolve().parent.parent / "knowledge"
LEVELS = ["self_care", "see_soon", "urgent", "emergency"]
BACKGROUND_RATE = 0.03  # chance a symptom shows up with a condition it isn't linked to


def load_json(name):
    with open(KNOWLEDGE_DIR / name, encoding="utf-8") as fh:
        return json.load(fh)


@dataclass
class ConditionInfo:
    code: str
    name: str
    summary: str
    baseline_urgency: str
    duration: tuple
    sex: str
    likelihoods: dict
    prevalence: float = 1.0
    first_aid: list = field(default_factory=list)
    pk: int = None


@dataclass
class Snapshot:
    symptoms: dict = field(default_factory=dict)        # code -> {name, probe, red_flag, sex, synonyms, pk}
    conditions: dict = field(default_factory=dict)      # code -> ConditionInfo
    rules: list = field(default_factory=list)           # list of dicts
    safety_probes: dict = field(default_factory=dict)
    fingerprint: str = ""

    def likelihood(self, condition_code, symptom_code):
        return self.conditions[condition_code].likelihoods.get(symptom_code, BACKGROUND_RATE)


_cache = {"snapshot": None, "key": None}
_lock = Lock()


def _cache_key():
    from django.db.models import Max

    from apps.ai_engine.models import RedFlagRule
    from apps.medical_guidelines.models import Condition, ConditionSymptom
    from apps.symptoms.models import Symptom

    return (
        Symptom.objects.filter(is_active=True).count(),
        Symptom.objects.aggregate(m=Max("id"))["m"],
        Condition.objects.filter(is_active=True).count(),
        ConditionSymptom.objects.count(),
        ConditionSymptom.objects.aggregate(m=Max("id"))["m"],
        RedFlagRule.objects.filter(is_active=True).count(),
        RedFlagRule.objects.aggregate(m=Max("id"))["m"],
    )


def build_snapshot():
    from apps.ai_engine.models import RedFlagRule
    from apps.medical_guidelines.models import Condition
    from apps.symptoms.models import Symptom

    snap = Snapshot()
    for s in Symptom.objects.filter(is_active=True):
        snap.symptoms[s.code] = {
            "pk": s.pk, "name": s.name, "probe": s.probe_question, "red_flag": s.is_red_flag,
            "sex": s.applies_to_sex, "synonyms": s.synonyms or [], "category": s.category,
        }
    for c in Condition.objects.filter(is_active=True).prefetch_related("symptom_links__symptom"):
        snap.conditions[c.code] = ConditionInfo(
            pk=c.pk, code=c.code, name=c.name, summary=c.summary, baseline_urgency=c.baseline_urgency,
            duration=(c.typical_duration_min_days, c.typical_duration_max_days), sex=c.applies_to_sex, prevalence=c.relative_prevalence, first_aid=c.first_aid or [],
            likelihoods={link.symptom.code: float(link.likelihood) for link in c.symptom_links.all() if link.symptom.is_active},
        )
    for r in RedFlagRule.objects.filter(is_active=True):
        snap.rules.append({
            "pk": r.pk, "code": r.code, "title": r.title, "level": r.level, "kind": r.kind, "logic": r.logic,
            "message": fill(r.message), "actions": fill(r.actions), "source": r.source, "review_status": r.review_status,
            "first_aid": r.first_aid or [],
        })
    snap.safety_probes = {k: v for k, v in load_json("safety_probes.json").items() if not k.startswith("_comment")}

    payload = json.dumps(
        {"s": sorted(snap.symptoms), "c": {k: [v.prevalence, sorted(v.likelihoods.items())] for k, v in sorted(snap.conditions.items())}},
        sort_keys=True,
    )
    snap.fingerprint = hashlib.sha256(payload.encode()).hexdigest()
    return snap


def get_snapshot(force=False):
    with _lock:
        key = _cache_key()
        if force or _cache["snapshot"] is None or _cache["key"] != key:
            _cache["snapshot"] = build_snapshot()
            _cache["key"] = key
        return _cache["snapshot"]
