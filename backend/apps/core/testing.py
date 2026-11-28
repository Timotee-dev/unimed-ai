import tempfile
from pathlib import Path

from django.core.management import call_command
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.users.models import UserProfile

_TMP = Path(tempfile.mkdtemp(prefix="unimed-test-"))


@override_settings(AI_ARTIFACT_DIR=_TMP / "artifacts", PROJECT_ROOT=_TMP, THROTTLE_RATES=None)
class EngineTestCase(TestCase):
    """Loads the knowledge base and trains a small model once per test class."""

    train_model = True

    @classmethod
    def setUpTestData(cls):
        call_command("load_knowledge", verbosity=0, stdout=open("/dev/null", "w") if Path("/dev/null").exists() else None)
        if cls.train_model:
            call_command("train_screening_model", per_condition=150, activate=True, min_top3=0.0, stdout=_Silent())

    def make_user(self, email="student@test.ng", role="patient", password="Str0ng!pass", **profile):
        user = User.objects.create_user(email=email, password=password, first_name="Test", last_name="User", role=role, email_verified=True)
        UserProfile.objects.create(user=user, **profile)
        return user

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user)
        return client


class _Silent:
    def write(self, *args, **kwargs):
        pass

    def flush(self):
        pass
