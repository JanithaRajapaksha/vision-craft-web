import type { Metadata } from "next";
import { JsonLd } from "@/components/seo/json-ld";
import { absoluteUrl, buildPageMetadata } from "@/lib/seo";

export const metadata: Metadata = buildPageMetadata({
  title: "PCB Printing, Gerber Viewer & Quote Tool",
  description:
    "Upload your Gerber ZIP package to preview copper layers and drill files in 3D and request a single-sided PCB printing quote in Sri Lanka.",
  path: "/pcb-printing",
  keywords: [
    "PCB printing Sri Lanka",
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
      name: "PCB Printing",
      item: absoluteUrl("/pcb-printing"),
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
