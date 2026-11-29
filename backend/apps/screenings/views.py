from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.audit.services import record
from apps.core.permissions import IsPatient

from . import services
from .models import RiskIndicator, ScreeningSession, SessionSymptom
from .serializers import (
    ResultReportSerializer,
    ResultSerializer,
    ScreeningListSerializer,
    ScreeningSerializer,
    StartScreeningSerializer,
    SubmitAnswersSerializer,
)


def error(message, code=400):
    return Response({"error": {"status": code, "message": message, "fields": {}}}, status=code)


def own_session(request, pk):
    return get_object_or_404(ScreeningSession.objects.select_related("user__profile"), public_id=pk, user=request.user)


class ScreeningListCreateView(APIView):
    permission_classes = [IsPatient]
    throttle_scope = "screening"

    def get_throttles(self):
        return [ScopedRateThrottle()] if self.request.method == "POST" else super().get_throttles()

    def get(self, request):
        qs = (
            ScreeningSession.objects.filter(user=request.user)
            .exclude(status=ScreeningSession.Status.CANCELLED)
            .select_related("result")
            .prefetch_related(
                Prefetch("symptom_entries", queryset=SessionSymptom.objects.select_related("symptom")),
                Prefetch("result__indicators", queryset=RiskIndicator.objects.order_by("rank")),
            )
        )
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(ScreeningListSerializer(page, many=True).data)

    def post(self, request):
        serializer = StartScreeningSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            session = services.start_screening(request.user, serializer.validated_data)
        except services.ScreeningError as exc:
            return error(str(exc))
        record("screening.started", request, target=session, status=session.status)
        return Response(ScreeningSerializer(session).data, status=status.HTTP_201_CREATED)


class ScreeningDetailView(APIView):
    permission_classes = [IsPatient]

    def get(self, request, pk):
        return Response(ScreeningSerializer(own_session(request, pk)).data)

    def delete(self, request, pk):
        session = own_session(request, pk)
        if session.referrals.filter(status__in=["requested", "assigned"]).exists():
            return error("This screening is being reviewed by a professional. Cancel the review request first.")
        record("screening.deleted", request, target=session)
        session.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ScreeningResponsesView(APIView):
    permission_classes = [IsPatient]

    def post(self, request, pk):
        session = own_session(request, pk)
        serializer = SubmitAnswersSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            session = services.submit_answers(session, serializer.validated_data["answers"], finish=serializer.validated_data["finish"])
        except services.ScreeningError as exc:
            return error(str(exc))
        if session.status != ScreeningSession.Status.AWAITING_ANSWERS:
            record("screening.completed", request, target=session, status=session.status)
        return Response(ScreeningSerializer(session).data)


class ScreeningResultView(APIView):
    permission_classes = [IsPatient]

    def get(self, request, pk):
        session = own_session(request, pk)
        result = getattr(session, "result", None)
        if result is None:
            return error("This screening doesn't have a result yet.", 404)
        return Response(ResultSerializer(result).data)


class ResultReportView(APIView):
    """Lets users flag a result as inaccurate, unsafe or offensive without leaving the app."""

    permission_classes = [IsPatient]

    def post(self, request, pk):
        session = own_session(request, pk)
        result = getattr(session, "result", None)
        if result is None:
            return error("There is no result to report.", 404)
        serializer = ResultReportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = serializer.save(result=result, user=request.user)
        record("screening.result_reported", request, target=report, reason=report.reason)
        return Response(ResultReportSerializer(report).data, status=status.HTTP_201_CREATED)


class FollowUpDueView(APIView):
    """Check-ins that are due. Creates one in-app reminder per check-in the first time it's seen."""

    permission_classes = [IsPatient]

    def get(self, request):
        from django.utils import timezone

        from apps.notifications.services import notify

        from .models import FollowUp
        from .serializers import follow_up_data

        due = FollowUp.objects.filter(
            session__user=request.user, answered_at__isnull=True, due_at__lte=timezone.now()
        ).select_related("session__result")
        out = []
        for f in due:
            if f.reminded_at is None:
                notify(request.user, "follow_up.due", "How are you feeling now?", body="Tell us how you're doing since your last screening.",
                       link=f"/app/screening/result/?id={f.session.public_id}")
                f.reminded_at = timezone.now()
                f.save(update_fields=["reminded_at"])
            out.append({"screening": str(f.session.public_id), "headline": f.session.result.headline if hasattr(f.session, "result") else "",
                        "screened_at": f.session.created_at, **follow_up_data(f)})
        return Response(out)


class FollowUpAnswerView(APIView):
    permission_classes = [IsPatient]

    def post(self, request, pk):
        from rest_framework import serializers as s

        from .serializers import follow_up_data

        class AnswerFollowUp(s.Serializer):
            response = s.ChoiceField(choices=["better", "same", "worse"])
            saw_health_worker = s.BooleanField(required=False, allow_null=True, default=None)
            note = s.CharField(required=False, allow_blank=True, max_length=1000, default="")

        session = own_session(request, pk)
        if not hasattr(session, "result"):
            return error("Finish the screening first.")
        data = AnswerFollowUp(data=request.data)
        data.is_valid(raise_exception=True)
        follow_up, advice = services.answer_follow_up(session, **data.validated_data)
        record("screening.follow_up_answered", request, target=session, response=follow_up.response)
        return Response({"follow_up": follow_up_data(follow_up), "advice": advice})
