import type { Metadata } from "next";
import { AccountView } from "@/features/account/AccountView";

export const metadata: Metadata = { title: "Мои разборы — MyFace Style", robots: { index: false, follow: false } };

export default function AccountPage() {
  return <AccountView />;
}
