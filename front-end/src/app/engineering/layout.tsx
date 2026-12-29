import type { Metadata } from "next";
import { JsonLd } from "@/components/seo/json-ld";
import { absoluteUrl, buildPageMetadata } from "@/lib/seo";

export const metadata: Metadata = buildPageMetadata({
  title: "PCB Gerber Viewer & Single-Sided PCB Quote Tool",
  description:
    "Upload your Gerber ZIP package to preview copper layers and drill files in 3D and request a single-sided PCB fabrication quote in Sri Lanka.",
  path: "/engineering",
  keywords: [
    "PCB Gerber viewer",
    "PCB prototyping Sri Lanka",
    "single-sided PCB fabrication",
    "PCB quote Sri Lanka",
  ],
});

const breadcrumbJsonLd = {
  "@context": "https://schema.org",
  "@type": "BreadcrumbList",
  itemListElement: [
    {
      "@type": "ListItem",
      position: 1,
      name: "Home",
      item: absoluteUrl("/"),
    },
    {
      "@type": "ListItem",
      position: 2,
      name: "PCB Gerber Viewer & Quote Tool",
      item: absoluteUrl("/engineering"),
    },
  ],
};

export default function EngineeringLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <>
      <JsonLd data={breadcrumbJsonLd} />
      {children}
    </>
  );
}
