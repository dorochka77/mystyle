import type { Metadata } from "next";
import { AdminView } from "@/features/admin/AdminView";

export const metadata: Metadata = {
  title: "Админка — MyStyle",
  robots: { index: false, follow: false },
};

export default function AdminPage() {
  return <AdminView />;
}
