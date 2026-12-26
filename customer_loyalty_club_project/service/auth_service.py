from sqlalchemy.exc import IntegrityError
from flask_jwt_extended import create_access_token
from database import db
from models.user import User
from repository import user_repository
from auth import ROLE_USER, ROLE_ADMIN, hash_password, verify_password
from service.audit_service import record_audit
from utils.validation import require_text


def _user_to_dict(user):
    return {
        "id": user.id,
        "username": user.username,
        "role": int(user.role),
        "role_name": "admin" if int(user.role) == ROLE_ADMIN else "user",
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def _parse_user_id(identity):
    try:
        user_id = int(identity)
        return user_id if user_id > 0 else None
    except (TypeError, ValueError):
        return None


def register(data):
    try:
        username = require_text(data.get("username"), "username", 50)
        password = data.get("password")
        if not 3 <= len(username) <= 50:
            return {"error": "Username must contain 3 to 50 characters"}, 400
        if not isinstance(password, str) or len(password) < 8:
            return {"error": "Password must contain at least 8 characters"}, 400
        if len(password) > 128:
            return {"error": "Password is too long"}, 400
    except ValueError as exc:
        return {"error": str(exc)}, 400

    try:
        with db.session.begin():
            if user_repository.get_by_username(db.session, username):
                return {"error": "Username already exists"}, 409
            user = user_repository.create(
                db.session, username, hash_password(password), ROLE_USER
            )
            record_audit(
                action="user_registered", user_id=user.id, username=user.username,
                target=f"user:{user.id}", session=db.session,
            )
            result = _user_to_dict(user)
        return {"message": "Registration successful", "user": result}, 201
    except IntegrityError:
        db.session.rollback()
        return {"error": "Username already exists"}, 409


def login(data):
    username = data.get("username")
    password = data.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return {"error": "Username and password are required"}, 400
    username = username.strip()
    user = user_repository.get_by_username(db.session, username)
    if user is None or not verify_password(password, user.password_hash):
        return {"error": "Invalid username or password"}, 401
    if int(user.role) not in (ROLE_USER, ROLE_ADMIN):
        return {"error": "Invalid account role"}, 403

    token = create_access_token(
        identity=str(user.id),
        additional_claims={"role": int(user.role), "username": user.username},
    )
    return {
        "message": "Login successful",
        "access_token": token,
        "token_type": "Bearer",
        "expires_in": 7200,
        "user": _user_to_dict(user),
    }, 200


def logout(identity):
    user_id = _parse_user_id(identity)
    if user_id is None:
        return {"error": "Invalid token identity"}, 401
    user = db.session.get(User, user_id)
    if user is None:
        return {"error": "Account not found"}, 404
    # This endpoint does not revoke a JWT. It only acknowledges the request.
    return {
        "message": "Logout acknowledged. This access token remains valid until expiration."
    }, 200


def get_profile(identity):
    user_id = _parse_user_id(identity)
    if user_id is None:
        return {"error": "Invalid token identity"}, 401
    user = db.session.get(User, user_id)
    if user is None:
        return {"error": "Account not found"}, 404
    return {"user": _user_to_dict(user)}, 200
