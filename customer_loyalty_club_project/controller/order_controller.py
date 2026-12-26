from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity
from service import order_service

order_bp = Blueprint("orders", __name__)


@order_bp.get("/api/orders")
@jwt_required()
def get_orders():
    result, status = order_service.get_user_orders(get_jwt_identity(), request.args)
    return jsonify(result), status
