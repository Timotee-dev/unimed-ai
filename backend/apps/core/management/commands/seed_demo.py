from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.professionals.models import HealthcareProfessional, ProfessionalVerification
from apps.users.models import ConsentRecord, UserProfile

DEMO_PASSWORD = "Unimed@2026"


class Command(BaseCommand):
    help = "Create demo accounts (admin, verified professional, patient) for local testing and presentations."

    def add_arguments(self, parser):
        parser.add_argument("--password", default=DEMO_PASSWORD)

    @transaction.atomic
    def handle(self, *args, **opts):
        pw = opts["password"]
        admin, created = User.objects.get_or_create(
            email="admin@unimedai.ng",
            defaults={"first_name": "Platform", "last_name": "Admin", "role": "admin", "is_staff": True, "is_superuser": True, "email_verified": True},
        )
        if created:
            admin.set_password(pw)
            admin.save()

        doc, created = User.objects.get_or_create(
            email="doctor@unimedai.ng",
            defaults={"first_name": "Adaeze", "last_name": "Okafor", "role": "professional", "email_verified": True},
        )
        if created:
            doc.set_password(pw)
            doc.save()
        UserProfile.objects.get_or_create(user=doc)
        pro, _ = HealthcareProfessional.objects.get_or_create(
            user=doc,
            defaults={"profession": "doctor", "regulator": "MDCN", "license_number": "DEMO-00000", "institution": "University Health Centre",
                      "specialty": "General practice", "is_verified": True, "verified_at": timezone.now()},
        )
        if not pro.verifications.exists():
            ProfessionalVerification.objects.create(professional=pro, status="approved", reviewer=admin, reviewed_at=timezone.now(), reviewer_notes="Demo account")

        patient, created = User.objects.get_or_create(
            email="student@unimedai.ng", defaults={"first_name": "Tobi", "last_name": "Adeyemi", "role": "patient", "email_verified": True}
        )
        if created:
            patient.set_password(pw)
            patient.save()
            for kind in ("terms", "data_processing"):
                ConsentRecord.objects.create(user=patient, kind=kind, version="2026-11")
        UserProfile.objects.update_or_create(user=patient, defaults={"sex": "male", "genotype": "AA", "blood_group": "O+", "phone": "08000000000"})

        self.stdout.write(self.style.SUCCESS(f"Demo accounts ready (password: {pw}):"))
        for u in (admin, doc, patient):
            self.stdout.write(f"  {u.role:<13} {u.email}")
