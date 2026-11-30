# Deploy on Vercel with a Neon database (beginner guide)

You need free accounts on **GitHub** (the code is already there), **Neon** (database) and **Vercel** (hosting). Do the steps in order.

Vercel cannot keep files between requests, so the local SQLite file will not work there. That is why a Neon PostgreSQL database is required.

## 1. Create the Neon database

1. Go to https://neon.tech and sign up (you can use your GitHub login).
2. Click **Create project**. Name it `exam-integrity`, accept the defaults, and click *Create*.
3. On the project dashboard click **Connect**. Make sure **Connection pooling** is switched **on**, then copy the connection string. It looks like:

   ```
   postgresql://neondb_owner:YOUR_PASSWORD@ep-something-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require
   ```

   Keep it private. Treat it like a password. Paste it somewhere safe for the next steps.

You do not have to create any tables. The app creates them the first time it runs.

## 2. Load the sample data into Neon (from your computer)

This uses the local setup from the [Windows guide](WINDOWS_SETUP.md) (steps 1 to 4 must be done).

1. Open the `.env` file in VS Code and set:

   ```
   DATABASE_URL=postgresql://...your Neon string...
   SECRET_KEY=any-long-random-text
   ```

2. In the VS Code terminal (with `(.venv)` active) run:

   ```
   python seed.py
   ```

   It should print "Demo data is ready". Your sample teacher, students and the exams `DEMO01` and `STRICT` are now in Neon.

3. **Important:** the sample passwords are public. If the site will be visible to others, add these lines to `.env` before running `seed.py`, so the demo accounts get your own passwords:

   ```
   SEED_TEACHER_PASSWORD=choose-something-strong
   SEED_STUDENT_PASSWORD=choose-something-else
   ```

   (If you already seeded with the defaults, open the Neon dashboard > *Tables* or *SQL Editor* and remove the demo users, or create a fresh database.)

`.env` is in `.gitignore`, so it will not be uploaded to GitHub. Never paste your connection string into code or commit it.

## 3. Make sure the code is on GitHub

The project lives at https://github.com/iammarkyiii/Online-Exam-Cheating-Detector. If you changed anything locally, upload it:

```
git add .
git commit -m "My changes"
git push
```

## 4. Create the Vercel project

1. Go to https://vercel.com and sign up with GitHub.
2. Click **Add New... > Project**.
3. Find `Online-Exam-Cheating-Detector` and click **Import**. (If you do not see it, click *Adjust GitHub App Permissions* and allow access to that repository.)
4. Leave **Framework Preset** as detected (Flask or Other) and leave **Root Directory** as `./`.
5. Open **Environment Variables** and add:

   | Name | Value |
   | --- | --- |
   | `SECRET_KEY` | A long random text. Generate with `python -c "import secrets; print(secrets.token_hex(32))"` |
   | `DATABASE_URL` | Your Neon connection string from step 1 |
   | `TEACHER_SIGNUP_CODE` | Optional. A secret word that lets other teachers register. Leave out to disable |

6. Click **Deploy** and wait for the confetti (about a minute).

Vercel gives you an address like `https://online-exam-cheating-detector.vercel.app`.

## 5. Check that it works

1. Open your Vercel address. You should see the login page.
2. Log in as the teacher (from step 2) and open *Demo Quiz*.
3. In a private window, log in as a student, enter `DEMO01`, and take the exam.
4. Use the **Live monitor** tab to watch the student appear.

Use `https://` addresses only. Login cookies are marked `Secure` on Vercel and will not work over plain `http`.

## Updating the site later

Push to GitHub (`git push`). Vercel redeploys automatically.

## If something goes wrong

| Symptom | What to do |
| --- | --- |
| "Server error" or a blank page | In Vercel open your project > **Logs** (or *Deployments > the latest > Functions logs*) and read the error. |
| `SECRET_KEY is not set` or `DATABASE_URL is not set` in the logs | Add the variable in *Project > Settings > Environment Variables*, then go to *Deployments*, open the latest one and choose *Redeploy*. |
| `password authentication failed` or `SSL` errors | The Neon string was copied wrongly. Copy it again from Neon, keep `?sslmode=require` at the end, and update the variable on Vercel. |
| Login works but you are logged out on every click | `SECRET_KEY` is missing or different between deployments. Set one fixed value. |
| The first page is slow after a quiet period | Neon pauses idle free databases and Vercel starts functions on demand. The first request wakes both. Open the site a few minutes before an exam. |
| Everything is OK locally but not on Vercel | Make sure `vercel.json`, `api/index.py` and `requirements.txt` are in the repository root on GitHub. |

## Before a real exam

- Change or remove the demo accounts.
- Do a rehearsal with a few students on the devices they will use.
- Remember that Neon and Vercel free plans have usage limits. Check them if you have a large class.
