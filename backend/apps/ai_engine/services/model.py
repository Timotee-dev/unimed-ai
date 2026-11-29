"""
Screening classifier: training, evaluation and inference.

Training data
-------------
There is no public, clinically validated Nigerian symptom dataset we can use, so the
model is trained on patient records *simulated* from the knowledge base: each condition
lists how often each symptom occurs (from the cited guidelines), and we sample many
plausible presentations from those frequencies, including missing answers and
explicit "no" answers. Evaluation then uses separately written clinical vignettes.

This is a development dataset. The model must be re-validated on real, anonymised,
clinician-labelled cases before any clinical use. The system records this status on
every AIModelVersion and shows it to administrators.
"""
import hashlib
import json
import logging
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
from django.conf import settings
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import BernoulliNB

from .knowledge import BACKGROUND_RATE, load_json

DURATIONS = ["less_than_day", "1_3_days", "4_7_days", "more_than_week"]
SEVERITIES = ["mild", "moderate", "severe"]
SEVERITY_PRIOR = {
    "self_care": [0.55, 0.35, 0.10],
    "see_soon": [0.30, 0.50, 0.20],
    "urgent": [0.15, 0.45, 0.40],
}
REPORT_RATE = 0.88     # chance a symptom the person has gets reported
logger = logging.getLogger(__name__)
NEGATIVE_RATE = 0.4    # chance any symptom they don't have gets an explicit "no" during follow-up
SAFETY_ASK_RATE = 0.95 # warning signs linked to a reported symptom are almost always asked


def duration_bucket(days):
    if days < 1:
        return "less_than_day"
    if days <= 3:
        return "1_3_days"
    if days <= 7:
        return "4_7_days"
    return "more_than_week"


class FeatureSpace:
    def __init__(self, symptom_codes):
        self.symptom_codes = list(symptom_codes)
        self.index = {code: i for i, code in enumerate(self.symptom_codes)}
        n = len(self.symptom_codes)
        self.names = [f"has:{c}" for c in self.symptom_codes] + [f"not:{c}" for c in self.symptom_codes]
        self.names += [f"duration:{d}" for d in DURATIONS] + [f"severity:{s}" for s in SEVERITIES]
        self.size = 2 * n + len(DURATIONS) + len(SEVERITIES)

    def encode(self, known, duration, severity):
        """known: {symptom_code: True/False}. Unknown codes are ignored."""
        x = np.zeros(self.size, dtype=np.float32)
        n = len(self.symptom_codes)
        for code, present in known.items():
            i = self.index.get(code)
            if i is None:
                continue
            x[i if present else n + i] = 1.0
        if duration in DURATIONS:
            x[2 * n + DURATIONS.index(duration)] = 1.0
        if severity in SEVERITIES:
            x[2 * n + len(DURATIONS) + SEVERITIES.index(severity)] = 1.0
        return x


# ---------------------------------------------------------------- data simulation

def simulate_cases(snapshot, per_condition=700, seed=7):
    rng = np.random.default_rng(seed)
    space = FeatureSpace(sorted(snapshot.symptoms))
    red_flag_codes = {c for c, s in snapshot.symptoms.items() if s["red_flag"]}
    X, y = [], []
    for code, cond in sorted(snapshot.conditions.items()):
        # Common conditions get more simulated cases so the model learns realistic base rates.
        # Rare but dangerous conditions keep a floor; warning-sign rules cover them independently.
        n_cases = int(per_condition * max(cond.prevalence, 0.4))
        for _ in range(n_cases):
            has = {}
            for s in space.symptom_codes:
                p = cond.likelihoods.get(s, BACKGROUND_RATE / (3 if s in red_flag_codes else 1))
                has[s] = rng.random() < p
            if not any(has.values()):
                top = max(cond.likelihoods, key=cond.likelihoods.get)
                has[top] = True

            known = {}
            for s, present in has.items():
                if present and rng.random() < REPORT_RATE:
                    known[s] = True
            # Mirror the real interview: safety questions follow from what was reported,
            # then a spread of other questions gets explicit answers.
            for reported in [s for s, v in known.items() if v]:
                for probe in snapshot.safety_probes.get(reported, []):
                    if probe in space.index and probe not in known and rng.random() < SAFETY_ASK_RATE:
                        known[probe] = has[probe]
            for s, present in has.items():
                if s not in known and not present and rng.random() < NEGATIVE_RATE:
                    known[s] = False
            if not any(known.values()):
                known[max((s for s in has if has[s]), key=lambda s: cond.likelihoods.get(s, 0))] = True

            lo, hi = cond.duration
            days = rng.uniform(max(lo - 0.5, 0), hi * 1.3 + 0.5)
            duration = duration_bucket(days) if rng.random() > 0.1 else rng.choice(DURATIONS)
            severity = rng.choice(SEVERITIES, p=SEVERITY_PRIOR.get(cond.baseline_urgency, SEVERITY_PRIOR["see_soon"]))
            X.append(space.encode(known, duration, severity))
            y.append(code)
    return np.vstack(X), np.array(y), space


# ---------------------------------------------------------------- evaluation helpers

def per_class_metrics(y_true, y_pred, labels):
    cm = confusion_matrix(y_true, y_pred, labels=labels)
    precision, recall, f1, support = precision_recall_fscore_support(y_true, y_pred, labels=labels, zero_division=0)
    total = cm.sum()
    rows = {}
    for i, label in enumerate(labels):
        tp = cm[i, i]
        fn = cm[i, :].sum() - tp
        fp = cm[:, i].sum() - tp
        tn = total - tp - fn - fp
        rows[label] = {
            "precision": round(float(precision[i]), 3),
            "recall_sensitivity": round(float(recall[i]), 3),
            "specificity": round(float(tn / (tn + fp)) if (tn + fp) else 0.0, 3),
            "f1": round(float(f1[i]), 3),
            "support": int(support[i]),
        }
    return rows, cm.tolist()


def top_k_accuracy(proba, y_true, classes, k=3):
    top = np.argsort(-proba, axis=1)[:, :k]
    idx = {c: i for i, c in enumerate(classes)}
    return float(np.mean([idx[t] in row for t, row in zip(y_true, top)]))


def evaluate_vignettes(model, space, classes, vignettes):
    X, y, misses = [], [], []
    for v in vignettes:
        known = {s: True for s in v["present"]}
        known.update({s: False for s in v.get("absent", [])})
        X.append(space.encode(known, v["duration"], v["severity"]))
        y.append(v["expected"])
    X = np.vstack(X)
    proba = model.predict_proba(X)
    pred = classes[np.argmax(proba, axis=1)]
    for v, p, row in zip(vignettes, pred, proba):
        if p != v["expected"]:
            top3 = [classes[i] for i in np.argsort(-row)[:3]]
            misses.append({"id": v["id"], "expected": v["expected"], "predicted": str(p), "top3": [str(t) for t in top3]})
    return {
        "cases": len(vignettes),
        "top1_accuracy": round(float(accuracy_score(y, pred)), 3),
        "top3_accuracy": round(top_k_accuracy(proba, np.array(y), list(classes)), 3),
        "misses": misses,
    }


# ---------------------------------------------------------------- training

def train(snapshot, per_condition=700, seed=7):
    X, y, space = simulate_cases(snapshot, per_condition=per_condition, seed=seed)
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, stratify=y, random_state=seed)

    candidates = {
        "logistic_regression": LogisticRegression(C=0.8, max_iter=3000),
        "bernoulli_naive_bayes": BernoulliNB(alpha=0.5),
        "random_forest": RandomForestClassifier(n_estimators=150, min_samples_leaf=3, random_state=seed, n_jobs=1),
    }
    comparison = {}
    for name, clf in candidates.items():
        clf.fit(X_train, y_train)
        pred = clf.predict(X_test)
        comparison[name] = {
            "accuracy": round(float(accuracy_score(y_test, pred)), 3),
            "macro_f1": round(float(f1_score(y_test, pred, average="macro")), 3),
            "top3_accuracy": round(top_k_accuracy(clf.predict_proba(X_test), y_test, list(clf.classes_)), 3),
        }

    # Logistic regression is preferred when it is within 1 point of the best macro-F1:
    # its probabilities are better behaved and its weights can be inspected by clinicians.
    best_f1 = max(m["macro_f1"] for m in comparison.values())
    chosen = "logistic_regression" if comparison["logistic_regression"]["macro_f1"] >= best_f1 - 0.01 else max(comparison, key=lambda k: comparison[k]["macro_f1"])
    model = candidates[chosen]
    classes = model.classes_
    pred = model.predict(X_test)
    per_class, cm = per_class_metrics(y_test, pred, list(classes))

    vignettes = load_json("vignettes.json")["conditions"]
    vignette_eval = evaluate_vignettes(model, space, classes, vignettes)

    metrics = {
        "held_out_simulated": {
            "cases": int(len(y_test)),
            "accuracy": round(float(accuracy_score(y_test, pred)), 3),
            "macro_f1": round(float(f1_score(y_test, pred, average="macro")), 3),
            "top3_accuracy": round(top_k_accuracy(model.predict_proba(X_test), y_test, list(classes)), 3),
            "per_class": per_class,
            "confusion_matrix": {"labels": list(classes), "matrix": cm},
        },
        "clinical_vignettes": vignette_eval,
        "algorithm_comparison": comparison,
    }
    summary = {
        "training_cases": int(len(y_train)),
        "test_cases": int(len(y_test)),
        "conditions": len(classes),
        "features": space.size,
        "data_source": "Simulated from knowledge-base symptom frequencies (development dataset, not clinically validated)",
        "chosen_algorithm": chosen,
        "seed": seed,
    }
    return model, space, classes, metrics, summary


def save_artifact(model, space, classes, version):
    out_dir = Path(settings.AI_ARTIFACT_DIR)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"screening-{version}.joblib"
    joblib.dump({"model": model, "symptom_codes": space.symptom_codes, "classes": list(classes), "version": version}, path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return path, digest


def new_version_label():
    return datetime.now().strftime("v%Y.%m.%d-%H%M%S")


# ---------------------------------------------------------------- inference

class LoadedModel:
    def __init__(self, bundle, version_pk, version_label):
        self.model = bundle["model"]
        self.space = FeatureSpace(bundle["symptom_codes"])
        self.classes = list(bundle["classes"])
        self.version_pk = version_pk
        self.version_label = version_label

    def predict(self, known, duration, severity, allowed=None):
        x = self.space.encode(known, duration, severity).reshape(1, -1)
        proba = self.model.predict_proba(x)[0]
        scores = {c: float(p) for c, p in zip(self.classes, proba)}
        if allowed is not None:
            scores = {c: p for c, p in scores.items() if c in allowed}
        total = sum(scores.values()) or 1.0
        return {c: p / total for c, p in sorted(scores.items(), key=lambda kv: -kv[1])}


@lru_cache(maxsize=2)
def _load(path, sha, version_pk, version_label):
    file = Path(path)
    if not file.is_absolute():
        file = Path(settings.AI_ARTIFACT_DIR) / file
    if hashlib.sha256(file.read_bytes()).hexdigest() != sha:
        raise RuntimeError(f"Model artefact {file.name} failed its integrity check.")
    return LoadedModel(joblib.load(file), version_pk, version_label)


def get_active_model():
    """The live model, or None. A missing or corrupt artefact must never break a screening:
    the engine then falls back to knowledge-base scoring and records that in the result trace."""
    from apps.ai_engine.models import AIModelVersion

    version = AIModelVersion.objects.filter(is_active=True).first()
    if version is None:
        return None
    try:
        return _load(version.artifact_path, version.artifact_sha256, version.pk, version.version)
    except Exception:
        logger.exception("Could not load screening model %s. Using knowledge-base scoring instead.", version.version)
        return None


def metrics_markdown(metrics, summary, version):
    """Human-readable evaluation report for docs/ and the presentation."""
    h = metrics["held_out_simulated"]
    v = metrics["clinical_vignettes"]
    lines = [
        f"# Screening model evaluation: {version}",
        "",
        f"Algorithm: **{summary['chosen_algorithm'].replace('_', ' ')}**  ",
        f"Training cases: {summary['training_cases']:,} (simulated)  ",
        f"Conditions: {summary['conditions']}  ",
        f"Features: {summary['features']}",
        "",
        "> Data source: " + summary["data_source"],
        "",
        "## Algorithm comparison (held-out simulated cases)",
        "",
        "| Algorithm | Accuracy | Macro F1 | Top-3 accuracy |",
        "|---|---|---|---|",
    ]
    for name, m in metrics["algorithm_comparison"].items():
        lines.append(f"| {name.replace('_', ' ')} | {m['accuracy']:.3f} | {m['macro_f1']:.3f} | {m['top3_accuracy']:.3f} |")
    lines += [
        "",
        "## Clinical vignettes",
        "",
        f"{v['cases']} hand-written cases. Top-1 accuracy **{v['top1_accuracy']:.0%}**, top-3 accuracy **{v['top3_accuracy']:.0%}**.",
        "",
    ]
    if v["misses"]:
        lines += ["| Case | Expected | Predicted | Top 3 |", "|---|---|---|---|"]
        for m in v["misses"]:
            lines.append(f"| {m['id']} | {m['expected']} | {m['predicted']} | {', '.join(m['top3'])} |")
        lines.append("")
    lines += [
        "## Per-condition results (held-out simulated cases)",
        "",
        "| Condition | Precision | Sensitivity | Specificity | F1 | n |",
        "|---|---|---|---|---|---|",
    ]
    for label, m in h["per_class"].items():
        lines.append(f"| {label} | {m['precision']:.3f} | {m['recall_sensitivity']:.3f} | {m['specificity']:.3f} | {m['f1']:.3f} | {m['support']} |")
    lines += ["", "Confusion matrix labels (rows = true, columns = predicted):", "", "```", json.dumps(h["confusion_matrix"]["labels"]), "```", ""]
    return "\n".join(lines)
