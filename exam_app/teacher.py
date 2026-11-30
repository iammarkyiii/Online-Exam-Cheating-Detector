"""Teacher API: exams, questions, live monitoring, scores and CSV export."""
import csv
import io
import secrets

from flask import Blueprint, Response, g, jsonify

from .models import Answer, Attempt, Exam, Question, db, iso, utcnow
from .services import ONLINE_SECONDS, finalize_expired, score_attempt
from .utils import (
    ApiError,
    body,
    get_int,
    get_text,
    login_required,
    parse_dt,
)

bp = Blueprint("teacher", __name__, url_prefix="/api/teacher")

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I


def exam_json(exam, with_counts=False):
    data = {
        "id": exam.id,
        "code": exam.code,
        "title": exam.title,
        "instructions": exam.instructions,
        "start_time": iso(exam.start_time),
        "end_time": iso(exam.end_time),
        "time_limit_minutes": exam.time_limit_minutes,
        "shuffle_questions": exam.shuffle_questions,
        "shuffle_choices": exam.shuffle_choices,
        "one_attempt": exam.one_attempt,
        "max_violations": exam.max_violations,
        "auto_submit": exam.auto_submit,
    }
    if with_counts:
        data["question_count"] = len(exam.questions)
        data["attempt_count"] = len(exam.attempts)
    return data


def question_json(q):
    return {
        "id": q.id,
        "type": q.type,
        "text": q.text,
        "choices": q.choices,
        "correct_answer": q.correct_answer,
        "points": q.points,
    }


def own_exam(exam_id):
    exam = db.session.get(Exam, exam_id)
    if exam is None or exam.teacher_id != g.user.id:
        raise ApiError("Exam not found.", 404)
    return exam


def own_attempt(attempt_id):
    attempt = db.session.get(Attempt, attempt_id)
    if attempt is None or attempt.exam.teacher_id != g.user.id:
        raise ApiError("Attempt not found.", 404)
    return attempt


def new_code():
    for _ in range(20):
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        if not Exam.query.filter_by(code=code).first():
            return code
    raise ApiError("Could not make an exam code. Try again.", 500)


def apply_exam_fields(exam, data):
    exam.title = get_text(data, "title", 200)
    exam.instructions = get_text(data, "instructions", 5000, required=False)
    exam.start_time = parse_dt(data.get("start_time"), "start_time")
    exam.end_time = parse_dt(data.get("end_time"), "end_time")
    if exam.end_time <= exam.start_time:
        raise ApiError("The end time must be after the start time.")
    exam.time_limit_minutes = get_int(data, "time_limit_minutes", 1, 600)
    for flag in ("shuffle_questions", "shuffle_choices", "one_attempt", "auto_submit"):
        value = data.get(flag, getattr(exam, flag))
        if not isinstance(value, bool):
            raise ApiError(f"'{flag}' must be true or false.")
        setattr(exam, flag, value)
    if "max_violations" in data:
        exam.max_violations = get_int(data, "max_violations", 1, 20)


# ---------------------------------------------------------------- exams


@bp.get("/exams")
@login_required("teacher")
def list_exams():
    exams = Exam.query.filter_by(teacher_id=g.user.id).order_by(Exam.id.desc()).all()
    return jsonify(exams=[exam_json(e, with_counts=True) for e in exams])


@bp.post("/exams")
@login_required("teacher")
def create_exam():
    exam = Exam(teacher_id=g.user.id, code=new_code(), shuffle_questions=False,
                shuffle_choices=False, one_attempt=True, auto_submit=False, max_violations=3,
                instructions="", time_limit_minutes=1, start_time=utcnow(), end_time=utcnow())
    apply_exam_fields(exam, body())
    db.session.add(exam)
    db.session.commit()
    return jsonify(exam=exam_json(exam)), 201


@bp.get("/exams/<int:exam_id>")
@login_required("teacher")
def get_exam(exam_id):
    exam = own_exam(exam_id)
    return jsonify(
        exam=exam_json(exam, with_counts=True),
        questions=[question_json(q) for q in exam.questions],
    )


@bp.put("/exams/<int:exam_id>")
@login_required("teacher")
def update_exam(exam_id):
    exam = own_exam(exam_id)
    apply_exam_fields(exam, body())
    db.session.commit()
    return jsonify(exam=exam_json(exam, with_counts=True))


@bp.delete("/exams/<int:exam_id>")
@login_required("teacher")
def delete_exam(exam_id):
    exam = own_exam(exam_id)
    db.session.delete(exam)
    db.session.commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------- questions


def apply_question_fields(q, data):
    qtype = data.get("type")
    if qtype not in ("mc", "tf", "short"):
        raise ApiError("Question type must be mc, tf or short.")
    q.type = qtype
    q.text = get_text(data, "text", 2000)
    q.points = get_int(data, "points", 1, 100) if "points" in data else 1
    if qtype == "mc":
        raw = data.get("choices")
        if not isinstance(raw, list) or not all(isinstance(c, str) for c in raw):
            raise ApiError("Choices must be a list of text.")
        choices = [c.strip() for c in raw if c.strip()]
        if not 2 <= len(choices) <= 8:
            raise ApiError("Multiple choice needs 2 to 8 choices.")
        if len({c.casefold() for c in choices}) != len(choices):
            raise ApiError("Choices must be different from each other.")
        if any(len(c) > 500 for c in choices):
            raise ApiError("A choice is too long (max 500 characters).")
        correct = get_text(data, "correct_answer", 500)
        if correct not in choices:
            raise ApiError("The correct answer must be one of the choices.")
        q.choices, q.correct_answer = choices, correct
    elif qtype == "tf":
        correct = data.get("correct_answer")
        if correct not in ("True", "False"):
            raise ApiError("The correct answer must be True or False.")
        q.choices, q.correct_answer = ["True", "False"], correct
    else:
        q.choices = []
        q.correct_answer = get_text(data, "correct_answer", 2000, required=False)


def ensure_editable(exam):
    if exam.attempts:
        raise ApiError("Questions cannot be changed after a student has started the exam.", 409)


@bp.post("/exams/<int:exam_id>/questions")
@login_required("teacher")
def add_question(exam_id):
    exam = own_exam(exam_id)
    ensure_editable(exam)
    q = Question(exam_id=exam.id, position=len(exam.questions))
    apply_question_fields(q, body())
    db.session.add(q)
    db.session.commit()
    return jsonify(question=question_json(q)), 201


def own_question(question_id):
    q = db.session.get(Question, question_id)
    if q is None or db.session.get(Exam, q.exam_id).teacher_id != g.user.id:
        raise ApiError("Question not found.", 404)
    return q


@bp.put("/questions/<int:question_id>")
@login_required("teacher")
def update_question(question_id):
    q = own_question(question_id)
    ensure_editable(db.session.get(Exam, q.exam_id))
    apply_question_fields(q, body())
    db.session.commit()
    return jsonify(question=question_json(q))


@bp.delete("/questions/<int:question_id>")
@login_required("teacher")
def delete_question(question_id):
    q = own_question(question_id)
    ensure_editable(db.session.get(Exam, q.exam_id))
    db.session.delete(q)
    db.session.commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------- monitoring and scores


def attempt_row(a, now):
    s = score_attempt(a)
    online = (
        a.status == "in_progress"
        and a.last_seen is not None
        and (now - a.last_seen).total_seconds() <= ONLINE_SECONDS
    )
    return {
        "id": a.id,
        "student_username": a.student.username,
        "student_name": a.student.name,
        "status": a.status,
        "online": online,
        "started_at": iso(a.started_at),
        "submitted_at": iso(a.submitted_at),
        "submit_reason": a.submit_reason,
        "last_seen": iso(a.last_seen),
        "violation_count": a.violation_count,
        "flagged": a.flagged,
        "score": s["total"],
        "max_score": s["max"],
        "pending_grading": s["pending"],
    }


@bp.get("/exams/<int:exam_id>/attempts")
@login_required("teacher")
def list_attempts(exam_id):
    exam = own_exam(exam_id)
    finalize_expired(exam_id=exam.id)
    now = utcnow()
    attempts = Attempt.query.filter_by(exam_id=exam.id).order_by(Attempt.id.desc()).all()
    rows = [attempt_row(a, now) for a in attempts]
    rows.sort(key=lambda r: r["status"] != "in_progress")  # stable: live ones first
    return jsonify(attempts=rows, server_time=iso(now))


@bp.get("/attempts/<int:attempt_id>")
@login_required("teacher")
def attempt_detail(attempt_id):
    a = own_attempt(attempt_id)
    finalize_expired(exam_id=a.exam_id)
    s = score_attempt(a)
    return jsonify(
        attempt=attempt_row(a, utcnow()),
        answers=s["rows"],
        events=[
            {"time": iso(e.created_at), "type": e.type, "detail": e.detail, "counted": e.counted}
            for e in a.events
        ],
    )


@bp.post("/attempts/<int:attempt_id>/grade")
@login_required("teacher")
def grade(attempt_id):
    a = own_attempt(attempt_id)
    data = body()
    qid = data.get("question_id")
    q = next((x for x in a.exam.questions if x.id == qid), None)
    if q is None or q.type != "short":
        raise ApiError("Only short-answer questions are graded by hand.")
    ans = Answer.query.filter_by(attempt_id=a.id, question_id=q.id).first()
    if ans is None:
        ans = Answer(attempt_id=a.id, question_id=q.id, answer="")
        db.session.add(ans)
    ans.manual_points = get_int(data, "points", 0, q.points)
    db.session.commit()
    return jsonify(ok=True)


def csv_safe(value):
    """Stop spreadsheet programs from running text such as =CMD() as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@bp.get("/exams/<int:exam_id>/export.csv")
@login_required("teacher")
def export_csv(exam_id):
    exam = own_exam(exam_id)
    finalize_expired(exam_id=exam.id)
    now = utcnow()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        ["username", "name", "attempt", "status", "started_at_utc", "submitted_at_utc",
         "submit_reason", "score", "max_score", "needs_grading", "violations", "flagged"]
    )
    per_student = {}
    for a in Attempt.query.filter_by(exam_id=exam.id).order_by(Attempt.id).all():
        per_student[a.student_id] = per_student.get(a.student_id, 0) + 1
        r = attempt_row(a, now)
        writer.writerow(
            [csv_safe(x) for x in (
                r["student_username"], r["student_name"], per_student[a.student_id], r["status"],
                r["started_at"], r["submitted_at"], r["submit_reason"], r["score"],
                r["max_score"], r["pending_grading"], r["violation_count"],
                "yes" if r["flagged"] else "no",
            )]
        )
    return Response(
        out.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=results-{exam.code}.csv"},
    )
