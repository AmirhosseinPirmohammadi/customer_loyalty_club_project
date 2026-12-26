from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity
from service import cart_service

cart_bp = Blueprint("cart", __name__)


def _json_object():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


@cart_bp.get("/api/cart")
@jwt_required()
def get_cart():
    result, status = cart_service.get_cart(get_jwt_identity())
    return jsonify(result), status


@cart_bp.post("/api/cart/items")
@jwt_required()
def add_cart_item():
    data = _json_object()
    if data is None:
        return jsonify({"error": "Request body must be a JSON object"}), 400
    result, status = cart_service.add_item(get_jwt_identity(), data)
    return jsonify(result), status


@cart_bp.put("/api/cart/items/<int:product_id>")
@jwt_required()
def update_cart_item(product_id):
    data = _json_object()
    if data is None:
        return jsonify({"error": "Request body must be a JSON object"}), 400
    result, status = cart_service.update_item(get_jwt_identity(), product_id, data)
    return jsonify(result), status


@cart_bp.delete("/api/cart/items/<int:product_id>")
@jwt_required()
def delete_cart_item(product_id):
    result, status = cart_service.remove_item(get_jwt_identity(), product_id)
    return jsonify(result), status


@cart_bp.delete("/api/cart")
@jwt_required()
def clear_cart():
    result, status = cart_service.clear_cart(get_jwt_identity())
    return jsonify(result), status
