from database import db


class Product(db.Model):
    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.Text, nullable=False)
    description = db.Column(db.Text, nullable=False, default="")
    price = db.Column(db.Float, nullable=False)
    stock = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(
        db.DateTime, nullable=False, server_default=db.func.current_timestamp()
    )

    cart_items = db.relationship(
        "CartItem", back_populates="product",
        cascade="all, delete-orphan", passive_deletes=True,
    )
    order_items = db.relationship(
        "OrderItem", back_populates="product", passive_deletes=True
    )
