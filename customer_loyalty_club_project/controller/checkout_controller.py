from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity
from service import checkout_service

checkout_bp = Blueprint("checkout", __name__)


@checkout_bp.post("/api/checkout")
@jwt_required()
def checkout():
    data = request.get_json(silent=True)
    if data is None:
        if request.data:
            return jsonify({"error": "Request body must be a JSON object"}), 400
        data = {}
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400
    result, status = checkout_service.checkout(get_jwt_identity(), data)
    return jsonify(result), status
