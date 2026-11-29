import csv
from datetime import date

from django.core.management.base import BaseCommand, CommandError

from apps.care.models import HealthFacility

YES = {"yes", "y", "true", "1"}


class Command(BaseCommand):
    help = "Import or update health facilities from a CSV file (see docs/facilities-template.csv)."

    def add_arguments(self, parser):
        parser.add_argument("path")

    def handle(self, path, **opts):
        kinds = {k for k, _ in HealthFacility.Kind.choices}
        created = updated = 0
        try:
            fh = open(path, newline="", encoding="utf-8-sig")
        except OSError as exc:
            raise CommandError(str(exc))
        with fh:
            for line, row in enumerate(csv.DictReader(fh), start=2):
                row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
                if not row.get("name") or row["name"].upper().startswith("EXAMPLE"):
                    continue
                kind = row.get("kind", "").lower().replace(" ", "_")
                if kind not in kinds:
                    raise CommandError(f"Line {line}: kind must be one of {', '.join(sorted(kinds))}")
                values = {
                    "kind": kind, "address": row.get("address", ""), "town": row.get("town") or "Ondo",
                    "phone": row.get("phone", ""), "hours": row.get("hours", ""), "services": row.get("services", ""),
                    "open_24h": row.get("open_24h", "").lower() in YES,
                    "has_emergency_unit": row.get("has_emergency_unit", "").lower() in YES,
                    "latitude": float(row["latitude"]) if row.get("latitude") else None,
                    "longitude": float(row["longitude"]) if row.get("longitude") else None,
                    "verified_on": date.fromisoformat(row["verified_on"]) if row.get("verified_on") else None,
                }
                _, was_created = HealthFacility.objects.update_or_create(name=row["name"], town=values["town"], defaults=values)
                created += was_created
                updated += not was_created
        self.stdout.write(self.style.SUCCESS(f"Imported facilities: {created} new, {updated} updated."))
