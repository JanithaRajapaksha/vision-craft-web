import type { Metadata } from "next";
import { buildNoIndexMetadata } from "@/lib/seo";

export const metadata: Metadata = buildNoIndexMetadata(
  "Account Settings",
  "Private Vision Craft user account settings."
);

export default function AccountLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
