"""Add the sample teacher, students and exams:  python seed.py"""
from exam_app import create_app
from exam_app.seed_data import DEMO_CODE, STRICT_CODE, seed_demo

app = create_app()
with app.app_context():
    seed_demo()

print("Demo data is ready.")
print("  Teacher : teacher / teacher123 (or SEED_TEACHER_PASSWORD)")
print("  Students: student1, student2, student3 / student123 (or SEED_STUDENT_PASSWORD)")
print(f"  Exam codes: {DEMO_CODE} (retakes allowed), {STRICT_CODE} (one attempt, auto-submit)")
print("Change these passwords before showing the site to anyone else.")
