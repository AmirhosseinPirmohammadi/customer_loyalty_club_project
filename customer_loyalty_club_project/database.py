"""Shared Flask-SQLAlchemy and Flask-Migrate extensions."""
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate

# Do not create another SQLAlchemy() instance in individual modules.
db = SQLAlchemy()
migrate = Migrate(compare_type=True, render_as_batch=False)
