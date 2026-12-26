from database import db


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.Text, nullable=False)
    role = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(
        db.DateTime, nullable=False, server_default=db.func.current_timestamp()
    )

    cart_items = db.relationship(
        "CartItem", back_populates="user",
        cascade="all, delete-orphan", passive_deletes=True,
    )
    orders = db.relationship("Order", back_populates="user", passive_deletes=True)
    loyalty_transactions = db.relationship(
        "LoyaltyTransaction",
        foreign_keys="LoyaltyTransaction.user_id",
        back_populates="user",
        passive_deletes=True,
    )
