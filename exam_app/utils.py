"""Small helpers shared by the route modules."""
from datetime import timezone, datetime
from functools import wraps

from flask import g, redirect, request, session, url_for

from .models import User, db


class ApiError(Exception):
    def __init__(self, message, status=400, code=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code


def body():
    """JSON body as a dict (empty dict if missing or invalid)."""
    data = request.get_json(silent=True, force=True)
    return data if isinstance(data, dict) else {}


def get_text(data, key, max_len, required=True):
    value = data.get(key, "")
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ApiError(f"'{key}' must be text.")
    value = value.strip()
    if required and not value:
        raise ApiError(f"'{key}' is required.")
    if len(value) > max_len:
        raise ApiError(f"'{key}' is too long (max {max_len} characters).")
    return value


def get_int(data, key, low, high):
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ApiError(f"'{key}' must be a whole number.")
    if not low <= value <= high:
        raise ApiError(f"'{key}' must be between {low} and {high}.")
    return value


def parse_dt(value, key):
    """Parse an ISO date-time string into naive UTC."""
    if not isinstance(value, str) or not value:
        raise ApiError(f"'{key}' is required.")
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ApiError(f"'{key}' is not a valid date and time.")
    if dt.tzinfo is not None:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def current_user():
    uid = session.get("uid")
    return db.session.get(User, uid) if uid else None


def login_required(role=None, page=False):
    """Protect a route. page=True redirects to /login instead of returning JSON."""

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = current_user()
            if user is None or (role and user.role != role):
                if page:
                    return redirect(url_for("auth.login_page"))
                if user is None:
                    raise ApiError("Please log in.", 401)
                raise ApiError("You are not allowed to do that.", 403)
            g.user = user
            return fn(*args, **kwargs)

        return wrapper

    return decorator
