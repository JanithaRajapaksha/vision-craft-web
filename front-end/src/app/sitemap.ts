import type { MetadataRoute } from "next";
import { absoluteUrl } from "@/lib/seo";
import { SERVICE_LIST } from "@/lib/services-data";

export default function sitemap(): MetadataRoute.Sitemap {
  const staticRoutes: MetadataRoute.Sitemap = [
    {
      url: absoluteUrl("/"),
      changeFrequency: "weekly",
      priority: 1.0,
    },
    {
      url: absoluteUrl("/services"),
      changeFrequency: "weekly",
      priority: 0.95,
    },
    ...SERVICE_LIST.map((service) => ({
      url: absoluteUrl(service.path),
      changeFrequency: "monthly" as const,
      priority: 0.9,
    })),
    {
      url: absoluteUrl("/3d-printing"),
      changeFrequency: "weekly",
      priority: 0.85,
    },
    {
      url: absoluteUrl("/pcb-printing"),
      changeFrequency: "weekly",
      priority: 0.85,
    },
    {
      url: absoluteUrl("/contact"),
      changeFrequency: "monthly",
      priority: 0.8,
    },
  ];

  return staticRoutes;
}
