"""
Deterministic warning-sign rules.

A rule fires when:
  - every code in "all" is reported present, and
  - at least one code in "any" is present (if "any" is given), and
  - every "context" condition holds (pregnancy, temperature, duration, genotype).
"""
from .knowledge import LEVELS


def _context_matches(context_rule, ctx):
    for key, expected in context_rule.items():
        if key == "temperature_min":
            temp = ctx.get("temperature_c")
            if temp is None or float(temp) < float(expected):
                return False
        elif key == "duration":
            if ctx.get("duration") != expected:
                return False
        elif key == "genotype":
            if (ctx.get("genotype") or "").upper() != expected:
                return False
        elif ctx.get(key) != expected:
            return False
    return True


def evaluate_rules(rules, present_codes, ctx):
    present = set(present_codes)
    fired = []
    for rule in rules:
        logic = rule["logic"] or {}
        all_codes = logic.get("all", [])
        any_codes = logic.get("any", [])
        if all_codes and not set(all_codes) <= present:
            continue
        if any_codes and not present.intersection(any_codes):
            continue
        if "context" in logic and not _context_matches(logic["context"], ctx):
            continue
        if not all_codes and not any_codes and "context" not in logic:
            continue
        matched = sorted(present.intersection(set(all_codes) | set(any_codes)))
        fired.append({**rule, "matched": matched})

    # Most serious first; drop a lower-level rule when a higher one already covers the same symptoms.
    fired.sort(key=lambda r: -LEVELS.index(r["level"]))
    kept = []
    for rule in fired:
        if any(k["level"] != rule["level"] and set(rule["matched"]) and set(rule["matched"]) <= set(k["matched"]) for k in kept):
            continue
        kept.append(rule)
    return kept


def highest_level(fired):
    if not fired:
        return None
    return max((r["level"] for r in fired), key=LEVELS.index)
