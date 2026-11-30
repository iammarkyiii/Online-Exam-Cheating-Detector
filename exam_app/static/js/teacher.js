"use strict";

async function loadExams() {
  const list = $("exam-list");
  const { exams } = await api("GET", "/api/teacher/exams");
  list.replaceChildren();
  if (!exams.length) list.append(h("p", { class: "muted" }, "No exams yet. Create your first one."));
  for (const e of exams) {
    list.append(h("div", { class: "card" },
      h("div", {},
        h("strong", {}, e.title),
        h("div", { class: "muted" }, "Code ", h("span", { class: "code" }, e.code), " · " +
          e.question_count + " questions · " + e.attempt_count + " attempts"),
        h("div", { class: "muted" }, fmtDate(e.start_time) + " to " + fmtDate(e.end_time))),
      h("a", { class: "btn primary", href: "/teacher/exam/" + e.id }, "Open")));
  }
}

$("new-exam").addEventListener("click", () => {
  show($("create-card"), $("create-card").classList.contains("hidden"));
  if (!$("f-start").value) defaultExamTimes();
});

$("exam-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  setError($("f-error"), "");
  try {
    const { exam } = await api("POST", "/api/teacher/exams", readExamForm());
    window.location.href = "/teacher/exam/" + exam.id;
  } catch (err) {
    setError($("f-error"), err.message);
  }
});

$("f-submit").textContent = "Create exam";
loadExams().catch((e) => toast(e.message));
