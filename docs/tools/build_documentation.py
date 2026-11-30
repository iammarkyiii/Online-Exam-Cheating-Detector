"""Builds the school documentation as .docx, .pdf and .md from one content list.

Run from the repository root:
    python docs/tools/build_documentation.py
Needs: python-docx, reportlab.
"""
import os
from xml.sax.saxutils import escape

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DOCS = os.path.join(ROOT, "docs")
IMG = os.path.join(DOCS, "images")
NAME = "Exam_Integrity_System_Documentation"

TITLE = "Exam Integrity System"
SUBTITLE = "Project documentation: an online exam platform that discourages cheating"
LIVE = "https://online-exam-cheating-detector.vercel.app"
REPO = "https://github.com/iammarkyiii/Online-Exam-Cheating-Detector"

# ("h", text) heading | ("p", text) | ("b", [items]) bullets | ("n", [items]) numbered
# ("t", header, rows, col_widths_in_cm) table | ("img", [(file, caption), ...])
CONTENT = [
    ("h", "1. Introduction"),
    ("p", "Taking exams online is convenient, but a teacher cannot see what students do on their own computers. "
          "Students may open other tabs, copy answers or share the exam with a friend. The Exam Integrity System is a "
          "web application that makes this kind of cheating harder and, more importantly, visible. It records a small "
          "set of events during an exam, warns the student on every violation, and shows the teacher a live monitor and "
          "an activity log afterwards."),
    ("p", f"The system is online at {LIVE}. The source code is at {REPO}."),

    ("h", "2. Who uses it and what it can do"),
    ("t", ["Teacher", "Student"], [[
        "- Create exams: title, instructions, open and close time, time limit\n"
        "- Add multiple choice, true/false and short-answer questions\n"
        "- Options: shuffle questions and choices, one attempt only, violation limit (default 3), optional auto-submit\n"
        "- Live monitor with violation counts and a FLAGGED marker\n"
        "- Activity log for each student\n"
        "- Automatic marking of multiple choice and true/false; hand grading of short answers\n"
        "- Export all results to CSV",
        "- Sign up or log in\n"
        "- Enter an exam code given by the teacher\n"
        "- Read and accept the consent screen\n"
        "- Answer one question at a time\n"
        "- See a countdown timer taken from the server\n"
        "- Answers are saved automatically\n"
        "- The exam is submitted automatically when time runs out"]], [8.5, 8.5]),

    ("h", "3. How it works"),
    ("h2", "3.1 Getting an account"),
    ("n", ["Open the website and choose Login / Sign up.",
           "Click \"New student? Create an account\".",
           "Choose your role in \"I am a\". Students need nothing else.",
           "Teachers must also type the teacher sign-up code. The administrator sets this code on the server, so only "
           "approved people can become teachers."]),
    ("h2", "3.2 Steps for a teacher"),
    ("n", ["Log in and click to create a new exam. Fill in the title, instructions, open and close time and time limit.",
           "Set the options: shuffling, one attempt, violation limit and auto-submit.",
           "Add the questions. For multiple choice and true/false, mark the correct answer. Questions cannot be changed "
           "once a student has started.",
           "Give the exam code (shown in the exam settings) to the students.",
           "During the exam, open the Live monitor. It refreshes every 5 seconds and shows who is taking the exam, how "
           "many violations they have and whether they are FLAGGED.",
           "Afterwards, open the Results tab to see scores, read each student's activity log, grade short answers and "
           "export a CSV file."]),
    ("h2", "3.3 Steps for a student"),
    ("n", ["Log in and type the exam code on the student page.",
           "Read the consent screen. It lists exactly what is and is not monitored. Tick the box and press "
           "\"Agree and start\". Monitoring only begins now.",
           "The exam opens in full screen. Answer the questions one by one and use the numbered buttons to move around. "
           "Each answer is saved straight away.",
           "If a rule is broken, a warning appears. Press \"I understand\" and continue.",
           "Press \"Submit exam\" when done, or wait for the timer to reach zero. Monitoring stops at submission."]),
    ("img", [("landing.png", "Figure 1: The landing page"),
             ("consent.png", "Figure 2: The consent screen shown before an exam")]),

    ("h", "4. Anti-cheating rules"),
    ("t", ["Rule", "What the system does"], [
        ["Full screen required", "The exam starts in full screen. If the student leaves it, the exam is hidden until they return, and the event is logged."],
        ["Tab or window switch, leaving the page", "Switching tabs, clicking another window, reloading or closing the page is detected and logged."],
        ["Copy, cut, paste, right-click, text selection", "These are blocked. Attempts are logged. Typing an answer still works."],
        ["One device only", "A second device or tab that opens the same attempt is refused, and this is counted as a violation."],
        ["Warnings and flagging", "Every violation shows a warning with the count (for example 1 of 3). At the limit the attempt is FLAGGED for the teacher, and submitted automatically if the teacher chose auto-submit."],
        ["No answer key in the browser", "Questions are sent one at a time. Correct answers stay on the server, and marking is done on the server."],
    ], [5.0, 12.0]),
    ("p", "Events caused by one action (for example Alt+Tab) are counted as one violation. All of them still appear in the activity log."),
    ("img", [("exam-warning.png", "Figure 3: A warning after a copy attempt (violation 1 of 3)"),
             ("monitor.png", "Figure 4: The teacher's live monitor")]),

    ("h", "5. Privacy and consent"),
    ("b", ["Monitoring starts only after the student agrees, and stops at submission.",
           "Collected: answers, the time and type of each rule event, and the last time the browser contacted the server.",
           "Not collected: camera, microphone, screen recording, keystrokes, files or IP address.",
           "The server tells the browser to block camera, microphone and screen capture for the site, and an automated test "
           "checks that the code contains no such features.",
           "Passwords are stored hashed, never as plain text."]),

    ("h", "6. Technology and architecture"),
    ("t", ["Part", "Technology"], [
        ["Backend", "Python 3 with Flask"],
        ["Database access", "SQLAlchemy"],
        ["Database", "PostgreSQL hosted on Neon (SQLite file when run locally)"],
        ["Frontend", "Plain HTML, CSS and JavaScript, no build step, works on phones"],
        ["Hosting", "Vercel (serverless)"],
        ["Testing", "pytest"],
    ], [5.0, 12.0]),
    ("p", "Architecture: the student's or teacher's browser sends requests to the Flask application running on Vercel. "
          "Flask checks the login, applies the exam rules and timer, and reads or writes data in the Neon PostgreSQL "
          "database. The browser never talks to the database directly."),
    ("p", "Browser  <->  Flask app on Vercel  <->  Neon PostgreSQL"),
    ("p", "Security basics: login cookies are HttpOnly and Secure, every change request carries a CSRF token, teachers "
          "can only open their own exams, and CSV cells are protected against spreadsheet formulas."),

    ("h", "7. Testing"),
    ("p", "The project has 68 automated pytest tests. They run on a temporary database, so real data is never touched. "
          "They cover login and registration, exam creation, answering and scoring, timer expiry, each violation rule, "
          "the two-device rule, CSV export, the sample data and the privacy checks. All 68 tests pass."),

    ("h", "8. Limitations and future improvements"),
    ("b", ["A browser cannot see a phone, a second monitor or another person in the room.",
           "A technical student could switch off browser checks with developer tools. The server still enforces the timer, "
           "the answers and the one-device rule.",
           "iPhone Safari has no full screen for web pages, so iPhones cannot be used. Laptops, tablets and Android work.",
           "Logging in has no rate limit yet. Future work: add one (for example Flask-Limiter).",
           "Short answers need hand grading. Future work: help with grading and richer reports."]),

    ("h", "9. Running and deploying"),
    ("p", "Use the site online at the address above. To run it on your own computer or put it online, follow the existing guides "
          "in the repository: docs/WINDOWS_SETUP.md (run locally with VS Code) and docs/VERCEL_DEPLOY.md (deploy on Vercel with "
          "Neon). Optionally, running seed.py locally creates demo accounts and two sample exams for trying the system."),
]


# ------------------------------------------------------------------ markdown
def build_md():
    out = [f"# {TITLE}", "", f"*{SUBTITLE}*", ""]
    for item in CONTENT:
        k = item[0]
        if k == "h":
            out += [f"## {item[1]}", ""]
        elif k == "h2":
            out += [f"### {item[1]}", ""]
        elif k == "p":
            t = item[1]
            out += [f"`{t}`" if t.startswith("Browser  <->") else t, ""]
        elif k == "b":
            out += [f"- {x}" for x in item[1]] + [""]
        elif k == "n":
            out += [f"{i}. {x}" for i, x in enumerate(item[1], 1)] + [""]
        elif k == "t":
            out.append("| " + " | ".join(item[1]) + " |")
            out.append("|" + " --- |" * len(item[1]))
            for r in item[2]:
                out.append("| " + " | ".join(c.replace("\n", "<br>") for c in r) + " |")
            out.append("")
        elif k == "img":
            for f, cap in item[1]:
                out += [f"![{cap}](images/{f})", f"*{cap}*", ""]
    with open(os.path.join(DOCS, "DOCUMENTATION.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(out))


# ---------------------------------------------------------------------- docx
def build_docx():
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    d = Document()
    s = d.sections[0]
    s.page_width, s.page_height = Cm(21.0), Cm(29.7)
    s.left_margin = s.right_margin = Cm(2.0)
    s.top_margin = s.bottom_margin = Cm(1.8)
    st = d.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(10.5)
    st.paragraph_format.space_after = Pt(3)
    for name, size, before in (("Heading 1", 14, 8), ("Heading 2", 11.5, 4)):
        h = d.styles[name]
        h.font.name, h.font.size, h.font.bold = "Calibri", Pt(size), True
        h.font.color.rgb = RGBColor(0x2A, 0x1A, 0xC8)
        h.paragraph_format.space_before, h.paragraph_format.space_after = Pt(before), Pt(2)
        h.paragraph_format.keep_with_next = True

    t = d.add_paragraph(style="Title")
    r = t.add_run(TITLE)
    r.font.size, r.font.name = Pt(24), "Calibri"
    t.paragraph_format.space_after = Pt(0)
    p = d.add_paragraph(SUBTITLE)
    p.runs[0].italic = True

    def shade(cell, color):
        tcPr = cell._tc.get_or_add_tcPr()
        sh = OxmlElement("w:shd")
        sh.set(qn("w:val"), "clear"); sh.set(qn("w:fill"), color)
        tcPr.append(sh)

    def cell_text(cell, text, bold=False):
        cell.text = ""
        lines = text.split("\n")
        for i, line in enumerate(lines):
            para = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
            para.paragraph_format.space_after = Pt(1)
            run = para.add_run(line)
            run.font.size = Pt(9.5)
            run.bold = bold

    for item in CONTENT:
        k = item[0]
        if k == "h":
            d.add_heading(item[1], 1)
        elif k == "h2":
            d.add_heading(item[1], 2)
        elif k == "p":
            para = d.add_paragraph(item[1])
            if item[1].startswith("Browser  <->"):
                para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                para.runs[0].bold = True
                para.runs[0].text = "Browser   \u2194   Flask app on Vercel   \u2194   Neon PostgreSQL"
        elif k in ("b", "n"):
            for i, x in enumerate(item[1], 1):
                if k == "b":
                    para = d.add_paragraph(x, style="List Bullet")
                else:  # manual numbers so each list restarts at 1
                    para = d.add_paragraph("%d.\t%s" % (i, x))
                    para.paragraph_format.left_indent = Cm(0.9)
                    para.paragraph_format.first_line_indent = Cm(-0.6)
                    para.paragraph_format.tab_stops.add_tab_stop(Cm(0.9))
                para.paragraph_format.space_after = Pt(1)
        elif k == "t":
            tb = d.add_table(rows=1, cols=len(item[1]))
            tb.style = "Table Grid"
            for i, hd in enumerate(item[1]):
                cell_text(tb.rows[0].cells[i], hd, True)
                shade(tb.rows[0].cells[i], "E6E3FF")
            for row in item[2]:
                cells = tb.add_row().cells
                for i, c in enumerate(row):
                    cell_text(cells[i], c)
            for row in tb.rows:
                for i, w in enumerate(item[3]):
                    row.cells[i].width = Cm(w)
            d.add_paragraph().paragraph_format.space_after = Pt(0)
        elif k == "img":
            tb = d.add_table(rows=2, cols=len(item[1]))
            for i, (f, cap) in enumerate(item[1]):
                c = tb.rows[0].cells[i]
                c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                c.paragraphs[0].add_run().add_picture(os.path.join(IMG, f), width=Cm(8.2))
                cp = tb.rows[1].cells[i].paragraphs[0]
                cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                rr = cp.add_run(cap); rr.italic = True; rr.font.size = Pt(9)
    d.save(os.path.join(DOCS, NAME + ".docx"))


# ----------------------------------------------------------------------- pdf
def build_pdf():
    """PDF laid out to match the docx (same content, fonts and sizes)."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (Image, KeepTogether, ListFlowable, ListItem, Paragraph,
                                    SimpleDocTemplate, Spacer, Table, TableStyle)
    from PIL import Image as PILImage

    base = ParagraphStyle("b", fontName="Helvetica", fontSize=9.8, leading=13, spaceAfter=3)
    h1 = ParagraphStyle("h1", parent=base, fontName="Helvetica-Bold", fontSize=13.5, leading=16,
                        textColor=colors.HexColor("#2A1AC8"), spaceBefore=8, spaceAfter=3, keepWithNext=1)
    h2 = ParagraphStyle("h2", parent=h1, fontSize=11, leading=14, spaceBefore=4)
    title = ParagraphStyle("t", parent=base, fontName="Helvetica-Bold", fontSize=24, leading=28)
    sub = ParagraphStyle("s", parent=base, fontName="Helvetica-Oblique")
    small = ParagraphStyle("sm", parent=base, fontSize=9, leading=11.5, spaceAfter=1)
    cap = ParagraphStyle("c", parent=small, fontName="Helvetica-Oblique", alignment=TA_CENTER)
    arch = ParagraphStyle("a", parent=base, fontName="Helvetica-Bold", alignment=TA_CENTER)

    def esc(x):
        return escape(x)

    story = [Paragraph(esc(TITLE), title), Paragraph(esc(SUBTITLE), sub)]
    width = A4[0] - 4 * cm
    for item in CONTENT:
        k = item[0]
        if k == "h":
            story.append(Paragraph(esc(item[1]), h1))
        elif k == "h2":
            story.append(Paragraph(esc(item[1]), h2))
        elif k == "p":
            if item[1].startswith("Browser  <->"):
                story.append(Paragraph("Browser &lt;-&gt; Flask app on Vercel &lt;-&gt; Neon PostgreSQL", arch))
            else:
                story.append(Paragraph(esc(item[1]), base))
        elif k in ("b", "n"):
            items = [ListItem(Paragraph(esc(x), base), leftIndent=16) for x in item[1]]
            story.append(ListFlowable(items, bulletType="bullet" if k == "b" else "1",
                                      bulletFontSize=9, leftIndent=16, start="\u2022" if k == "b" else 1))
        elif k == "t":
            data = [[Paragraph("<b>%s</b>" % esc(h), small) for h in item[1]]]
            for row in item[2]:
                data.append([Paragraph(esc(c).replace("\n", "<br/>"), small) for c in row])
            tb = Table(data, colWidths=[w * cm for w in item[3]], repeatRows=1)
            tb.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E6E3FF")),
                                    ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            story += [tb, Spacer(1, 6)]
        elif k == "img":
            cells, caps = [], []
            for f, c in item[1]:
                w, h = PILImage.open(os.path.join(IMG, f)).size
                iw = 8.2 * cm
                cells.append(Image(os.path.join(IMG, f), iw, iw * h / w))
                caps.append(Paragraph(esc(c), cap))
            tb = Table([cells, caps], colWidths=[width / len(cells)] * len(cells))
            tb.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
            story.append(KeepTogether([tb, Spacer(1, 4)]))

    def footer(canvas, doc):
        canvas.setFont("Helvetica", 8)
        canvas.drawCentredString(A4[0] / 2, 1 * cm, "Exam Integrity System - page %d" % doc.page)

    SimpleDocTemplate(os.path.join(DOCS, NAME + ".pdf"), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                      topMargin=1.8 * cm, bottomMargin=1.8 * cm, title=TITLE).build(
        story, onFirstPage=footer, onLaterPages=footer)


if __name__ == "__main__":
    build_md()
    build_docx()
    build_pdf()
    print("done")
