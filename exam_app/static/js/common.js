/* Shared helpers. Data from the server is always inserted with textContent
   (never innerHTML), so a student's name or answer cannot inject HTML. */
"use strict";

let csrfToken = null;

async function getCsrf(force) {
  if (!csrfToken || force) {
    const res = await fetch("/api/csrf", { credentials: "same-origin" });
    csrfToken = (await res.json()).token;
  }
  return csrfToken;
}

/** Call the JSON API. Throws an Error with .status and .code on failure. */
async function api(method, url, data, extraHeaders) {
  const headers = Object.assign({}, extraHeaders || {});
  const opts = { method, headers, credentials: "same-origin" };
  if (method !== "GET") {
    headers["X-CSRF-Token"] = await getCsrf();
    headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(data || {});
  }
  const res = await fetch(url, opts);
  let json = {};
  try { json = await res.json(); } catch (e) { /* not JSON */ }
  if (!res.ok) {
    const err = new Error(json.error || "Request failed (" + res.status + ")");
    err.status = res.status;
    err.code = json.code;
    throw err;
  }
  return json;
}

/** Build a DOM element: h("div", {class: "x"}, "text", childElement). */
function h(tag, attrs, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v === null || v === undefined) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "value") el.value = v;
    else if (k === "checked") el.checked = !!v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

function $(id) { return document.getElementById(id); }
function show(el, on) { el.classList.toggle("hidden", on === false); }

function setError(el, message) {
  el.textContent = message || "";
  show(el, !!message);
}

let toastTimer = null;
function toast(message) {
  const t = $("toast");
  t.textContent = message;
  show(t, true);
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => show(t, false), 3500);
}

function fmtDate(iso) {
  return iso ? new Date(iso).toLocaleString() : "-";
}

/** <input type=datetime-local> value <-> UTC ISO string. */
function localToIso(value) { return value ? new Date(value).toISOString() : ""; }
function isoToLocal(iso) {
  const d = new Date(iso);
  const pad = (n) => String(n).padStart(2, "0");
  return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate()) +
    "T" + pad(d.getHours()) + ":" + pad(d.getMinutes());
}

async function logout() {
  try { await api("POST", "/api/auth/logout"); } catch (e) { /* ignore */ }
  window.location.href = "/login";
}

async function renderNav() {
  const nav = $("nav");
  if (!nav) return;
  try {
    const { user } = await api("GET", "/api/auth/me");
    nav.append(h("span", { class: "muted" }, user.name + " (" + user.role + ")"),
      h("button", { class: "btn small", onclick: logout }, "Log out"));
  } catch (e) { /* not logged in */ }
}
if (!document.body.classList.contains("exam-body") && window.location.pathname !== "/login" && window.location.pathname !== "/") renderNav();
