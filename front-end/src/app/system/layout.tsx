import type { Metadata } from "next";
import { buildNoIndexMetadata } from "@/lib/seo";

export const metadata: Metadata = buildNoIndexMetadata(
  "System Telemetry",
  "Private Vision Craft system monitoring dashboard."
);

export default function SystemLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return children;
}
