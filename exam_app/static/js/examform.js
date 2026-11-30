/* Shared by the "create exam" and "exam settings" forms. */
"use strict";

function readExamForm() {
  return {
    title: $("f-title").value,
    instructions: $("f-instructions").value,
    start_time: localToIso($("f-start").value),
    end_time: localToIso($("f-end").value),
    time_limit_minutes: parseInt($("f-limit").value, 10),
    shuffle_questions: $("f-shuffle-q").checked,
    shuffle_choices: $("f-shuffle-c").checked,
    one_attempt: $("f-one").checked,
    max_violations: parseInt($("f-max").value, 10),
    auto_submit: $("f-auto").checked,
  };
}

function fillExamForm(exam) {
  $("f-title").value = exam.title;
  $("f-instructions").value = exam.instructions;
  $("f-start").value = isoToLocal(exam.start_time);
  $("f-end").value = isoToLocal(exam.end_time);
  $("f-limit").value = exam.time_limit_minutes;
  $("f-shuffle-q").checked = exam.shuffle_questions;
  $("f-shuffle-c").checked = exam.shuffle_choices;
  $("f-one").checked = exam.one_attempt;
  $("f-max").value = exam.max_violations;
  $("f-auto").checked = exam.auto_submit;
}

function defaultExamTimes() {
  const now = new Date();
  now.setSeconds(0, 0);
  const end = new Date(now.getTime() + 7 * 24 * 3600 * 1000);
  $("f-start").value = isoToLocal(now.toISOString());
  $("f-end").value = isoToLocal(end.toISOString());
}
