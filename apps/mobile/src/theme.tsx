import { font, palette, radius, space, touchTarget, type Palette, type Scheme } from "@school/design-tokens";
import { createContext, useContext, type ReactNode } from "react";
import { useColorScheme } from "react-native";

export type Theme = {
  scheme: Scheme;
  c: Palette;
  radius: typeof radius;
  space: typeof space;
  touchTarget: number;
  font: { regular: string; bold: string; size: typeof font.size; lineHeight: number };
};

export const FONTS = { regular: "Vazirmatn_400Regular", bold: "Vazirmatn_700Bold" } as const;

export function makeTheme(scheme: Scheme): Theme {
  return {
    scheme,
    c: palette(scheme),
    radius,
    space,
    touchTarget,
    font: { ...FONTS, size: font.size, lineHeight: font.lineHeight },
  };
}

const ThemeContext = createContext<Theme>(makeTheme("light"));

export function ThemeProvider({ pref, children }: { pref: "system" | "light" | "dark"; children: ReactNode }) {
  const system = useColorScheme();
  const scheme: Scheme = pref === "system" ? (system === "dark" ? "dark" : "light") : pref;
  return <ThemeContext.Provider value={makeTheme(scheme)}>{children}</ThemeContext.Provider>;
}

export const useTheme = (): Theme => useContext(ThemeContext);
