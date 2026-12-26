from sqlalchemy import select, func
from models.user import User


def get_by_id(session, user_id, for_update=False):
    statement = select(User).where(User.id == user_id)
    if for_update:
        statement = statement.with_for_update()
    return session.scalar(statement)


def get_by_username(session, username):
    return session.scalar(select(User).where(User.username == username))


def create(session, username, password_hash, role):
    user = User(username=username, password_hash=password_hash, role=role)
    session.add(user)
    session.flush()
    return user


def list_customers(session, limit=50, offset=0):
    return list(session.scalars(
        select(User).where(User.role == 1).order_by(User.id.desc())
        .limit(limit).offset(offset)
    ))


def count_customers(session):
    return int(session.scalar(select(func.count(User.id)).where(User.role == 1)) or 0)
