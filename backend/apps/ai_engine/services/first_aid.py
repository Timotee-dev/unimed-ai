"""
First aid for a screening: what to do right now.

Three parts, all taken from reviewed knowledge files, never generated:
  1. Guides: step-by-step first aid linked to the warning signs that fired, the likely
     condition, and the symptoms reported (e.g. CPR, asthma attack, dehydration).
  2. Symptom relief: practical steps for each symptom the person has.
  3. Medicines: over-the-counter doses, each checked against pregnancy, allergies,
     long-term conditions, symptoms and suspected conditions. Unsafe ones are shown
     as "don't take this" with the reason, not hidden, so people know why.
"""
from functools import lru_cache

from apps.core.contacts import fill

from .knowledge import load_json

MAX_GUIDES = 3
MAX_SYMPTOMS = 8
SEVERITY_ORDER = {"emergency": 0, "urgent": 1, "minor": 2}
PAINKILLERS = {"paracetamol", "ibuprofen"}


@lru_cache(maxsize=1)
def _symptom_care():
    return {k: v for k, v in load_json("symptom_care.json").items() if not k.startswith("_")}


@lru_cache(maxsize=1)
def _medicines():
    return {m["code"]: m for m in load_json("medicines.json")}


def guide_dict(p):
    return {
        "code": p.code, "title": p.title, "severity": p.severity, "summary": fill(p.summary),
        "steps": fill(p.steps), "do_not": fill(p.do_not), "get_help": fill(p.get_help),
        "tool": p.tool, "source": {"name": p.source_name, "url": p.source_url}, "review_status": p.review_status,
        "clinician": p.clinician if p.review_status == "approved" else "",
    }


def medicine_check(code, ctx, present, suspected, rule_codes):
    """Return the medicine card for this person: dose details, or a block with a reason."""
    med = _medicines()[code]
    reasons = []
    for rule in med["avoid_if"]:
        kind = rule["type"]
        hit = False
        if kind == "pregnant":
            hit = bool(ctx.get("is_pregnant"))
        elif kind == "text":
            text = (ctx.get("_" + rule["field"]) or "").lower()
            hit = any(word in text for word in rule["any"])
        elif kind == "symptom":
            hit = bool(present.intersection(rule["any"]))
        elif kind == "condition":
            hit = bool(suspected.intersection(rule["any"]))
        elif kind == "rule":
            hit = bool(rule_codes.intersection(rule["any"]))
        if hit:
            reasons.append(rule["reason"])
    card = {
        "code": code, "name": med["name"], "for": med["for"], "source": med["source"],
        "safe": not reasons, "reasons": reasons,
    }
    if not reasons:
        card.update({"dose": med["dose"], "max": med["max"], "how": med["how"], "notes": med["notes"]})
    return card


def build(snapshot, known, ctx, fired=(), condition_codes=()):
    from apps.medical_guidelines.models import FirstAidProtocol

    present = {c for c, v in known.items() if v}
    rule_codes = {r["code"] for r in fired}
    emergency = any(r["level"] == "emergency" for r in fired)
    suspected = set(condition_codes)

    # 1. Guides: warning signs first (most serious first), then the likely condition, then symptoms
    wanted = []
    for rule in sorted(fired, key=lambda r: 0 if r["level"] == "emergency" else 1):
        wanted += rule.get("first_aid", [])
    for code in ([] if emergency else list(condition_codes)[:1]):
        info = snapshot.conditions.get(code)
        if info:
            wanted += info.first_aid
    care = _symptom_care()
    for code in known:
        if known[code] and care.get(code, {}).get("protocol"):
            wanted.append(care[code]["protocol"])
    order = list(dict.fromkeys(wanted))
    protocols = {p.code: p for p in FirstAidProtocol.objects.filter(code__in=order)}
    guides = [protocols[c] for c in order if c in protocols]
    if fired:
        # With a warning sign, lead with emergency guides; drop everyday ones that would distract.
        guides = [g for g in guides if g.severity != "minor"] or guides
    guides = sorted(guides[: MAX_GUIDES + 2], key=lambda g: SEVERITY_ORDER.get(g.severity, 3))[:MAX_GUIDES]

    # 2. Symptom relief, for symptoms the person has (most specific first)
    relief = []
    for code in known:
        if known[code] and code in care and code in snapshot.symptoms:
            relief.append({"symptom": code, "name": snapshot.symptoms[code]["name"], "steps": fill(care[code]["steps"])})
    relief = relief[:MAX_SYMPTOMS]

    # 3. Medicines named by the relief steps and guides
    med_codes = []
    if not emergency:
        # In an emergency, only medicines that are part of the emergency guide (e.g. aspirin for a
        # heart attack). General painkillers can wait for a health worker and may hide signs.
        for item in relief:
            med_codes += care[item["symptom"]]["medicines"]
    for g in guides:
        med_codes += g.medicines
    if "heart_attack" not in {g.code for g in guides}:
        med_codes = [m for m in med_codes if m != "aspirin_heart"]
    medicines = [medicine_check(m, ctx, present, suspected, rule_codes) for m in dict.fromkeys(med_codes)]
    medicines.sort(key=lambda m: not m["safe"])

    note = ""
    if emergency:
        note = "Hold off on painkillers and other medicines until a health worker has seen you, unless a guide above says otherwise."
    else:
        painkillers = [m for m in medicines if m["code"] in PAINKILLERS]
        if painkillers and not any(m["safe"] for m in painkillers):
            note = "None of the usual painkillers look safe for you. Ask a pharmacist or health worker what you can take."
    return {"guides": [guide_dict(g) for g in guides], "symptom_relief": relief, "medicines": medicines, "medicine_note": note}
