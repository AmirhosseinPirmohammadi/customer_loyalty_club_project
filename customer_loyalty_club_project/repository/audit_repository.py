from sqlalchemy import select, func, or_
from models.audit_log import AuditLog


def create(session, **values):
    audit = AuditLog(**values)
    session.add(audit)
    session.flush()
    return audit


def apply_filters(statement, search=None, action=None, username=None, status=None):
    if search:
        pattern = f"%{search}%"
        statement = statement.where(or_(
            AuditLog.action.ilike(pattern),
            AuditLog.username.ilike(pattern),
            AuditLog.target.ilike(pattern),
            AuditLog.details.ilike(pattern),
        ))
    if action:
        statement = statement.where(AuditLog.action == action)
    if username:
        statement = statement.where(AuditLog.username.ilike(f"%{username}%"))
    if status:
        statement = statement.where(AuditLog.status == status)
    return statement


def list_logs(session, limit=50, offset=0, **filters):
    statement = apply_filters(select(AuditLog), **filters)
    statement = statement.order_by(AuditLog.timestamp.desc(), AuditLog.id.desc())
    return list(session.scalars(statement.limit(limit).offset(offset)))


def count_logs(session, **filters):
    statement = apply_filters(select(func.count(AuditLog.id)), **filters)
    return int(session.scalar(statement) or 0)
