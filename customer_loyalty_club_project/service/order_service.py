from database import db
from repository import order_repository, user_repository
from utils.validation import parse_int, parse_pagination


def _item_dict(item):
    return {
        "id": item.id,
        "order_id": item.order_id,
        "product_id": item.product_id,
        "product_name": item.product_name,
        "unit_price": float(item.unit_price),
        "quantity": item.quantity,
        "subtotal": float(item.subtotal),
    }


def get_user_orders(raw_user_id, query=None):
    try:
        user_id = parse_int(raw_user_id, "user_id", minimum=1)
        limit, offset = parse_pagination(query or {}, default_limit=50)
    except ValueError as exc:
        return {"error": str(exc)}, 400
    if user_repository.get_by_id(db.session, user_id) is None:
        return {"error": "User not found"}, 404
    orders = order_repository.get_user_orders(db.session, user_id, limit, offset)
    serialized = []
    for order in orders:
        serialized.append({
            "id": order.id,
            "user_id": order.user_id,
            "total": float(order.total),
            "subtotal": float(order.subtotal),
            "discount": float(order.discount),
            "points_redeemed": order.points_redeemed,
            "points_earned": order.points_earned,
            "status": order.status,
            "created_at": order.created_at.isoformat() if order.created_at else None,
            "items": [_item_dict(item) for item in order.items],
        })
    return {"orders": serialized,
            "pagination": {"limit": limit, "offset": offset}}, 200
