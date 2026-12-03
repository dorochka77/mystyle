import type { Metadata } from "next";
import { AccountView } from "@/features/account/AccountView";

export const metadata: Metadata = { title: "Мои разборы — MyStyle" };

export default function AccountPage() {
  return <AccountView />;
}
