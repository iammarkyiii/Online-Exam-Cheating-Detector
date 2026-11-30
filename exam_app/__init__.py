"""Exam Integrity System - Flask application factory."""
import hmac
import os
from pathlib import Path

from flask import Flask, jsonify, request, session

from .models import db
from .utils import ApiError, body

ROOT = Path(__file__).resolve().parent.parent


def database_url():
    url = os.environ.get("DATABASE_URL", "").strip()
    if not url:
        if os.environ.get("VERCEL"):
            raise RuntimeError("DATABASE_URL is not set. Add your Neon connection string in Vercel.")
        (ROOT / "instance").mkdir(exist_ok=True)
        return "sqlite:///" + str(ROOT / "instance" / "exam.db")
    # Neon gives "postgresql://..."; SQLAlchemy needs to be told which driver.
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


def create_app(test_config=None):
    try:  # read a local .env file if python-dotenv is installed (not needed on Vercel)
        from dotenv import load_dotenv

        load_dotenv(ROOT / ".env")
    except ImportError:
        pass
    app = Flask(__name__)
    on_vercel = bool(os.environ.get("VERCEL"))

    secret = os.environ.get("SECRET_KEY")
    if not secret:
        if on_vercel:
            raise RuntimeError("SECRET_KEY is not set. Add it in the Vercel project settings.")
        secret = "dev-only-secret-do-not-use-in-production"

    app.config.update(
        SECRET_KEY=secret,
        SQLALCHEMY_DATABASE_URI=database_url() if not test_config else None,
        SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True, "pool_recycle": 280},
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=on_vercel,
        MAX_CONTENT_LENGTH=256 * 1024,
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)

    from .auth import bp as auth_bp, pages
    from .student import bp as student_bp
    from .teacher import bp as teacher_bp

    for blueprint in (auth_bp, pages, student_bp, teacher_bp):
        app.register_blueprint(blueprint)

    if os.environ.get("AUTO_CREATE_DB", "1") == "1" or test_config:
        with app.app_context():
            db.create_all()

    @app.before_request
    def csrf_protect():
        if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.path.startswith("/api/"):
            sent = request.headers.get("X-CSRF-Token") or body().get("_csrf") or ""
            expected = session.get("csrf", "")
            if not expected or not hmac.compare_digest(str(sent), expected):
                raise ApiError("Security check failed. Reload the page and try again.", 403,
                               code="csrf")

    @app.get("/favicon.ico")
    def favicon():
        return "", 204

    @app.errorhandler(ApiError)
    def handle_api_error(err):
        payload = {"error": err.message}
        if err.code:
            payload["code"] = err.code
        return jsonify(payload), err.status

    @app.errorhandler(404)
    def not_found(_):
        if request.path.startswith("/api/"):
            return jsonify(error="Not found."), 404
        return "Page not found.", 404

    @app.errorhandler(405)
    def bad_method(_):
        return jsonify(error="Method not allowed."), 405

    @app.errorhandler(413)
    def too_big(_):
        return jsonify(error="Request too large."), 413

    @app.errorhandler(500)
    def server_error(_):
        db.session.rollback()
        return jsonify(error="Something went wrong on the server."), 500

    @app.after_request
    def security_headers(resp):
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; form-action 'self'"
        )
        # Camera, microphone and screen capture are never needed.
        resp.headers["Permissions-Policy"] = "camera=(), microphone=(), display-capture=(), geolocation=()"
        if request.path.startswith("/api/") or resp.mimetype == "text/html":
            resp.headers["Cache-Control"] = "no-store"
        return resp

    @app.teardown_request
    def cleanup(exc):
        if exc:
            db.session.rollback()

    from .seed_data import register_cli

    register_cli(app)
    return app
