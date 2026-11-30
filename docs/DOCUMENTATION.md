# Exam Integrity System

*Project documentation: an online exam platform that discourages cheating*

## 1. Introduction

Taking exams online is convenient, but a teacher cannot see what students do on their own computers. Students may open other tabs, copy answers or share the exam with a friend. The Exam Integrity System is a web application that makes this kind of cheating harder and, more importantly, visible. It records a small set of events during an exam, warns the student on every violation, and shows the teacher a live monitor and an activity log afterwards.

The system is online at https://online-exam-cheating-detector.vercel.app. The source code is at https://github.com/iammarkyiii/Online-Exam-Cheating-Detector.

## 2. Who uses it and what it can do

| Teacher | Student |
| --- | --- |
| - Create exams: title, instructions, open and close time, time limit<br>- Add multiple choice, true/false and short-answer questions<br>- Options: shuffle questions and choices, one attempt only, violation limit (default 3), optional auto-submit<br>- Live monitor with violation counts and a FLAGGED marker<br>- Activity log for each student<br>- Automatic marking of multiple choice and true/false; hand grading of short answers<br>- Export all results to CSV | - Sign up or log in<br>- Enter an exam code given by the teacher<br>- Read and accept the consent screen<br>- Answer one question at a time<br>- See a countdown timer taken from the server<br>- Answers are saved automatically<br>- The exam is submitted automatically when time runs out |

## 3. How it works

### 3.1 Getting an account

1. Open the website and choose Login / Sign up.
2. Click "New student? Create an account".
3. Choose your role in "I am a". Students need nothing else.
4. Teachers must also type the teacher sign-up code. The administrator sets this code on the server, so only approved people can become teachers.

### 3.2 Steps for a teacher

1. Log in and click to create a new exam. Fill in the title, instructions, open and close time and time limit.
2. Set the options: shuffling, one attempt, violation limit and auto-submit.
3. Add the questions. For multiple choice and true/false, mark the correct answer. Questions cannot be changed once a student has started.
4. Give the exam code (shown in the exam settings) to the students.
5. During the exam, open the Live monitor. It refreshes every 5 seconds and shows who is taking the exam, how many violations they have and whether they are FLAGGED.
6. Afterwards, open the Results tab to see scores, read each student's activity log, grade short answers and export a CSV file.

### 3.3 Steps for a student

1. Log in and type the exam code on the student page.
2. Read the consent screen. It lists exactly what is and is not monitored. Tick the box and press "Agree and start". Monitoring only begins now.
3. The exam opens in full screen. Answer the questions one by one and use the numbered buttons to move around. Each answer is saved straight away.
4. If a rule is broken, a warning appears. Press "I understand" and continue.
5. Press "Submit exam" when done, or wait for the timer to reach zero. Monitoring stops at submission.

![Figure 1: The landing page](images/landing.png)
*Figure 1: The landing page*

![Figure 2: The consent screen shown before an exam](images/consent.png)
*Figure 2: The consent screen shown before an exam*

## 4. Anti-cheating rules

| Rule | What the system does |
| --- | --- |
| Full screen required | The exam starts in full screen. If the student leaves it, the exam is hidden until they return, and the event is logged. |
| Tab or window switch, leaving the page | Switching tabs, clicking another window, reloading or closing the page is detected and logged. |
| Copy, cut, paste, right-click, text selection | These are blocked. Attempts are logged. Typing an answer still works. |
| One device only | A second device or tab that opens the same attempt is refused, and this is counted as a violation. |
| Warnings and flagging | Every violation shows a warning with the count (for example 1 of 3). At the limit the attempt is FLAGGED for the teacher, and submitted automatically if the teacher chose auto-submit. |
| No answer key in the browser | Questions are sent one at a time. Correct answers stay on the server, and marking is done on the server. |

Events caused by one action (for example Alt+Tab) are counted as one violation. All of them still appear in the activity log.

![Figure 3: A warning after a copy attempt (violation 1 of 3)](images/exam-warning.png)
*Figure 3: A warning after a copy attempt (violation 1 of 3)*

![Figure 4: The teacher's live monitor](images/monitor.png)
*Figure 4: The teacher's live monitor*

## 5. Privacy and consent

- Monitoring starts only after the student agrees, and stops at submission.
- Collected: answers, the time and type of each rule event, and the last time the browser contacted the server.
- Not collected: camera, microphone, screen recording, keystrokes, files or IP address.
- The server tells the browser to block camera, microphone and screen capture for the site, and an automated test checks that the code contains no such features.
- Passwords are stored hashed, never as plain text.

## 6. Technology and architecture

| Part | Technology |
| --- | --- |
| Backend | Python 3 with Flask |
| Database access | SQLAlchemy |
| Database | PostgreSQL hosted on Neon (SQLite file when run locally) |
| Frontend | Plain HTML, CSS and JavaScript, no build step, works on phones |
| Hosting | Vercel (serverless) |
| Testing | pytest |

Architecture: the student's or teacher's browser sends requests to the Flask application running on Vercel. Flask checks the login, applies the exam rules and timer, and reads or writes data in the Neon PostgreSQL database. The browser never talks to the database directly.

`Browser  <->  Flask app on Vercel  <->  Neon PostgreSQL`

Security basics: login cookies are HttpOnly and Secure, every change request carries a CSRF token, teachers can only open their own exams, and CSV cells are protected against spreadsheet formulas.

## 7. Testing

The project has 68 automated pytest tests. They run on a temporary database, so real data is never touched. They cover login and registration, exam creation, answering and scoring, timer expiry, each violation rule, the two-device rule, CSV export, the sample data and the privacy checks. All 68 tests pass.

## 8. Limitations and future improvements

- A browser cannot see a phone, a second monitor or another person in the room.
- A technical student could switch off browser checks with developer tools. The server still enforces the timer, the answers and the one-device rule.
- iPhone Safari has no full screen for web pages, so iPhones cannot be used. Laptops, tablets and Android work.
- Logging in has no rate limit yet. Future work: add one (for example Flask-Limiter).
- Short answers need hand grading. Future work: help with grading and richer reports.

## 9. Running and deploying

Use the site online at the address above. To run it on your own computer or put it online, follow the existing guides in the repository: docs/WINDOWS_SETUP.md (run locally with VS Code) and docs/VERCEL_DEPLOY.md (deploy on Vercel with Neon). Optionally, running seed.py locally creates demo accounts and two sample exams for trying the system.
