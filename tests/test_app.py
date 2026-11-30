"""Automated checks for the Exam Integrity System.

Run with:  python -m pytest -v
Each test starts from an empty temporary database.
"""
import csv
import io
from datetime import timedelta
from pathlib import Path

import pytest

from exam_app import create_app
from exam_app.models import Attempt, Event, Exam, db, iso, utcnow
from exam_app.seed_data import DEMO_CODE, STRICT_CODE, seed_demo
from exam_app.services import DEBOUNCE_SECONDS, ONLINE_SECONDS


# ------------------------------------------------------------------ helpers


class Browser:
    """A fake browser: keeps cookies, adds the CSRF header and device token."""

    def __init__(self, app):
        self.client = app.test_client()
        self.csrf = None
        self.device = ""

    def call(self, method, url, data=None, device=True):
        if self.csrf is None:
            self.csrf = self.client.get("/api/csrf").get_json()["token"]
        headers = {"X-CSRF-Token": self.csrf}
        if device and self.device:
            headers["X-Device-Token"] = self.device
        resp = self.client.open(url, method=method, json=data, headers=headers)
        if resp.mimetype == "application/json":
            body = resp.get_json()
            if isinstance(body, dict) and "csrf" in body:
                self.csrf = body["csrf"]  # the token changes at login/register
            return resp.status_code, body
        return resp.status_code, resp.get_data(as_text=True)

    def get(self, url, **kw):
        return self.call("GET", url, **kw)

    def post(self, url, data=None, **kw):
        return self.call("POST", url, data or {}, **kw)

    def put(self, url, data=None, **kw):
        return self.call("PUT", url, data or {}, **kw)

    def delete(self, url, **kw):
        return self.call("DELETE", url, **kw)

    def login(self, username, password):
        status, data = self.post("/api/auth/login", {"username": username, "password": password})
        if status == 200:
            self.csrf = data["csrf"]
        return status, data


@pytest.fixture()
def app(tmp_path):
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///" + str(tmp_path / "test.db"),
        "SECRET_KEY": "test",
    })
    with app.app_context():
        seed_demo()
    yield app
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture()
def teacher(app):
    b = Browser(app)
    assert b.login("teacher", "teacher123")[0] == 200
    return b


def new_student(app, name="student1"):
    b = Browser(app)
    assert b.login(name, "student123")[0] == 200
    return b


def future(hours):
    return iso(utcnow() + timedelta(hours=hours))


def exam_payload(**overrides):
    data = {
        "title": "Unit Test Exam", "instructions": "Be honest.",
        "start_time": future(-1), "end_time": future(24), "time_limit_minutes": 30,
        "shuffle_questions": False, "shuffle_choices": False, "one_attempt": True,
        "max_violations": 3, "auto_submit": False,
    }
    data.update(overrides)
    return data


def make_exam(teacher, questions=True, **overrides):
    status, data = teacher.post("/api/teacher/exams", exam_payload(**overrides))
    assert status == 201, data
    exam = data["exam"]
    if questions:
        for q in (
            {"type": "mc", "text": "2+2?", "choices": ["3", "4", "5"], "correct_answer": "4", "points": 2},
            {"type": "tf", "text": "Sky is blue", "correct_answer": "True", "points": 1},
            {"type": "short", "text": "Explain", "correct_answer": "model", "points": 4},
        ):
            status, resp = teacher.post(f"/api/teacher/exams/{exam['id']}/questions", q)
            assert status == 201, resp
    return exam


def start_attempt(student, code):
    status, data = student.post("/api/attempts/start", {"code": code, "consent": True})
    assert status in (200, 201), data
    student.device = data["device_token"]
    return data["attempt_id"]


def age_events(app, attempt_id, seconds=DEBOUNCE_SECONDS + 5):
    """Pretend earlier events happened a while ago (skips the 2-second debounce)."""
    with app.app_context():
        for e in Event.query.filter_by(attempt_id=attempt_id).all():
            e.created_at = e.created_at - timedelta(seconds=seconds)
        db.session.commit()


def violation(app, student, aid, type_):
    age_events(app, aid)
    status, data = student.post(f"/api/attempts/{aid}/events", {"type": type_})
    assert status == 200, data
    return data


def answer_by_text(student, aid, n, value):
    return student.put(f"/api/attempts/{aid}/answers/{n}", {"answer": value})


# ------------------------------------------------------------------ login


def test_teacher_and_student_login(app):
    assert Browser(app).login("teacher", "teacher123")[0] == 200
    assert Browser(app).login("student1", "student123")[0] == 200


def test_wrong_password_and_unknown_user_rejected(app):
    assert Browser(app).login("teacher", "nope")[0] == 401
    assert Browser(app).login("ghost", "whatever123")[0] == 401


def test_pages_and_api_require_login(app):
    b = Browser(app)
    assert b.get("/api/teacher/exams")[0] == 401
    assert b.client.get("/teacher").status_code == 302  # redirected to /login


def test_roles_are_separated(app, teacher):
    student = new_student(app)
    assert student.get("/api/teacher/exams")[0] == 403
    assert teacher.get("/api/exams/lookup?code=DEMO01")[0] == 403
    assert student.client.get("/teacher").status_code == 302


def test_csrf_token_is_required(app):
    c = app.test_client()
    resp = c.post("/api/auth/login", json={"username": "teacher", "password": "teacher123"})
    assert resp.status_code == 403


def test_student_can_register_but_not_as_teacher(app):
    b = Browser(app)
    status, _ = b.post("/api/auth/register", {"username": "newkid", "name": "New Kid", "password": "longenough1"})
    assert status == 201
    status, _ = Browser(app).post("/api/auth/register", {
        "username": "sneaky", "name": "S", "password": "longenough1", "role": "teacher", "teacher_code": "x"})
    assert status == 403


def test_register_validates_input(app):
    b = Browser(app)
    assert b.post("/api/auth/register", {"username": "a", "name": "A", "password": "longenough1"})[0] == 400
    assert b.post("/api/auth/register", {"username": "okname", "name": "A", "password": "short"})[0] == 400
    assert b.post("/api/auth/register", {"username": "student1", "name": "A", "password": "longenough1"})[0] == 409


# ------------------------------------------------------------------ exam creation


def test_create_exam_with_all_options(teacher):
    exam = make_exam(teacher, shuffle_questions=True, shuffle_choices=True, one_attempt=False,
                     max_violations=5, auto_submit=True)
    assert len(exam["code"]) == 6
    status, data = teacher.get(f"/api/teacher/exams/{exam['id']}")
    assert status == 200
    e = data["exam"]
    assert (e["shuffle_questions"], e["shuffle_choices"], e["one_attempt"]) == (True, True, False)
    assert (e["max_violations"], e["auto_submit"], e["time_limit_minutes"]) == (5, True, 30)
    assert [q["type"] for q in data["questions"]] == ["mc", "tf", "short"]


@pytest.mark.parametrize("override", [
    {"title": ""},
    {"time_limit_minutes": 0},
    {"time_limit_minutes": "30"},
    {"start_time": "not a date"},
    {"end_time": future(-5)},          # ends before it starts
    {"one_attempt": "yes"},
])
def test_exam_validation(teacher, override):
    assert teacher.post("/api/teacher/exams", exam_payload(**override))[0] == 400


@pytest.mark.parametrize("question", [
    {"type": "essay", "text": "x"},
    {"type": "mc", "text": "x", "choices": ["only one"], "correct_answer": "only one"},
    {"type": "mc", "text": "x", "choices": ["a", "b"], "correct_answer": "c"},
    {"type": "mc", "text": "x", "choices": ["a", "A"], "correct_answer": "a"},
    {"type": "tf", "text": "x", "correct_answer": "maybe"},
    {"type": "short", "text": ""},
])
def test_question_validation(teacher, question):
    exam = make_exam(teacher, questions=False)
    assert teacher.post(f"/api/teacher/exams/{exam['id']}/questions", question)[0] == 400


def test_teacher_cannot_touch_another_teachers_exam(app, teacher):
    exam = make_exam(teacher)
    other = Browser(app)
    other.post("/api/auth/register", {"username": "teacher2", "name": "T2", "password": "longenough1"})
    from exam_app.models import User
    with app.app_context():
        User.query.filter_by(username="teacher2").one().role = "teacher"
        db.session.commit()
    assert other.login("teacher2", "longenough1")[0] == 200
    assert other.get(f"/api/teacher/exams/{exam['id']}")[0] == 404
    assert other.delete(f"/api/teacher/exams/{exam['id']}")[0] == 404
    assert other.get(f"/api/teacher/exams/{exam['id']}/export.csv")[0] == 404


def test_questions_locked_after_students_start(app, teacher):
    exam = make_exam(teacher)
    start_attempt(new_student(app), exam["code"])
    status, _ = teacher.post(f"/api/teacher/exams/{exam['id']}/questions",
                             {"type": "tf", "text": "late", "correct_answer": "True"})
    assert status == 409


# ------------------------------------------------------------------ joining, consent, answering


def test_consent_is_required_to_start(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    assert s.post("/api/attempts/start", {"code": exam["code"]})[0] == 400
    assert s.post("/api/attempts/start", {"code": exam["code"], "consent": "yes"})[0] == 400
    with app.app_context():
        assert Attempt.query.count() == 0  # nothing recorded without consent


def test_wrong_code_and_closed_windows(app, teacher):
    s = new_student(app)
    assert s.get("/api/exams/lookup?code=NOPE99")[0] == 404
    upcoming = make_exam(teacher, start_time=future(5), end_time=future(10))
    closed = make_exam(teacher, start_time=future(-10), end_time=future(-5))
    empty = make_exam(teacher, questions=False)
    for e in (upcoming, closed, empty):
        assert s.post("/api/attempts/start", {"code": e["code"], "consent": True})[0] == 403
        assert s.get(f"/api/exams/lookup?code={e['code']}")[1]["can_start"] is False


def test_questions_come_one_at_a_time_without_the_answer_key(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    seen = []
    for n in range(3):
        status, q = s.get(f"/api/attempts/{aid}/questions/{n}")
        assert status == 200
        assert set(q) == {"index", "total", "type", "text", "choices", "points", "answer"}
        assert q["total"] == 3
        seen.append(q["text"])
    assert seen == ["2+2?", "Sky is blue", "Explain"]
    assert s.get(f"/api/attempts/{aid}/questions/3")[0] == 404
    # The state/lookup responses do not carry the key or the question text either.
    state = s.post(f"/api/attempts/{aid}/sync")[1]
    lookup = s.get(f"/api/exams/lookup?code={exam['code']}")[1]
    for payload in (state, lookup):
        text = str(payload)
        assert "correct" not in text and "model" not in text and "2+2" not in text
    # The exam page itself is a static shell with no questions or answers in it.
    html = s.client.get(f"/exam/{exam['code']}").get_data(as_text=True)
    assert "2+2" not in html and "correct_answer" not in html


def test_shuffle_options_are_stable_across_reloads(app, teacher):
    exam = make_exam(teacher, shuffle_questions=True, shuffle_choices=True)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    first = [s.get(f"/api/attempts/{aid}/questions/{n}")[1] for n in range(3)]
    again = [s.get(f"/api/attempts/{aid}/questions/{n}")[1] for n in range(3)]
    assert first == again
    with app.app_context():
        order = db.session.get(Attempt, aid).question_order
    assert sorted(order) == sorted(set(order)) and len(order) == 3


def test_shuffle_actually_changes_order_for_some_students(app, teacher):
    exam = make_exam(teacher, shuffle_questions=True, one_attempt=False)
    orders = set()
    s = new_student(app)
    for _ in range(12):
        aid = start_attempt(s, exam["code"])
        orders.add(tuple(s.get(f"/api/attempts/{aid}/questions/{n}")[1]["text"] for n in range(3)))
        s.post(f"/api/attempts/{aid}/submit")
    assert len(orders) > 1


def test_answers_autosave_and_survive_reload(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    assert answer_by_text(s, aid, 0, "4")[0] == 200
    assert answer_by_text(s, aid, 2, "my short answer")[0] == 200
    # "Reload": a brand-new browser tab for the same student and the same device token.
    s2 = Browser(app)
    s2.login("student1", "student123")
    s2.device = s.device
    status, data = s2.post("/api/attempts/start", {"code": exam["code"], "consent": True, "device_token": s.device})
    assert status == 200 and data["attempt_id"] == aid
    assert s2.post(f"/api/attempts/{aid}/sync")[1]["answered"] == [0, 2]
    assert s2.get(f"/api/attempts/{aid}/questions/0")[1]["answer"] == "4"
    assert s2.get(f"/api/attempts/{aid}/questions/2")[1]["answer"] == "my short answer"


def test_invalid_answers_rejected(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    assert answer_by_text(s, aid, 0, "not a choice")[0] == 400
    assert answer_by_text(s, aid, 9, "4")[0] == 404
    assert s.put(f"/api/attempts/{aid}/answers/0", {"answer": 5})[0] == 400


def test_one_student_cannot_use_anothers_attempt(app, teacher):
    exam = make_exam(teacher)
    aid = start_attempt(new_student(app, "student1"), exam["code"])
    other = new_student(app, "student2")
    assert other.get(f"/api/attempts/{aid}/questions/0")[0] == 404
    assert other.post(f"/api/attempts/{aid}/events", {"type": "copy"})[0] == 404


# ------------------------------------------------------------------ scoring


def test_automatic_scoring_manual_grading_and_csv(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    answer_by_text(s, aid, 0, "4")        # correct, 2 points
    answer_by_text(s, aid, 1, "False")    # wrong
    answer_by_text(s, aid, 2, "=HYPERLINK(\"http://evil\")")
    assert s.post(f"/api/attempts/{aid}/submit")[1]["status"] == "submitted"

    status, data = teacher.get(f"/api/teacher/exams/{exam['id']}/attempts")
    row = data["attempts"][0]
    assert (row["score"], row["max_score"], row["pending_grading"]) == (2, 7, 1)

    detail = teacher.get(f"/api/teacher/attempts/{aid}")[1]
    assert [a["correct"] for a in detail["answers"]] == [True, False, None]

    assert teacher.post(f"/api/teacher/attempts/{aid}/grade", {"question_id": detail["answers"][2]["question_id"], "points": 5})[0] == 400
    assert teacher.post(f"/api/teacher/attempts/{aid}/grade", {"question_id": detail["answers"][2]["question_id"], "points": 3})[0] == 200
    assert teacher.post(f"/api/teacher/attempts/{aid}/grade", {"question_id": detail["answers"][0]["question_id"], "points": 1})[0] == 400
    row = teacher.get(f"/api/teacher/exams/{exam['id']}/attempts")[1]["attempts"][0]
    assert (row["score"], row["pending_grading"]) == (5, 0)

    status, text = teacher.get(f"/api/teacher/exams/{exam['id']}/export.csv")
    assert status == 200
    rows = list(csv.DictReader(io.StringIO(text)))
    assert rows[0]["username"] == "student1"
    assert (rows[0]["score"], rows[0]["max_score"], rows[0]["violations"], rows[0]["flagged"]) == ("5", "7", "0", "no")


def test_csv_neutralises_spreadsheet_formulas(app, teacher):
    exam = make_exam(teacher)
    with app.app_context():
        from exam_app.models import User
        User.query.filter_by(username="student1").one().name = "=SUM(1+1)"
        db.session.commit()
    start_attempt(new_student(app), exam["code"])
    text = teacher.get(f"/api/teacher/exams/{exam['id']}/export.csv")[1]
    assert "'=SUM(1+1)" in text


def test_all_correct_gets_full_auto_points(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    answer_by_text(s, aid, 0, "4")
    answer_by_text(s, aid, 1, "True")
    s.post(f"/api/attempts/{aid}/submit")
    assert teacher.get(f"/api/teacher/exams/{exam['id']}/attempts")[1]["attempts"][0]["score"] == 3


# ------------------------------------------------------------------ attempts and the timer


def test_one_attempt_rule(app, teacher):
    exam = make_exam(teacher, one_attempt=True)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    s.post(f"/api/attempts/{aid}/submit")
    assert s.post("/api/attempts/start", {"code": exam["code"], "consent": True})[0] == 403
    assert s.get(f"/api/exams/lookup?code={exam['code']}")[1]["can_start"] is False


def test_retakes_allowed_when_option_is_off(app, teacher):
    exam = make_exam(teacher, one_attempt=False)
    s = new_student(app)
    first = start_attempt(s, exam["code"])
    s.post(f"/api/attempts/{first}/submit")
    assert start_attempt(s, exam["code"]) != first


def test_cannot_change_answers_after_submit(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    s.post(f"/api/attempts/{aid}/submit")
    status, data = answer_by_text(s, aid, 0, "4")
    assert status == 409 and data["code"] == "submitted"
    assert s.post(f"/api/attempts/{aid}/events", {"type": "copy"})[0] == 409  # monitoring has stopped


def test_timer_deadline_matches_time_limit(app, teacher):
    exam = make_exam(teacher, time_limit_minutes=10)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    remaining = s.post(f"/api/attempts/{aid}/sync")[1]["remaining_seconds"]
    assert 595 <= remaining <= 600


def test_deadline_never_passes_exam_closing_time(app, teacher):
    exam = make_exam(teacher, time_limit_minutes=120, end_time=future(0.5))
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    assert s.post(f"/api/attempts/{aid}/sync")[1]["remaining_seconds"] <= 1800


def expire(app, aid, seconds_ago=60):
    with app.app_context():
        db.session.get(Attempt, aid).deadline = utcnow() - timedelta(seconds=seconds_ago)
        db.session.commit()


def test_timer_expiry_submits_automatically_and_blocks_answers(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    answer_by_text(s, aid, 0, "4")
    expire(app, aid)
    status, data = answer_by_text(s, aid, 1, "True")
    assert status == 410 and data["code"] == "time_up"
    with app.app_context():
        a = db.session.get(Attempt, aid)
        assert (a.status, a.submit_reason) == ("submitted", "time")
    # The answer saved before time ran out still counts.
    row = teacher.get(f"/api/teacher/exams/{exam['id']}/attempts")[1]["attempts"][0]
    assert row["score"] == 2 and row["submit_reason"] == "time"


def test_teacher_view_submits_expired_attempts_without_student_action(app, teacher):
    exam = make_exam(teacher)
    aid = start_attempt(new_student(app), exam["code"])
    expire(app, aid)
    row = teacher.get(f"/api/teacher/exams/{exam['id']}/attempts")[1]["attempts"][0]
    assert (row["status"], row["submit_reason"]) == ("submitted", "time")


def test_browser_can_submit_at_zero_and_sync_reports_it(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    expire(app, aid, seconds_ago=1)    # inside the 5 second grace period
    assert s.post(f"/api/attempts/{aid}/submit")[1]["status"] == "submitted"
    state = s.post(f"/api/attempts/{aid}/sync")[1]
    assert state["status"] == "submitted" and state["remaining_seconds"] == 0


def test_lookup_after_timeout_does_not_allow_resume(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    expire(app, aid)
    info = s.get(f"/api/exams/lookup?code={exam['code']}")[1]
    assert info["resume"] is False and info["can_start"] is False


# ------------------------------------------------------------------ violation rules


@pytest.mark.parametrize("event_type", [
    "fullscreen_exit", "tab_hidden", "window_blur", "page_leave",
    "copy", "cut", "paste", "right_click",
])
def test_each_violation_type_is_logged_and_counted(app, teacher, event_type):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    result = violation(app, s, aid, event_type)
    assert result["counted"] is True and result["violation_count"] == 1
    assert result["flagged"] is False
    detail = teacher.get(f"/api/teacher/attempts/{aid}")[1]
    logged = [e for e in detail["events"] if e["type"] == event_type]
    assert len(logged) == 1 and logged[0]["counted"] is True and logged[0]["time"].endswith("Z")


def test_info_events_are_logged_but_not_counted(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    for t in ("fullscreen_enter", "tab_visible", "window_focus"):
        assert s.post(f"/api/attempts/{aid}/events", {"type": t})[1]["violation_count"] == 0
    assert s.post(f"/api/attempts/{aid}/sync")[1]["violation_count"] == 0


def test_unknown_and_server_only_event_types_rejected(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    for t in ("hacked", "multiple_devices", "submitted", ""):
        assert s.post(f"/api/attempts/{aid}/events", {"type": t})[0] == 400


def test_one_physical_action_counts_once(app, teacher):
    """Alt+Tab fires blur, visibility change and full-screen exit within a moment."""
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    results = [s.post(f"/api/attempts/{aid}/events", {"type": t})[1]
               for t in ("window_blur", "tab_hidden", "fullscreen_exit")]
    assert [r["counted"] for r in results] == [True, False, False]
    assert results[-1]["violation_count"] == 1
    # All three still show up in the teacher's activity log.
    events = teacher.get(f"/api/teacher/attempts/{aid}")[1]["events"]
    assert {"window_blur", "tab_hidden", "fullscreen_exit"} <= {e["type"] for e in events}


def test_flag_after_three_violations_without_auto_submit(app, teacher):
    exam = make_exam(teacher, auto_submit=False)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    flags = [violation(app, s, aid, "tab_hidden")["flagged"] for _ in range(3)]
    assert flags == [False, False, True]
    state = s.post(f"/api/attempts/{aid}/sync")[1]
    assert state["status"] == "in_progress" and state["flagged"] is True  # keeps going
    row = teacher.get(f"/api/teacher/exams/{exam['id']}/attempts")[1]["attempts"][0]
    assert row["flagged"] is True and row["violation_count"] == 3


def test_auto_submit_after_three_violations_when_enabled(app, teacher):
    exam = make_exam(teacher, auto_submit=True)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    answer_by_text(s, aid, 0, "4")
    violation(app, s, aid, "copy")
    violation(app, s, aid, "paste")
    last = violation(app, s, aid, "right_click")
    assert last["flagged"] and last["auto_submitted"]
    status, data = answer_by_text(s, aid, 1, "True")
    assert status == 410 and data["code"] == "auto_submitted"
    row = teacher.get(f"/api/teacher/exams/{exam['id']}/attempts")[1]["attempts"][0]
    assert (row["status"], row["submit_reason"], row["score"]) == ("submitted", "violations", 2)


def test_custom_violation_limit(app, teacher):
    exam = make_exam(teacher, max_violations=2)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    assert violation(app, s, aid, "copy")["flagged"] is False
    assert violation(app, s, aid, "copy")["flagged"] is True


# ------------------------------------------------------------------ two devices


def test_second_device_is_blocked_logged_and_counted(app, teacher):
    exam = make_exam(teacher)
    phone = new_student(app)
    aid = start_attempt(phone, exam["code"])
    phone.post(f"/api/attempts/{aid}/sync")   # first device is active

    laptop = new_student(app)                 # same account, no device token
    status, data = laptop.post("/api/attempts/start", {"code": exam["code"], "consent": True})
    assert status == 409 and data["code"] == "another_device"

    # The first device keeps working, and the teacher sees one violation.
    assert phone.post(f"/api/attempts/{aid}/sync")[0] == 200
    detail = teacher.get(f"/api/teacher/attempts/{aid}")[1]
    assert detail["attempt"]["violation_count"] == 1
    assert "multiple_devices" in [e["type"] for e in detail["events"]]


def test_stale_wrong_device_token_is_rejected_on_every_call(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    s.device = "0" * 32
    for call in (lambda: s.post(f"/api/attempts/{aid}/sync"),
                 lambda: s.get(f"/api/attempts/{aid}/questions/0"),
                 lambda: answer_by_text(s, aid, 0, "4"),
                 lambda: s.post(f"/api/attempts/{aid}/submit")):
        status, data = call()
        assert status == 409 and data["code"] == "another_device"


def test_takeover_allowed_when_first_device_went_silent(app, teacher):
    exam = make_exam(teacher)
    old = new_student(app)
    aid = start_attempt(old, exam["code"])
    with app.app_context():
        db.session.get(Attempt, aid).last_seen = utcnow() - timedelta(seconds=ONLINE_SECONDS + 5)
        db.session.commit()
    new = new_student(app)
    new_aid = start_attempt(new, exam["code"])
    assert new_aid == aid and new.device != old.device
    assert new.post(f"/api/attempts/{aid}/sync")[0] == 200
    assert old.post(f"/api/attempts/{aid}/sync")[1]["code"] == "another_device"  # old one is shut out


def test_closing_the_page_frees_the_attempt_for_a_quick_reopen(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    s.post(f"/api/attempts/{aid}/events", {"type": "page_leave"})  # sent as the tab closes
    reopened = new_student(app)
    assert reopened.post("/api/attempts/start", {"code": exam["code"], "consent": True})[0] == 200


def test_beacon_style_request_with_token_in_body(app, teacher):
    """The browser sends page_leave with sendBeacon, which cannot set headers."""
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    resp = s.client.post(f"/api/attempts/{aid}/events",
                         json={"type": "page_leave", "_csrf": s.csrf, "_device": s.device})
    assert resp.status_code == 200 and resp.get_json()["counted"] is True


# ------------------------------------------------------------------ live view and logs


def test_live_list_shows_students_with_violation_counts(app, teacher):
    exam = make_exam(teacher)
    a = new_student(app, "student1")
    b = new_student(app, "student2")
    aid = start_attempt(a, exam["code"])
    start_attempt(b, exam["code"])
    violation(app, a, aid, "paste")
    rows = teacher.get(f"/api/teacher/exams/{exam['id']}/attempts")[1]["attempts"]
    by_user = {r["student_username"]: r for r in rows}
    assert by_user["student1"]["violation_count"] == 1
    assert by_user["student2"]["violation_count"] == 0
    assert all(r["status"] == "in_progress" and r["online"] for r in rows)


def test_activity_log_has_time_and_type_from_consent_onwards(app, teacher):
    exam = make_exam(teacher)
    s = new_student(app)
    aid = start_attempt(s, exam["code"])
    violation(app, s, aid, "right_click")
    s.post(f"/api/attempts/{aid}/submit")
    events = teacher.get(f"/api/teacher/attempts/{aid}")[1]["events"]
    assert [e["type"] for e in events] == ["consent_given", "attempt_started", "right_click", "submitted"]
    assert all(e["time"] for e in events)


# ------------------------------------------------------------------ sample data, privacy


def test_sample_data_can_be_tried_right_away(app):
    student = Browser(app)
    assert student.login("student2", "student123")[0] == 200
    for code in (DEMO_CODE, STRICT_CODE):
        info = student.get(f"/api/exams/lookup?code={code}")[1]
        assert info["can_start"] and info["exam"]["question_count"] == 6
    aid = start_attempt(student, DEMO_CODE)
    assert student.get(f"/api/attempts/{aid}/questions/0")[0] == 200
    teacher = Browser(app)
    teacher.login("teacher", "teacher123")
    codes = {e["code"] for e in teacher.get("/api/teacher/exams")[1]["exams"]}
    assert {DEMO_CODE, STRICT_CODE} <= codes


def test_seeding_twice_does_not_duplicate(app):
    with app.app_context():
        seed_demo()
        assert Exam.query.count() == 2


def test_no_screen_camera_or_keystroke_capture_in_the_frontend():
    js_dir = Path(__file__).resolve().parent.parent / "exam_app" / "static" / "js"
    source = "\n".join(p.read_text() for p in js_dir.glob("*.js"))
    for banned in ("getUserMedia", "getDisplayMedia", "MediaRecorder", "keydown", "keyup", "keypress"):
        assert banned not in source, banned


def test_security_headers_block_camera_and_inline_scripts(app):
    resp = app.test_client().get("/login")
    assert "camera=()" in resp.headers["Permissions-Policy"]
    assert "default-src 'self'" in resp.headers["Content-Security-Policy"]
    assert "<script>" not in resp.get_data(as_text=True)


def test_landing_page_when_logged_out_and_redirect_when_logged_in(app, teacher):
    resp = app.test_client().get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert 'href="/login"' in html
    assert "<script>" not in html
    assert 'aria-hidden="true"' in html  # decorative SVGs are hidden from screen readers
    resp = teacher.client.get("/")
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/teacher")
