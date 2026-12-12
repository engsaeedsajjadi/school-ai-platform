// Puts a header on the generated schema saying where it comes from, so nobody edits it by hand.
import { readFileSync, writeFileSync } from "node:fs";

const path = new URL("../src/schema.ts", import.meta.url);
const body = readFileSync(path, "utf8").replace(/^\/\*\*[\s\S]*?\*\/\n+/, "");
writeFileSync(
  path,
  "/**\n * Generated from docs/api/openapi.json by `pnpm --filter @school/api-client generate`.\n" +
    " * Do not edit: test/schema.test.ts fails when this file is behind the API.\n */\n\n" +
    body,
);
