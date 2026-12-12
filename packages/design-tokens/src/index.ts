/**
 * One design system for every client. The web app's CSS variables in apps/web/app/globals.css
 * are the source; test/tokens.test.ts fails when these values drift from them.
 *
 * Colours meet WCAG AA contrast for body text on their backgrounds in both themes
 * (test/tokens.test.ts checks the pairs that carry text).
 */

export type ColorName =
  | "bg"
  | "surface"
  | "surfaceMuted"
  | "border"
  | "text"
  | "textMuted"
  | "primary"
  | "primaryStrong"
  | "onPrimary"
  | "accent"
  | "success"
  | "danger"
  | "dangerBg"
  | "focus";

export type Palette = Record<ColorName, string>;

export const light: Palette = {
  bg: "#f6f5f1",
  surface: "#ffffff",
  surfaceMuted: "#efede6",
  border: "#dcd8cc",
  text: "#1d2422",
  textMuted: "#56605c",
  primary: "#0f5f58",
  primaryStrong: "#0a4540",
  onPrimary: "#ffffff",
  accent: "#b4532a",
  success: "#1f7a43",
  danger: "#b3261e",
  dangerBg: "#fbeceb",
  focus: "#2f6fdf",
};

export const dark: Palette = {
  bg: "#111614",
  surface: "#1a211f",
  surfaceMuted: "#222b28",
  border: "#33403c",
  text: "#e8ece9",
  textMuted: "#a3aeaa",
  primary: "#5cc0b4",
  primaryStrong: "#82d6cb",
  onPrimary: "#08211e",
  accent: "#e5895f",
  success: "#6fcf97",
  danger: "#f2a19b",
  dangerBg: "#3a1d1b",
  focus: "#8ab4ff",
};

export const radius = { sm: 6, md: 10, lg: 16 } as const;
export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 } as const;
/** Minimum touch target (WCAG 2.5.5 / platform guidelines). */
export const touchTarget = 44;
export const motion = { fastMs: 120 } as const;

/** Vazirmatn: a Persian typeface with Latin and Persian digits (SIL OFL 1.1). */
export const font = {
  family: "Vazirmatn",
  size: { caption: 13, body: 16, title: 20, heading: 24 },
  lineHeight: 1.6,
} as const;

export type Scheme = "light" | "dark";
export const palette = (scheme: Scheme): Palette => (scheme === "dark" ? dark : light);

/** CSS variable name on the web for a token, e.g. surfaceMuted → --color-surface-muted. */
export const cssVar = (name: ColorName): string => `--color-${name.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`;

function channel(hex: string, i: number): number {
  const v = parseInt(hex.slice(1 + 2 * i, 3 + 2 * i), 16) / 255;
  return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
}

/** WCAG 2.x contrast ratio between two #rrggbb colours. */
export function contrast(a: string, b: string): number {
  const lum = (h: string) => 0.2126 * channel(h, 0) + 0.7152 * channel(h, 1) + 0.0722 * channel(h, 2);
  const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x) as [number, number];
  return (hi + 0.05) / (lo + 0.05);
}
