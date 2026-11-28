from rest_framework import serializers

from .models import Symptom


class SymptomSerializer(serializers.ModelSerializer):
    category_label = serializers.CharField(source="get_category_display", read_only=True)

    class Meta:
        model = Symptom
        fields = ["code", "name", "description", "category", "category_label", "synonyms", "is_red_flag", "applies_to_sex"]
