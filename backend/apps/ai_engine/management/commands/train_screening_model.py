from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.ai_engine.models import AIModelVersion
from apps.ai_engine.services import model as model_service
from apps.ai_engine.services.emergency import evaluate_rules, highest_level
from apps.ai_engine.services.knowledge import get_snapshot, load_json


class Command(BaseCommand):
    help = "Train the screening classifier from the knowledge base, evaluate it and register a new model version."

    def add_arguments(self, parser):
        parser.add_argument("--per-condition", type=int, default=700)
        parser.add_argument("--seed", type=int, default=7)
        parser.add_argument("--activate", action="store_true", help="Make this the live model if it passes the quality gate")
        parser.add_argument("--min-top3", type=float, default=0.85, help="Minimum vignette top-3 accuracy to allow activation")

    def handle(self, *args, **opts):
        snapshot = get_snapshot(force=True)
        if not snapshot.conditions:
            raise CommandError("No conditions found. Run `python manage.py load_knowledge` first.")

        self.stdout.write("Checking warning-sign rules against emergency vignettes...")
        rule_failures = []
        for case in load_json("vignettes.json")["emergency"]:
            ctx = dict(case["context"])
            level = highest_level(evaluate_rules(snapshot.rules, case["present"], ctx))
            if level != case["expected"]:
                rule_failures.append(f"{case['id']}: expected {case['expected']}, got {level}")
        if rule_failures:
            raise CommandError("Warning-sign rules failed:\n  " + "\n  ".join(rule_failures))
        self.stdout.write(self.style.SUCCESS("  all emergency vignettes behave as expected"))

        self.stdout.write("Training...")
        clf, space, classes, metrics, summary = model_service.train(snapshot, per_condition=opts["per_condition"], seed=opts["seed"])
        version = model_service.new_version_label()
        path, digest = model_service.save_artifact(clf, space, classes, version)

        held, vig = metrics["held_out_simulated"], metrics["clinical_vignettes"]
        self.stdout.write(f"  algorithm comparison: {metrics['algorithm_comparison']}")
        self.stdout.write(f"  chosen: {summary['chosen_algorithm']}")
        self.stdout.write(f"  held-out simulated: accuracy {held['accuracy']}, macro F1 {held['macro_f1']}, top-3 {held['top3_accuracy']}")
        self.stdout.write(f"  clinical vignettes: top-1 {vig['top1_accuracy']}, top-3 {vig['top3_accuracy']} ({vig['cases']} cases)")
        for miss in vig["misses"]:
            self.stdout.write(f"    miss {miss['id']}: expected {miss['expected']}, got {miss['predicted']} (top-3 {miss['top3']})")

        with transaction.atomic():
            record = AIModelVersion.objects.create(
                version=version,
                algorithm=summary["chosen_algorithm"],
                artifact_path=path.name,
                artifact_sha256=digest,
                knowledge_fingerprint=snapshot.fingerprint,
                training_summary=summary,
                metrics=metrics,
                notes="Trained on simulated cases from the knowledge base. Requires clinical validation on real cases before clinical use.",
            )
            passed = vig["top3_accuracy"] >= opts["min_top3"]
            if opts["activate"]:
                if not passed:
                    raise CommandError(f"Vignette top-3 accuracy {vig['top3_accuracy']} is below the gate of {opts['min_top3']}. Not activated.")
                AIModelVersion.objects.filter(is_active=True).update(is_active=False)
                record.is_active = True
                record.activated_at = timezone.now()
                record.save(update_fields=["is_active", "activated_at"])

        report_dir = Path(settings.PROJECT_ROOT) / "docs" / "model-reports"
        report_dir.mkdir(parents=True, exist_ok=True)
        (report_dir / f"{version}.md").write_text(model_service.metrics_markdown(metrics, summary, version), encoding="utf-8")
        state = "active" if record.is_active else "registered (not active)"
        self.stdout.write(self.style.SUCCESS(f"Model {version} {state}. Report: docs/model-reports/{version}.md"))
