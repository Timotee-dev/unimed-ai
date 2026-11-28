import logging

from apps.core.utils import client_ip, user_agent

from .models import AuditLog

logger = logging.getLogger("unimed.audit")


def record(action, request=None, actor=None, target=None, **metadata):
    """Write an audit entry. Never raises: auditing must not break the request."""
    try:
        if actor is None and request is not None and request.user.is_authenticated:
            actor = request.user
        entry = AuditLog(
            actor=actor,
            actor_role=getattr(actor, "role", "") or "",
            action=action,
            metadata=metadata,
        )
        if target is not None:
            entry.target_type = target.__class__.__name__
            entry.target_id = str(target.pk)
        if request is not None:
            entry.ip_address = client_ip(request)
            entry.user_agent = user_agent(request)
        entry.save()
        return entry
    except Exception:  # pragma: no cover
        logger.exception("Failed to write audit entry for %s", action)
        return None
