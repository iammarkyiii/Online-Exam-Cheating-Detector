"""Student API: join, consent, one question at a time, autosave, events, submit."""
import hmac
import random
import secrets

from flask import Blueprint, g, jsonify, request

from .models import Answer, Attempt, Exam, Question, db, iso, utcnow
from .services import (
    CLIENT_EVENT_TYPES,
    CLIENT_VIOLATIONS,
    ONLINE_SECONDS,
    compute_deadline,
    finalize,
    finalize_expired,
    is_expired,
    log_event,
    record_violation,
    set_answer,
)
from .utils import ApiError, body, login_required

bp = Blueprint("student", __name__, url_prefix="/api")


def exam_by_code(code):
    exam = Exam.query.filter_by(code=str(code or "").strip().upper()).first()
    if exam is None:
        raise ApiError("No exam has that code.", 404)
    return exam


def window_state(exam, now):
    if now < exam.start_time:
        return "upcoming"
    if now > exam.end_time:
        return "closed"
    return "open"


@bp.get("/exams/lookup")
@login_required("student")
def lookup():
    exam = exam_by_code(request.args.get("code"))
    finalize_expired(exam_id=exam.id, student_id=g.user.id)
    now = utcnow()
    state = window_state(exam, now)
    attempts = (
        Attempt.query.filter_by(exam_id=exam.id, student_id=g.user.id).order_by(Attempt.id.desc()).all()
    )
    active = next((a for a in attempts if a.status == "in_progress"), None)
    can_start, reason = True, ""
    if active:
        reason = "You have an exam in progress. You can resume it."
    elif not exam.questions:
        can_start, reason = False, "This exam has no questions yet."
    elif state == "upcoming":
        can_start, reason = False, "This exam has not opened yet."
    elif state == "closed":
        can_start, reason = False, "This exam is closed."
    elif attempts and exam.one_attempt:
        can_start, reason = False, "You have already taken this exam. Only one attempt is allowed."
    return jsonify(
        exam={
            "code": exam.code,
            "title": exam.title,
            "instructions": exam.instructions,
            "time_limit_minutes": exam.time_limit_minutes,
            "start_time": iso(exam.start_time),
            "end_time": iso(exam.end_time),
            "question_count": len(exam.questions),
            "one_attempt": exam.one_attempt,
            "max_violations": exam.max_violations,
            "auto_submit": exam.auto_submit,
        },
        window=state,
        resume=active is not None,
        can_start=can_start,
        reason=reason,
    )


@bp.post("/attempts/start")
@login_required("student")
def start():
    data = body()
    if data.get("consent") is not True:
        raise ApiError("You must agree to the monitoring rules before starting.", 400)
    exam = exam_by_code(data.get("code"))
    finalize_expired(exam_id=exam.id, student_id=g.user.id)
    now = utcnow()
    active = Attempt.query.filter_by(
        exam_id=exam.id, student_id=g.user.id, status="in_progress"
    ).first()

    if active:
        sent = data.get("device_token")
        if isinstance(sent, str) and hmac.compare_digest(sent, active.device_token):
            pass  # same tab/device reloading the page
        elif active.last_seen and (now - active.last_seen).total_seconds() < ONLINE_SECONDS:
            # Someone else is using this attempt right now.
            record_violation(active, "multiple_devices", "Second device or tab tried to join")
            raise ApiError(
                "This exam is already open on another device or tab. "
                "This was reported to your teacher.",
                409,
                code="another_device",
            )
        else:
            active.device_token = secrets.token_hex(16)  # take over from a dead session
        active.last_seen = now
        log_event(active, "resumed", "Student resumed the exam")
        db.session.commit()
        return jsonify(attempt_id=active.id, device_token=active.device_token)

    state = window_state(exam, now)
    if not exam.questions:
        raise ApiError("This exam has no questions yet.", 403)
    if state != "open":
        raise ApiError("This exam is not open right now.", 403)
    if exam.one_attempt and Attempt.query.filter_by(exam_id=exam.id, student_id=g.user.id).first():
        raise ApiError("You have already taken this exam.", 403)

    order = [q.id for q in exam.questions]
    if exam.shuffle_questions:
        random.shuffle(order)
    choice_orders = {}
    if exam.shuffle_choices:
        for q in exam.questions:
            if q.type == "mc":
                idx = list(range(len(q.choices)))
                random.shuffle(idx)
                choice_orders[str(q.id)] = idx
    attempt = Attempt(
        exam_id=exam.id,
        student_id=g.user.id,
        consent_at=now,
        started_at=now,
        deadline=compute_deadline(exam, now),
        question_order=order,
        choice_orders=choice_orders,
        device_token=secrets.token_hex(16),
        last_seen=now,
    )
    db.session.add(attempt)
    db.session.flush()
    log_event(attempt, "consent_given", "Student agreed to the monitoring rules")
    log_event(attempt, "attempt_started", "Monitoring started")
    db.session.commit()
    return jsonify(attempt_id=attempt.id, device_token=attempt.device_token), 201


# ---------------------------------------------------------------- guarded attempt access


def device_token_from_request():
    return request.headers.get("X-Device-Token") or body().get("_device") or ""


def load_attempt(attempt_id, require_active=True):
    """Fetch the student's own attempt and enforce time and single-device rules."""
    a = db.session.get(Attempt, attempt_id)
    if a is None or a.student_id != g.user.id:
        raise ApiError("Attempt not found.", 404)
    if a.status == "in_progress" and is_expired(a):
        finalize(a, "time")
    if a.status == "in_progress":
        token = device_token_from_request()
        if not hmac.compare_digest(str(token), a.device_token):
            raise ApiError(
                "This exam was opened on another device or tab. This session is closed.",
                409,
                code="another_device",
            )
    elif require_active:
        if a.submit_reason == "time":
            raise ApiError("Time is up. Your exam was submitted.", 410, code="time_up")
        if a.submit_reason == "violations":
            raise ApiError("Your exam was submitted because of too many violations.", 410,
                           code="auto_submitted")
        raise ApiError("This exam was already submitted.", 409, code="submitted")
    return a


def state_json(a):
    now = utcnow()
    answered_ids = {x.question_id for x in a.answers if x.answer}
    return {
        "status": a.status,
        "submit_reason": a.submit_reason,
        "remaining_seconds": max(0, int((a.deadline - now).total_seconds())) if a.status == "in_progress" else 0,
        "total_questions": len(a.question_order),
        "answered": [i for i, qid in enumerate(a.question_order) if qid in answered_ids],
        "violation_count": a.violation_count,
        "max_violations": a.exam.max_violations,
        "flagged": a.flagged,
        "title": a.exam.title,
    }


@bp.post("/attempts/<int:attempt_id>/sync")
@login_required("student")
def sync(attempt_id):
    """Heartbeat. Also returns the time left so the browser clock cannot drift."""
    a = load_attempt(attempt_id, require_active=False)
    if a.status == "in_progress":
        a.last_seen = utcnow()
        db.session.commit()
    return jsonify(state_json(a))


@bp.get("/attempts/<int:attempt_id>/questions/<int:n>")
@login_required("student")
def get_question(attempt_id, n):
    a = load_attempt(attempt_id)
    if not 0 <= n < len(a.question_order):
        raise ApiError("No such question.", 404)
    q = db.session.get(Question, a.question_order[n])
    if q.type == "mc":
        order = a.choice_orders.get(str(q.id)) or list(range(len(q.choices)))
        choices = [q.choices[i] for i in order]
    else:
        choices = list(q.choices)
    ans = Answer.query.filter_by(attempt_id=a.id, question_id=q.id).first()
    # Deliberately no correct_answer here: the key never leaves the server.
    return jsonify(
        index=n,
        total=len(a.question_order),
        type=q.type,
        text=q.text,
        choices=choices,
        points=q.points,
        answer=ans.answer if ans else "",
    )


@bp.put("/attempts/<int:attempt_id>/answers/<int:n>")
@login_required("student")
def save_answer(attempt_id, n):
    a = load_attempt(attempt_id)
    if not 0 <= n < len(a.question_order):
        raise ApiError("No such question.", 404)
    q = db.session.get(Question, a.question_order[n])
    value = body().get("answer", "")
    if not isinstance(value, str):
        raise ApiError("Answer must be text.")
    if q.type == "short":
        if len(value) > 5000:
            raise ApiError("Answer is too long (max 5000 characters).")
    elif value and value not in q.choices:
        raise ApiError("That is not one of the choices.")
    set_answer(a, q.id, value)
    return jsonify(saved=True)


@bp.post("/attempts/<int:attempt_id>/events")
@login_required("student")
def post_event(attempt_id):
    a = load_attempt(attempt_id)
    data = body()
    type_ = data.get("type")
    if type_ not in CLIENT_EVENT_TYPES:
        raise ApiError("Unknown event type.")
    detail = str(data.get("detail", ""))[:200]
    if type_ == "page_leave":
        # The page is closing or reloading, so this device is no longer "online".
        a.last_seen = None
    if type_ in CLIENT_VIOLATIONS:
        return jsonify(record_violation(a, type_, detail))
    log_event(a, type_, detail)
    db.session.commit()
    return jsonify(
        counted=False,
        violation_count=a.violation_count,
        max_violations=a.exam.max_violations,
        flagged=a.flagged,
        auto_submitted=False,
    )


@bp.post("/attempts/<int:attempt_id>/submit")
@login_required("student")
def submit(attempt_id):
    a = load_attempt(attempt_id, require_active=False)
    finalize(a, "student")
    return jsonify(status=a.status)
