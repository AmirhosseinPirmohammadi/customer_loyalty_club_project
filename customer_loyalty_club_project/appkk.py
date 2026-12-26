import json
import math
import os
from functools import wraps
from pathlib import Path

from flask import Flask, jsonify, request
from flask_jwt_extended import (
    JWTManager, jwt_required, get_jwt, get_jwt_identity
)
from flask_swagger_ui import get_swaggerui_blueprint

from database import get_db, init_db
from auth import ROLE_USER, ROLE_ADMIN, hash_password, verify_password, create_user_token

BASE_DIR = Path(__file__).resolve().parent
app = Flask(__name__, static_folder=str(BASE_DIR / "static"), static_url_path="/static")
app.config["JWT_SECRET_KEY"] = os.getenv(
    "JWT_SECRET_KEY", "CHANGE_THIS_TO_A_LONG_RANDOM_SECRET_BEFORE_DEPLOYMENT"
)
app.config["JWT_ACCESS_TOKEN_EXPIRES"] = 7200
jwt = JWTManager(app)

# Loyalty policy (prices use the same currency unit as products.price):
# - Earn 1 point for every 10 currency units actually charged at checkout.
# - Redeem 100 points for 1 currency unit discount.
LOYALTY_EARN_SPEND_UNIT = 10
LOYALTY_REDEEM_POINTS = 100
LOYALTY_REDEEM_VALUE = 1.0

swagger_blueprint = get_swaggerui_blueprint(
    "/docs", "/static/swagger.json", config={"app_name": "Products API"}
)
app.register_blueprint(swagger_blueprint, url_prefix="/docs")

def error(message, status=400):
    return jsonify({"error": message}), status

def get_json_body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None

def request_ip():
    # If deployed behind a proxy, configure trusted proxy handling explicitly.
    return request.remote_addr

def user_to_dict(user):
    role = int(user["role"])
    return {
        "id": user["id"], "username": user["username"], "role": role,
        "role_name": "admin" if role == ROLE_ADMIN else "user",
        "created_at": user["created_at"],
    }

def product_to_dict(product):
    return {
        "id": product["id"], "name": product["name"],
        "description": product["description"], "price": product["price"],
        "stock": product["stock"], "created_at": product["created_at"],
    }

def record_audit(action, status="success", user_id=None, username=None,
                 target=None, details=None):
    """Write audit events; never store passwords, JWTs, or secret keys."""
    try:
        safe_details = details if isinstance(details, str) else (
            json.dumps(details, ensure_ascii=False) if details is not None else None
        )
        with get_db() as db:
            db.execute("""
                INSERT INTO audit_logs
                    (ip_address, user_id, username, action, target, details, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (request_ip(), user_id, username, action, target, safe_details, status))
    except Exception:
        app.logger.exception("Could not save audit event: %s", action)

def current_user_for_audit():
    try:
        user_id = int(get_jwt_identity())
    except (TypeError, ValueError):
        return None
    with get_db() as db:
        return db.execute(
            "SELECT id, username, role FROM users WHERE id = ?", (user_id,)
        ).fetchone()

def token_username():
    value = get_jwt().get("username")
    return value if isinstance(value, str) else None

def role_required(required_role):
    def decorator(func):
        @wraps(func)
        @jwt_required()
        def wrapper(*args, **kwargs):
            try:
                user_id = int(get_jwt_identity())
            except (TypeError, ValueError):
                return error("Invalid token identity", 401)
            with get_db() as db:
                user = db.execute(
                    "SELECT id, username, role FROM users WHERE id = ?", (user_id,)
                ).fetchone()
            if user is None:
                record_audit("admin_access", "denied", user_id=user_id,
                             target=request.path, details={"reason": "account_not_found"})
                return error("Account not found", 401)
            current_role = int(user["role"])
            if current_role != required_role:
                record_audit("admin_access", "denied", user_id=user["id"],
                             username=user["username"], target=request.path,
                             details={"reason": "insufficient_role"})
                return error("Permission denied", 403)
            if get_jwt().get("role") != current_role:
                record_audit("admin_access", "denied", user_id=user["id"],
                             username=user["username"], target=request.path,
                             details={"reason": "token_role_mismatch"})
                return error("Token role is no longer valid; log in again", 401)
            return func(*args, **kwargs)
        return wrapper
    return decorator

def validate_product(data, partial=False):
    if data is None:
        return None, "Request body must be a JSON object"
    allowed = {"name", "description", "price", "stock"}
    unknown = set(data) - allowed
    if unknown:
        return None, "Unknown fields: " + ", ".join(sorted(unknown))
    if not partial:
        for field in ("name", "price", "stock"):
            if field not in data:
                return None, f"{field} is required"
    if "name" in data and (
        not isinstance(data["name"], str) or not data["name"].strip()
    ):
        return None, "name must be a non-empty string"
    if "description" in data and not isinstance(data["description"], str):
        return None, "description must be a string"
    if "price" in data:
        price = data["price"]
        if isinstance(price, bool) or not isinstance(price, (int, float)):
            return None, "price must be a number"
        if not math.isfinite(price) or price < 0:
            return None, "price must be a finite non-negative number"
    if "stock" in data:
        stock = data["stock"]
        if isinstance(stock, bool) or not isinstance(stock, int):
            return None, "stock must be an integer"
        if stock < 0:
            return None, "stock cannot be negative"
    return data, None

def current_user_id():
    try:
        return int(get_jwt_identity())
    except (TypeError, ValueError):
        return None

def load_cart(db, user_id):
    rows = db.execute("""
        SELECT ci.product_id, ci.quantity, p.name, p.description, p.price, p.stock
        FROM cart_items ci
        JOIN products p ON p.id = ci.product_id
        WHERE ci.user_id = ?
        ORDER BY ci.id
    """, (user_id,)).fetchall()
    items = []
    total = 0.0
    for row in rows:
        subtotal = round(float(row["price"]) * int(row["quantity"]), 2)
        total += subtotal
        items.append({
            "product_id": row["product_id"], "name": row["name"],
            "description": row["description"], "unit_price": row["price"],
            "stock": row["stock"], "quantity": row["quantity"],
            "subtotal": subtotal,
        })
    return {"items": items, "count": len(items), "total": round(total, 2)}

@app.get("/")
def home():
    return jsonify({
        "message": "Products API is running", "docs": "/docs",
        "register": "POST /api/register", "login": "POST /api/login",
        "logout": "POST /api/logout", "products": "GET /api/products",
        "cart": "GET /api/cart", "checkout": "POST /api/checkout",
        "audit_logs": "GET /api/admin/logs",
        "loyalty": "GET /api/loyalty",
        "loyalty_transactions": "GET /api/loyalty/transactions",
    })

@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})

@app.post("/api/register")
def register():
    data = get_json_body()
    if data is None:
        record_audit("register", "failure", details={"reason": "invalid_json"})
        return error("Send a JSON object")
    username, password = data.get("username"), data.get("password")
    if not isinstance(username, str):
        return error("username is required")
    username = username.strip()
    if not 3 <= len(username) <= 50:
        return error("username must contain 3 to 50 characters")
    if not isinstance(password, str) or len(password) < 8:
        return error("password must contain at least 8 characters")
    try:
        with get_db() as db:
            cursor = db.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                (username, hash_password(password), ROLE_USER),
            )
            user = db.execute("SELECT * FROM users WHERE id = ?",
                              (cursor.lastrowid,)).fetchone()
    except Exception as exc:
        if "UNIQUE constraint failed" in str(exc):
            record_audit("register", "failure", username=username,
                         details={"reason": "username_exists"})
            return error("Username already exists", 409)
        raise
    record_audit("register", user_id=user["id"], username=username,
                 target=f"user:{user['id']}", details={"role": ROLE_USER})
    return jsonify({"message": "Registration successful", "user": user_to_dict(user)}), 201

@app.post("/api/login")
def login():
    data = get_json_body()
    if data is None:
        record_audit("login", "failure", details={"reason": "invalid_json"})
        return error("Send a JSON object")
    username, password = data.get("username"), data.get("password")
    if not isinstance(username, str) or not isinstance(password, str):
        return error("username and password are required")
    username = username.strip()
    with get_db() as db:
        user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if user is None or not verify_password(password, user["password_hash"]):
        record_audit("login", "failure", username=username,
                     details={"reason": "invalid_credentials"})
        return error("Invalid username or password", 401)
    role = int(user["role"])
    if role not in (ROLE_USER, ROLE_ADMIN):
        return error("Invalid account role", 403)
    token = create_user_token(user)
    record_audit("login", user_id=user["id"], username=username, details={"role": role})
    return jsonify({
        "message": "Login successful", "access_token": token,
        "token_type": "Bearer", "expires_in": 7200, "user": user_to_dict(user),
    })

@app.post("/api/logout")
@jwt_required()
def logout():
    user = current_user_for_audit()
    if user is None:
        return error("Account not found", 404)
    record_audit("logout", user_id=user["id"], username=user["username"],
                 details={"note": "logout recorded; JWT not revoked"})
    return jsonify({
        "message": "Logout event recorded. The JWT remains valid until expiration."
    })

@app.get("/api/me")
@jwt_required()
def me():
    user_id = current_user_id()
    if user_id is None:
        return error("Invalid token identity", 401)
    with get_db() as db:
        user = db.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if user is None:
        return error("Account not found", 404)
    record_audit("view_profile", user_id=user["id"], username=user["username"],
                 target=f"user:{user['id']}")
    return jsonify({"user": user_to_dict(user)})

@app.get("/api/products")
def get_products():
    with get_db() as db:
        products = db.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
    return jsonify({"count": len(products), "products": [product_to_dict(p) for p in products]})

@app.get("/api/products/<int:product_id>")
def get_product(product_id):
    with get_db() as db:
        product = db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if product is None:
        return error("Product not found", 404)
    return jsonify({"product": product_to_dict(product)})

@app.get("/api/admin/products")
@role_required(ROLE_ADMIN)
def admin_get_products():
    with get_db() as db:
        products = db.execute("SELECT * FROM products ORDER BY id DESC").fetchall()
    return jsonify({"count": len(products), "products": [product_to_dict(p) for p in products]})

@app.post("/api/admin/products")
@role_required(ROLE_ADMIN)
def create_product():
    data, validation_error = validate_product(get_json_body())
    if validation_error:
        return error(validation_error)
    with get_db() as db:
        cursor = db.execute("""
            INSERT INTO products (name, description, price, stock)
            VALUES (?, ?, ?, ?)
        """, (data["name"].strip(), data.get("description", ""),
              data["price"], data["stock"]))
        product = db.execute("SELECT * FROM products WHERE id = ?",
                             (cursor.lastrowid,)).fetchone()
    record_audit("product_create", user_id=current_user_id(), username=token_username(),
                 target=f"product:{product['id']}",
                 details={"name": product["name"], "price": product["price"],
                          "stock": product["stock"]})
    return jsonify({"message": "Product created", "product": product_to_dict(product)}), 201

@app.put("/api/admin/products/<int:product_id>")
@role_required(ROLE_ADMIN)
def replace_product(product_id):
    data, validation_error = validate_product(get_json_body())
    if validation_error:
        return error(validation_error)
    with get_db() as db:
        existing = db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if existing is None:
            return error("Product not found", 404)
        before = {k: existing[k] for k in ("name", "description", "price", "stock")}
        db.execute("""
            UPDATE products SET name = ?, description = ?, price = ?, stock = ?
            WHERE id = ?
        """, (data["name"].strip(), data.get("description", ""),
              data["price"], data["stock"], product_id))
        product = db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    record_audit("product_replace", user_id=current_user_id(), username=token_username(),
                 target=f"product:{product_id}",
                 details={"before": before, "after": {k: product[k] for k in
                          ("name", "description", "price", "stock")}})
    return jsonify({"message": "Product replaced", "product": product_to_dict(product)})

@app.patch("/api/admin/products/<int:product_id>")
@role_required(ROLE_ADMIN)
def update_product(product_id):
    data, validation_error = validate_product(get_json_body(), partial=True)
    if validation_error:
        return error(validation_error)
    if not data:
        return error("Provide at least one field to update")
    if "name" in data and not data["name"].strip():
        return error("name cannot be empty")
    with get_db() as db:
        existing = db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if existing is None:
            return error("Product not found", 404)
        before = {k: existing[k] for k in ("name", "description", "price", "stock")}
        assignments, values = [], []
        for field in ("name", "description", "price", "stock"):
            if field in data:
                assignments.append(f"{field} = ?")
                values.append(data[field].strip() if field == "name" else data[field])
        values.append(product_id)
        db.execute(f"UPDATE products SET {', '.join(assignments)} WHERE id = ?", values)
        product = db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    record_audit("product_update", user_id=current_user_id(), username=token_username(),
                 target=f"product:{product_id}",
                 details={"changed_fields": sorted(data), "before": before,
                          "after": {k: product[k] for k in ("name", "description", "price", "stock")}})
    return jsonify({"message": "Product updated", "product": product_to_dict(product)})

@app.delete("/api/admin/products/<int:product_id>")
@role_required(ROLE_ADMIN)
def delete_product(product_id):
    with get_db() as db:
        product = db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            return error("Product not found", 404)
        snapshot = {k: product[k] for k in ("name", "description", "price", "stock")}
        db.execute("DELETE FROM products WHERE id = ?", (product_id,))
    record_audit("product_delete", user_id=current_user_id(), username=token_username(),
                 target=f"product:{product_id}", details={"deleted_product": snapshot})
    return jsonify({"message": "Product deleted"})

# ---------------------------- Cart ----------------------------

@app.get("/api/cart")
@jwt_required()
def get_cart():
    user_id = current_user_id()
    if user_id is None:
        return error("Invalid token identity", 401)
    with get_db() as db:
        user = db.execute("SELECT id, role FROM users WHERE id = ?", (user_id,)).fetchone()
        if user is None:
            return error("Account not found", 401)
        if int(user["role"]) != ROLE_USER:
            return error("Regular user role required", 403)
        cart = load_cart(db, user_id)
    return jsonify(cart)

@app.post("/api/cart/items")
@jwt_required()
def add_cart_item():
    user_id = current_user_id()
    data = get_json_body()
    if user_id is None:
        return error("Invalid token identity", 401)
    if data is None:
        return error("Send a JSON object")
    product_id, quantity = data.get("product_id"), data.get("quantity", 1)
    if isinstance(product_id, bool) or not isinstance(product_id, int) or product_id < 1:
        return error("product_id must be a positive integer")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
        return error("quantity must be a positive integer")
    with get_db() as db:
        user = db.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
        if user is None:
            return error("Account not found", 401)
        if int(user["role"]) != ROLE_USER:
            return error("Regular user role required", 403)
        product = db.execute("SELECT id, stock FROM products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            return error("Product not found", 404)
        existing = db.execute("""
            SELECT quantity FROM cart_items WHERE user_id = ? AND product_id = ?
        """, (user_id, product_id)).fetchone()
        new_quantity = quantity + (int(existing["quantity"]) if existing else 0)
        if new_quantity > int(product["stock"]):
            return error("Requested quantity exceeds available stock", 409)
        if existing:
            db.execute("""
                UPDATE cart_items SET quantity = ? WHERE user_id = ? AND product_id = ?
            """, (new_quantity, user_id, product_id))
        else:
            db.execute("""
                INSERT INTO cart_items (user_id, product_id, quantity) VALUES (?, ?, ?)
            """, (user_id, product_id, quantity))
        cart = load_cart(db, user_id)
    record_audit("cart_add", user_id=user_id, target=f"product:{product_id}",
                 details={"quantity_added": quantity})
    return jsonify({"message": "Item added to cart", **cart}), 201

@app.put("/api/cart/items/<int:product_id>")
@jwt_required()
def update_cart_item(product_id):
    user_id = current_user_id()
    data = get_json_body()
    if user_id is None:
        return error("Invalid token identity", 401)
    if data is None:
        return error("Send a JSON object")
    quantity = data.get("quantity")
    if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
        return error("quantity must be a positive integer; use DELETE to remove an item")
    with get_db() as db:
        user = db.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
        if user is None:
            return error("Account not found", 401)
        if int(user["role"]) != ROLE_USER:
            return error("Regular user role required", 403)
        product = db.execute("SELECT stock FROM products WHERE id = ?", (product_id,)).fetchone()
        if product is None:
            return error("Product not found", 404)
        item = db.execute("""
            SELECT id FROM cart_items WHERE user_id = ? AND product_id = ?
        """, (user_id, product_id)).fetchone()
        if item is None:
            return error("Item not found in cart", 404)
        if quantity > int(product["stock"]):
            return error("Requested quantity exceeds available stock", 409)
        db.execute("UPDATE cart_items SET quantity = ? WHERE user_id = ? AND product_id = ?",
                   (quantity, user_id, product_id))
        cart = load_cart(db, user_id)
    record_audit("cart_update", user_id=user_id, target=f"product:{product_id}",
                 details={"quantity": quantity})
    return jsonify({"message": "Cart item updated", **cart})

@app.delete("/api/cart/items/<int:product_id>")
@jwt_required()
def delete_cart_item(product_id):
    user_id = current_user_id()
    if user_id is None:
        return error("Invalid token identity", 401)
    with get_db() as db:
        user = db.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
        if user is None:
            return error("Account not found", 401)
        if int(user["role"]) != ROLE_USER:
            return error("Regular user role required", 403)
        cursor = db.execute("DELETE FROM cart_items WHERE user_id = ? AND product_id = ?",
                            (user_id, product_id))
        if cursor.rowcount == 0:
            return error("Item not found in cart", 404)
        cart = load_cart(db, user_id)
    record_audit("cart_remove", user_id=user_id, target=f"product:{product_id}")
    return jsonify({"message": "Item removed from cart", **cart})

@app.delete("/api/cart")
@jwt_required()
def clear_cart():
    user_id = current_user_id()
    if user_id is None:
        return error("Invalid token identity", 401)
    with get_db() as db:
        user = db.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
        if user is None:
            return error("Account not found", 401)
        if int(user["role"]) != ROLE_USER:
            return error("Regular user role required", 403)
        db.execute("DELETE FROM cart_items WHERE user_id = ?", (user_id,))
    record_audit("cart_clear", user_id=user_id)
    return jsonify({"message": "Cart cleared", "items": [], "count": 0, "total": 0})

@app.post("/api/checkout")
@jwt_required()
def checkout():
    user_id = current_user_id()
    if user_id is None:
        return error("Invalid token identity", 401)

    data = get_json_body()
    if data is None:
        if request.data:
            return error("Request body must be a JSON object")
        data = {}
    unknown = set(data) - {"redeem_points"}
    if unknown:
        return error("Unknown checkout fields: " + ", ".join(sorted(unknown)))
    redeem_points = data.get("redeem_points", 0)
    if isinstance(redeem_points, bool) or not isinstance(redeem_points, int) or redeem_points < 0:
        return error("redeem_points must be a non-negative integer")
    if redeem_points and redeem_points % LOYALTY_REDEEM_POINTS != 0:
        return error(f"redeem_points must be a multiple of {LOYALTY_REDEEM_POINTS}")

    # One write transaction prevents overselling and prevents loyalty points
    # from being spent/earned twice during concurrent checkout requests.
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        user = db.execute(
            "SELECT id, username, role FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if user is None:
            return error("Account not found", 401)
        if int(user["role"]) != ROLE_USER:
            return error("Regular user role required", 403)

        rows = db.execute("""
            SELECT ci.product_id, ci.quantity, p.name, p.price, p.stock
            FROM cart_items ci JOIN products p ON p.id = ci.product_id
            WHERE ci.user_id = ? ORDER BY ci.id
        """, (user_id,)).fetchall()
        if not rows:
            return error("Cart is empty", 400)
        for row in rows:
            if int(row["quantity"]) > int(row["stock"]):
                return error(f"Insufficient stock for product: {row['name']}", 409)

        subtotal = round(sum(float(r["price"]) * int(r["quantity"]) for r in rows), 2)
        balance_row = db.execute(
            "SELECT COALESCE(SUM(points), 0) AS balance FROM loyalty_transactions WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        points_balance = int(balance_row["balance"])
        if redeem_points > points_balance:
            return error("Insufficient loyalty points", 400)

        discount = round((redeem_points / LOYALTY_REDEEM_POINTS) * LOYALTY_REDEEM_VALUE, 2)
        if discount > subtotal:
            return error("Loyalty discount cannot exceed the order subtotal", 400)
        total = round(subtotal - discount, 2)
        # Earn on the amount charged after discount, not on the discounted portion.
        points_earned = int(math.floor((total + 1e-9) / LOYALTY_EARN_SPEND_UNIT))

        cursor = db.execute("""
            INSERT INTO orders (user_id, total, status, subtotal, discount,
                                points_redeemed, points_earned)
            VALUES (?, ?, 'placed', ?, ?, ?, ?)
        """, (user_id, total, subtotal, discount, redeem_points, points_earned))
        order_id = cursor.lastrowid

        for row in rows:
            quantity = int(row["quantity"])
            changed = db.execute("""
                UPDATE products SET stock = stock - ?
                WHERE id = ? AND stock >= ?
            """, (quantity, row["product_id"], quantity))
            if changed.rowcount != 1:
                raise RuntimeError("Stock changed during checkout; retry the request")
            item_subtotal = round(float(row["price"]) * quantity, 2)
            db.execute("""
                INSERT INTO order_items
                    (order_id, product_id, product_name, unit_price, quantity, subtotal)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (order_id, row["product_id"], row["name"], row["price"], quantity, item_subtotal))

        if redeem_points > 0:
            db.execute("""
                INSERT INTO loyalty_transactions
                    (user_id, order_id, points, transaction_type, reason)
                VALUES (?, ?, ?, 'redeem', ?)
            """, (user_id, order_id, -redeem_points, "Redeemed at checkout"))
        if points_earned > 0:
            db.execute("""
                INSERT INTO loyalty_transactions
                    (user_id, order_id, points, transaction_type, reason)
                VALUES (?, ?, ?, 'earn', ?)
            """, (user_id, order_id, points_earned, "Points earned from checkout"))

        db.execute("DELETE FROM cart_items WHERE user_id = ?", (user_id,))
        order = db.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        items = db.execute("""
            SELECT product_id, product_name, unit_price, quantity, subtotal
            FROM order_items WHERE order_id = ? ORDER BY id
        """, (order_id,)).fetchall()
        new_balance = db.execute(
            "SELECT COALESCE(SUM(points), 0) AS balance FROM loyalty_transactions WHERE user_id = ?",
            (user_id,),
        ).fetchone()["balance"]

    record_audit("checkout", user_id=user_id, username=user["username"],
                 target=f"order:{order_id}", details={
                     "subtotal": subtotal, "discount": discount, "total": total,
                     "points_redeemed": redeem_points, "points_earned": points_earned,
                     "items": len(items),
                 })
    return jsonify({
        "message": "Order placed successfully",
        "order": {
            "id": order["id"], "subtotal": order["subtotal"],
            "discount": order["discount"], "total": order["total"],
            "points_redeemed": order["points_redeemed"],
            "points_earned": order["points_earned"],
            "loyalty_points_balance": int(new_balance),
            "status": order["status"], "created_at": order["created_at"],
            "items": [dict(item) for item in items],
        },
    }), 201

@app.get("/api/orders")
@jwt_required()
def get_orders():
    user_id = current_user_id()
    if user_id is None:
        return error("Invalid token identity", 401)
    with get_db() as db:
        user = db.execute("SELECT id, role FROM users WHERE id = ?", (user_id,)).fetchone()
        if user is None:
            return error("Account not found", 401)
        if int(user["role"]) != ROLE_USER:
            return error("Regular user role required", 403)
        orders = db.execute("""
            SELECT id, total, subtotal, discount, points_redeemed, points_earned, status, created_at FROM orders
            WHERE user_id = ? ORDER BY id DESC
        """, (user_id,)).fetchall()
        result = []
        for order in orders:
            items = db.execute("""
                SELECT product_id, product_name, unit_price, quantity, subtotal
                FROM order_items WHERE order_id = ? ORDER BY id
            """, (order["id"],)).fetchall()
            result.append({**dict(order), "items": [dict(item) for item in items]})
    return jsonify({"count": len(result), "orders": result})

# -------------------------- Customer Loyalty Club --------------------------

@app.get("/api/loyalty")
@jwt_required()
def get_loyalty_summary():
    user_id = current_user_id()
    if user_id is None:
        return error("Invalid token identity", 401)
    with get_db() as db:
        user = db.execute("SELECT id, username, role FROM users WHERE id = ?", (user_id,)).fetchone()
        if user is None:
            return error("Account not found", 401)
        if int(user["role"]) != ROLE_USER:
            return error("Regular user role required", 403)
        stats = db.execute("""
            SELECT COALESCE(SUM(points), 0) AS balance,
                   COALESCE(SUM(CASE WHEN points > 0 THEN points ELSE 0 END), 0) AS total_earned,
                   COALESCE(SUM(CASE WHEN transaction_type = 'redeem' THEN -points ELSE 0 END), 0) AS total_redeemed
            FROM loyalty_transactions WHERE user_id = ?
        """, (user_id,)).fetchone()
    return jsonify({
        "club": "Customer Loyalty Club",
        "user_id": user_id,
        "username": user["username"],
        "points_balance": int(stats["balance"]),
        "total_earned": int(stats["total_earned"]),
        "total_redeemed": int(stats["total_redeemed"]),
        "rules": {
            "earn_rate": f"1 point per {LOYALTY_EARN_SPEND_UNIT} currency units charged",
            "redemption_rate": f"{LOYALTY_REDEEM_POINTS} points = {LOYALTY_REDEEM_VALUE:g} currency unit discount",
            "minimum_redemption_points": LOYALTY_REDEEM_POINTS,
            "redemption_increment_points": LOYALTY_REDEEM_POINTS,
        },
    })

@app.get("/api/loyalty/transactions")
@jwt_required()
def get_loyalty_transactions():
    user_id = current_user_id()
    if user_id is None:
        return error("Invalid token identity", 401)
    try:
        limit = int(request.args.get("limit", 50))
        offset = int(request.args.get("offset", 0))
    except (TypeError, ValueError):
        return error("limit and offset must be integers")
    if not 1 <= limit <= 200:
        return error("limit must be between 1 and 200")
    if offset < 0:
        return error("offset cannot be negative")
    with get_db() as db:
        user = db.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
        if user is None:
            return error("Account not found", 401)
        if int(user["role"]) != ROLE_USER:
            return error("Regular user role required", 403)
        rows = db.execute("""
            SELECT id, order_id, points, transaction_type, reason, created_at
            FROM loyalty_transactions WHERE user_id = ?
            ORDER BY id DESC LIMIT ? OFFSET ?
        """, (user_id, limit, offset)).fetchall()
        total = db.execute(
            "SELECT COUNT(*) AS total FROM loyalty_transactions WHERE user_id = ?", (user_id,)
        ).fetchone()["total"]
        balance = db.execute(
            "SELECT COALESCE(SUM(points), 0) AS balance FROM loyalty_transactions WHERE user_id = ?",
            (user_id,),
        ).fetchone()["balance"]
    return jsonify({
        "count": len(rows), "total": total, "limit": limit, "offset": offset,
        "points_balance": int(balance), "transactions": [dict(row) for row in rows],
    })

@app.get("/api/admin/loyalty/users")
@role_required(ROLE_ADMIN)
def admin_loyalty_users():
    with get_db() as db:
        rows = db.execute("""
            SELECT u.id AS user_id, u.username, u.created_at,
                   COALESCE(SUM(lt.points), 0) AS points_balance,
                   COALESCE(SUM(CASE WHEN lt.points > 0 THEN lt.points ELSE 0 END), 0) AS total_earned,
                   COALESCE(SUM(CASE WHEN lt.transaction_type = 'redeem' THEN -lt.points ELSE 0 END), 0) AS total_redeemed
            FROM users u LEFT JOIN loyalty_transactions lt ON lt.user_id = u.id
            WHERE u.role = ?
            GROUP BY u.id, u.username, u.created_at
            ORDER BY u.id DESC
        """, (ROLE_USER,)).fetchall()
    return jsonify({"count": len(rows), "customers": [dict(row) for row in rows]})

@app.post("/api/admin/loyalty/users/<int:target_user_id>/adjust")
@role_required(ROLE_ADMIN)
def admin_adjust_loyalty_points(target_user_id):
    data = get_json_body()
    if data is None:
        return error("Request body must be a JSON object")
    unknown = set(data) - {"points", "reason"}
    if unknown:
        return error("Unknown fields: " + ", ".join(sorted(unknown)))
    points = data.get("points")
    reason = data.get("reason")
    if isinstance(points, bool) or not isinstance(points, int) or points == 0:
        return error("points must be a non-zero integer (positive to add, negative to subtract)")
    if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 250:
        return error("reason is required and must be at most 250 characters")
    admin_id = current_user_id()
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        customer = db.execute(
            "SELECT id, username, role FROM users WHERE id = ?", (target_user_id,)
        ).fetchone()
        if customer is None or int(customer["role"]) != ROLE_USER:
            return error("Customer not found", 404)
        balance = int(db.execute(
            "SELECT COALESCE(SUM(points), 0) AS balance FROM loyalty_transactions WHERE user_id = ?",
            (target_user_id,),
        ).fetchone()["balance"])
        if balance + points < 0:
            return error("Adjustment would make the customer's points balance negative", 400)
        db.execute("""
            INSERT INTO loyalty_transactions
                (user_id, points, transaction_type, reason, created_by_user_id)
            VALUES (?, ?, 'adjustment', ?, ?)
        """, (target_user_id, points, reason.strip(), admin_id))
        new_balance = balance + points
    record_audit("loyalty_adjustment", user_id=admin_id, username=token_username(),
                 target=f"user:{target_user_id}",
                 details={"points": points, "reason": reason.strip(), "new_balance": new_balance})
    return jsonify({
        "message": "Loyalty points adjusted",
        "customer": {"user_id": target_user_id, "username": customer["username"],
                     "points_balance": new_balance},
    })

# -------------------------- Audit logs --------------------------

@app.get("/api/admin/logs")
@role_required(ROLE_ADMIN)
def get_audit_logs():
    try:
        limit = int(request.args.get("limit", 50))
        offset = int(request.args.get("offset", 0))
    except (TypeError, ValueError):
        return error("limit and offset must be integers")
    if not 1 <= limit <= 200:
        return error("limit must be between 1 and 200")
    if offset < 0:
        return error("offset cannot be negative")
    search = request.args.get("search", "").strip()
    action = request.args.get("action", "").strip()
    username = request.args.get("username", "").strip()
    status = request.args.get("status", "").strip()
    if status and status not in ("success", "failure", "denied"):
        return error("status must be success, failure, or denied")
    conditions, params = [], []
    if search:
        pattern = f"%{search}%"
        conditions.append("""
            (CAST(id AS TEXT) LIKE ? OR COALESCE(username, '') LIKE ?
             OR COALESCE(ip_address, '') LIKE ? OR COALESCE(action, '') LIKE ?
             OR COALESCE(target, '') LIKE ? OR COALESCE(details, '') LIKE ?
             OR COALESCE(status, '') LIKE ? OR COALESCE(timestamp, '') LIKE ?
             OR CAST(COALESCE(user_id, '') AS TEXT) LIKE ?)
        """)
        params.extend([pattern] * 9)
    if action:
        conditions.append("action = ?")
        params.append(action)
    if username:
        conditions.append("username LIKE ?")
        params.append(f"%{username}%")
    if status:
        conditions.append("status = ?")
        params.append(status)
    where_clause = (" WHERE " + " AND ".join(conditions)) if conditions else ""
    with get_db() as db:
        total = db.execute(
            "SELECT COUNT(*) AS total FROM audit_logs" + where_clause, params
        ).fetchone()["total"]
        rows = db.execute("""
            SELECT id, timestamp, ip_address, user_id, username, action, target, details, status
            FROM audit_logs
        """ + where_clause + " ORDER BY id DESC LIMIT ? OFFSET ?",
            params + [limit, offset]).fetchall()
    logs = []
    for row in rows:
        item = dict(row)
        if item["details"]:
            try:
                item["details"] = json.loads(item["details"])
            except (TypeError, json.JSONDecodeError):
                pass
        logs.append(item)
    return jsonify({
        "count": len(logs), "total": total, "limit": limit, "offset": offset,
        "search": search,
        "filters": {"action": action or None, "username": username or None,
                    "status": status or None},
        "logs": logs,
    })

@app.errorhandler(404)
def not_found(_exc):
    return jsonify({"error": "Route not found"}), 404

@app.errorhandler(405)
def method_not_allowed(_exc):
    return jsonify({"error": "Method not allowed"}), 405

if __name__ == "__main__":
    init_db()
    app.run(debug=os.getenv("FLASK_DEBUG", "0") == "1")
