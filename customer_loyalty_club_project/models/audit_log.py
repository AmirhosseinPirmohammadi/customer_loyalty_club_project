from datetime import datetime, timezone
from database import db


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(
        db.DateTime(timezone=True), nullable=False,
        default=lambda: datetime.now(timezone.utc), index=True,
    )
    ip_address = db.Column(db.String(45))
    user_id = db.Column(db.Integer, nullable=True)
    username = db.Column(db.Text)
    action = db.Column(db.Text, nullable=False)
    target = db.Column(db.Text)
    details = db.Column(db.Text)
    status = db.Column(db.Text, nullable=False, default="success")

    def to_dict(self):
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "ip_address": self.ip_address,
            "user_id": self.user_id,
            "username": self.username,
            "action": self.action,
            "target": self.target,
            "details": self.details,
            "status": self.status,
        }
