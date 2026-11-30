# Run it on Windows with VS Code (beginner guide)

You will install three free tools, download the project, and start it. Allow about 20 minutes the first time.

## 1. Install the tools

1. **Python 3.11 or newer**: download from https://www.python.org/downloads/.
   On the first installer screen, **tick "Add python.exe to PATH"**, then click *Install Now*.
2. **Git**: download from https://git-scm.com/download/win and click *Next* through the installer.
3. **Visual Studio Code**: download from https://code.visualstudio.com/ and install it.
4. Open VS Code, click the Extensions icon (four squares on the left), search for **Python** (by Microsoft) and click *Install*.

Check it worked: open the Start menu, type `PowerShell`, open it, and run:

```
python --version
git --version
```

Both should print a version number. If `python` is not found, re-run the Python installer, choose *Modify*, and make sure "Add to PATH" is ticked. Then close and reopen PowerShell.

## 2. Download the project

In PowerShell, go to the folder where you keep schoolwork (for example `cd $HOME\Documents`) and run:

```
git clone https://github.com/iammarkyiii/Online-Exam-Cheating-Detector.git
cd Online-Exam-Cheating-Detector
code .
```

`code .` opens the project in VS Code. Click *Yes, I trust the authors* if asked.

## 3. Open the terminal inside VS Code

In VS Code choose **Terminal > New Terminal** (or press `` Ctrl+` ``). All the commands below are typed there. It should show PowerShell and end with the project folder name.

## 4. Create a virtual environment and install the packages

A virtual environment is a private box for this project's Python packages.

```
python -m venv .venv
.venv\Scripts\Activate.ps1
```

You should now see `(.venv)` at the start of the line.

**If you get an error saying "running scripts is disabled"**, run this once, then repeat the activate line:

```
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Install the packages:

```
pip install -r requirements-dev.txt
```

VS Code may pop up "We noticed a new virtual environment" - click *Yes*. If not, press `Ctrl+Shift+P`, type `Python: Select Interpreter` and choose the one inside `.venv`.

## 5. Create your settings file

```
copy .env.example .env
```

Open the new `.env` file in VS Code and set `SECRET_KEY` to any long random text. You can generate one with:

```
python -c "import secrets; print(secrets.token_hex(32))"
```

Leave `DATABASE_URL` empty for now. The app then stores data in a local file (`instance/exam.db`), so you do not need PostgreSQL on your computer. (To use Neon locally, paste its connection string there. See the Vercel guide, step 1.)

## 6. Load the sample data and start the app

```
python seed.py
python run.py
```

`seed.py` creates the sample teacher, students and two exams. `run.py` starts the website. Leave the terminal running and open **http://127.0.0.1:5000** in Chrome, Edge or Firefox.

Log in:

- Teacher: `teacher` / `teacher123`
- Student: `student1` / `student123`

To stop the app, click in the terminal and press `Ctrl+C`.

## 7. Try a full exam (two browser windows)

1. In a normal window, log in as **teacher**. Open *Demo Quiz*. You will see the **Live monitor** tab.
2. In a Private/Incognito window (so it has its own login), open http://127.0.0.1:5000 and log in as **student1**.
3. Enter the code `DEMO01`, tick the consent box, click *Agree and start*, and allow full screen.
4. Answer a question, then break a rule: press `Esc` to leave full screen, switch to another tab, or right-click. A warning appears.
5. Back in the teacher window, the student appears with a growing violation count. Click *Details* to see the activity log with times.
6. Submit the exam as the student, then open the **Scores** tab and click *Export CSV*.

To test the two-device rule, open the same exam as `student1` in a second private window or another browser while the first is still open. The second one is refused and the teacher sees a violation.

## 8. Run the automatic tests

In the VS Code terminal (with `(.venv)` showing):

```
python -m pytest -v
```

Every line should say `PASSED` and the last line should say `67 passed`. This takes about 30 seconds.

## Common problems

| Problem | Fix |
| --- | --- |
| `python` is not recognised | Reinstall Python with "Add to PATH" ticked, then open a new terminal. Or try `py` instead of `python`. |
| `Activate.ps1 cannot be loaded` | Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, then activate again. |
| `ModuleNotFoundError: No module named 'flask'` | The virtual environment is not active. Run `.venv\Scripts\Activate.ps1`, then `pip install -r requirements-dev.txt`. |
| Port 5000 already in use | Close the other program, or change `port=5000` in `run.py` to `5001` and open that address. |
| Want a clean start | Stop the app, delete the `instance` folder, run `python seed.py` again. |
| Student cannot start: "full screen blocked" | Click the button again and choose *Allow* if the browser asks. |
