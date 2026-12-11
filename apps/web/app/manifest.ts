import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "پلتفرم هوشمند مدرسه",
    short_name: "مدرسه",
    description: "School AI Platform",
    lang: "fa",
    dir: "rtl",
    start_url: "/learn",
    scope: "/",
    display: "standalone",
    background_color: "#ffffff",
    theme_color: "#1d4ed8",
    icons: [{ src: "/icon.svg", sizes: "any", type: "image/svg+xml", purpose: "any" }],
  };
}
