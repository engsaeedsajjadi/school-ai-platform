/** The client's types are generated from the API's OpenAPI file and must not fall behind it. */

import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

import { expect, it } from "vitest";

const root = path.resolve(import.meta.dirname, "..");
const strip = (s: string) => s.replace(/^\/\*\*[\s\S]*?\*\/\n+/, "");

it("src/schema.ts matches docs/api/openapi.json", () => {
  const dir = mkdtempSync(path.join(tmpdir(), "schema-"));
  try {
    const out = path.join(dir, "schema.ts");
    const bin = path.join(root, "node_modules", ".bin", "openapi-typescript");
    execFileSync(bin, [path.join(root, "../../docs/api/openapi.json"), "--default-non-nullable", "false", "-o", out], { stdio: "pipe" });
    expect(strip(readFileSync(path.join(root, "src/schema.ts"), "utf8"))).toBe(strip(readFileSync(out, "utf8")));
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
