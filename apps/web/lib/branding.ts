// Branding of the organization and of each school (REM-010, spec v2 §5.2 and §11.1).
// The API keeps one row for the organization and one per school; a school's own values win
// over the organization's, field by field. The page turns the one primary color into light and
// dark tokens that keep text readable (WCAG AA, 4.5:1).

import { request } from "./api";

export type BrandingRow = { display_name: string | null; primary_color: string | null; logo_url: string | null };
export type Branding = {
  tenant_id: string;
  school_id: string | null;
  display_name: string;
  primary_color: string | null;
  on_primary: string | null;
  logo_url: string | null;
  own: BrandingRow;
};
export type BrandingInput = { display_name?: string | null; primary_color?: string | null };

const enc = encodeURIComponent;
const T = (tid: string) => `/tenants/${enc(tid)}`;
const level = (tid: string, sid: string | null) => (sid ? `${T(tid)}/schools/${enc(sid)}` : T(tid));

export const branding = {
  get: (tid: string, sid: string | null = null) =>
    request<Branding>(`${T(tid)}/branding${sid ? `?school_id=${enc(sid)}` : ""}`),
  update: (tid: string, sid: string | null, body: BrandingInput) =>
    request<Branding>(`${level(tid, sid)}/branding`, { method: "PATCH", body: JSON.stringify(body) }),
  setLogo: (tid: string, sid: string | null, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return request<Branding>(`${level(tid, sid)}/branding/logo`, { method: "POST", body: form });
  },
  removeLogo: (tid: string, sid: string | null) =>
    request<Branding>(`${level(tid, sid)}/branding/logo`, { method: "DELETE" }),
};

// --- Color math (WCAG 2.2 relative luminance) -------------------------------------------------

export const MIN_CONTRAST = 4.5;
const DARK_SURFACE = "#1a211f"; // --color-surface in dark mode (globals.css)
const LIGHT_SURFACE = "#ffffff";

function rgb(hex: string): [number, number, number] {
  const at = (i: number) => parseInt(hex.slice(i, i + 2), 16);
  return [at(1), at(3), at(5)];
}

function hex([r, g, b]: [number, number, number]): string {
  return `#${[r, g, b].map((v) => Math.round(Math.min(255, Math.max(0, v))).toString(16).padStart(2, "0")).join("")}`;
}

function luminance(color: string): number {
  const channel = (v: number) => {
    const c = v / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  const [r, g, b] = rgb(color);
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

export function contrast(a: string, b: string): number {
  const la = luminance(a);
  const lb = luminance(b);
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05);
}

export const isHexColor = (v: string) => /^#[0-9a-fA-F]{6}$/.test(v);

/** Mix `color` toward `toward` by `t` (0..1). */
function mix(color: string, toward: string, t: number): string {
  const [r1, g1, b1] = rgb(color);
  const [r2, g2, b2] = rgb(toward);
  return hex([r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t]);
}

export type Palette = {
  primary: string;
  strong: string;
  onPrimary: string;
  darkPrimary: string;
  darkStrong: string;
  darkOnPrimary: string;
};

/**
 * Light tokens use the brand color with white text (the API only accepts colors that pass
 * 4.5:1 against white). Dark tokens lighten it until it reads on the dark surface, and pick
 * the text color on it that reads best.
 */
export function palette(color: string): Palette {
  const primary = color.toLowerCase();
  let darkPrimary = primary;
  for (let t = 0.05; contrast(darkPrimary, DARK_SURFACE) < MIN_CONTRAST && t <= 1; t += 0.05) {
    darkPrimary = mix(primary, LIGHT_SURFACE, t);
  }
  const darkOnPrimary = contrast(darkPrimary, "#08211e") >= contrast(darkPrimary, "#ffffff") ? "#08211e" : "#ffffff";
  return {
    primary,
    strong: mix(primary, "#000000", 0.2),
    onPrimary: "#ffffff",
    darkPrimary,
    darkStrong: mix(darkPrimary, LIGHT_SURFACE, 0.25),
    darkOnPrimary,
  };
}

/** CSS custom properties for a `.branded` wrapper (globals.css maps them per theme). */
export function brandStyle(color: string | null): Record<string, string> | undefined {
  if (!color || !isHexColor(color)) return undefined;
  const p = palette(color);
  return {
    "--brand-primary": p.primary,
    "--brand-primary-strong": p.strong,
    "--brand-on-primary": p.onPrimary,
    "--brand-dark-primary": p.darkPrimary,
    "--brand-dark-primary-strong": p.darkStrong,
    "--brand-dark-on-primary": p.darkOnPrimary,
  };
}
