from sqlalchemy import select, func, case
from models.loyalty_transaction import LoyaltyTransaction
from models.user import User


def get_balance(session, user_id):
    value = session.scalar(
        select(func.coalesce(func.sum(LoyaltyTransaction.points), 0))
        .where(LoyaltyTransaction.user_id == user_id)
    )
    return int(value or 0)


def get_totals(session, user_id):
    row = session.execute(
        select(
            func.coalesce(func.sum(case((LoyaltyTransaction.points > 0, LoyaltyTransaction.points), else_=0)), 0).label("earned"),
            func.coalesce(func.sum(case((LoyaltyTransaction.points < 0, -LoyaltyTransaction.points), else_=0)), 0).label("redeemed"),
        ).where(LoyaltyTransaction.user_id == user_id)
    ).one()
    return {"earned": int(row.earned or 0), "redeemed": int(row.redeemed or 0)}


def create_transaction(session, user_id, points, transaction_type, reason,
                        order_id=None, created_by_user_id=None):
    transaction = LoyaltyTransaction(
        user_id=user_id, order_id=order_id, points=points,
        transaction_type=transaction_type, reason=reason,
        created_by_user_id=created_by_user_id,
    )
    session.add(transaction)
    session.flush()
    return transaction


def get_transactions(session, user_id, limit=50, offset=0):
    statement = (
        select(LoyaltyTransaction).where(LoyaltyTransaction.user_id == user_id)
        .order_by(LoyaltyTransaction.id.desc()).limit(limit).offset(offset)
    )
    return list(session.scalars(statement))


def count_transactions(session, user_id):
    return int(session.scalar(
        select(func.count(LoyaltyTransaction.id))
        .where(LoyaltyTransaction.user_id == user_id)
    ) or 0)


def list_customer_balances(session, limit=50, offset=0):
    balance_subquery = (
        select(
            LoyaltyTransaction.user_id.label("user_id"),
            func.coalesce(func.sum(LoyaltyTransaction.points), 0).label("balance"),
        ).group_by(LoyaltyTransaction.user_id).subquery()
    )
    statement = (
        select(User.id.label("user_id"), User.username,
               func.coalesce(balance_subquery.c.balance, 0).label("balance"))
        .outerjoin(balance_subquery, balance_subquery.c.user_id == User.id)
        .where(User.role == 1).order_by(User.id.desc())
        .limit(limit).offset(offset)
    )
    return list(session.execute(statement).mappings())
