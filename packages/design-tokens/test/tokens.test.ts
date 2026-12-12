import { readFileSync } from "node:fs";
import path from "node:path";

import { describe, expect, it } from "vitest";

import { contrast, cssVar, dark, light, radius, type ColorName, type Palette } from "../src";

const css = readFileSync(path.resolve(import.meta.dirname, "../../../apps/web/app/globals.css"), "utf8");

function block(selector: string): Record<string, string> {
  const start = css.indexOf(`${selector} {`);
  expect(start, selector).toBeGreaterThanOrEqual(0);
  const body = css.slice(start, css.indexOf("}", start));
  return Object.fromEntries([...body.matchAll(/(--[a-z-]+):\s*([^;]+);/g)].map((m) => [m[1]!, m[2]!.trim()]));
}

describe("tokens follow the web app's CSS variables", () => {
  it.each([
    ["light", ":root", light],
    ["dark", ':root[data-theme="dark"]', dark],
  ] as [string, string, Palette][])("%s", (_name, selector, palette) => {
    const vars = block(selector);
    for (const name of Object.keys(palette) as ColorName[]) expect(vars[cssVar(name)], name).toBe(palette[name]);
    // Every colour variable on the web has a token here.
    const colours = Object.keys(vars).filter((k) => k.startsWith("--color-"));
    expect(colours.sort()).toEqual((Object.keys(palette) as ColorName[]).map(cssVar).sort());
  });

  it("radii", () => {
    const vars = block(":root");
    expect(vars["--radius-sm"]).toBe(`${radius.sm}px`);
    expect(vars["--radius-md"]).toBe(`${radius.md}px`);
    expect(vars["--radius-lg"]).toBe(`${radius.lg}px`);
  });
});

describe("text stays readable (WCAG AA)", () => {
  it.each([
    ["light", light],
    ["dark", dark],
  ] as [string, Palette][])("%s", (_name, p) => {
    for (const bg of [p.bg, p.surface, p.surfaceMuted]) {
      expect(contrast(p.text, bg)).toBeGreaterThanOrEqual(4.5);
      expect(contrast(p.textMuted, bg)).toBeGreaterThanOrEqual(4.5);
    }
    expect(contrast(p.onPrimary, p.primary)).toBeGreaterThanOrEqual(4.5);
    expect(contrast(p.danger, p.dangerBg)).toBeGreaterThanOrEqual(4.5);
    expect(contrast(p.primary, p.surface)).toBeGreaterThanOrEqual(3); // links and controls
  });
});
