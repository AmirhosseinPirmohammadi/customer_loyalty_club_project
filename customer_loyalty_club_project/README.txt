# Customer Loyalty Club — PostgreSQL + SQLAlchemy (Layered Architecture)

This package replaces the SQLite-style repository code with one consistent PostgreSQL / Flask-SQLAlchemy ORM implementation.

## 1. Install

Windows CMD, from this folder:

```cmd
py -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` and set your PostgreSQL password and a long random JWT secret:

```cmd
copy .env.example .env
notepad .env
```

The configured database (`shop` in the example) must already exist in PostgreSQL. The PostgreSQL role must have permission to create/alter tables when migrations are run.

**Security:** a database password was included in the earlier source pasted into chat. Change/rotate that PostgreSQL password before continuing, and do not commit `.env`.

## 2. Existing database (the database you already stamped)

Your current database was verified with `db check` and stamped at revision `e1df4f0ba030`. Keep that revision ID. Do not run `db init` again.

After replacing the source files, run:

```cmd
python -m flask --app app db current
python -m flask --app app db check
```

Expected current revision: `e1df4f0ba030 (head)`.

The baseline revision in `migrations/versions/e1df4f0ba030_baseline_existing_database.py` has an `upgrade()` that creates tables on a brand-new empty database. Your existing database has already been stamped at that revision, so running `db upgrade` there will not recreate tables.

Before using `db upgrade` on an existing database, take a PostgreSQL backup. Do not delete `alembic_version` or stamp a different revision without understanding the database state.

## 3. Run

```cmd
python app.py
```

Open `http://127.0.0.1:5000/docs`.

Health check: `GET http://127.0.0.1:5000/api/health`.

## 4. Create an admin account

Public registration always creates role `1` (customer). It never accepts a role from the client. After registering your first user, promote that account directly in PostgreSQL from a trusted administrator session:

```sql
UPDATE users SET role = 2 WHERE username = 'your_admin_username';
```

Do not expose an unauthenticated API endpoint for admin promotion.

## 5. Architecture

- `controller/`: HTTP routes, JSON parsing, HTTP status codes.
- `service/`: business rules, validation coordination and transactions.
- `repository/`: SQLAlchemy ORM data access.
- `models/`: database schema and relationships.
- `database.py`: shared SQLAlchemy and Flask-Migrate extensions.
- `migrations/`: Alembic schema history.
- `utils/`: validation and authorization helpers.

All writes use SQLAlchemy sessions and explicit transaction boundaries. No raw SQLite `?` placeholders or `get_db()` connection wrappers remain.

## 6. Important limitations

- `/api/logout` acknowledges logout but does not revoke a JWT. A token remains valid until expiry. Add a token blocklist if immediate revocation is required.
- Checkout places an order and updates stock/points atomically, but it does not charge a real payment gateway. The order status is `placed`.
- Product/order money columns remain floating-point to match your existing schema. For a production financial system, migrate these columns to `NUMERIC(12, 2)` with a reviewed data migration.
- This is a corrected application foundation based on the files supplied in the conversation. Run the smoke checks below and test business flows against a backup/staging database before production use.

## 7. Smoke checks

```cmd
python -m flask --app app db current
python -m flask --app app db check
python -m compileall app.py auth.py config.py database.py controller models repository service utils
python app.py
```
