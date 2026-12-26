import logging
from flask import Flask, jsonify
from flask_jwt_extended import JWTManager
from flask_swagger_ui import get_swaggerui_blueprint

from config import Config
from database import db, migrate

jwt = JWTManager()


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if config:
        app.config.update(config)

    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        raise RuntimeError("DATABASE_URL / SQLALCHEMY_DATABASE_URI is required")

    db.init_app(app)
    migrate.init_app(app, db, compare_type=True)
    jwt.init_app(app)

    # Import every model before Alembic reads db.metadata.
    import models  # noqa: F401

    # JWT errors are returned as JSON instead of Flask's default HTML.
    @jwt.expired_token_loader
    def expired_token_callback(jwt_header, jwt_payload):
        return jsonify({"success": False, "error": "Token has expired"}), 401

    @jwt.invalid_token_loader
    def invalid_token_callback(reason):
        return jsonify({"success": False, "error": "Invalid token"}), 401

    @jwt.unauthorized_loader
    def missing_token_callback(reason):
        return jsonify({"success": False, "error": "Authorization token is required"}), 401

    SWAGGER_URL = "/docs"
    API_URL = "/static/swagger.json"
    swagger_bp = get_swaggerui_blueprint(
        SWAGGER_URL,
        API_URL,
        config={"app_name": "Customer Loyalty Club API"},
    )
    app.register_blueprint(swagger_bp, url_prefix=SWAGGER_URL)

    from controller.auth_controller import auth_bp
    from controller.product_controller import product_bp
    from controller.cart_controller import cart_bp
    from controller.checkout_controller import checkout_bp
    from controller.order_controller import order_bp
    from controller.loyalty_controller import loyalty_bp
    from controller.admin_controller import admin_bp

    for blueprint in (
        auth_bp,
        product_bp,
        cart_bp,
        checkout_bp,
        order_bp,
        loyalty_bp,
        admin_bp,
    ):
        app.register_blueprint(blueprint)

    @app.get("/")
    def home():
        return {"message": "Customer Loyalty API is running", "docs": "/docs"}, 200

    @app.get("/api/health")
    def health():
        # A successful response also verifies the database connection.
        from sqlalchemy import text
        db.session.execute(text("SELECT 1"))
        return {"status": "healthy", "database": "connected"}, 200

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({"success": False, "error": "Resource not found"}), 404

    @app.errorhandler(405)
    def method_not_allowed(error):
        return jsonify({"success": False, "error": "Method not allowed"}), 405

    @app.errorhandler(500)
    def internal_server_error(error):
        app.logger.error("Unhandled internal server error: %s", error)
        db.session.rollback()
        return jsonify({"success": False, "error": "Internal server error"}), 500

    logging.basicConfig(level=logging.INFO)
    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
