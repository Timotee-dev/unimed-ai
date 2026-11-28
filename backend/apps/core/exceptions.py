from rest_framework.views import exception_handler


def api_exception_handler(exc, context):
    """Return every API error in one predictable shape: {"error": {...}}."""
    response = exception_handler(exc, context)
    if response is None:
        return None

    data = response.data
    if isinstance(data, dict) and "detail" in data and len(data) == 1:
        message = str(data["detail"])
        fields = {}
    elif isinstance(data, dict):
        fields = data
        first = next(iter(data.values()), "")
        message = str(first[0] if isinstance(first, list) and first else first) or "Please check the form."
    elif isinstance(data, list):
        fields = {}
        message = str(data[0]) if data else "Request failed."
    else:
        fields = {}
        message = str(data)

    response.data = {"error": {"status": response.status_code, "message": message, "fields": fields}}
    return response
