from rest_framework import serializers

from apps.accounts.serializers import UserSerializer

from .models import ConsentRecord, UserProfile


class ProfileSerializer(serializers.ModelSerializer):
    age = serializers.IntegerField(read_only=True)
    completion = serializers.IntegerField(read_only=True)

    class Meta:
        model = UserProfile
        fields = [
            "phone", "date_of_birth", "sex", "genotype", "blood_group", "allergies", "chronic_conditions",
            "current_medications", "emergency_contact_name", "emergency_contact_phone", "matric_or_staff_number",
            "age", "completion", "updated_at",
        ]
        read_only_fields = ["updated_at"]

    def validate_phone(self, value):
        cleaned = value.replace(" ", "")
        if cleaned and not cleaned.lstrip("+").isdigit():
            raise serializers.ValidationError("Enter a valid phone number.")
        return cleaned

    validate_emergency_contact_phone = validate_phone

    def validate_date_of_birth(self, value):
        from datetime import date

        if value and (value > date.today() or value.year < 1900):
            raise serializers.ValidationError("Enter a valid date of birth.")
        return value


class MeSerializer(UserSerializer):
    profile = ProfileSerializer()

    class Meta(UserSerializer.Meta):
        fields = UserSerializer.Meta.fields + ["profile"]

    def update(self, instance, validated_data):
        profile_data = validated_data.pop("profile", None)
        for attr in ("first_name", "last_name"):
            if attr in validated_data:
                setattr(instance, attr, validated_data[attr].strip())
        instance.save()
        if profile_data:
            profile, _ = UserProfile.objects.get_or_create(user=instance)
            for key, value in profile_data.items():
                setattr(profile, key, value)
            profile.save()
        return instance


class ConsentSerializer(serializers.ModelSerializer):
    is_active = serializers.BooleanField(read_only=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = ConsentRecord
        fields = ["id", "kind", "kind_label", "version", "granted", "scope", "created_at", "withdrawn_at", "is_active"]
        read_only_fields = fields
