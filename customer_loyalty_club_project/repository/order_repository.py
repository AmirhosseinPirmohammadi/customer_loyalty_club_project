from sqlalchemy import select
from sqlalchemy.orm import selectinload
from models.order import Order
from models.order_item import OrderItem


def create_order(session, **values):
    order = Order(**values)
    session.add(order)
    session.flush()
    return order


def create_order_item(session, **values):
    item = OrderItem(**values)
    session.add(item)
    session.flush()
    return item


def get_by_id(session, order_id):
    return session.scalar(select(Order).where(Order.id == order_id))


def get_user_orders(session, user_id, limit=50, offset=0):
    statement = (
        select(Order).options(selectinload(Order.items))
        .where(Order.user_id == user_id)
        .order_by(Order.id.desc()).limit(limit).offset(offset)
    )
    return list(session.scalars(statement).unique())
