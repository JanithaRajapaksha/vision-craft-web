import type { Metadata } from "next";
import { ServicePageView } from "@/components/seo/service-page-view";
import { buildPageMetadata } from "@/lib/seo";
import { SERVICE_PAGES } from "@/lib/services-data";

const service = SERVICE_PAGES["3d-printing"];

export const metadata: Metadata = buildPageMetadata({
  title: service.metaTitle,
  description: service.metaDescription,
  path: service.path,
  keywords: service.keywords,
});

export default function ThreeDPrintingServicePage() {
  return <ServicePageView service={service} />;
}
