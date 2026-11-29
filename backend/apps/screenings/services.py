"""Screening workflow: persistence around the engine in apps.ai_engine.services.engine."""
import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.ai_engine.models import AIModelVersion, RedFlagRule
from apps.ai_engine.services import engine
from apps.ai_engine.services.extraction import extract_symptoms
from apps.medical_guidelines.models import Condition
from apps.symptoms.models import Symptom

from .models import FollowUp, RiskIndicator, ScreeningQuestion, ScreeningResponse, ScreeningResult, ScreeningSession, SessionSymptom

logger = logging.getLogger(__name__)
FOLLOW_UP_HOURS = {"emergency": 6, "urgent": 12, "see_soon": 24, "self_care": 24}

FOLLOW_UP_ADVICE = {
    "better": {
        "level": "good",
        "title": "Good to hear you're feeling better",
        "steps": ["Keep resting and drinking enough fluids until you're fully well.", "If you were given medicine, finish the full course.", "Start a new screening if anything new comes up."],
    },
    "same": {
        "level": "watch",
        "title": "No better yet",
        "steps": ["Keep following the first-aid steps from your result.", "If you haven't seen a health worker yet, plan to within the next day.", "Start a new screening if you have new symptoms. Your answers may have changed."],
    },
    "worse": {
        "level": "act",
        "title": "Please get seen today",
        "steps": ["Go to the health centre or a hospital today. Don't wait for it to settle.", "If you have any danger sign, such as difficulty breathing, confusion, severe pain or bleeding, call {EMERGENCY} now.", "Take your screening summary with you so the nurse doesn't start from zero."],
    },
}


def answer_follow_up(session, response, saw_health_worker=None, note=""):
    from apps.core.contacts import fill

    follow_up, _ = FollowUp.objects.get_or_create(session=session, defaults={"due_at": timezone.now()})
    follow_up.response = response
    follow_up.saw_health_worker = saw_health_worker
    follow_up.note = (note or "")[:1000]
    follow_up.answered_at = timezone.now()
    follow_up.save()
    advice = dict(FOLLOW_UP_ADVICE[response])
    advice["steps"] = fill(advice["steps"])
    if response == "worse" and session.result.urgency in ("urgent", "emergency"):
        advice["title"] = "Go to hospital now"
        advice["level"] = "emergency"
        advice["steps"] = [fill("Go to the nearest hospital or the health centre now. Don't wait to see if it settles."), *advice["steps"][1:]]
    return follow_up, advice


class ScreeningError(Exception):
    pass


def age_band(age):
    if age is None:
        return None
    for limit, label in ((18, "under_18"), (25, "18_24"), (35, "25_34"), (60, "35_59")):
        if age < limit:
            return label
    return "60_plus"


def build_context(session):
    profile = getattr(session.user, "profile", None)
    ctx = {
        "duration": session.duration,
        "severity": session.severity,
        "temperature_c": float(session.temperature_c) if session.temperature_c is not None else None,
        "is_pregnant": session.is_pregnant,
        "sex": getattr(profile, "sex", "") or None,
        "genotype": getattr(profile, "genotype", "") or None,
        "age": getattr(profile, "age", None),
        "has_chronic_condition": bool(getattr(profile, "chronic_conditions", "")),
        # Private: used only for medicine safety checks, never written to the result trace.
        "_allergies": (getattr(profile, "allergies", "") or "").lower(),
        "_chronic": (getattr(profile, "chronic_conditions", "") or "").lower(),
    }
    return ctx


def known_symptoms(session):
    return {e.symptom.code: e.present for e in session.symptom_entries.select_related("symptom")}


def _questions_for(codes):
    questions = {q.symptom.code: q for q in ScreeningQuestion.objects.filter(symptom__code__in=codes, is_active=True).select_related("symptom")}
    return [questions[c] for c in codes if c in questions]


@transaction.atomic
def start_screening(user, data):
    codes = list(dict.fromkeys(data.get("symptoms") or []))
    symptoms = {s.code: s for s in Symptom.objects.filter(code__in=codes, is_active=True)}
    unknown = [c for c in codes if c not in symptoms]
    if unknown:
        raise ScreeningError(f"Unknown symptom codes: {', '.join(unknown)}")

    description = (data.get("description") or "").strip()
    extracted = extract_symptoms(description) if description else {}
    if not symptoms and not any(extracted.values()):
        raise ScreeningError("Choose at least one symptom, or describe how you feel in a few words.")

    profile = getattr(user, "profile", None)
    session = ScreeningSession.objects.create(
        user=user,
        description=description,
        duration=data["duration"],
        severity=data["severity"],
        temperature_c=data.get("temperature_c"),
        is_pregnant=data.get("is_pregnant") if getattr(profile, "sex", "") != "male" else False,
        area_id=data.get("area"),
        context={"age_band": age_band(getattr(profile, "age", None)), "sex": getattr(profile, "sex", ""), "genotype": getattr(profile, "genotype", "")},
    )
    for symptom in symptoms.values():
        SessionSymptom.objects.create(session=session, symptom=symptom, present=True, source=SessionSymptom.Source.SELECTED)
    extra = Symptom.objects.filter(code__in=[c for c in extracted if c not in symptoms])
    for symptom in extra:
        SessionSymptom.objects.create(session=session, symptom=symptom, present=extracted[symptom.code], source=SessionSymptom.Source.EXTRACTED)

    return _advance(session)


@transaction.atomic
def submit_answers(session, answers, finish=False):
    if session.status != ScreeningSession.Status.AWAITING_ANSWERS:
        raise ScreeningError("This screening is already finished.")

    pending = set(session.pending_question_codes)
    by_code = {q.symptom.code: q for q in _questions_for(list(pending))}
    for item in answers:
        code = item.get("symptom")
        value = item.get("answer")
        if code not in pending or code not in by_code:
            raise ScreeningError(f"'{code}' wasn't one of the questions asked.")
        if value not in ("yes", "no", "unsure"):
            raise ScreeningError("Each answer must be 'yes', 'no' or 'unsure'.")
        ScreeningResponse.objects.update_or_create(
            session=session, question=by_code[code], defaults={"value": value, "round": session.round}
        )
        if value != "unsure":
            SessionSymptom.objects.update_or_create(
                session=session, symptom=by_code[code].symptom,
                defaults={"present": value == "yes", "source": SessionSymptom.Source.ANSWERED},
            )
    session.pending_question_codes = []
    session.save(update_fields=["pending_question_codes"])
    return _advance(session, finish=finish)


def _advance(session, finish=False):
    known = known_symptoms(session)
    ctx = build_context(session)

    _, level = engine.check_warning_signs(known, ctx)
    if level == "emergency":
        return finalise(session, known, ctx)

    max_rounds = settings.SCREENING["MAX_FOLLOW_UP_ROUNDS"]
    if not finish and session.round < max_rounds:
        asked = list(session.responses.values_list("question__symptom__code", flat=True))
        codes = engine.next_questions(known, ctx, asked, session.round + 1)
        questions = _questions_for(codes)
        if questions:
            session.round += 1
            session.pending_question_codes = [q.symptom.code for q in questions]
            session.save(update_fields=["round", "pending_question_codes"])
            return session
    return finalise(session, known, ctx)


def finalise(session, known=None, ctx=None):
    known = known if known is not None else known_symptoms(session)
    ctx = ctx if ctx is not None else build_context(session)
    outcome = engine.assess(known, ctx)

    model_version = None
    if outcome["trace"].get("model_version"):
        model_version = AIModelVersion.objects.filter(version=outcome["trace"]["model_version"]).first()

    result = ScreeningResult.objects.create(
        session=session,
        outcome=outcome["outcome"],
        urgency=outcome["urgency"],
        headline=outcome["headline"],
        explanation=outcome["explanation"],
        next_steps=outcome["next_steps"],
        avoid=outcome["avoid"],
        seek_care_if=outcome["seek_care_if"],
        sources=outcome["sources"],
        uncertainty_note=outcome["uncertainty_note"],
        first_aid=outcome.get("first_aid", {}),
        engine_trace={**outcome["trace"], "kind": outcome.get("kind", "medical")},
        disclaimer_version=settings.SCREENING["DISCLAIMER_VERSION"],
    )
    conditions = {c.code: c for c in Condition.objects.filter(code__in=[i.get("condition_code") for i in outcome["indicators"] if i.get("condition_code")])}
    rules = {r.code: r for r in RedFlagRule.objects.filter(code__in=[i.get("rule_code") for i in outcome["indicators"] if i.get("rule_code")])}
    for rank, ind in enumerate(outcome["indicators"]):
        RiskIndicator.objects.create(
            result=result,
            kind=ind["kind"],
            condition=conditions.get(ind.get("condition_code")),
            rule=rules.get(ind.get("rule_code")),
            label=ind["label"],
            strength=ind.get("strength", ""),
            model_score=ind.get("score"),
            explanation=ind.get("explanation", ""),
            supporting_symptoms=ind.get("supporting", []),
            rank=rank,
        )

    session.status = ScreeningSession.Status.EMERGENCY if outcome["outcome"] == "emergency" else ScreeningSession.Status.COMPLETED
    session.completed_at = timezone.now()
    session.pending_question_codes = []
    session.model_version = model_version
    session.save(update_fields=["status", "completed_at", "pending_question_codes", "model_version"])

    # Check in later: sooner after an emergency or urgent result.
    hours = FOLLOW_UP_HOURS.get(outcome["urgency"], 24)
    FollowUp.objects.get_or_create(session=session, defaults={"due_at": session.completed_at + timedelta(hours=hours)})

    try:
        from apps.surveillance.services import check_after_screening

        check_after_screening(session)
    except Exception:  # outbreak counting must never break someone's screening
        logger.exception("Outbreak check failed for screening %s", session.pk)
    return session
