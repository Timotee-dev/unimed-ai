"""
Choosing follow-up questions.

1. Safety first: if a reported symptom has known warning signs (fever -> stiff neck,
   unusual bleeding...), we ask about those before anything else.
2. Then we pick the questions expected to reduce uncertainty the most, i.e. the
   symptoms with the highest expected information gain over the current
   probability distribution across candidate conditions.
"""
import math


def _entropy(dist):
    return -sum(p * math.log2(p) for p in dist.values() if p > 0)


def _update(dist, snapshot, symptom, present):
    post = {}
    for c, p in dist.items():
        like = snapshot.likelihood(c, symptom)
        post[c] = p * (like if present else 1 - like)
    total = sum(post.values()) or 1.0
    return {c: p / total for c, p in post.items()}


def information_gain(dist, snapshot, symptom):
    p_yes = sum(p * snapshot.likelihood(c, symptom) for c, p in dist.items())
    if p_yes <= 0 or p_yes >= 1:
        return 0.0
    h_after = p_yes * _entropy(_update(dist, snapshot, symptom, True)) + (1 - p_yes) * _entropy(_update(dist, snapshot, symptom, False))
    return _entropy(dist) - h_after


def _applies(snapshot, code, sex):
    info = snapshot.symptoms.get(code)
    if info is None:
        return False
    return not info["sex"] or not sex or info["sex"] == sex


def safety_questions(snapshot, known, ctx, asked):
    present = [c for c, v in known.items() if v]
    seen, out = set(), []
    keys = present + (["_pregnant"] if ctx.get("is_pregnant") else [])
    for key in keys:
        for code in snapshot.safety_probes.get(key, []):
            if code in known or code in asked or code in seen or not _applies(snapshot, code, ctx.get("sex")):
                continue
            seen.add(code)
            out.append(code)
    return out


def discriminative_questions(snapshot, dist, known, ctx, asked, limit):
    top = dict(list(dist.items())[:8])  # focus on the leading candidates
    total = sum(top.values()) or 1.0
    top = {c: p / total for c, p in top.items()}
    candidates = set()
    for c in top:
        candidates.update(snapshot.conditions[c].likelihoods)
    scored = []
    for code in candidates:
        if code in known or code in asked or snapshot.symptoms.get(code, {}).get("red_flag"):
            continue
        if not _applies(snapshot, code, ctx.get("sex")):
            continue
        gain = information_gain(top, snapshot, code)
        if gain > 0.02:
            scored.append((gain, code))
    scored.sort(reverse=True)
    return [code for _, code in scored[:limit]]
