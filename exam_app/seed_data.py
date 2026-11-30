"""Sample data so the system can be tried right away."""
import os
from datetime import timedelta

from werkzeug.security import generate_password_hash

from .models import Exam, Question, User, db, utcnow

DEMO_CODE = "DEMO01"
STRICT_CODE = "STRICT"

QUESTIONS = [
    ("mc", "Which planet is known as the Red Planet?", ["Venus", "Mars", "Jupiter", "Mercury"], "Mars", 2),
    ("mc", "What is 7 x 8?", ["54", "56", "58", "64"], "56", 2),
    ("mc", "Which language runs inside a web browser?", ["Python", "C++", "JavaScript", "Java"], "JavaScript", 2),
    ("tf", "Water boils at 100 degrees Celsius at sea level.", [], "True", 1),
    ("tf", "The Great Wall of China is visible from the Moon with the naked eye.", [], "False", 1),
    ("short", "In one or two sentences, explain why academic integrity matters.",
     [], "Any answer about fairness, trust or honest evaluation of learning.", 4),
]


def _user(username, name, role, password):
    user = User.query.filter_by(username=username).first()
    if user is None:
        user = User(username=username, name=name, role=role,
                    password_hash=generate_password_hash(password))
        db.session.add(user)
        db.session.flush()
    return user


def _exam(teacher, code, title, **options):
    now = utcnow()
    exam = Exam.query.filter_by(code=code).first()
    if exam is None:
        exam = Exam(teacher_id=teacher.id, code=code, title=title, start_time=now,
                    end_time=now, time_limit_minutes=1)
        db.session.add(exam)
        db.session.flush()
        for pos, (qtype, text, choices, answer, points) in enumerate(QUESTIONS):
            db.session.add(Question(
                exam_id=exam.id, position=pos, type=qtype, text=text,
                choices=choices if qtype == "mc" else (["True", "False"] if qtype == "tf" else []),
                correct_answer=answer, points=points))
    # Refresh the open window every time so the demo exam is always available.
    exam.start_time = now - timedelta(days=1)
    exam.end_time = now + timedelta(days=60)
    for key, value in options.items():
        setattr(exam, key, value)
    return exam


def seed_demo():
    """Create demo accounts and two demo exams. Safe to run more than once."""
    teacher_pw = os.environ.get("SEED_TEACHER_PASSWORD", "teacher123")
    student_pw = os.environ.get("SEED_STUDENT_PASSWORD", "student123")
    teacher = _user("teacher", "Demo Teacher", "teacher", teacher_pw)
    for i in (1, 2, 3):
        _user(f"student{i}", f"Demo Student {i}", "student", student_pw)
    _exam(teacher, DEMO_CODE, "Demo Quiz (practice, retakes allowed)",
          instructions="Answer all questions. This demo can be retaken.",
          time_limit_minutes=15, shuffle_questions=True, shuffle_choices=True,
          one_attempt=False, max_violations=3, auto_submit=False)
    _exam(teacher, STRICT_CODE, "Strict Quiz (one attempt, auto-submit)",
          instructions="One attempt only. Too many violations submit the exam automatically.",
          time_limit_minutes=10, shuffle_questions=True, shuffle_choices=True,
          one_attempt=True, max_violations=3, auto_submit=True)
    db.session.commit()
    return teacher


def register_cli(app):
    @app.cli.command("seed")
    def seed_command():
        """Create demo teacher, students and exams."""
        seed_demo()
        print("Demo data ready.")
        print("Teacher: teacher / (SEED_TEACHER_PASSWORD or teacher123)")
        print("Students: student1, student2, student3 / (SEED_STUDENT_PASSWORD or student123)")
        print(f"Exam codes: {DEMO_CODE} (retakes allowed), {STRICT_CODE} (one attempt, auto-submit)")
