from sqlalchemy.exc import IntegrityError
from database import db
from repository import product_repository
from utils.validation import parse_pagination, validate_product


def _serialize(product):
    if product is None:
        return None
    return {
        "id": product.id,
        "name": product.name,
        "description": product.description,
        "price": float(product.price),
        "stock": product.stock,
        "created_at": product.created_at.isoformat() if product.created_at else None,
    }


def get_all_products(query=None):
    query = query or {}
    try:
        limit, offset = parse_pagination(query, default_limit=100)
    except ValueError as exc:
        return {"error": str(exc)}, 400
    products = product_repository.list_all(db.session, limit, offset)
    return {"products": [_serialize(p) for p in products],
            "pagination": {"limit": limit, "offset": offset}}, 200


def get_product(product_id):
    product = product_repository.get_by_id(db.session, product_id)
    if product is None:
        return {"error": "Product not found"}, 404
    return {"product": _serialize(product)}, 200


def create_product(data):
    cleaned, error = validate_product(data, partial=False)
    if error:
        return {"error": error}, 400
    try:
        with db.session.begin():
            product = product_repository.create(db.session, **{
                "name": cleaned["name"],
                "description": cleaned.get("description", ""),
                "price": cleaned["price"],
                "stock": cleaned["stock"],
            })
            result = _serialize(product)
        return {"message": "Product created", "product": result}, 201
    except IntegrityError:
        db.session.rollback()
        return {"error": "Could not create product"}, 409


def replace_product(product_id, data):
    cleaned, error = validate_product(data, partial=False)
    if error:
        return {"error": error}, 400
    cleaned.setdefault("description", "")
    with db.session.begin():
        product = product_repository.update_fields(db.session, product_id, cleaned)
        if product is None:
            return {"error": "Product not found"}, 404
        result = _serialize(product)
    return {"message": "Product replaced", "product": result}, 200


def update_product(product_id, data):
    cleaned, error = validate_product(data, partial=True)
    if error:
        return {"error": error}, 400
    with db.session.begin():
        product = product_repository.update_fields(db.session, product_id, cleaned)
        if product is None:
            return {"error": "Product not found"}, 404
        result = _serialize(product)
    return {"message": "Product updated", "product": result}, 200


def delete_product(product_id):
    try:
        with db.session.begin():
            product = product_repository.get_by_id(db.session, product_id, for_update=True)
            if product is None:
                return {"error": "Product not found"}, 404
            product_repository.delete(db.session, product)
        return {"message": "Product deleted"}, 200
    except IntegrityError:
        db.session.rollback()
        return {"error": "Product cannot be deleted because it is referenced by existing data"}, 409
