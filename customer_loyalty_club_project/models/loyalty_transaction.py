from database import db


class LoyaltyTransaction(db.Model):
    __tablename__ = "loyalty_transactions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    order_id = db.Column(
        db.Integer, db.ForeignKey("orders.id", ondelete="SET NULL"), nullable=True
    )
    points = db.Column(db.Integer, nullable=False)
    transaction_type = db.Column(db.Text, nullable=False)
    reason = db.Column(db.Text, nullable=False)
    created_by_user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at = db.Column(
        db.DateTime, nullable=False, server_default=db.func.current_timestamp()
    )

    user = db.relationship(
        "User", foreign_keys=[user_id], back_populates="loyalty_transactions"
    )
    created_by = db.relationship("User", foreign_keys=[created_by_user_id])
    order = db.relationship("Order", back_populates="loyalty_transactions")

    __table_args__ = (
        db.CheckConstraint("points != 0", name="ck_loyalty_points_nonzero"),
        db.UniqueConstraint("order_id", "transaction_type", name="uq_loyalty_order_type"),
    )
