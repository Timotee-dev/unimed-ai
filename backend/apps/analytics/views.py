"""
Administrator API.

Administrators manage the platform but do not get routine access to medical details.
Screening lists show metadata only. Opening one screening's details requires a stated
reason, and that access is written to the audit log.
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.ai_engine.models import AIModelVersion, RedFlagRule
from apps.audit.models import AuditLog
from apps.audit.services import record
from apps.core.permissions import IsAdminRole
from apps.medical_guidelines.models import Condition, FirstAidProtocol
from apps.notifications.models import ContactMessage
from apps.notifications.services import notify
from apps.professionals.models import ProfessionalVerification
from apps.screenings.models import ResultReport, RiskIndicator, ScreeningQuestion, ScreeningResult, ScreeningSession
from apps.screenings.serializers import ScreeningSerializer

User = get_user_model()


def err(message, code=400):
    return Response({"error": {"status": code, "message": message, "fields": {}}}, status=code)


def paginate(request, qs, view, fn):
    paginator = PageNumberPagination()
    page = paginator.paginate_queryset(qs, request, view=view)
    return paginator.get_paginated_response([fn(o) for o in page])


class AdminView(APIView):
    permission_classes = [IsAdminRole]


class DashboardView(AdminView):
    def get(self, request):
        now = timezone.now()
        since = now - timedelta(days=30)
        sessions = ScreeningSession.objects.filter(created_at__gte=since)
        results = ScreeningResult.objects.filter(created_at__gte=since)
        daily = (
            sessions.annotate(day=TruncDate("created_at")).values("day").annotate(n=Count("id")).order_by("day")
        )
        top_conditions = (
            RiskIndicator.objects.filter(kind="condition_match", rank__lte=1, result__created_at__gte=since, condition__isnull=False)
            .values("condition__name").annotate(n=Count("id")).order_by("-n")[:8]
        )
        active = AIModelVersion.objects.filter(is_active=True).first()
        users = User.objects.values("role").annotate(n=Count("id"))
        return Response({
            "users": {row["role"]: row["n"] for row in users},
            "new_users_30d": User.objects.filter(date_joined__gte=since).count(),
            "screenings_30d": sessions.count(),
            "screenings_total": ScreeningSession.objects.count(),
            "outcomes_30d": {r["outcome"]: r["n"] for r in results.values("outcome").annotate(n=Count("id"))},
            "urgency_30d": {r["urgency"]: r["n"] for r in results.values("urgency").annotate(n=Count("id"))},
            "daily_screenings": [{"day": r["day"].isoformat(), "count": r["n"]} for r in daily],
            "top_conditions_30d": [{"name": r["condition__name"], "count": r["n"]} for r in top_conditions],
            "pending_verifications": ProfessionalVerification.objects.filter(status="pending").count(),
            "open_reports": ResultReport.objects.filter(status="open").count(),
            "unhandled_messages": ContactMessage.objects.filter(handled=False).count(),
            "rules_pending_review": RedFlagRule.objects.filter(is_active=True).exclude(review_status="approved").count(),
            "guides_pending_review": FirstAidProtocol.objects.exclude(review_status="approved").count(),
            "active_model": {
                "version": active.version, "algorithm": active.algorithm,
                "vignette_top3": active.metrics.get("clinical_vignettes", {}).get("top3_accuracy"),
                "validation_status": active.get_clinical_validation_status_display(),
            } if active else None,
        })


def user_row(u):
    return {"id": u.pk, "email": u.email, "name": u.get_full_name(), "role": u.role, "is_active": u.is_active,
            "email_verified": u.email_verified, "date_joined": u.date_joined, "last_login": u.last_login}


class UserListView(AdminView):
    def get(self, request):
        qs = User.objects.all()
        q = request.query_params.get("q")
        if q:
            qs = qs.filter(Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
        if request.query_params.get("role"):
            qs = qs.filter(role=request.query_params["role"])
        return paginate(request, qs, self, user_row)


class UserUpdateSerializer(serializers.Serializer):
    is_active = serializers.BooleanField(required=False)
    role = serializers.ChoiceField(choices=["patient", "admin"], required=False)


class UserDetailView(AdminView):
    def patch(self, request, pk):
        user = get_object_or_404(User, pk=pk)
        serializer = UserUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if user == request.user:
            return err("You can't change your own role or status.")
        for key, value in serializer.validated_data.items():
            setattr(user, key, value)
        user.save()
        record("admin.user_updated", request, target=user, changes=serializer.validated_data)
        return Response(user_row(user))


def verification_row(v):
    p = v.professional
    return {
        "id": v.pk, "status": v.status, "submitted_at": v.submitted_at, "reviewed_at": v.reviewed_at, "notes": v.reviewer_notes,
        "document_url": f"/api/admin/verifications/{v.pk}/document/" if v.document_size else None,
        "document_name": v.document_name,
        "professional": {"name": p.user.get_full_name(), "email": p.user.email, "profession": p.get_profession_display(),
                         "regulator": p.regulator, "license_number": p.license_number, "institution": p.institution, "specialty": p.specialty},
    }


class VerificationListView(AdminView):
    def get(self, request):
        qs = ProfessionalVerification.objects.select_related("professional__user").defer("document_data")
        status_filter = request.query_params.get("status", "pending")
        if status_filter != "all":
            qs = qs.filter(status=status_filter)
        return paginate(request, qs, self, verification_row)


class VerificationDocumentView(AdminView):
    """Download an applicant's licence document. Every download is audited."""

    def get(self, request, pk):
        from django.http import HttpResponse

        v = get_object_or_404(ProfessionalVerification, pk=pk)
        if not v.document_size:
            return err("This application has no document.", 404)
        record("admin.verification_document_viewed", request, target=v)
        ext = {"application/pdf": "pdf", "image/png": "png", "image/jpeg": "jpg"}.get(v.document_type, "bin")
        response = HttpResponse(bytes(v.document_data), content_type=v.document_type or "application/octet-stream")
        response["Content-Disposition"] = f'attachment; filename="licence-{v.pk}.{ext}"'
        response["X-Content-Type-Options"] = "nosniff"
        return response


class VerificationDecisionView(AdminView):
    @transaction.atomic
    def post(self, request, pk):
        v = get_object_or_404(ProfessionalVerification.objects.select_related("professional__user"), pk=pk, status="pending")
        decision = request.data.get("decision")
        if decision not in ("approved", "rejected"):
            return err("Decision must be 'approved' or 'rejected'.")
        v.status = decision
        v.reviewer = request.user
        v.reviewer_notes = (request.data.get("notes") or "")[:1000]
        v.reviewed_at = timezone.now()
        v.save()
        professional = v.professional
        if decision == "approved":
            professional.is_verified = True
            professional.verified_at = timezone.now()
            professional.save(update_fields=["is_verified", "verified_at"])
            professional.user.role = "professional"
            professional.user.save(update_fields=["role"])
            notify(professional.user, "verification.approved", "Your professional account has been verified", link="/pro/", email=True)
        else:
            notify(professional.user, "verification.rejected", "Your professional verification needs attention", body=v.reviewer_notes, link="/app/profile/", email=True)
        record("admin.verification_decided", request, target=v, decision=decision)
        return Response(verification_row(v))


def screening_meta(s):
    result = getattr(s, "result", None)
    return {"id": str(s.public_id), "created_at": s.created_at, "status": s.status, "outcome": result.outcome if result else None,
            "urgency": result.urgency if result else None, "age_band": s.context.get("age_band"), "model_version": s.model_version.version if s.model_version else None}


class ScreeningListView(AdminView):
    def get(self, request):
        qs = ScreeningSession.objects.select_related("result", "model_version")
        if request.query_params.get("outcome"):
            qs = qs.filter(result__outcome=request.query_params["outcome"])
        return paginate(request, qs, self, screening_meta)


class ScreeningAccessView(AdminView):
    """Break-glass access to one screening's details, with a mandatory reason."""

    def post(self, request, pk):
        reason = (request.data.get("reason") or "").strip()
        if len(reason) < 15:
            return err("Give a specific reason (at least 15 characters). It will be recorded in the audit log.")
        session = get_object_or_404(ScreeningSession, public_id=pk)
        record("admin.screening_accessed", request, target=session, reason=reason)
        data = ScreeningSerializer(session).data
        data.pop("description", None)
        return Response(data)


def model_row(m):
    vig = m.metrics.get("clinical_vignettes", {})
    held = m.metrics.get("held_out_simulated", {})
    return {"id": m.pk, "version": m.version, "algorithm": m.algorithm, "is_active": m.is_active, "trained_at": m.trained_at,
            "activated_at": m.activated_at, "validation_status": m.clinical_validation_status, "notes": m.notes,
            "summary": m.training_summary, "vignette_top1": vig.get("top1_accuracy"), "vignette_top3": vig.get("top3_accuracy"),
            "held_out_accuracy": held.get("accuracy"), "held_out_macro_f1": held.get("macro_f1"),
            "comparison": m.metrics.get("algorithm_comparison"), "per_class": held.get("per_class")}


class ModelListView(AdminView):
    def get(self, request):
        models = AIModelVersion.objects.all()[:20]
        # Agreement between professionals and the model, from real reviews.
        from apps.professionals.models import ProfessionalReview

        reviews = ProfessionalReview.objects.exclude(agrees_with_screening__isnull=True)
        agreement = None
        if reviews.exists():
            agreement = round(reviews.filter(agrees_with_screening=True).count() / reviews.count(), 3)
        from apps.screenings.models import FollowUp

        outcomes = {}
        for f in FollowUp.objects.exclude(response="").select_related("session__result"):
            top = next((i.label for i in f.session.result.indicators.all() if i.kind == "condition_match"), "No clear match") if hasattr(f.session, "result") else "Unknown"
            row = outcomes.setdefault(top, {"condition": top, "better": 0, "same": 0, "worse": 0})
            row[f.response] += 1
        return Response({"models": [model_row(m) for m in models], "professional_agreement": agreement, "reviews_counted": reviews.count(),
                         "follow_up_outcomes": sorted(outcomes.values(), key=lambda r: -(r["better"] + r["same"] + r["worse"]))})


class ModelActivateView(AdminView):
    @transaction.atomic
    def post(self, request, pk):
        model = get_object_or_404(AIModelVersion, pk=pk)
        AIModelVersion.objects.filter(is_active=True).update(is_active=False)
        model.is_active = True
        model.activated_at = timezone.now()
        model.activated_by = request.user
        model.save()
        record("admin.model_activated", request, target=model, version=model.version)
        return Response(model_row(model))


def rule_row(r):
    return {"id": r.pk, "code": r.code, "title": r.title, "level": r.level, "logic": r.logic, "message": r.message,
            "actions": r.actions, "source": r.source, "review_status": r.review_status, "reviewed_at": r.reviewed_at,
            "reviewed_by": r.reviewed_by.get_full_name() if r.reviewed_by else None, "clinician": r.clinician, "is_active": r.is_active}


def apply_review(request, obj):
    """Shared by rules and first-aid guides. Approval needs the reviewing clinician's name."""
    status_value = request.data.get("review_status")
    clinician = (request.data.get("clinician") or "").strip()[:150]
    if status_value not in ("pending", "approved", "changes_requested"):
        return "Invalid review status."
    if status_value == "approved" and not clinician:
        return "Enter the name of the clinician who reviewed it."
    obj.review_status = status_value
    obj.clinician = clinician if status_value != "pending" else ""
    obj.reviewed_by = request.user if status_value != "pending" else None
    obj.reviewed_at = timezone.now() if status_value != "pending" else None
    obj.save()
    record(f"admin.{obj.__class__.__name__.lower()}_reviewed", request, target=obj, status=status_value, clinician=clinician)
    return None


class RuleListView(AdminView):
    def get(self, request):
        return Response([rule_row(r) for r in RedFlagRule.objects.select_related("reviewed_by")])


class RuleReviewView(AdminView):
    def post(self, request, pk):
        rule = get_object_or_404(RedFlagRule, pk=pk)
        problem = apply_review(request, rule)
        return err(problem) if problem else Response(rule_row(rule))


def guide_row(g):
    from apps.core.contacts import fill

    return {"id": g.pk, "code": g.code, "title": g.title, "severity": g.severity, "summary": fill(g.summary), "steps": fill(g.steps),
            "do_not": fill(g.do_not), "get_help": fill(g.get_help), "source": g.source_name, "review_status": g.review_status,
            "clinician": g.clinician, "reviewed_at": g.reviewed_at}


class FirstAidReviewListView(AdminView):
    def get(self, request):
        from apps.medical_guidelines.models import FirstAidProtocol

        return Response([guide_row(g) for g in FirstAidProtocol.objects.all()])


class FirstAidReviewView(AdminView):
    def post(self, request, pk):
        from apps.medical_guidelines.models import FirstAidProtocol

        guide = get_object_or_404(FirstAidProtocol, pk=pk)
        problem = apply_review(request, guide)
        return err(problem) if problem else Response(guide_row(guide))


def question_row(q):
    return {"id": q.pk, "code": q.code, "text": q.text, "help_text": q.help_text, "purpose": q.purpose, "kind": q.kind,
            "symptom": q.symptom.name if q.symptom else None, "is_active": q.is_active, "order": q.order}


class QuestionListView(AdminView):
    def get(self, request):
        qs = ScreeningQuestion.objects.select_related("symptom")
        if request.query_params.get("purpose"):
            qs = qs.filter(purpose=request.query_params["purpose"])
        return Response([question_row(q) for q in qs])


class QuestionUpdateSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=255, required=False)
    help_text = serializers.CharField(max_length=255, required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)


class QuestionDetailView(AdminView):
    def patch(self, request, pk):
        q = get_object_or_404(ScreeningQuestion, pk=pk)
        serializer = QuestionUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if q.symptom and q.symptom.is_red_flag and serializer.validated_data.get("is_active") is False:
            return err("Warning-sign questions can't be switched off.")
        for k, v in serializer.validated_data.items():
            setattr(q, k, v)
        q.save()
        if "text" in serializer.validated_data and q.symptom:
            q.symptom.probe_question = q.text
            q.symptom.save(update_fields=["probe_question"])
        record("admin.question_updated", request, target=q, changes=serializer.validated_data)
        return Response(question_row(q))


class ConditionListView(AdminView):
    def get(self, request):
        return Response([
            {"id": c.pk, "code": c.code, "name": c.name, "category": c.category, "baseline_urgency": c.baseline_urgency,
             "prevalence": c.relative_prevalence, "symptom_count": c.symptom_links.count(), "is_active": c.is_active}
            for c in Condition.objects.all()
        ])


class ConditionToggleView(AdminView):
    def post(self, request, pk):
        c = get_object_or_404(Condition, pk=pk)
        c.is_active = bool(request.data.get("is_active"))
        c.save(update_fields=["is_active"])
        record("admin.condition_toggled", request, target=c, is_active=c.is_active)
        return Response({"id": c.pk, "is_active": c.is_active, "note": "Retrain the model so it matches the active conditions."})


class ReportListView(AdminView):
    def get(self, request):
        qs = ResultReport.objects.select_related("result__session")
        if request.query_params.get("status", "open") != "all":
            qs = qs.filter(status=request.query_params.get("status", "open"))
        return paginate(request, qs, self, lambda r: {
            "id": r.pk, "reason": r.reason, "reason_label": r.get_reason_display(), "details": r.details, "status": r.status,
            "created_at": r.created_at, "screening": str(r.result.session.public_id), "result_headline": r.result.headline,
            "result_outcome": r.result.outcome,
        })


class ReportResolveView(AdminView):
    def post(self, request, pk):
        r = get_object_or_404(ResultReport, pk=pk)
        r.status = "reviewed"
        r.save(update_fields=["status"])
        record("admin.report_resolved", request, target=r)
        return Response({"id": r.pk, "status": r.status})


class AuditLogView(AdminView):
    def get(self, request):
        qs = AuditLog.objects.select_related("actor")
        if request.query_params.get("action"):
            qs = qs.filter(action__startswith=request.query_params["action"])
        return paginate(request, qs, self, lambda a: {
            "id": a.pk, "created_at": a.created_at, "action": a.action, "actor": a.actor.email if a.actor else None,
            "actor_role": a.actor_role, "target": f"{a.target_type}:{a.target_id}" if a.target_type else "",
            "ip": a.ip_address, "metadata": a.metadata,
        })


class ContactMessageListView(AdminView):
    def get(self, request):
        return paginate(request, ContactMessage.objects.all(), self, lambda m: {
            "id": m.pk, "name": m.name, "email": m.email, "subject": m.subject, "message": m.message, "handled": m.handled, "created_at": m.created_at})

    def post(self, request):
        ContactMessage.objects.filter(pk=request.data.get("id")).update(handled=True)
        return Response({"ok": True})


class TranslationListView(AdminView):
    def get(self, request):
        from apps.medical_guidelines.models import FirstAidTranslation

        lang = request.query_params.get("lang", "pcm")
        if lang not in dict(FirstAidTranslation.Language.choices):
            return err("Unknown language.")
        existing = {t.protocol_id: t for t in FirstAidTranslation.objects.filter(language=lang)}
        return Response([
            {"protocol_id": p.pk, "code": p.code, "english": {"title": p.title, "summary": p.summary, "steps": p.steps, "do_not": p.do_not, "get_help": p.get_help},
             "translation": translation_row(existing.get(p.pk))}
            for p in FirstAidProtocol.objects.all()
        ])


def translation_row(t):
    if t is None:
        return None
    return {"title": t.title, "summary": t.summary, "steps": t.steps, "do_not": t.do_not, "get_help": t.get_help,
            "status": t.status, "translator": t.translator, "clinician": t.clinician, "updated_at": t.updated_at}


class TranslationSaveSerializer(serializers.Serializer):
    title = serializers.CharField(max_length=150)
    summary = serializers.CharField(allow_blank=True, required=False, default="")
    steps = serializers.ListField(child=serializers.CharField(max_length=600), min_length=1)
    do_not = serializers.ListField(child=serializers.CharField(max_length=600), required=False, default=list)
    get_help = serializers.ListField(child=serializers.CharField(max_length=600), required=False, default=list)
    status = serializers.ChoiceField(choices=["draft", "approved"])
    translator = serializers.CharField(max_length=150, allow_blank=True, required=False, default="")
    clinician = serializers.CharField(max_length=150, allow_blank=True, required=False, default="")

    def validate(self, attrs):
        if attrs["status"] == "approved" and not (attrs["translator"].strip() and attrs["clinician"].strip()):
            raise serializers.ValidationError({"status": "Before approving, enter both the fluent speaker who checked the wording and the clinician who checked the meaning."})
        return attrs


class TranslationSaveView(AdminView):
    def put(self, request, pk, lang):
        from apps.medical_guidelines.models import FirstAidTranslation

        protocol = get_object_or_404(FirstAidProtocol, pk=pk)
        if lang not in dict(FirstAidTranslation.Language.choices):
            return err("Unknown language.")
        serializer = TranslationSaveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        t, _ = FirstAidTranslation.objects.update_or_create(protocol=protocol, language=lang, defaults=serializer.validated_data)
        record("admin.translation_saved", request, target=t, language=lang, status=t.status)
        return Response(translation_row(t))
