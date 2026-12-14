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
  | "surfaceElevated"
  | "border"
  | "borderStrong"
  | "text"
  | "textMuted"
  | "primary"
  | "primaryStrong"
  | "primarySoft"
  | "onPrimary"
  | "brand"
  | "accent"
  | "success"
  | "successBg"
  | "warning"
  | "warningBg"
  | "danger"
  | "dangerBg"
  | "onDanger"
  | "info"
  | "infoBg"
  | "focus"
  | "sidebar"
  | "sidebarText"
  | "sidebarMuted"
  | "sidebarActive"
  | "overlay";

export type Palette = Record<ColorName, string>;

/** Premium Enterprise palette: navy and indigo brand, teal accent, status colors tuned for AA. */
export const light: Palette = {
  bg: "#f8fafc",
  surface: "#ffffff",
  surfaceMuted: "#f1f5f9",
  surfaceElevated: "#ffffff",
  border: "#e2e8f0",
  borderStrong: "#74839a",
  text: "#0f172a",
  textMuted: "#475569",
  primary: "#4f46e5",
  primaryStrong: "#4338ca",
  primarySoft: "#eef2ff",
  onPrimary: "#ffffff",
  brand: "#172554",
  accent: "#0f766e",
  success: "#15803d",
  successBg: "#f0fdf4",
  warning: "#b45309",
  warningBg: "#fffbeb",
  danger: "#b91c1c",
  dangerBg: "#fef2f2",
  onDanger: "#ffffff",
  info: "#1d4ed8",
  infoBg: "#eff6ff",
  focus: "#2563eb",
  sidebar: "#172554",
  sidebarText: "#e2e8f0",
  sidebarMuted: "#a5b4cf",
  sidebarActive: "#2a3a75",
  overlay: "#0f172a99",
};

export const dark: Palette = {
  bg: "#0b1220",
  surface: "#111c2e",
  surfaceMuted: "#17243a",
  surfaceElevated: "#1c2b45",
  border: "#263449",
  borderStrong: "#6b7f9e",
  text: "#e2e8f0",
  textMuted: "#9aa8bd",
  primary: "#818cf8",
  primaryStrong: "#a5b4fc",
  primarySoft: "#1e2250",
  onPrimary: "#0b1220",
  brand: "#c7d2fe",
  accent: "#2dd4bf",
  success: "#4ade80",
  successBg: "#0f2a1c",
  warning: "#fbbf24",
  warningBg: "#2d2208",
  danger: "#f87171",
  dangerBg: "#3a1517",
  onDanger: "#0b1220",
  info: "#60a5fa",
  infoBg: "#10223f",
  focus: "#93c5fd",
  sidebar: "#0e1830",
  sidebarText: "#e2e8f0",
  sidebarMuted: "#9aa8bd",
  sidebarActive: "#1e2d52",
  overlay: "#000000b3",
};

export const radius = { sm: 6, md: 10, lg: 16, xl: 20 } as const;
export const space = { xs: 4, sm: 8, md: 12, lg: 16, xl: 24, xxl: 32 } as const;
/** Minimum touch target (WCAG 2.5.5 / platform guidelines). */
export const touchTarget = 44;
export const motion = { fastMs: 120, baseMs: 200, slowMs: 320 } as const;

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
