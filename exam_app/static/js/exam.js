/* Student exam page.
 *
 * Privacy: this script only reports the events listed in MESSAGES (leaving full
 * screen, switching tabs, copy/paste/right-click attempts, closing the page).
 * It never records the screen, camera, microphone or keystrokes. Monitoring is
 * switched on by startMonitoring(), which only runs after the student agrees.
 */
"use strict";

const code = $("exam-root").dataset.code;
const deviceKey = "exam_device_" + code;
const SYNC_EVERY_MS = 10000;

let attemptId = null;
let deviceToken = sessionStorage.getItem(deviceKey) || "";
let monitoring = false;     // true only between "agree" and "submit"
let listenersAdded = false;
let examVisible = false;
let finished = false;
let submitting = false;
let total = 0;
let current = 0;
let maxViolations = 3;
let answered = new Set();
let deadlineAt = 0;
let pending = {};           // question index -> latest answer not yet saved
let flushing = false;
let saveTimer = null;
let navigating = false;
let lookupInfo = null;

const MESSAGES = {
  fullscreen_exit: "You left full-screen mode.",
  tab_hidden: "You switched to another tab or window.",
  window_blur: "The exam window lost focus.",
  page_leave: "You left or reloaded the exam page.",
  copy: "Copying is not allowed during the exam.",
  cut: "Cutting is not allowed during the exam.",
  paste: "Pasting is not allowed during the exam.",
  right_click: "Right-click is disabled during the exam.",
};

// ------------------------------------------------------------ screens and helpers

function showScreen(name) {
  for (const s of ["loading", "consent", "exam", "done"]) show($("screen-" + s), s === name);
  examVisible = name === "exam";
}

function fsElement() { return document.fullscreenElement || document.webkitFullscreenElement; }

function fsSupported() {
  const el = document.documentElement;
  return !!(el.requestFullscreen || el.webkitRequestFullscreen);
}

function requestFs() {
  const el = document.documentElement;
  const fn = el.requestFullscreen || el.webkitRequestFullscreen;
  if (!fn) return Promise.reject(new Error("Full screen is not supported."));
  return Promise.resolve(fn.call(el));
}

function exitFs() {
  try {
    if (fsElement()) (document.exitFullscreen || document.webkitExitFullscreen).call(document);
  } catch (e) { /* ignore */ }
}

function exApi(method, path, data) {
  return api(method, "/api/attempts/" + attemptId + path, data, { "X-Device-Token": deviceToken });
}

function formatTime(seconds) {
  const hh = Math.floor(seconds / 3600);
  const mm = String(Math.floor((seconds % 3600) / 60)).padStart(2, "0");
  const ss = String(seconds % 60).padStart(2, "0");
  return (hh ? hh + ":" : "") + mm + ":" + ss;
}

/** Errors that end the exam on this page. Returns true if it handled the error. */
function handleFatal(err) {
  if (!err || !err.code) return false;
  const texts = {
    another_device: ["Exam closed on this device",
      "This exam was opened on another device or tab, so this session was closed. Your teacher can see this."],
    time_up: ["Time is up", "Your time ran out and your answers were submitted automatically."],
    auto_submitted: ["Exam submitted",
      "Your exam was submitted automatically because of too many rule violations. Your teacher will review it."],
    submitted: ["Exam submitted", "Your exam has been submitted."],
  };
  if (!texts[err.code]) return false;
  finish(texts[err.code][0], texts[err.code][1]);
  return true;
}

function finish(title, message) {
  if (finished) return;
  finished = true;
  monitoring = false;           // monitoring stops the moment the exam ends
  clearInterval(timerInterval);
  clearInterval(syncInterval);
  sessionStorage.removeItem(deviceKey);
  show($("fs-overlay"), false);
  show($("warn-overlay"), false);
  show($("confirm-overlay"), false);
  exitFs();
  $("d-title").textContent = title;
  $("d-message").textContent = message;
  showScreen("done");
}

// ------------------------------------------------------------ consent screen

async function loadLookup() {
  try {
    lookupInfo = await api("GET", "/api/exams/lookup?code=" + encodeURIComponent(code));
  } catch (err) {
    showScreen("consent");
    $("c-title").textContent = "Exam not available";
    show($("c-consent-box"), false);
    show($("c-back"), true);
    setError($("c-reason"), err.message);
    return;
  }
  const e = lookupInfo.exam;
  maxViolations = e.max_violations;
  $("c-title").textContent = e.title;
  $("c-instructions").textContent = e.instructions;
  const facts = $("c-facts");
  facts.replaceChildren(
    h("li", {}, e.question_count + " questions"),
    h("li", {}, e.time_limit_minutes + " minutes"),
    h("li", {}, "Open: " + fmtDate(e.start_time) + " to " + fmtDate(e.end_time)),
    h("li", {}, e.one_attempt ? "One attempt only" : "Retakes allowed"));
  $("c-rules").textContent = "If you break a rule you will see a warning. After " + e.max_violations +
    " violations your attempt is flagged for your teacher" +
    (e.auto_submit ? " and submitted automatically." : ".");
  showScreen("consent");

  if (!lookupInfo.can_start) {
    show($("c-consent-box"), false);
    show($("c-back"), true);
    setError($("c-reason"), lookupInfo.reason);
    return;
  }
  if (lookupInfo.resume) $("c-start").textContent = "Agree and resume exam";
  if (!fsSupported()) {
    setError($("c-error"), "This browser or device cannot use full-screen mode, which this exam requires. " +
      "Please use a laptop, desktop, tablet or Android phone.");
    $("c-agree").disabled = true;
  }
}

$("c-agree").addEventListener("change", () => { $("c-start").disabled = !$("c-agree").checked; });

$("c-start").addEventListener("click", async () => {
  setError($("c-error"), "");
  $("c-start").disabled = true;
  // Full screen must be requested directly inside the click.
  try {
    await requestFs();
  } catch (e) {
    setError($("c-error"), "Full screen was blocked. Please allow full screen and try again.");
    $("c-start").disabled = false;
    return;
  }
  try {
    const res = await api("POST", "/api/attempts/start",
      { code, consent: true, device_token: deviceToken });
    attemptId = res.attempt_id;
    deviceToken = res.device_token;
    sessionStorage.setItem(deviceKey, deviceToken);
  } catch (err) {
    exitFs();
    setError($("c-error"), err.message);
    $("c-start").disabled = false;
    return;
  }
  beginExam();
});

// ------------------------------------------------------------ the exam

let timerInterval = null;
let syncInterval = null;

async function beginExam() {
  let st;
  try {
    st = await exApi("POST", "/sync");
  } catch (err) {
    if (!handleFatal(err)) { exitFs(); setError($("c-error"), err.message); $("c-start").disabled = false; }
    return;
  }
  if (st.status !== "in_progress") { finish("Exam submitted", "Your exam has already been submitted."); return; }
  applyState(st);
  $("e-title").textContent = st.title;
  buildPalette();
  showScreen("exam");
  startMonitoring();
  timerInterval = setInterval(tick, 500);
  syncInterval = setInterval(sync, SYNC_EVERY_MS);
  tick();
  await go(0);
}

function applyState(st) {
  total = st.total_questions;
  maxViolations = st.max_violations;
  answered = new Set(st.answered);
  deadlineAt = Date.now() + st.remaining_seconds * 1000;
  $("e-violations").textContent = "Violations: " + st.violation_count + " / " + st.max_violations;
  refreshPalette();
}

async function sync() {
  if (finished) return;
  try {
    const st = await exApi("POST", "/sync");
    if (st.status !== "in_progress") {
      finish(st.submit_reason === "time" ? "Time is up" : "Exam submitted",
        st.submit_reason === "violations"
          ? "Your exam was submitted automatically because of too many rule violations."
          : "Your exam has been submitted.");
      return;
    }
    deadlineAt = Date.now() + st.remaining_seconds * 1000;
    $("e-violations").textContent = "Violations: " + st.violation_count + " / " + st.max_violations;
  } catch (err) {
    handleFatal(err);   // network errors are ignored; the next sync will retry
  }
}

function tick() {
  if (finished) return;
  const remaining = Math.max(0, Math.round((deadlineAt - Date.now()) / 1000));
  $("e-timer").textContent = formatTime(remaining);
  $("e-timer").classList.toggle("low", remaining <= 60);
  if (remaining <= 0) submitExam("time");
}

function buildPalette() {
  const p = $("e-palette");
  p.replaceChildren();
  for (let i = 0; i < total; i++) {
    p.append(h("button", { type: "button", "aria-label": "Question " + (i + 1), onclick: () => go(i) }, String(i + 1)));
  }
}

function refreshPalette() {
  [...$("e-palette").children].forEach((b, i) => {
    b.classList.toggle("answered", answered.has(i));
    b.classList.toggle("current", i === current);
  });
}

async function go(n) {
  if (navigating || finished || n < 0 || n >= total) return;
  navigating = true;
  try {
    await flush();
    const q = await exApi("GET", "/questions/" + n);
    current = n;
    renderQuestion(q);
    refreshPalette();
  } catch (err) {
    if (!handleFatal(err)) toast(err.message);
  } finally {
    navigating = false;
  }
}

function renderQuestion(q) {
  $("e-progress").textContent = "Question " + (q.index + 1) + " of " + q.total;
  $("e-points").textContent = "(" + q.points + " point" + (q.points === 1 ? "" : "s") + ")";
  $("e-text").textContent = q.text;
  const box = $("e-answer");
  box.replaceChildren();
  if (q.type === "short") {
    const area = h("textarea", { rows: "6", maxlength: "5000", "aria-label": "Your answer",
      autocomplete: "off", spellcheck: "false" });
    area.value = q.answer;
    area.addEventListener("input", () => queueSave(q.index, area.value, false));
    area.addEventListener("blur", () => queueSave(q.index, area.value, true));
    box.append(area);
  } else {
    q.choices.forEach((c) => {
      const input = h("input", { type: "radio", name: "choice", value: c, checked: c === q.answer });
      const label = h("label", { class: "option" + (c === q.answer ? " selected" : "") }, input, c);
      input.addEventListener("change", () => {
        box.querySelectorAll(".option").forEach((o) => o.classList.remove("selected"));
        label.classList.add("selected");
        queueSave(q.index, c, true);
      });
      box.append(label);
    });
  }
  $("e-prev").disabled = q.index === 0;
  $("e-next").disabled = q.index === q.total - 1;
}

$("e-prev").addEventListener("click", () => go(current - 1));
$("e-next").addEventListener("click", () => go(current + 1));

// ------------------------------------------------------------ autosave

function queueSave(n, value, immediate) {
  pending[n] = value;
  $("e-save").textContent = "Saving...";
  clearTimeout(saveTimer);
  saveTimer = setTimeout(flush, immediate ? 0 : 600);
}

async function flush() {
  clearTimeout(saveTimer);
  if (flushing) return;
  flushing = true;
  let failed = false;
  try {
    for (const key of Object.keys(pending)) {
      const n = parseInt(key, 10);
      const value = pending[key];
      await exApi("PUT", "/answers/" + n, { answer: value });
      if (pending[key] === value) delete pending[key];
      if (value) answered.add(n); else answered.delete(n);
    }
    refreshPalette();
  } catch (err) {
    failed = true;
    if (!handleFatal(err)) {
      $("e-save").textContent = "Not saved yet. Retrying...";
      saveTimer = setTimeout(flush, 3000);
    }
  } finally {
    flushing = false;
  }
  if (!failed) {
    if (Object.keys(pending).length) saveTimer = setTimeout(flush, 300);  // changed while saving
    else $("e-save").textContent = "All answers saved";
  }
}

// ------------------------------------------------------------ submit

$("e-submit").addEventListener("click", async () => {
  await flush();
  const missing = total - answered.size;
  $("confirm-text").textContent = missing > 0
    ? "You have " + missing + " unanswered question" + (missing === 1 ? "" : "s") + ". You cannot change answers after submitting."
    : "You cannot change answers after submitting.";
  show($("confirm-overlay"), true);
});
$("confirm-no").addEventListener("click", () => show($("confirm-overlay"), false));
$("confirm-yes").addEventListener("click", () => { show($("confirm-overlay"), false); submitExam("student"); });

async function submitExam(reason) {
  if (submitting || finished) return;
  submitting = true;
  try {
    await flush();
    await exApi("POST", "/submit");
    finish(reason === "time" ? "Time is up" : "Exam submitted",
      reason === "time" ? "Your time ran out and your answers were submitted automatically."
        : "Your answers were submitted. You can close this page.");
  } catch (err) {
    if (!handleFatal(err)) {
      submitting = false;
      if (reason === "time") setTimeout(() => submitExam("time"), 2000);  // keep trying
      else toast("Could not submit: " + err.message);
    }
  }
}

// ------------------------------------------------------------ monitoring (only after consent)

function startMonitoring() {
  monitoring = true;
  if (listenersAdded) return;
  listenersAdded = true;

  const onFsChange = () => {
    if (!monitoring) return;
    if (fsElement()) { show($("fs-overlay"), false); report("fullscreen_enter"); }
    else { show($("fs-overlay"), true); report("fullscreen_exit"); }
  };
  document.addEventListener("fullscreenchange", onFsChange);
  document.addEventListener("webkitfullscreenchange", onFsChange);

  document.addEventListener("visibilitychange", () =>
    report(document.hidden ? "tab_hidden" : "tab_visible"));
  window.addEventListener("blur", () => report("window_blur"));
  window.addEventListener("focus", () => report("window_focus"));

  // Leaving or reloading the page. sendBeacon still works while the page unloads.
  window.addEventListener("pagehide", () => {
    if (!monitoring || !attemptId) return;
    const payload = JSON.stringify({ type: "page_leave", _csrf: csrfToken, _device: deviceToken });
    navigator.sendBeacon("/api/attempts/" + attemptId + "/events", new Blob([payload], { type: "application/json" }));
  });

  // Block copy, cut, paste, right-click, text selection and dragging.
  for (const type of ["copy", "cut", "paste"]) {
    document.addEventListener(type, (e) => {
      if (!examVisible) return;
      e.preventDefault();
      report(type);
    }, true);
  }
  document.addEventListener("contextmenu", (e) => {
    if (!examVisible) return;
    e.preventDefault();
    report("right_click");
  }, true);
  document.addEventListener("selectstart", (e) => {
    if (examVisible && !(e.target.closest && e.target.closest("textarea"))) e.preventDefault();
  }, true);
  document.addEventListener("dragstart", (e) => { if (examVisible) e.preventDefault(); }, true);
}

async function report(type) {
  if (!monitoring || finished) return;
  try {
    const res = await exApi("POST", "/events", { type });
    $("e-violations").textContent = "Violations: " + res.violation_count + " / " + res.max_violations;
    if (!res.counted) return;
    if (res.auto_submitted) {
      handleFatal({ code: "auto_submitted" });
      return;
    }
    let msg = MESSAGES[type] + " This is violation " + res.violation_count + " of " + res.max_violations + ".";
    if (res.flagged) msg += " Your attempt has been flagged for your teacher.";
    else if (res.violation_count === res.max_violations - 1) msg += " One more and your attempt will be flagged.";
    showWarning(msg);
  } catch (err) {
    handleFatal(err);
  }
}

function showWarning(text) {
  $("warn-text").textContent = text;
  show($("warn-overlay"), true);
}

$("warn-ok").addEventListener("click", () => {
  show($("warn-overlay"), false);
  if (monitoring && !fsElement()) requestFs().catch(() => { /* overlay stays visible */ });
});

$("fs-return").addEventListener("click", () => { requestFs().catch(() => toast("Please allow full screen.")); });

// ------------------------------------------------------------ go

loadLookup();
