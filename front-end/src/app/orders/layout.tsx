import type { Metadata } from "next";
import { buildNoIndexMetadata } from "@/lib/seo";

export const metadata: Metadata = buildNoIndexMetadata(
  "Orders Management",
  "Private Vision Craft orders, quotations and invoicing console."
);

export default function OrdersLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
