from sqlalchemy import select, update
from models.product import Product


def get_by_id(session, product_id, for_update=False):
    statement = select(Product).where(Product.id == product_id)
    if for_update:
        statement = statement.with_for_update()
    return session.scalar(statement)


def list_all(session, limit=100, offset=0):
    return list(session.scalars(
        select(Product).order_by(Product.id.desc()).limit(limit).offset(offset)
    ))


def create(session, name, description, price, stock):
    product = Product(name=name, description=description, price=price, stock=stock)
    session.add(product)
    session.flush()
    return product


def update_fields(session, product_id, fields):
    product = get_by_id(session, product_id, for_update=True)
    if product is None:
        return None
    for key, value in fields.items():
        setattr(product, key, value)
    session.flush()
    return product


def delete(session, product):
    session.delete(product)
    session.flush()


def decrement_stock(session, product_id, quantity):
    result = session.execute(
        update(Product)
        .where(Product.id == product_id, Product.stock >= quantity)
        .values(stock=Product.stock - quantity)
    )
    return result.rowcount == 1
