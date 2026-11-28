from django.db import models


class Symptom(models.Model):
    class Category(models.TextChoices):
        GENERAL = "general", "General"
        NEUROLOGICAL = "neurological", "Head and nerves"
        RESPIRATORY = "respiratory", "Breathing, nose and throat"
        CARDIOVASCULAR = "cardiovascular", "Heart and circulation"
        DIGESTIVE = "digestive", "Stomach and digestion"
        URINARY = "urinary", "Urine and kidneys"
        REPRODUCTIVE = "reproductive", "Periods and pregnancy"
        SKIN = "skin", "Skin"
        EYES = "eyes", "Eyes"
        MUSCULOSKELETAL = "musculoskeletal", "Muscles and joints"
        INJURY = "injury", "Injuries and poisoning"
        MENTAL_HEALTH = "mental_health", "Mood and sleep"

    code = models.SlugField(max_length=60, unique=True)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=255, blank=True)
    category = models.CharField(max_length=30, choices=Category.choices, db_index=True)
    synonyms = models.JSONField(default=list, blank=True, help_text="Everyday words people use, including Nigerian English and Pidgin")
    probe_question = models.CharField(max_length=255, help_text="Yes/no question used when the engine asks about this symptom")
    is_red_flag = models.BooleanField(default=False, help_text="Used by emergency rules")
    applies_to_sex = models.CharField(max_length=10, blank=True, help_text="Leave blank for everyone")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "name"]

    def __str__(self):
        return self.name
