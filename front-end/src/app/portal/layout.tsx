import type { Metadata } from "next";
import { buildNoIndexMetadata } from "@/lib/seo";

export const metadata: Metadata = buildNoIndexMetadata(
  "Customer Portal",
  "Private Vision Craft customer portal for quotations, orders and invoices."
);

export default function PortalLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
