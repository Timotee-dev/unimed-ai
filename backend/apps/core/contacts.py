"""The emergency line, configured once in settings and used everywhere."""
from django.conf import settings

TOKEN = "{EMERGENCY}"


def emergency_line():
    return {"name": settings.EMERGENCY_LINE_NAME, "phone": settings.EMERGENCY_LINE_PHONE}


def emergency_label():
    line = emergency_line()
    return f"{line['name']} on {line['phone']}" if line["phone"] else line["name"]


def fill(value):
    """Replace {EMERGENCY} in a string, or in every string of a list."""
    if isinstance(value, list):
        return [fill(v) for v in value]
    if isinstance(value, str) and TOKEN in value:
        return value.replace(TOKEN, emergency_label())
    return value
