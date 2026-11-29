"""
Campus outbreak watch.

After every screening we check whether it matches one of the signals below, then count
matching screenings from the same area in the signal's time window. Crossing the threshold
raises one alert per signal, area and window, and notifies the health centre staff
(administrators and verified professionals). Only counts leave this module, never identities.
"""
from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.utils import timezone

SIGNALS = [
    {"code": "vhf", "name": "Fever with unusual bleeding", "level": "high", "window_days": 14, "threshold": 1,
     "concern": "Possible Lassa fever or another viral haemorrhagic fever.",
     "action": "Contact the NCDC on 6232, trace close contacts, and remind staff about gloves and hand-washing.",
     "rules": ["RF-VHF"], "all": ["fever", "unusual_bleeding"]},
    {"code": "meningitis", "name": "Fever with stiff neck or non-fading rash", "level": "high", "window_days": 14, "threshold": 1,
     "concern": "Possible meningitis. Ondo is close to the meningitis belt.",
     "action": "Confirm the case with the hospital and inform the State Epidemiologist if confirmed.",
     "rules": ["RF-MENINGITIS", "RF-RASH-NONBLANCHING"]},
    {"code": "watery_diarrhoea", "name": "Acute watery diarrhoea", "level": "high", "window_days": 7, "threshold": 3,
     "concern": "Possible cholera, or contaminated water or food.",
     "action": "Check the area's water source and food vendors, and make sure ORS is available.",
     "any": ["rice_water_stool"], "all_any": [["diarrhoea"], ["vomiting", "dehydration_signs"]]},
    {"code": "gastro", "name": "Diarrhoea or vomiting", "level": "medium", "window_days": 7, "threshold": 5,
     "concern": "Possible food poisoning or a stomach infection spreading.",
     "action": "Ask where affected students ate recently, and check hostel kitchens and vendors.",
     "any": ["diarrhoea", "vomiting"]},
    {"code": "chickenpox", "name": "Itchy blister rash", "level": "medium", "window_days": 14, "threshold": 3,
     "concern": "Possible chickenpox outbreak.",
     "action": "Advise affected students to stay away from class until blisters crust over. Warn pregnant staff.",
     "any": ["itchy_blister_rash"]},
    {"code": "fever", "name": "Fever", "level": "medium", "window_days": 7, "threshold": 10,
     "concern": "Rise in malaria, typhoid or flu.",
     "action": "Check for stagnant water and broken nets in the area, and make sure malaria tests are in stock.",
     "any": ["fever"]},
    {"code": "respiratory", "name": "Cough with fever", "level": "low", "window_days": 7, "threshold": 8,
     "concern": "Flu or another respiratory infection spreading.",
     "action": "Encourage covering coughs, hand-washing and staying home when unwell.",
     "all": ["cough", "fever"]},
    {"code": "conjunctivitis", "name": "Red eyes with discharge", "level": "low", "window_days": 7, "threshold": 4,
     "concern": "Possible conjunctivitis (Apollo) outbreak.",
     "action": "Encourage hand-washing and not sharing towels. Remind students not to use home remedies in the eye.",
     "all": ["red_eyes", "eye_discharge"]},
]
BY_CODE = {s["code"]: s for s in SIGNALS}


def matches(signal, present, rules):
    if rules.intersection(signal.get("rules", [])):
        return True
    if signal.get("all") and set(signal["all"]) <= present:
        return True
    if signal.get("any") and present.intersection(signal["any"]):
        return True
    if signal.get("all_any") and all(present.intersection(group) for group in signal["all_any"]):
        return True
    return False


def session_facts(session):
    present = {e.symptom.code for e in session.symptom_entries.all() if e.present}
    result = getattr(session, "result", None)
    rules = set(result.engine_trace.get("rules_fired", [])) if result else set()
    return present, rules


def signals_for(session):
    present, rules = session_facts(session)
    return [s for s in SIGNALS if matches(s, present, rules)]


def window_start(signal, today=None):
    today = today or timezone.localdate()
    n = signal["window_days"]
    return date.fromordinal(today.toordinal() - (today.toordinal() % n))


def recent_sessions(days, area_id="any"):
    from apps.screenings.models import ScreeningSession

    qs = (
        ScreeningSession.objects.filter(created_at__gte=timezone.now() - timedelta(days=days))
        .exclude(status__in=["awaiting_answers", "cancelled"])
        .select_related("result")
        .prefetch_related("symptom_entries__symptom")
    )
    if area_id != "any":
        qs = qs.filter(area_id=area_id)
    return qs


def count_matching(signal, area_id):
    return sum(1 for s in recent_sessions(signal["window_days"], area_id) if matches(signal, *session_facts(s)))


def check_after_screening(session):
    """Called once a screening is finished. Returns any alerts that were newly raised."""
    from apps.notifications.services import notify

    from .models import OutbreakAlert

    raised = []
    for signal in signals_for(session):
        count = count_matching(signal, session.area_id)
        if count < signal["threshold"]:
            continue
        start = window_start(signal)
        try:
            with transaction.atomic():
                alert, created = OutbreakAlert.objects.get_or_create(
                    signal=signal["code"], area_id=session.area_id, window_start=start, defaults={"count": count}
                )
        except IntegrityError:
            alert, created = OutbreakAlert.objects.get(signal=signal["code"], area_id=session.area_id, window_start=start), False
        if not created:
            if count != alert.count:
                alert.count = count
                alert.save(update_fields=["count", "updated_at"])
            continue
        raised.append(alert)
        where = session.area.name if session.area_id else "an unspecified area"
        title = f"Outbreak watch: {signal['name'].lower()} in {where}"
        body = f"{count} screening{'s' if count != 1 else ''} in the last {signal['window_days']} days. {signal['concern']}"
        User = get_user_model()
        staff = User.objects.filter(is_active=True).filter(role="admin") | User.objects.filter(
            is_active=True, role="professional", professional_profile__is_verified=True
        )
        for user in staff.distinct():
            notify(user, "outbreak.alert", title, body=body, link="/pro/outbreaks/", email=signal["level"] == "high")
    return raised


def weekly_counts(signal, weeks=8):
    """Campus-wide matching screenings per week, oldest first."""
    today = timezone.localdate()
    counts = [0] * weeks
    for s in recent_sessions(weeks * 7):
        if matches(signal, *session_facts(s)):
            age = (today - timezone.localtime(s.created_at).date()).days // 7
            if age < weeks:
                counts[weeks - 1 - age] += 1
    return counts
