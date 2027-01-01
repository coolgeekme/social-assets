import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "VisionKinetix Lab", short_name: "VK Lab", description: "Training picked from your own game film.",
    start_url: "/feed", display: "standalone", background_color: "#0A0A0A", theme_color: "#0A0A0A", orientation: "portrait",
    icons: [{ src: "/icon-192.png", sizes: "192x192", type: "image/png" }, { src: "/icon-512.png", sizes: "512x512", type: "image/png" }, { src: "/icon-maskable.png", sizes: "512x512", type: "image/png", purpose: "maskable" }],
  };
}
