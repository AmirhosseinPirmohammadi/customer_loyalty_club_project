from flask import Blueprint, jsonify, request
from auth import ROLE_ADMIN
from utils.permissions import role_required
from service import product_service

product_bp = Blueprint("products", __name__)


def _json_object():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


@product_bp.get("/api/products")
def get_products():
    result, status = product_service.get_all_products(request.args)
    return jsonify(result), status


@product_bp.get("/api/products/<int:product_id>")
def get_product(product_id):
    result, status = product_service.get_product(product_id)
    return jsonify(result), status


@product_bp.get("/api/admin/products")
@role_required(ROLE_ADMIN)
def admin_get_products():
    result, status = product_service.get_all_products(request.args)
    return jsonify(result), status


@product_bp.post("/api/admin/products")
@role_required(ROLE_ADMIN)
def create_product():
    data = _json_object()
    if data is None:
        return jsonify({"error": "Request body must be a JSON object"}), 400
    result, status = product_service.create_product(data)
    return jsonify(result), status


@product_bp.put("/api/admin/products/<int:product_id>")
@role_required(ROLE_ADMIN)
def replace_product(product_id):
    data = _json_object()
    if data is None:
        return jsonify({"error": "Request body must be a JSON object"}), 400
    result, status = product_service.replace_product(product_id, data)
    return jsonify(result), status


@product_bp.patch("/api/admin/products/<int:product_id>")
@role_required(ROLE_ADMIN)
def update_product(product_id):
    data = _json_object()
    if data is None:
        return jsonify({"error": "Request body must be a JSON object"}), 400
    result, status = product_service.update_product(product_id, data)
    return jsonify(result), status


@product_bp.delete("/api/admin/products/<int:product_id>")
@role_required(ROLE_ADMIN)
def delete_product(product_id):
    result, status = product_service.delete_product(product_id)
    return jsonify(result), status
