from database import db
from models.user import User
from repository import cart_repository, product_repository
from utils.validation import parse_int, require_object


def _user_id(raw_user_id):
    return parse_int(raw_user_id, "user_id", minimum=1)


def _cart_response(items):
    serialized = []
    subtotal = 0.0
    for item in items:
        product = item.product
        line_total = round(float(product.price) * item.quantity, 2)
        subtotal += line_total
        serialized.append({
            "cart_item_id": item.id,
            "user_id": item.user_id,
            "product_id": item.product_id,
            "product_name": product.name,
            "description": product.description,
            "price": float(product.price),
            "stock": product.stock,
            "quantity": item.quantity,
            "subtotal": line_total,
        })
    return {"items": serialized, "item_count": sum(i.quantity for i in items),
            "subtotal": round(subtotal, 2)}


def get_cart(raw_user_id):
    try:
        user_id = _user_id(raw_user_id)
    except ValueError as exc:
        return {"error": str(exc)}, 400
    if db.session.get(User, user_id) is None:
        return {"error": "User not found"}, 404
    return _cart_response(cart_repository.get_items(db.session, user_id)), 200


def add_item(raw_user_id, data):
    try:
        user_id = _user_id(raw_user_id)
        data = require_object(data)
        product_id = parse_int(data.get("product_id"), "product_id", minimum=1)
        quantity = parse_int(data.get("quantity", 1), "quantity", minimum=1, maximum=10000)
    except ValueError as exc:
        return {"error": str(exc)}, 400

    with db.session.begin():
        if db.session.get(User, user_id) is None:
            return {"error": "User not found"}, 404
        product = product_repository.get_by_id(db.session, product_id, for_update=True)
        if product is None:
            return {"error": "Product not found"}, 404
        existing = cart_repository.get_item(db.session, user_id, product_id, for_update=True)
        new_quantity = quantity + (existing.quantity if existing else 0)
        if new_quantity > product.stock:
            return {"error": "Insufficient stock"}, 409
        cart_repository.add_item(db.session, user_id, product_id, quantity)
    return {"message": "Item added to cart"}, 200


def update_item(raw_user_id, product_id, data):
    try:
        user_id = _user_id(raw_user_id)
        product_id = parse_int(product_id, "product_id", minimum=1)
        data = require_object(data)
        quantity = parse_int(data.get("quantity"), "quantity", minimum=1, maximum=10000)
    except ValueError as exc:
        return {"error": str(exc)}, 400

    with db.session.begin():
        product = product_repository.get_by_id(db.session, product_id, for_update=True)
        if product is None:
            return {"error": "Product not found"}, 404
        item = cart_repository.get_item(db.session, user_id, product_id, for_update=True)
        if item is None:
            return {"error": "Cart item not found"}, 404
        if quantity > product.stock:
            return {"error": "Insufficient stock"}, 409
        cart_repository.set_quantity(db.session, item, quantity)
    return {"message": "Cart item updated"}, 200


def remove_item(raw_user_id, product_id):
    try:
        user_id = _user_id(raw_user_id)
        product_id = parse_int(product_id, "product_id", minimum=1)
    except ValueError as exc:
        return {"error": str(exc)}, 400
    with db.session.begin():
        item = cart_repository.get_item(db.session, user_id, product_id, for_update=True)
        if item is None:
            return {"error": "Cart item not found"}, 404
        cart_repository.remove_item(db.session, item)
    return {"message": "Item removed from cart"}, 200


def clear_cart(raw_user_id):
    try:
        user_id = _user_id(raw_user_id)
    except ValueError as exc:
        return {"error": str(exc)}, 400
    with db.session.begin():
        if db.session.get(User, user_id) is None:
            return {"error": "User not found"}, 404
        cart_repository.clear(db.session, user_id)
    return {"message": "Cart cleared"}, 200
