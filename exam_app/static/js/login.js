"use strict";
let registering = false;

function updateMode() {
  $("form-title").textContent = registering ? "Create account" : "Log in";
  $("submit-btn").textContent = registering ? "Create account" : "Log in";
  $("toggle").textContent = registering ? "I already have an account" : "New student? Create an account";
  show($("name-row"), registering);
  if ($("role-row")) { show($("role-row"), registering); show($("code-row"), registering && $("role").value === "teacher"); }
  $("password").autocomplete = registering ? "new-password" : "current-password";
}

$("toggle").addEventListener("click", (e) => { e.preventDefault(); registering = !registering; updateMode(); });
if ($("role")) $("role").addEventListener("change", updateMode);

$("auth-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  setError($("form-error"), "");
  const data = { username: $("username").value, password: $("password").value };
  let url = "/api/auth/login";
  if (registering) {
    url = "/api/auth/register";
    data.name = $("name").value;
    if ($("role")) { data.role = $("role").value; data.teacher_code = $("teacher-code").value; }
  }
  try {
    const res = await api("POST", url, data);
    window.location.href = res.user.role === "teacher" ? "/teacher" : "/student";
  } catch (err) {
    setError($("form-error"), err.message);
  }
});
