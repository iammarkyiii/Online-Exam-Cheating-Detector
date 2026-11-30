# Exam Integrity System

A web-based online exam platform that discourages cheating and records student behaviour during an exam so the teacher can review it afterwards. School project.

- Repository: https://github.com/iammarkyiii/Online-Exam-Cheating-Detector
- Backend: Python 3 + Flask, PostgreSQL (Neon) through SQLAlchemy
- Frontend: plain HTML, CSS and JavaScript served by Flask (no build step, works on phones)
- Hosting: Vercel

Step-by-step guides:

- [Run it on Windows with VS Code](docs/WINDOWS_SETUP.md)
- [Deploy it on Vercel with Neon](docs/VERCEL_DEPLOY.md)
- [Project documentation for school (overview, how it works, limits)](docs/DOCUMENTATION.md), also as [Word](docs/Exam_Integrity_System_Documentation.docx) and [PDF](docs/Exam_Integrity_System_Documentation.pdf)

## Try it in two minutes

After following the Windows guide (or running `python seed.py` then `python run.py`), open http://127.0.0.1:5000 and log in with the sample accounts:

| Role | Username | Password |
| --- | --- | --- |
| Teacher | `teacher` | `teacher123` |
| Student | `student1`, `student2`, `student3` | `student123` |

| Exam code | What it is |
| --- | --- |
| `DEMO01` | 6 questions, 15 minutes, retakes allowed, violations only flag the attempt |
| `STRICT` | Same questions, one attempt only, the attempt is auto-submitted after 3 violations |

These passwords are public. Change them (see `.env.example`) or delete the demo users before putting the site in front of real students.

## Features

### Teacher
- Log in, create exams (title, instructions, open and close time, time limit).
- Add multiple choice, true/false and short-answer questions.
- Options per exam: shuffle questions, shuffle choices, one attempt per student, number of violations before flagging, optional auto-submit.
- **Live monitor**: students currently taking the exam, with violation count and a FLAGGED marker. Refreshes every 5 seconds.
- **Activity log** per student: time and type of every event.
- **Scores**: multiple choice and true/false are marked automatically. Short answers are graded by hand in the attempt details. Export everything to CSV.

### Student
- Log in (or create a student account), enter an exam code.
- Consent screen listing exactly what is and is not monitored. Nothing is monitored until the student agrees, and monitoring ends at submission.
- Countdown timer taken from the server clock. The exam is submitted automatically at zero.
- Every answer is saved to the server as soon as it is given, so a reload loses nothing.

### Anti-cheating rules

| Rule | How it works |
| --- | --- |
| Full screen required | The exam starts in full screen. Leaving it hides the exam behind a "return to full screen" screen and logs `fullscreen_exit`. |
| Tab or window switch, leaving the page | `visibilitychange`, window `blur` and `pagehide` events are logged as `tab_hidden`, `window_blur`, `page_leave`. |
| Copy, cut, paste, right-click, text selection | Blocked in the page. Attempts to copy, cut, paste or right-click are logged. Selection is blocked with CSS and `selectstart` (typing in the answer box still works). |
| Same exam on two devices | Each attempt has one device token (kept per browser tab). A second tab or device that joins while the first is active is refused, and a `multiple_devices` violation is logged. If the first device has been silent for 30 seconds, the new one takes over. |
| Warnings and flagging | Each violation shows a warning. When the count reaches the exam's limit (3 by default) the attempt is flagged for the teacher. If the teacher turned on auto-submit, it is also submitted. |
| No answer key in the page | Questions are fetched one at a time from the server. Correct answers are stored only on the server and are never sent to a student, and scoring happens on the server. |

Details that matter when you read the logs:

- Events that come from one physical action (for example Alt+Tab fires blur, tab hidden and full-screen exit together) count as **one** violation if they arrive within 2 seconds. All of them still appear in the activity log, and the log shows which one was counted.
- Copy, cut, paste and right-click attempts count as violations, just like leaving full screen. To change what counts, edit `CLIENT_VIOLATIONS` in `exam_app/services.py`.
- Reloading the exam page counts as leaving the page.

### Privacy: only what is needed
Collected during an exam: answers, the time and type of the events above, and the last time the browser contacted the server. **Not collected**: screen, camera, microphone, keystrokes, files, IP address, other tabs' content. The server also sends a `Permissions-Policy` header that disables camera, microphone and screen capture for the site, and a test checks that the frontend code has no camera, screen-capture or key-logging calls.

### Known limits (be honest about them in your report)
These checks make cheating harder and visible. They cannot make it impossible.

- A browser cannot see other apps, a second monitor, a phone or a person in the room. A student can still look at another device.
- Browser events can be disabled by a technical student (developer tools, extensions). The server still enforces the timer, the answers and the single-device rule.
- iPhone Safari does not support full screen for web pages, so iPhones cannot sit this exam. Laptops, tablets and Android phones work.
- Logging in has no rate limit. Add one (for example Flask-Limiter) before a real deployment.
- Short answers need hand grading.

## Project layout

```
api/index.py          Vercel entry point
exam_app/             The Flask application
  __init__.py         App setup, security headers, CSRF check
  models.py           Database tables
  auth.py             Login, registration and the HTML pages
  teacher.py          Teacher API (exams, questions, live view, scores, CSV)
  student.py          Student API (join, consent, questions, answers, events)
  services.py         Timer, violation rules and scoring
  seed_data.py        Sample data
  templates/          HTML pages
  static/             CSS and JavaScript
tests/test_app.py     Automated tests
run.py                Start the app locally
seed.py               Load the sample data
vercel.json           Vercel settings
```

## Running the tests

```
python -m pytest -v
```

The tests use a temporary SQLite database, so they never touch your real data. They cover login, exam creation, answering, scoring, timer expiry, each violation rule, the two-device rule, CSV export, the sample data and the privacy checks (67 checks in total).

## Settings (environment variables)

| Name | Needed | Meaning |
| --- | --- | --- |
| `SECRET_KEY` | On Vercel | Long random text used to sign login cookies |
| `DATABASE_URL` | On Vercel | Neon connection string. If empty locally, a SQLite file is used |
| `TEACHER_SIGNUP_CODE` | No | If set, new teachers can register on the login page using this code |
| `SEED_TEACHER_PASSWORD`, `SEED_STUDENT_PASSWORD` | No | Passwords used by `python seed.py` |

## Security notes

- Passwords are hashed. Login cookies are `HttpOnly`, `SameSite=Lax` and `Secure` on Vercel.
- Every change request needs a CSRF token. Teachers can only open their own exams.
- Pages use no inline scripts (a Content-Security-Policy allows only the site's own files), and all data from the database is inserted with `textContent`, never as HTML.
- CSV cells that start with `=`, `+`, `-` or `@` are prefixed with `'` so a spreadsheet will not run them as formulas.
- Submissions are checked on the server, because a serverless host has no background timer: late attempts are closed the next time anyone touches them (student request or teacher page view).
