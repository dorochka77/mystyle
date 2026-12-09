import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { Analytics } from "@/features/analytics/Analytics";
import { FunnelBeacon } from "@/features/analytics/FunnelBeacon";
import "./globals.css";

export const metadata: Metadata = {
  title: "MyFace Style: разбор лица и стиля по одной фотографии",
  description: "Форма лица, цветотип, подходящие стрижки на вашем лице, оттенки волос и цвета одежды.",
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ru">
      <body className="min-h-dvh antialiased">
        {children}
        <Analytics />
        <FunnelBeacon />
      </body>
    </html>
  );
}
