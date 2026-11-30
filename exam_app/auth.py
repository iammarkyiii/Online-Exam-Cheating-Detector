"""Login, registration and the HTML pages."""
import hmac
import os
import re
import secrets

from flask import Blueprint, jsonify, redirect, render_template, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .models import User, db
from .utils import ApiError, body, current_user, get_text, login_required

bp = Blueprint("auth", __name__)

USERNAME_RE = re.compile(r"^[a-z0-9_.-]{3,30}$")


def user_json(user):
    return {"id": user.id, "username": user.username, "name": user.name, "role": user.role}


def start_session(user):
    session.clear()
    session["uid"] = user.id
    session["csrf"] = secrets.token_hex(16)


# ---------------------------------------------------------------- API


@bp.get("/api/csrf")
def csrf():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return jsonify(token=session["csrf"])


@bp.post("/api/auth/register")
def register():
    data = body()
    username = get_text(data, "username", 30).lower()
    if not USERNAME_RE.match(username):
        raise ApiError("Username must be 3-30 characters: letters, numbers, . _ -")
    name = get_text(data, "name", 80)
    password = data.get("password")
    if not isinstance(password, str) or not 8 <= len(password) <= 200:
        raise ApiError("Password must be 8-200 characters.")
    role = data.get("role", "student")
    if role == "teacher":
        expected = os.environ.get("TEACHER_SIGNUP_CODE", "")
        given = data.get("teacher_code")
        if not expected or not isinstance(given, str) or not hmac.compare_digest(given, expected):
            raise ApiError("Teacher sign-up is not enabled or the code is wrong.", 403)
    elif role != "student":
        raise ApiError("Invalid role.")
    if User.query.filter_by(username=username).first():
        raise ApiError("That username is taken.", 409)
    user = User(
        username=username, name=name, role=role, password_hash=generate_password_hash(password)
    )
    db.session.add(user)
    db.session.commit()
    start_session(user)
    return jsonify(user=user_json(user), csrf=session["csrf"]), 201


@bp.post("/api/auth/login")
def login():
    data = body()
    username = str(data.get("username", "")).strip().lower()
    password = data.get("password")
    user = User.query.filter_by(username=username).first()
    if user is None or not isinstance(password, str) or not check_password_hash(
        user.password_hash, password
    ):
        raise ApiError("Wrong username or password.", 401)
    start_session(user)
    return jsonify(user=user_json(user), csrf=session["csrf"])


@bp.post("/api/auth/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@bp.get("/api/auth/me")
@login_required()
def me():
    from flask import g

    return jsonify(user=user_json(g.user))


# ---------------------------------------------------------------- pages


@bp.get("/")
def home():
    user = current_user()
    if user is None:
        return redirect(url_for("auth.login_page"))
    return redirect(url_for("pages.teacher_home" if user.role == "teacher" else "pages.student_home"))


@bp.get("/login")
def login_page():
    return render_template(
        "login.html", teacher_signup=bool(os.environ.get("TEACHER_SIGNUP_CODE"))
    )


pages = Blueprint("pages", __name__)


@pages.get("/student")
@login_required("student", page=True)
def student_home():
    return render_template("student.html")


@pages.get("/exam/<code>")
@login_required("student", page=True)
def exam_page(code):
    return render_template("exam.html", code=code.upper()[:12])


@pages.get("/teacher")
@login_required("teacher", page=True)
def teacher_home():
    return render_template("teacher.html")


@pages.get("/teacher/exam/<int:exam_id>")
@login_required("teacher", page=True)
def teacher_exam_page(exam_id):
    return render_template("teacher_exam.html", exam_id=exam_id)
