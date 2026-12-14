"""
Screening engine: turns what we know about a person into a preliminary assessment.

Order of operations, on every step of a screening:
  1. Warning-sign rules (deterministic). Emergency rules stop the screening.
  2. Classifier over symptoms + duration + severity, limited to conditions that can apply.
  3. Uncertainty checks: too few symptoms, weak top match, or symptoms the model can't explain.
  4. Urgency: condition baseline, raised by severity, unusually long duration,
     personal risk factors and urgent warning signs.
  5. Guidance is pulled from the reviewed guideline library, never generated.
"""
from django.conf import settings

from apps.core.contacts import fill

from . import first_aid
from .emergency import evaluate_rules, highest_level
from .knowledge import LEVELS, get_snapshot
from .model import get_active_model
from .questions import discriminative_questions, safety_questions

DURATION_MIN_DAYS = {"less_than_day": 0, "1_3_days": 1, "4_7_days": 4, "more_than_week": 8}


def _join(items):
    items = [i.lower() for i in items]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def _bump(level, steps=1, cap="urgent"):
    idx = min(LEVELS.index(level) + steps, LEVELS.index(cap))
    return LEVELS[max(idx, LEVELS.index(level))]


def bayes_scores(snapshot, known, allowed):
    """Knowledge-base scoring used for question selection and as a fallback when no model is trained."""
    scores = {}
    for code in allowed:
        p = 1.0
        for s, present in known.items():
            if s not in snapshot.symptoms:
                continue
            like = snapshot.likelihood(code, s)
            p *= like if present else (1 - like)
        scores[code] = p
    total = sum(scores.values()) or 1.0
    return {c: p / total for c, p in sorted(scores.items(), key=lambda kv: -kv[1])}


def allowed_conditions(snapshot, ctx):
    sex = ctx.get("sex")
    return {c for c, info in snapshot.conditions.items() if not info.sex or not sex or info.sex == sex}


def distribution(snapshot, known, ctx):
    allowed = allowed_conditions(snapshot, ctx)
    model = get_active_model()
    if model is not None:
        return model.predict(known, ctx.get("duration"), ctx.get("severity"), allowed=allowed), model
    return bayes_scores(snapshot, known, allowed), None


def check_warning_signs(known, ctx):
    snapshot = get_snapshot()
    present = [c for c, v in known.items() if v]
    fired = evaluate_rules(snapshot.rules, present, ctx)
    return fired, highest_level(fired)


def next_questions(known, ctx, asked, round_number):
    """Return a list of symptom codes to ask about next (may be empty)."""
    snapshot = get_snapshot()
    limit = settings.SCREENING["QUESTIONS_PER_ROUND"]
    safety = safety_questions(snapshot, known, ctx, asked)[: limit if round_number == 1 else 3]
    dist, _ = distribution(snapshot, known, ctx)
    top = next(iter(dist.values()), 0)
    if round_number > 1 and top >= 0.75 and not safety:
        return []
    remaining = limit - len(safety) if round_number == 1 else max(0, 4 - len(safety))
    extra = discriminative_questions(snapshot, dist, known, ctx, set(asked) | set(safety), remaining)
    return safety + extra


def _guidance(condition_code):
    from apps.medical_guidelines.models import MedicalGuideline

    items = {g.kind: g for g in MedicalGuideline.objects.filter(condition__code=condition_code)}
    get = lambda kind: (fill(items[kind].steps) if kind in items else [])  # noqa: E731
    sources = []
    if "self_care" in items:
        g = items["self_care"]
        refs = g.references or [{"name": g.source_name, "url": g.source_url}]
        sources = [{"name": r["name"], "url": r.get("url", ""), "review_status": g.review_status} for r in refs]
    return get("self_care"), get("avoid"), get("seek_care"), sources


def emergency_result(fired, known, ctx=None):
    emergencies = [r for r in fired if r["level"] == "emergency"]
    patterns = pattern_matches(known, ctx or {})
    main = emergencies[0]
    actions = list(main["actions"])
    for extra in emergencies[1:3]:
        actions += [a for a in extra["actions"] if a not in actions]
    return {
        "outcome": "emergency",
        "urgency": "emergency",
        "kind": main.get("kind", "medical"),
        "headline": main["title"],
        "explanation": main["message"],
        "next_steps": actions,
        "avoid": [],
        "seek_care_if": [],
        "sources": [{"name": r["source"], "url": "", "review_status": r["review_status"]} for r in emergencies],
        "uncertainty_note": "",
        "indicators": [
            {"kind": "warning_sign", "rule_code": r["code"], "label": r["title"], "strength": "", "score": None,
             "explanation": r["message"], "supporting": r["matched"]}
            for r in fired
        ] + patterns,
        "first_aid": first_aid.build(get_snapshot(), known, ctx or {}, fired, [p["condition_code"] for p in patterns]),
        "trace": {"rules_fired": [r["code"] for r in fired], "known": known},
    }


def pattern_matches(known, ctx, limit=3):
    """Conditions the answers resemble. Shown on emergency results for context; they never lower urgency."""
    snapshot = get_snapshot()
    positives = [c for c, v in known.items() if v and c in snapshot.symptoms and not snapshot.symptoms[c]["red_flag"]]
    if len(positives) < 2:
        return []
    dist, _ = distribution(snapshot, known, ctx)
    out = []
    for rank, (code, score) in enumerate(list(dist.items())[:limit]):
        if score < 0.10 and rank > 0:
            break
        info = snapshot.conditions[code]
        supporting = sorted((s for s in positives if info.likelihoods.get(s, 0) >= 0.3), key=lambda s: -info.likelihoods[s])
        if len(supporting) < 2 and not (supporting and score >= 0.5):
            continue  # too little in common with what was reported to be worth showing
        out.append({
            "kind": "condition_match", "condition_code": code, "label": info.name,
            "strength": "strong" if score >= 0.6 else ("moderate" if score >= 0.3 else "weak"), "score": round(score, 4),
            "explanation": f"{info.name} commonly causes {_join([snapshot.symptoms[s]['name'] for s in supporting[:4]])}, which you reported." if supporting else "",
            "supporting": supporting,
        })
    return out


def assess(known, ctx):
    snapshot = get_snapshot()
    fired, level = check_warning_signs(known, ctx)
    if level == "emergency":
        return emergency_result(fired, known, ctx)

    dist, model = distribution(snapshot, known, ctx)
    cfg = settings.SCREENING
    positives = [c for c, v in known.items() if v and c in snapshot.symptoms]
    ranked = list(dist.items())
    top_code, top_score = ranked[0] if ranked else (None, 0.0)
    trace = {
        "model_version": model.version_label if model else None,
        "scoring": "classifier" if model else "knowledge_base_fallback",
        "top_scores": {c: round(p, 4) for c, p in ranked[:6]},
        "rules_fired": [r["code"] for r in fired],
        "known": known,
        "context": {k: v for k, v in ctx.items() if not k.startswith("_")},
    }

    # Symptoms none of the leading candidates explain well
    leading = [c for c, _ in ranked[:3]]
    unexplained = [
        snapshot.symptoms[s]["name"]
        for s in positives
        if leading and max(snapshot.likelihood(c, s) for c in leading) < 0.1 and not snapshot.symptoms[s]["red_flag"]
    ]

    urgent_rules = [r for r in fired if r["level"] == "urgent"]
    indicators = [
        {"kind": "warning_sign", "rule_code": r["code"], "label": r["title"], "strength": "", "score": None,
         "explanation": r["message"], "supporting": r["matched"]}
        for r in urgent_rules
    ]

    insufficient = len(positives) < cfg["MIN_POSITIVE_SYMPTOMS"] or top_score < cfg["MIN_TOP_SCORE"] or top_code is None
    if insufficient:
        urgency = "urgent" if urgent_rules else ("see_soon" if ctx.get("severity") == "severe" or ctx.get("duration") == "more_than_week" else "self_care")
        reason = (
            "You told us about only one symptom, so there isn't enough to compare against known patterns."
            if len(positives) < cfg["MIN_POSITIVE_SYMPTOMS"]
            else "Your symptoms don't clearly match any single pattern this system knows."
        )
        steps = [a for r in urgent_rules for a in r["actions"]] or [
            "Rest, drink enough water and keep track of how you feel.",
            "If your symptoms continue, get worse or worry you, visit the health centre.",
        ]
        return {
            "outcome": "insufficient",
            "urgency": urgency,
            "kind": "medical",
            "headline": "We can't give a confident screening result",
            "explanation": reason + " That isn't a sign that nothing is wrong. It means a health worker is better placed to assess you.",
            "next_steps": steps,
            "avoid": ["Don't start antibiotics or antimalarials without being tested or examined."],
            "seek_care_if": ["Symptoms get worse or new symptoms appear", "You develop a high fever, trouble breathing or severe pain"],
            "sources": [{"name": r["source"], "url": "", "review_status": r["review_status"]} for r in urgent_rules],
            "uncertainty_note": reason,
            "indicators": indicators,
            "first_aid": first_aid.build(snapshot, known, ctx, fired, []),
            "trace": trace,
        }

    # Possible conditions (pattern matches, not diagnoses)
    for rank, (code, score) in enumerate(ranked[:3]):
        if score < 0.10 and rank > 0:
            break
        info = snapshot.conditions[code]
        supporting = sorted(
            (s for s in positives if info.likelihoods.get(s, 0) >= 0.3), key=lambda s: -info.likelihoods[s]
        )
        if rank > 0 and not supporting:
            continue  # a lower-ranked match with none of the reported symptoms adds noise, not information
        against = [s for s, v in known.items() if v is False and info.likelihoods.get(s, 0) >= 0.6]
        strength = "strong" if score >= 0.6 else ("moderate" if score >= 0.3 else "weak")
        text = ""
        if supporting:
            text = f"{info.name} commonly causes {_join([snapshot.symptoms[s]['name'] for s in supporting[:4]])}, which you reported."
        if against:
            text += f" You said you don't have {_join([snapshot.symptoms[s]['name'] for s in against[:2]])}, which usually comes with it."
        indicators.append({
            "kind": "condition_match", "condition_code": code, "label": info.name, "strength": strength,
            "score": round(score, 4), "explanation": text.strip(), "supporting": supporting,
        })

    top = snapshot.conditions[top_code]
    urgency = top.baseline_urgency
    reasons = []
    if ctx.get("severity") == "severe" and urgency in ("self_care", "see_soon"):
        urgency = _bump(urgency)
        reasons.append("you rated your symptoms as severe")
    if DURATION_MIN_DAYS.get(ctx.get("duration"), 0) > top.duration[1]:
        urgency = _bump(urgency)
        reasons.append("they have lasted longer than expected")
    risk_factors = []
    if ctx.get("is_pregnant"):
        risk_factors.append("You may be pregnant")
    if (ctx.get("genotype") or "").upper() in ("SS", "SC"):
        risk_factors.append(f"Your genotype is {ctx['genotype'].upper()}")
    if ctx.get("has_chronic_condition"):
        risk_factors.append("You have a long-term health condition")
    if (ctx.get("age") or 0) >= 60:
        risk_factors.append("You are 60 or older")
    if risk_factors and urgency == "self_care":
        urgency = "see_soon"
        reasons.append("of your personal risk factors")
    for rf in risk_factors:
        indicators.append({"kind": "risk_factor", "label": rf, "strength": "", "score": None, "explanation": "", "supporting": []})
    if urgent_rules:
        urgency = "urgent"
        reasons.append("you reported a warning sign")

    self_care, avoid, seek_care, sources = _guidance(top_code)
    steps = []
    if urgency == "urgent":
        steps.append("Get seen at a clinic or hospital today.")
        for r in urgent_rules:
            steps += [a for a in r["actions"] if a not in steps]
    elif urgency == "see_soon":
        steps.append("Visit the health centre or a clinic within the next 1 to 3 days.")
    steps += [s for s in self_care if s not in steps]

    score = ranked[0][1]
    # First aid, not diagnosis: the result never names an illness. The likely patterns stay in
    # `indicators` for the engine trace, staff and clinicians, and drive the first-aid advice.
    headline = {
        "self_care": "Here's how to look after yourself",
        "see_soon": "Here's what to do until you're seen",
        "urgent": "Get seen today. Here's what to do in the meantime",
    }.get(urgency, "Here's what to do until you're seen")
    explanation = (
        "UNIMED AI doesn't tell you what illness you have. A health worker can, often with a quick test. "
        "Until then, the steps below help you stay safe and feel better."
    )
    if reasons:
        explanation += " We've raised the urgency because " + _join(reasons) + "."

    note = ""
    if score < 0.6 and len(ranked) > 1:
        note = "More than one condition fits your answers, so treat this as a starting point for a conversation with a health worker."
    if unexplained:
        note = (note + " " if note else "") + f"Some of what you reported ({_join(unexplained)}) doesn't fit this pattern and should be checked by a health worker."

    return {
        "outcome": "assessment",
        "urgency": urgency,
        "kind": "medical",
        "headline": headline,
        "explanation": explanation,
        "next_steps": steps,
        "avoid": avoid,
        "seek_care_if": seek_care,
        "sources": sources + [{"name": r["source"], "url": "", "review_status": r["review_status"]} for r in urgent_rules],
        "uncertainty_note": note,
        "indicators": indicators,
        "first_aid": first_aid.build(snapshot, known, ctx, fired, [c for c, p in ranked[:3] if p >= 0.10]),
        "trace": trace,
    }
