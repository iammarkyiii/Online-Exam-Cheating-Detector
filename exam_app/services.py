"""Exam rules: deadlines, auto-submit, violation counting and scoring."""
from datetime import timedelta

from .models import Answer, Attempt, Event, db, utcnow

# A request that arrives this long after the deadline is rejected (lets the last
# autosave of a student who is submitting at 00:00 still go through).
GRACE_SECONDS = 5
# A device that talked to the server in the last N seconds counts as "online".
ONLINE_SECONDS = 30
# Events that happen within this many seconds of each other and come from the same
# physical action (e.g. Alt+Tab fires blur + visibility change) count once.
DEBOUNCE_SECONDS = 2

# What the browser may report, and which of those count as violations.
FOCUS_EVENTS = {"fullscreen_exit", "tab_hidden", "window_blur", "page_leave"}
INPUT_EVENTS = {"copy", "cut", "paste", "right_click"}
CLIENT_VIOLATIONS = FOCUS_EVENTS | INPUT_EVENTS
INFO_EVENTS = {"fullscreen_enter", "tab_visible", "window_focus"}
CLIENT_EVENT_TYPES = CLIENT_VIOLATIONS | INFO_EVENTS
# Created by the server only: "multiple_devices" (violation) and
# "attempt_started", "consent_given", "resumed", "submitted" (information).


def compute_deadline(exam, started_at):
    return min(started_at + timedelta(minutes=exam.time_limit_minutes), exam.end_time)


def is_expired(attempt, now=None):
    now = now or utcnow()
    return now > attempt.deadline + timedelta(seconds=GRACE_SECONDS)


def log_event(attempt, type_, detail="", counted=False):
    event = Event(attempt_id=attempt.id, type=type_, detail=detail[:200], counted=counted)
    db.session.add(event)
    return event


def finalize(attempt, reason):
    """Mark an attempt as submitted. Safe to call twice."""
    if attempt.status != "in_progress":
        return
    now = utcnow()
    attempt.status = "submitted"
    attempt.submitted_at = min(now, attempt.deadline)
    attempt.submit_reason = reason
    log_event(attempt, "submitted", f"reason: {reason}")
    db.session.commit()


def finalize_expired(exam_id=None, student_id=None):
    """Submit every attempt whose time ran out. Called lazily, because a
    serverless host has no background worker to do it for us."""
    cutoff = utcnow() - timedelta(seconds=GRACE_SECONDS)
    query = Attempt.query.filter(Attempt.status == "in_progress", Attempt.deadline < cutoff)
    if exam_id is not None:
        query = query.filter(Attempt.exam_id == exam_id)
    if student_id is not None:
        query = query.filter(Attempt.student_id == student_id)
    for attempt in query.all():
        finalize(attempt, "time")


def record_violation(attempt, type_, detail=""):
    """Log a violation, update the counter, flag and maybe auto-submit.

    Returns a dict describing the outcome for the browser.
    """
    now = utcnow()
    counted = True
    if type_ in FOCUS_EVENTS:
        since = now - timedelta(seconds=DEBOUNCE_SECONDS)
        recent = (
            Event.query.filter(
                Event.attempt_id == attempt.id,
                Event.counted.is_(True),
                Event.type.in_(FOCUS_EVENTS),
                Event.created_at >= since,
            ).first()
        )
        counted = recent is None
    log_event(attempt, type_, detail, counted=counted)
    auto_submitted = False
    if counted:
        attempt.violation_count += 1
        if attempt.violation_count >= attempt.exam.max_violations:
            attempt.flagged = True
            if attempt.exam.auto_submit and attempt.status == "in_progress":
                db.session.flush()
                finalize(attempt, "violations")
                auto_submitted = True
    db.session.commit()
    return {
        "counted": counted,
        "violation_count": attempt.violation_count,
        "max_violations": attempt.exam.max_violations,
        "flagged": attempt.flagged,
        "auto_submitted": auto_submitted,
    }


def _norm(text):
    return " ".join((text or "").split()).casefold()


def score_attempt(attempt):
    """Return per-question results and totals for one attempt.

    Multiple choice and true/false are checked automatically. Short answers use
    the points the teacher entered (0 until graded).
    """
    answers = {a.question_id: a for a in attempt.answers}
    rows, total, max_points, pending = [], 0, 0, 0
    for q in attempt.exam.questions:
        ans = answers.get(q.id)
        given = ans.answer if ans else ""
        max_points += q.points
        if q.type in ("mc", "tf"):
            correct = bool(given) and _norm(given) == _norm(q.correct_answer)
            points = q.points if correct else 0
            graded = True
        else:
            correct = None
            graded = ans is not None and ans.manual_points is not None
            points = ans.manual_points if graded else 0
            if given and not graded:
                pending += 1
        total += points
        rows.append(
            {
                "question_id": q.id,
                "type": q.type,
                "text": q.text,
                "choices": q.choices,
                "correct_answer": q.correct_answer,
                "answer": given,
                "correct": correct,
                "points": points,
                "max_points": q.points,
                "graded": graded,
            }
        )
    return {"rows": rows, "total": total, "max": max_points, "pending": pending}


def set_answer(attempt, question_id, value):
    ans = Answer.query.filter_by(attempt_id=attempt.id, question_id=question_id).first()
    if ans is None:
        ans = Answer(attempt_id=attempt.id, question_id=question_id)
        db.session.add(ans)
    ans.answer = value
    ans.saved_at = utcnow()
    db.session.commit()
