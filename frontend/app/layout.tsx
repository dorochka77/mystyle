import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { Analytics } from "@/features/analytics/Analytics";
import { FunnelBeacon } from "@/features/analytics/FunnelBeacon";
import { PromoBeacon } from "@/features/analytics/PromoBeacon";
import { RefBeacon } from "@/features/analytics/RefBeacon";
import { SITE_DESCRIPTION, SITE_NAME, SITE_TITLE, SITE_URL } from "@/shared/seo";
import "./globals.css";

const yandexVerification = process.env.NEXT_PUBLIC_YANDEX_VERIFICATION;
const googleVerification = process.env.NEXT_PUBLIC_GOOGLE_VERIFICATION;

const verification: Metadata["verification"] =
  yandexVerification || googleVerification
    ? {
        ...(yandexVerification ? { yandex: yandexVerification } : {}),
        ...(googleVerification ? { google: googleVerification } : {}),
      }
    : undefined;

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: SITE_TITLE,
  description: SITE_DESCRIPTION,
  applicationName: SITE_NAME,
  alternates: { canonical: "/" },
  ...(verification ? { verification } : {}),
  openGraph: {
    type: "website",
    locale: "ru_RU",
    url: "/",
    siteName: SITE_NAME,
    title: SITE_TITLE,
    description: SITE_DESCRIPTION,
    images: [{ url: "/og.png", width: 1200, height: 630, alt: "MyFace Style: разбор лица и стиля по фото" }],
  },
  twitter: { card: "summary_large_image", title: SITE_TITLE, description: SITE_DESCRIPTION, images: ["/og.png"] },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ru">
      <body className="min-h-dvh antialiased">
        {children}
        <Analytics />
        <FunnelBeacon />
        <RefBeacon />
        <PromoBeacon />
      </body>
    </html>
  );
}
