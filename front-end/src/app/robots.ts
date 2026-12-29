import type { MetadataRoute } from "next";
import { SITE_URL } from "@/lib/seo";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: [
      {
        userAgent: "*",
        allow: [
          "/",
          "/services/",
          "/3d-printing",
          "/pcb-printing",
        ],
        disallow: [
          "/admin",
          "/admin/",
          "/portal",
          "/portal/",
          "/orders",
          "/orders/",
          "/account",
          "/account/",
          "/system",
          "/system/",
          "/login",
          "/register",
          "/api/",
        ],
      },
    ],
    sitemap: `${SITE_URL}/sitemap.xml`,
    host: SITE_URL,
  };
}
