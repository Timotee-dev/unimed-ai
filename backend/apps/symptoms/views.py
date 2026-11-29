from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.medical_guidelines.views import PublicReadThrottle

from .models import Symptom
from .serializers import SymptomSerializer


class SymptomListView(APIView):
    """All active symptoms, grouped by category. Small enough to send in one response."""

    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def get(self, request):
        query = (request.query_params.get("q") or "").strip().lower()
        symptoms = Symptom.objects.filter(is_active=True)
        if query:
            from apps.ai_engine.services.extraction import search_symptoms

            codes = search_symptoms(query, limit=12)
            order = {code: i for i, code in enumerate(codes)}
            matched = sorted(symptoms.filter(code__in=codes), key=lambda s: order[s.code])
            return Response(SymptomSerializer(matched, many=True).data)

        groups = {}
        for symptom in symptoms:
            group = groups.setdefault(symptom.category, {"category": symptom.category, "label": symptom.get_category_display(), "symptoms": []})
            group["symptoms"].append(SymptomSerializer(symptom).data)
        return Response(list(groups.values()))


class UnderstandView(APIView):
    """Recognise symptoms in a short description. Powers the live preview while typing."""

    permission_classes = [AllowAny]
    throttle_classes = [PublicReadThrottle]

    def post(self, request):
        from apps.ai_engine.services.extraction import extract_symptoms

        text = str(request.data.get("text", ""))[:500]
        found = extract_symptoms(text)
        names = dict(Symptom.objects.filter(code__in=found).values_list("code", "name"))
        return Response([{"code": c, "name": names.get(c, c), "present": p} for c, p in found.items() if c in names])
