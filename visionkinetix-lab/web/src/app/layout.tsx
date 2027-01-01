import type { Metadata, Viewport } from "next";
import { PwaRegister } from "@/components/pwa";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "VisionKinetix Lab", template: "%s | VisionKinetix Lab" },
  description: "Training picked from your own game film.",
  appleWebApp: { capable: true, title: "VK Lab", statusBarStyle: "black-translucent" },
  robots: { index: false },
};
export const viewport: Viewport = { themeColor: "#0A0A0A", width: "device-width", initialScale: 1, viewportFit: "cover" };

export default function Root({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body>{children}<PwaRegister /></body></html>;
}
