"use strict";
$("join-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  setError($("form-error"), "");
  const code = $("code").value.trim().toUpperCase();
  try {
    await api("GET", "/api/exams/lookup?code=" + encodeURIComponent(code));
    window.location.href = "/exam/" + encodeURIComponent(code);
  } catch (err) {
    setError($("form-error"), err.message);
  }
});
