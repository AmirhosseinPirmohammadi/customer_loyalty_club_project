import logging
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy.exc import IntegrityError
from database import db
from auth import ROLE_USER
from repository import (
    user_repository, product_repository, cart_repository,
    order_repository, loyalty_repository,
)
from service.audit_service import record_audit
from utils.validation import parse_int, require_object

logger = logging.getLogger(__name__)
POINTS_PER_CURRENCY = 0.1       # 1 point for each 10 currency units paid
POINTS_PER_REWARD_UNIT = 100    # 100 points = 1 currency unit discount
REWARD_VALUE_PER_UNIT = 1
CENT = Decimal("0.01")


def _money(value):
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def checkout(raw_user_id, data):
    try:
        user_id = parse_int(raw_user_id, "user_id", minimum=1)
        data = require_object(data)
        redeem_points = parse_int(data.get("redeem_points", 0), "redeem_points", minimum=0)
        if redeem_points % POINTS_PER_REWARD_UNIT:
            return {"error": "redeem_points must be a multiple of 100"}, 400
    except ValueError as exc:
        return {"error": str(exc)}, 400

    try:
        with db.session.begin():
            # Lock the customer row so two simultaneous checkouts cannot spend
            # the same loyalty balance concurrently.
            user = user_repository.get_by_id(db.session, user_id, for_update=True)
            if user is None or int(user.role) != ROLE_USER:
                return {"error": "Customer not found"}, 404

            cart_items = cart_repository.get_items(db.session, user_id)
            if not cart_items:
                return {"error": "Cart is empty"}, 400

            locked_products = {}
            subtotal_decimal = Decimal("0.00")
            for cart_item in cart_items:
                product = product_repository.get_by_id(
                    db.session, cart_item.product_id, for_update=True
                )
                if product is None:
                    return {"error": f"Product {cart_item.product_id} not found"}, 409
                if cart_item.quantity > product.stock:
                    return {"error": f"Insufficient stock for {product.name}"}, 409
                locked_products[product.id] = product
                subtotal_decimal += _money(product.price) * cart_item.quantity

            subtotal_decimal = subtotal_decimal.quantize(CENT)
            balance = loyalty_repository.get_balance(db.session, user_id)
            if redeem_points > balance:
                return {"error": "Insufficient loyalty points"}, 409

            discount_decimal = Decimal(
                (redeem_points // POINTS_PER_REWARD_UNIT) * REWARD_VALUE_PER_UNIT
            ).quantize(CENT)
            if discount_decimal > subtotal_decimal:
                return {"error": "Redeemed points exceed the order subtotal"}, 400

            total_decimal = (subtotal_decimal - discount_decimal).quantize(CENT)
            points_earned = int(total_decimal // Decimal("10"))

            order = order_repository.create_order(
                db.session,
                user_id=user_id,
                total=float(total_decimal),
                subtotal=float(subtotal_decimal),
                discount=float(discount_decimal),
                points_redeemed=redeem_points,
                points_earned=points_earned,
                status="placed",
            )

            for cart_item in cart_items:
                product = locked_products[cart_item.product_id]
                line_total = (_money(product.price) * cart_item.quantity).quantize(CENT)
                order_repository.create_order_item(
                    db.session,
                    order_id=order.id,
                    product_id=product.id,
                    product_name=product.name,
                    unit_price=float(_money(product.price)),
                    quantity=cart_item.quantity,
                    subtotal=float(line_total),
                )
                if not product_repository.decrement_stock(
                    db.session, product.id, cart_item.quantity
                ):
                    raise RuntimeError(f"Could not decrement stock for product {product.id}")

            if redeem_points:
                loyalty_repository.create_transaction(
                    db.session, user_id=user_id, order_id=order.id,
                    points=-redeem_points, transaction_type="redeem",
                    reason=f"Redeemed for order {order.id}",
                )
            if points_earned:
                loyalty_repository.create_transaction(
                    db.session, user_id=user_id, order_id=order.id,
                    points=points_earned, transaction_type="earn",
                    reason=f"Points earned for order {order.id}",
                )

            cart_repository.clear(db.session, user_id)
            record_audit(
                action="checkout_completed", user_id=user_id,
                username=user.username, target=f"order:{order.id}",
                details=(
                    f"subtotal={subtotal_decimal}; discount={discount_decimal}; "
                    f"total={total_decimal}; redeemed={redeem_points}; earned={points_earned}"
                ),
                session=db.session,
            )
            new_balance = loyalty_repository.get_balance(db.session, user_id)
            response = {
                "message": "Order placed successfully (no external payment gateway is connected)",
                "order_id": order.id,
                "subtotal": float(subtotal_decimal),
                "discount": float(discount_decimal),
                "total": float(total_decimal),
                "points_redeemed": redeem_points,
                "points_earned": points_earned,
                "loyalty_balance": new_balance,
            }
        return response, 201
    except IntegrityError:
        db.session.rollback()
        logger.exception("Checkout integrity error")
        return {"error": "Checkout conflicted with existing data; no order was committed"}, 409
    except Exception:
        db.session.rollback()
        logger.exception("Checkout failed")
        return {"error": "Checkout failed; no changes were committed"}, 500
