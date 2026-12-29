import type { Metadata } from "next";
import { JsonLd } from "@/components/seo/json-ld";
import { absoluteUrl, buildPageMetadata } from "@/lib/seo";

export const metadata: Metadata = buildPageMetadata({
  title: "3D Printing Instant Quote & STL Slicer",
  description:
    "Upload your STL 3D model for instant FDM 3D printing estimation in Sri Lanka. Choose PLA+, PETG, ABS or TPU filaments with 0.1mm or 0.2mm layer heights.",
  path: "/3d-printing",
  keywords: [
    "3D printing quote Sri Lanka",
    "STL slicer online",
    "FDM 3D printing estimator",
    "PLA+ PETG ABS TPU 3D printing",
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
      name: "3D Printing Slicer & Quote Tool",
      item: absoluteUrl("/3d-printing"),
    },
  ],
};

export default function Printing3DLayout({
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
