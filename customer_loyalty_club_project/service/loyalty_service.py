from sqlalchemy.exc import IntegrityError
from database import db
from auth import ROLE_USER, ROLE_ADMIN
from repository import user_repository, loyalty_repository
from service.audit_service import record_audit
from utils.validation import parse_int, parse_pagination, require_object, require_text


def get_summary(raw_user_id):
    try:
        user_id = parse_int(raw_user_id, "user_id", minimum=1)
    except ValueError as exc:
        return {"error": str(exc)}, 400
    user = user_repository.get_by_id(db.session, user_id)
    if user is None or int(user.role) != ROLE_USER:
        return {"error": "Customer not found"}, 404
    totals = loyalty_repository.get_totals(db.session, user_id)
    return {
        "user_id": user_id,
        "balance": loyalty_repository.get_balance(db.session, user_id),
        "total_earned": totals["earned"],
        "total_redeemed": totals["redeemed"],
        "rules": {
            "earn_rate": "1 point per 10 currency units paid",
            "redemption_rate": "100 points = 1 currency unit",
            "minimum_redemption_points": 100,
        },
    }, 200


def get_transactions(raw_user_id, query):
    try:
        user_id = parse_int(raw_user_id, "user_id", minimum=1)
        limit, offset = parse_pagination(query)
    except ValueError as exc:
        return {"error": str(exc)}, 400
    user = user_repository.get_by_id(db.session, user_id)
    if user is None or int(user.role) != ROLE_USER:
        return {"error": "Customer not found"}, 404
    rows = loyalty_repository.get_transactions(db.session, user_id, limit, offset)
    total = loyalty_repository.count_transactions(db.session, user_id)
    return {
        "transactions": [{
            "id": row.id,
            "user_id": row.user_id,
            "order_id": row.order_id,
            "points": row.points,
            "transaction_type": row.transaction_type,
            "reason": row.reason,
            "created_by_user_id": row.created_by_user_id,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        } for row in rows],
        "balance": loyalty_repository.get_balance(db.session, user_id),
        "pagination": {"limit": limit, "offset": offset, "total": total},
    }, 200


def get_all_customers(query=None):
    try:
        limit, offset = parse_pagination(query or {})
    except ValueError as exc:
        return {"error": str(exc)}, 400
    rows = loyalty_repository.list_customer_balances(db.session, limit, offset)
    total = user_repository.count_customers(db.session)
    return {
        "customers": [dict(row) for row in rows],
        "pagination": {"limit": limit, "offset": offset, "total": total},
    }, 200


def adjust_points(admin_id, target_user_id, data):
    try:
        admin_id = parse_int(admin_id, "admin_id", minimum=1)
        target_user_id = parse_int(target_user_id, "customer_id", minimum=1)
        data = require_object(data)
        points = parse_int(data.get("points"), "points")
        reason = require_text(data.get("reason"), "reason", 500)
        if points == 0:
            return {"error": "Points adjustment cannot be zero"}, 400
    except ValueError as exc:
        return {"error": str(exc)}, 400

    try:
        with db.session.begin():
            admin = user_repository.get_by_id(db.session, admin_id, for_update=True)
            customer = user_repository.get_by_id(db.session, target_user_id, for_update=True)
            if admin is None or int(admin.role) != ROLE_ADMIN:
                return {"error": "Admin account required"}, 403
            if customer is None or int(customer.role) != ROLE_USER:
                return {"error": "Customer not found"}, 404
            balance = loyalty_repository.get_balance(db.session, target_user_id)
            if balance + points < 0:
                return {"error": "Adjustment would make balance negative"}, 409
            loyalty_repository.create_transaction(
                db.session, user_id=target_user_id, points=points,
                transaction_type="admin_adjustment", reason=reason,
                created_by_user_id=admin_id,
            )
            record_audit(
                action="loyalty_points_adjusted", user_id=admin_id,
                username=admin.username, target=f"user:{target_user_id}",
                details=f"points={points}; reason={reason}", session=db.session,
            )
            new_balance = loyalty_repository.get_balance(db.session, target_user_id)
        return {
            "message": "Points adjusted", "customer_id": target_user_id,
            "adjustment": points, "balance": new_balance,
        }, 200
    except IntegrityError:
        db.session.rollback()
        return {"error": "Could not apply points adjustment"}, 409
