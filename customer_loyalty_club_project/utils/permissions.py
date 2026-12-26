from functools import wraps
from flask import jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity
from database import db
from models.user import User
from auth import ROLE_ADMIN
from utils.validation import parse_int


def role_required(required_role):
    def decorator(view_function):
        @wraps(view_function)
        @jwt_required()
        def wrapped(*args, **kwargs):
            try:
                user_id = parse_int(get_jwt_identity(), "token identity", minimum=1)
            except ValueError:
                return jsonify({"success": False, "error": "Invalid token identity"}), 401

            user = db.session.get(User, user_id)
            if user is None:
                db.session.rollback()
                return jsonify({"success": False, "error": "Account not found"}), 401
            current_role = int(user.role)
            # End the read-only transaction opened by the role lookup. This keeps
            # the service layer free to start its own explicit transaction.
            db.session.rollback()
            if current_role != int(required_role):
                return jsonify({"success": False, "error": "Access denied"}), 403
            return view_function(*args, **kwargs)
        return wrapped
    return decorator


def admin_required(view_function):
    return role_required(ROLE_ADMIN)(view_function)
