from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity
from auth import ROLE_ADMIN
from utils.permissions import role_required
from service import loyalty_service

loyalty_bp = Blueprint("loyalty", __name__)


def _json_object():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


@loyalty_bp.get("/api/loyalty")
@jwt_required()
def get_loyalty_summary():
    result, status = loyalty_service.get_summary(get_jwt_identity())
    return jsonify(result), status


@loyalty_bp.get("/api/loyalty/transactions")
@jwt_required()
def get_loyalty_transactions():
    result, status = loyalty_service.get_transactions(get_jwt_identity(), request.args)
    return jsonify(result), status


@loyalty_bp.get("/api/admin/loyalty/users")
@role_required(ROLE_ADMIN)
def admin_loyalty_users():
    result, status = loyalty_service.get_all_customers(request.args)
    return jsonify(result), status


@loyalty_bp.post("/api/admin/loyalty/users/<int:target_user_id>/adjust")
@role_required(ROLE_ADMIN)
def admin_adjust_loyalty_points(target_user_id):
    data = _json_object()
    if data is None:
        return jsonify({"error": "Request body must be a JSON object"}), 400
    result, status = loyalty_service.adjust_points(
        get_jwt_identity(), target_user_id, data
    )
    return jsonify(result), status
