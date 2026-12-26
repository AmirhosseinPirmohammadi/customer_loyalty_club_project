import math


def parse_int(value, field="value", minimum=None, maximum=None):
    if isinstance(value, bool):
        raise ValueError(f"{field} must be an integer")
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{field} must be an integer")
    if isinstance(value, float) and not value.is_integer():
        raise ValueError(f"{field} must be an integer")
    if isinstance(value, str) and value.strip() != str(number):
        raise ValueError(f"{field} must be an integer")
    if minimum is not None and number < minimum:
        raise ValueError(f"{field} must be at least {minimum}")
    if maximum is not None and number > maximum:
        raise ValueError(f"{field} must be at most {maximum}")
    return number


def parse_money(value, field="price", minimum=0):
    if isinstance(value, bool):
        raise ValueError(f"{field} must be a valid number")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{field} must be a valid number")
    if not math.isfinite(number) or number < minimum:
        raise ValueError(f"{field} must be a finite number at least {minimum}")
    if round(number, 2) != number:
        raise ValueError(f"{field} can have at most 2 decimal places")
    return round(number, 2)


def require_text(value, field, max_length=255):
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    value = value.strip()
    if not value:
        raise ValueError(f"{field} is required")
    if len(value) > max_length:
        raise ValueError(f"{field} must not exceed {max_length} characters")
    return value


def optional_text(value, field, max_length=2000):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    value = value.strip()
    if len(value) > max_length:
        raise ValueError(f"{field} must not exceed {max_length} characters")
    return value


def parse_pagination(query, default_limit=50, max_limit=100):
    limit = parse_int(query.get("limit", default_limit), "limit", 1, max_limit)
    offset = parse_int(query.get("offset", 0), "offset", 0)
    return limit, offset


def require_object(data):
    if not isinstance(data, dict):
        raise ValueError("Request body must be a JSON object")
    return data


def validate_product(data, partial=False):
    """Return (clean_data, error_message); clean_data is None on error."""
    if not isinstance(data, dict):
        return None, "Request body must be a JSON object"
    allowed = {"name", "description", "price", "stock"}
    unknown = set(data) - allowed
    if unknown:
        return None, f"Unknown fields: {', '.join(sorted(unknown))}"
    if not partial:
        missing = {"name", "price", "stock"} - set(data)
        if missing:
            return None, f"Missing fields: {', '.join(sorted(missing))}"
    if not data:
        return None, "Provide at least one field"
    try:
        cleaned = {}
        if "name" in data:
            cleaned["name"] = require_text(data["name"], "name", 150)
        if "description" in data:
            cleaned["description"] = optional_text(data["description"], "description")
        if "price" in data:
            cleaned["price"] = parse_money(data["price"], "price")
        if "stock" in data:
            cleaned["stock"] = parse_int(data["stock"], "stock", minimum=0)
        return cleaned, None
    except ValueError as exc:
        return None, str(exc)
