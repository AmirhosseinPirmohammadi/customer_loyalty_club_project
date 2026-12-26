from datetime import timedelta
from werkzeug.security import generate_password_hash, check_password_hash
from flask_jwt_extended import create_access_token

ROLE_USER = 1
ROLE_ADMIN = 2


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return check_password_hash(password_hash, password)


def create_user_token(user) -> str:
    """Create a two-hour access token for a User model instance."""
    role = int(user.role)
    if role not in (ROLE_USER, ROLE_ADMIN):
        raise ValueError("Invalid account role")
    return create_access_token(
        identity=str(user.id),
        additional_claims={"role": role, "username": user.username},
        expires_delta=timedelta(hours=2),
    )
