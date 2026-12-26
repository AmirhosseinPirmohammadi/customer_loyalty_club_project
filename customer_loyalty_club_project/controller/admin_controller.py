from flask import Blueprint, jsonify, request
from auth import ROLE_ADMIN
from utils.permissions import role_required
from service import audit_service

admin_bp = Blueprint("admin", __name__)


@admin_bp.get("/api/admin/logs")
@role_required(ROLE_ADMIN)
def get_audit_logs():
    result, status = audit_service.get_logs(request.args)
    return jsonify(result), status
