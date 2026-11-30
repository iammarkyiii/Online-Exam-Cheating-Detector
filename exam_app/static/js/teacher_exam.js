"use strict";
const examId = parseInt($("te-root").dataset.id, 10);
const base = "/api/teacher/exams/" + examId;
let exam = null;
let pollTimer = null;
let currentTab = "live";

const TYPE_NAMES = { mc: "Multiple choice", tf: "True / False", short: "Short answer" };
const EVENT_NAMES = {
  fullscreen_exit: "Left full screen", fullscreen_enter: "Entered full screen",
  tab_hidden: "Switched tab / window hidden", tab_visible: "Returned to tab",
  window_blur: "Window lost focus", window_focus: "Window regained focus",
  page_leave: "Left or reloaded page", copy: "Copy attempt", cut: "Cut attempt",
  paste: "Paste attempt", right_click: "Right-click attempt",
  multiple_devices: "Second device or tab tried to join", consent_given: "Consent given",
  attempt_started: "Monitoring started", resumed: "Resumed exam", submitted: "Submitted",
};

// ------------------------------------------------------------ tabs

function selectTab(name) {
  currentTab = name;
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t.dataset.tab === name));
  document.querySelectorAll(".tabpane").forEach((p) => show(p, p.id === "tab-" + name));
  refresh();
}
document.querySelectorAll(".tab").forEach((t) => t.addEventListener("click", () => selectTab(t.dataset.tab)));

function refresh() {
  if (currentTab === "live" || currentTab === "results") loadAttempts().catch((e) => toast(e.message));
}

// ------------------------------------------------------------ exam header + settings

async function loadExam() {
  const data = await api("GET", base);
  exam = data.exam;
  $("te-title").textContent = exam.title;
  $("te-meta").textContent = "Code " + exam.code + " · " + fmtDate(exam.start_time) + " to " +
    fmtDate(exam.end_time) + " · " + exam.time_limit_minutes + " min";
  $("s-code").textContent = exam.code;
  $("export-link").href = base + "/export.csv";
  fillExamForm(exam);
  renderQuestions(data.questions);
  show($("q-locked"), exam.attempt_count > 0);
  show($("q-form-card"), exam.attempt_count === 0);
}

$("exam-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  setError($("f-error"), "");
  try {
    await api("PUT", base, readExamForm());
    toast("Saved");
    await loadExam();
  } catch (err) { setError($("f-error"), err.message); }
});

$("delete-exam").addEventListener("click", async () => {
  if (!confirm("Delete this exam and all student attempts? This cannot be undone.")) return;
  try {
    await api("DELETE", base);
    window.location.href = "/teacher";
  } catch (err) { toast(err.message); }
});

// ------------------------------------------------------------ live + results

function statusBadge(a) {
  if (a.status === "submitted") {
    const why = { time: "time ran out", violations: "auto-submitted", student: "submitted" }[a.submit_reason] || "submitted";
    return h("span", { class: "badge" }, why);
  }
  return h("span", { class: "badge " + (a.online ? "ok" : "warn") }, a.online ? "taking exam" : "offline");
}

function violationCell(a) {
  return h("span", {}, String(a.violation_count), " ",
    a.flagged ? h("span", { class: "badge bad" }, "FLAGGED") : null);
}

function detailButton(a) {
  return h("button", { class: "btn small", onclick: () => openDetail(a.id, a.student_name) }, "Details");
}

async function loadAttempts() {
  const { attempts } = await api("GET", base + "/attempts");
  const live = $("live-table").tBodies[0];
  live.replaceChildren();
  const active = attempts.filter((a) => a.status === "in_progress");
  $("live-count").textContent = active.length + " in progress, " + attempts.length + " total attempts.";
  for (const a of attempts) {
    live.append(h("tr", {},
      h("td", {}, a.student_name, h("div", { class: "muted" }, a.student_username)),
      h("td", {}, statusBadge(a)),
      h("td", {}, violationCell(a)),
      h("td", {}, a.status === "in_progress" ? fmtDate(a.last_seen) : "-"),
      h("td", {}, detailButton(a))));
  }
  const res = $("results-table").tBodies[0];
  res.replaceChildren();
  for (const a of attempts) {
    res.append(h("tr", {},
      h("td", {}, a.student_name, h("div", { class: "muted" }, a.student_username)),
      h("td", {}, statusBadge(a)),
      h("td", {}, a.score + " / " + a.max_score,
        a.pending_grading ? h("div", { class: "muted" }, a.pending_grading + " short answer(s) to grade") : null),
      h("td", {}, violationCell(a)),
      h("td", {}, fmtDate(a.submitted_at)),
      h("td", {}, detailButton(a))));
  }
}

// ------------------------------------------------------------ attempt details

async function openDetail(attemptId, name) {
  try {
    const data = await api("GET", "/api/teacher/attempts/" + attemptId);
    $("d-heading").textContent = name + " - " + data.attempt.score + " / " + data.attempt.max_score;
    const body = $("d-events").tBodies[0];
    body.replaceChildren();
    for (const ev of data.events) {
      body.append(h("tr", {},
        h("td", {}, fmtDate(ev.time)),
        h("td", {}, EVENT_NAMES[ev.type] || ev.type),
        h("td", {}, ev.detail),
        h("td", {}, ev.counted ? "violation" : "")));
    }
    const box = $("d-answers");
    box.replaceChildren();
    data.answers.forEach((r, i) => {
      const item = h("div", { class: "q-item" },
        h("strong", {}, (i + 1) + ". " + r.text),
        h("div", {}, "Answer: ", h("span", { class: "pre" }, r.answer || "(no answer)")));
      if (r.type === "short") {
        const input = h("input", { type: "number", min: "0", max: String(r.max_points),
          value: r.graded ? r.points : "", "aria-label": "Points" });
        item.append(
          h("div", { class: "muted" }, "Model answer: " + (r.correct_answer || "(none)")),
          h("div", { class: "row" }, "Points (0-" + r.max_points + "): ", input,
            h("button", { class: "btn small", onclick: async () => {
              try {
                await api("POST", "/api/teacher/attempts/" + attemptId + "/grade",
                  { question_id: r.question_id, points: parseInt(input.value, 10) });
                toast("Grade saved");
                openDetail(attemptId, name);
                refresh();
              } catch (err) { toast(err.message); }
            } }, "Save grade")));
      } else {
        item.append(h("div", {}, h("span", { class: "badge " + (r.correct ? "ok" : "bad") },
          r.correct ? "correct" : "wrong"), " " + r.points + " / " + r.max_points + " points",
          r.correct ? null : h("span", { class: "muted" }, " (correct: " + r.correct_answer + ")")));
      }
      box.append(item);
    });
    show($("detail-overlay"), true);
  } catch (err) { toast(err.message); }
}
$("d-close").addEventListener("click", () => show($("detail-overlay"), false));

// ------------------------------------------------------------ questions

function renderQuestions(questions) {
  const list = $("q-list");
  list.replaceChildren();
  if (!questions.length) list.append(h("p", { class: "muted" }, "No questions yet."));
  questions.forEach((q, i) => {
    list.append(h("div", { class: "q-item" },
      h("div", { class: "row" },
        h("strong", {}, (i + 1) + ". " + q.text),
        exam.attempt_count === 0
          ? h("button", { class: "btn small danger right", onclick: () => removeQuestion(q.id) }, "Delete") : null),
      h("div", { class: "muted" }, TYPE_NAMES[q.type] + " · " + q.points + " point(s)"),
      q.type === "mc" ? h("ul", {}, q.choices.map((c) => h("li", {}, c, c === q.correct_answer ? " ✓" : ""))) : null,
      q.type === "tf" ? h("div", {}, "Correct: " + q.correct_answer) : null,
      q.type === "short" && q.correct_answer ? h("div", { class: "muted" }, "Model answer: " + q.correct_answer) : null));
  });
}

async function removeQuestion(id) {
  if (!confirm("Delete this question?")) return;
  try { await api("DELETE", "/api/teacher/questions/" + id); await loadExam(); }
  catch (err) { toast(err.message); }
}

function addChoiceRow(text, checked) {
  $("q-choices").append(h("div", { class: "choice-row" },
    h("input", { type: "radio", name: "q-correct", "aria-label": "Correct choice", checked }),
    h("input", { type: "text", maxlength: "500", placeholder: "Choice text", value: text || "" }),
    h("button", { type: "button", class: "btn small", onclick: (e) => e.target.closest(".choice-row").remove() }, "Remove")));
}

function resetQuestionForm() {
  $("q-text").value = "";
  $("q-short-answer").value = "";
  $("q-points").value = 1;
  $("q-choices").replaceChildren();
  addChoiceRow("", true); addChoiceRow("", false);
}

function updateQuestionType() {
  const t = $("q-type").value;
  show($("q-mc"), t === "mc"); show($("q-tf"), t === "tf"); show($("q-short"), t === "short");
}
$("q-type").addEventListener("change", updateQuestionType);
$("q-add-choice").addEventListener("click", () => addChoiceRow("", false));

$("q-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  setError($("q-error"), "");
  const type = $("q-type").value;
  const payload = { type, text: $("q-text").value, points: parseInt($("q-points").value, 10) };
  if (type === "mc") {
    const rows = [...document.querySelectorAll("#q-choices .choice-row")];
    payload.choices = rows.map((r) => r.querySelector("input[type=text]").value.trim());
    const correctRow = rows.find((r) => r.querySelector("input[type=radio]").checked);
    payload.correct_answer = correctRow ? correctRow.querySelector("input[type=text]").value.trim() : "";
  } else if (type === "tf") {
    payload.correct_answer = $("q-tf-answer").value;
  } else {
    payload.correct_answer = $("q-short-answer").value;
  }
  try {
    await api("POST", base + "/questions", payload);
    resetQuestionForm();
    await loadExam();
    toast("Question added");
  } catch (err) { setError($("q-error"), err.message); }
});

// ------------------------------------------------------------ start

resetQuestionForm();
updateQuestionType();
loadExam().then(() => selectTab("live")).catch((e) => toast(e.message));
pollTimer = setInterval(() => { if (!document.hidden) refresh(); }, 5000);
