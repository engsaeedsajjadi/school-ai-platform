import { test } from "node:test";
import assert from "node:assert/strict";
import { MESSAGES, messageFor, probeTarget, reachable } from "./messages.js";

test("every error code from the app has a sentence", () => {
  for (const code of ["empty", "not_a_url", "insecure_scheme", "has_credentials", "no_host", "save_failed", "navigate_failed"]) {
    assert.ok(MESSAGES[code], code);
  }
  assert.equal(messageFor("something_new"), MESSAGES.navigate_failed);
});

test("probes the origin the app would save", () => {
  assert.equal(probeTarget(" school.example/login?x=1 "), "https://school.example/");
  assert.equal(probeTarget("http://localhost:3000/a"), "http://localhost:3000/");
  assert.equal(probeTarget(""), null);
  assert.equal(probeTarget("https://exa mple"), null);
});

test("reachable is true when anything answers and false on failure or timeout", async () => {
  assert.equal(await reachable("https://a/", async () => ({ type: "opaque" })), true);
  assert.equal(await reachable("https://a/", async () => { throw new TypeError("net"); }), false);
  const hang = (_url, { signal }) =>
    new Promise((_r, reject) => signal.addEventListener("abort", () => reject(new Error("abort"))));
  assert.equal(await reachable("https://a/", hang, 20), false);
});
