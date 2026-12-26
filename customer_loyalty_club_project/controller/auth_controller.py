from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required, get_jwt_identity
from service import auth_service

auth_bp = Blueprint("auth", __name__)


def _json_object():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


@auth_bp.post("/api/register")
def register():
    data = _json_object()
    if data is None:
        return jsonify({"error": "Send a JSON object"}), 400
    result, status = auth_service.register(data)
    return jsonify(result), status


@auth_bp.post("/api/login")
def login():
    data = _json_object()
    if data is None:
        return jsonify({"error": "Send a JSON object"}), 400
    result, status = auth_service.login(data)
    return jsonify(result), status


@auth_bp.post("/api/logout")
@jwt_required()
def logout():
    result, status = auth_service.logout(get_jwt_identity())
    return jsonify(result), status


@auth_bp.get("/api/me")
@jwt_required()
def me():
    result, status = auth_service.get_profile(get_jwt_identity())
    return jsonify(result), status
