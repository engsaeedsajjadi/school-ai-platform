import { messageFor, probeTarget, reachable } from "./messages.js";

const invoke = window.__TAURI__.core.invoke;
const form = document.getElementById("setup");
const input = document.getElementById("server");
const button = document.getElementById("go");
const error = document.getElementById("error");

function showError(code) {
  error.textContent = messageFor(code);
  error.hidden = false;
  input.setAttribute("aria-invalid", "true");
  input.focus();
}

function clearError() {
  error.hidden = true;
  input.removeAttribute("aria-invalid");
}

async function start() {
  const saved = await invoke("get_server").catch(() => null);
  if (saved) input.value = saved;
  const info = await invoke("app_info").catch(() => null);
  if (info) document.getElementById("version").textContent = `نسخه ${info.version}`;
  input.focus();
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearError();
  const target = probeTarget(input.value);
  if (!target) {
    showError(input.value.trim() ? "not_a_url" : "empty");
    return;
  }
  button.disabled = true;
  try {
    // Address rules first (https only, no user:password@), then whether it answers.
    if (target.startsWith("http://") && !/^http:\/\/(localhost|127\.0\.0\.1|\[::1\])(:|\/)/.test(target)) {
      showError("insecure_scheme");
      return;
    }
    if (!(await reachable(target))) {
      showError("unreachable");
      return;
    }
    await invoke("set_server", { input: input.value });
  } catch (code) {
    showError(typeof code === "string" ? code : "navigate_failed");
  } finally {
    button.disabled = false;
  }
});

input.addEventListener("input", clearError);
start();
