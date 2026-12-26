from sqlalchemy import select, delete, func
from sqlalchemy.orm import joinedload
from models.cart_item import CartItem


def get_items(session, user_id):
    statement = (
        select(CartItem).options(joinedload(CartItem.product))
        .where(CartItem.user_id == user_id).order_by(CartItem.id)
    )
    return list(session.scalars(statement).unique())


def get_item(session, user_id, product_id, for_update=False):
    statement = select(CartItem).where(
        CartItem.user_id == user_id, CartItem.product_id == product_id
    )
    if for_update:
        statement = statement.with_for_update()
    return session.scalar(statement)


def add_item(session, user_id, product_id, quantity):
    item = get_item(session, user_id, product_id, for_update=True)
    if item:
        item.quantity += quantity
    else:
        item = CartItem(user_id=user_id, product_id=product_id, quantity=quantity)
        session.add(item)
    session.flush()
    return item


def set_quantity(session, item, quantity):
    item.quantity = quantity
    session.flush()
    return item


def remove_item(session, item):
    session.delete(item)
    session.flush()


def clear(session, user_id):
    session.execute(delete(CartItem).where(CartItem.user_id == user_id))


def count_items(session, user_id):
    return int(session.scalar(
        select(func.coalesce(func.sum(CartItem.quantity), 0))
        .where(CartItem.user_id == user_id)
    ) or 0)
