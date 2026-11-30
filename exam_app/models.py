"""Database tables.

All times are stored as naive UTC datetimes. The browser converts to local time.
"""
from datetime import datetime, timezone

from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def iso(dt):
    """Format a stored UTC datetime for JSON (e.g. 2026-01-01T09:00:00Z)."""
    return dt.isoformat(timespec="seconds") + "Z" if dt else None


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(40), unique=True, nullable=False, index=True)
    name = db.Column(db.String(80), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(10), nullable=False)  # "student" or "teacher"
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class Exam(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    code = db.Column(db.String(12), unique=True, nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    instructions = db.Column(db.Text, default="", nullable=False)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    time_limit_minutes = db.Column(db.Integer, nullable=False)
    shuffle_questions = db.Column(db.Boolean, default=False, nullable=False)
    shuffle_choices = db.Column(db.Boolean, default=False, nullable=False)
    one_attempt = db.Column(db.Boolean, default=True, nullable=False)
    max_violations = db.Column(db.Integer, default=3, nullable=False)
    auto_submit = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    questions = db.relationship(
        "Question", cascade="all, delete-orphan", order_by="Question.position, Question.id"
    )
    attempts = db.relationship("Attempt", cascade="all, delete-orphan")


class Question(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exam.id"), nullable=False, index=True)
    position = db.Column(db.Integer, default=0, nullable=False)
    type = db.Column(db.String(10), nullable=False)  # "mc", "tf" or "short"
    text = db.Column(db.Text, nullable=False)
    choices = db.Column(db.JSON, default=list, nullable=False)  # list of strings
    correct_answer = db.Column(db.Text, default="", nullable=False)  # never sent to students
    points = db.Column(db.Integer, default=1, nullable=False)


class Attempt(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    exam_id = db.Column(db.Integer, db.ForeignKey("exam.id"), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    status = db.Column(db.String(12), default="in_progress", nullable=False)
    consent_at = db.Column(db.DateTime, nullable=False)
    started_at = db.Column(db.DateTime, nullable=False)
    deadline = db.Column(db.DateTime, nullable=False)
    submitted_at = db.Column(db.DateTime)
    submit_reason = db.Column(db.String(20))  # student / time / violations
    question_order = db.Column(db.JSON, nullable=False)  # list of question ids
    choice_orders = db.Column(db.JSON, default=dict, nullable=False)  # {question_id: [index, ...]}
    device_token = db.Column(db.String(64), nullable=False)
    last_seen = db.Column(db.DateTime)
    violation_count = db.Column(db.Integer, default=0, nullable=False)
    flagged = db.Column(db.Boolean, default=False, nullable=False)

    student = db.relationship("User")
    exam = db.relationship("Exam", overlaps="attempts")
    answers = db.relationship("Answer", cascade="all, delete-orphan")
    events = db.relationship("Event", cascade="all, delete-orphan", order_by="Event.id")


class Answer(db.Model):
    __table_args__ = (db.UniqueConstraint("attempt_id", "question_id"),)
    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey("attempt.id"), nullable=False, index=True)
    question_id = db.Column(db.Integer, db.ForeignKey("question.id"), nullable=False)
    answer = db.Column(db.Text, default="", nullable=False)
    manual_points = db.Column(db.Integer)  # teacher grade for short answers
    saved_at = db.Column(db.DateTime, default=utcnow, nullable=False)


class Event(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey("attempt.id"), nullable=False, index=True)
    type = db.Column(db.String(30), nullable=False)
    detail = db.Column(db.String(200), default="", nullable=False)
    counted = db.Column(db.Boolean, default=False, nullable=False)  # counted as a violation
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
