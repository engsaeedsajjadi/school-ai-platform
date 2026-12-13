import type { Metadata } from "next";
import type { ReactNode } from "react";

export const metadata: Metadata = { title: "یادگیری من | School AI Platform" };

export default function Layout({ children }: { children: ReactNode }) {
  return children;
}
