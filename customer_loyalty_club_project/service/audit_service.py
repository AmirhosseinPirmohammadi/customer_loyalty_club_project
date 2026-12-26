from flask import request, has_request_context
from database import db
from repository import audit_repository
from utils.validation import parse_pagination


def record_audit(action, status="success", user_id=None, username=None,
                 target=None, details=None, session=None, db_session=None):
    """Add an audit record to an existing transaction; never commits itself."""
    active_session = session or db_session or db.session
    ip_address = request.remote_addr if has_request_context() else None
    return audit_repository.create(
        active_session,
        action=action,
        status=status,
        user_id=user_id,
        username=username,
        target=target,
        details=details,
        ip_address=ip_address,
    )


def get_logs(query):
    try:
        limit, offset = parse_pagination(query)
    except ValueError as exc:
        return {"error": str(exc)}, 400

    filters = {
        "search": (query.get("search") or "").strip() or None,
        "action": (query.get("action") or "").strip() or None,
        "username": (query.get("username") or "").strip() or None,
        "status": (query.get("status") or "").strip() or None,
    }
    logs = audit_repository.list_logs(db.session, limit, offset, **filters)
    total = audit_repository.count_logs(db.session, **filters)
    return {
        "items": [log.to_dict() for log in logs],
        "pagination": {"limit": limit, "offset": offset, "total": total},
    }, 200
