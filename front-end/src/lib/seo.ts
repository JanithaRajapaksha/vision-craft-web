import type { Metadata } from "next";

export const SITE_URL = "https://visioncraft.web.lk";
export const SITE_NAME = "Vision Craft";
export const DEFAULT_OG_IMAGE = "/og-image.png";
export const DEFAULT_OG_IMAGE_ALT =
  "Vision Craft – 3D Printing, PCB Design & Engineering Solutions in Sri Lanka";

export const DEFAULT_TITLE =
  "3D Printing & PCB Design Services in Sri Lanka | Vision Craft";
export const DEFAULT_DESCRIPTION =
  "Vision Craft provides 3D printing, CAD modelling, PCB design, prototyping and custom engineering solutions in Sri Lanka. Bring your ideas to life.";

export const CONTACT_EMAIL = "vcgraphicsofficial@gmail.com";
export const CONTACT_PHONE_DISPLAY = "+94 75 433 9117";
export const CONTACT_PHONE_E164 = "+94754339117";
export const WHATSAPP_URL = "https://wa.me/94754339117";
export const FACEBOOK_URL =
  "https://www.facebook.com/profile.php?id=61568434089038";

export const SITE_LOCATIONS = [
  {
    name: "Wadduwa",
    regionLabel: "Kalutara District Workshop",
    address: "Thilina, Pothupitiya North, Palawatta Road, Wadduwa.",
    phoneDisplay: "+94 75 433 9117",
    phoneRaw: "94754339117",
    whatsappText: "Hi! I'd like to visit your Wadduwa location",
    details: [
      { icon: "clock" as const, text: "Mon - Sun: 9:00 AM - 6:00 PM" },
      { icon: "truck" as const, text: "Local pickup & island-wide drop-off" },
    ],
  },
  {
    name: "Rathmalana",
    regionLabel: "Colombo District Hub",
    address: "47B, Kandawala Rd, Rathmalana, Western Province.",
    phoneDisplay: "+94 71 722 9083",
    phoneRaw: "94717229083",
    whatsappText: "Hi! I'd like to visit your Rathmalana location",
    mapEmbedUrl:
      "https://www.google.com/maps/embed?pb=!1m18!1m12!1m3!1d3961.63330523647!2d79.88163777499543!3d6.814377693183299!2m3!1f0!2f0!3f0!3m2!1i1024!2i768!4f13.1!3m3!1m2!1s0x3ae25ad2cab85325%3A0x7d64f8d86531c03e!2s47b%20Kandawala%20Road%2C%20Dehiwala-Mount%20Lavinia!5e0!3m2!1sen!2slk!4v1798521514690!5m2!1sen!2slk",
  },
  {
    name: "Galle",
    regionLabel: "Southern Province Hub",
    address: "384, 185 Wakwella Rd, Galle, Southern Province.",
    phoneDisplay: "+94 75 258 5027",
    phoneRaw: "94752585027",
    whatsappText: "Hi! I'd like to contact your Galle location",
    details: [
      { icon: "clock" as const, text: "Mon - Sun: 9:00 AM - 6:00 PM" },
      { icon: "truck" as const, text: "Southern express courier collection" },
    ],
  },
];

export function absoluteUrl(path = "/"): string {
  if (!path || path === "/") {
    return SITE_URL;
  }
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${SITE_URL}${normalized.replace(/\/+$/, "")}`;
}

interface PageMetadataOptions {
  title: string;
  description: string;
  path: string;
  keywords?: string[];
  absoluteTitle?: boolean;
  index?: boolean;
  follow?: boolean;
  ogImage?: string;
  ogImageAlt?: string;
}

export function buildPageMetadata({
  title,
  description,
  path,
  keywords,
  absoluteTitle = false,
  index = true,
  follow = true,
  ogImage = DEFAULT_OG_IMAGE,
  ogImageAlt = DEFAULT_OG_IMAGE_ALT,
}: PageMetadataOptions): Metadata {
  const canonical = absoluteUrl(path);
  const fullTitle =
    absoluteTitle || title.includes(SITE_NAME)
      ? title
      : `${title} | ${SITE_NAME}`;

  return {
    title: absoluteTitle ? { absolute: title } : title,
    description,
    ...(keywords && keywords.length > 0 ? { keywords } : {}),
    alternates: {
      canonical,
    },
    robots: {
      index,
      follow,
      googleBot: {
        index,
        follow,
        "max-image-preview": index ? "large" : "none",
        "max-snippet": index ? -1 : 0,
        "max-video-preview": index ? -1 : 0,
      },
    },
    openGraph: {
      title: fullTitle,
      description,
      url: canonical,
      siteName: SITE_NAME,
      locale: "en_LK",
      type: "website",
      images: [
        {
          url: ogImage,
          width: 1200,
          height: 630,
          alt: ogImageAlt,
        },
      ],
    },
    twitter: {
      card: "summary_large_image",
      title: fullTitle,
      description,
      images: [ogImage],
    },
  };
}

export function buildNoIndexMetadata(title: string, description: string): Metadata {
  return {
    title,
    description,
    robots: {
      index: false,
      follow: false,
      nocache: true,
      googleBot: {
        index: false,
        follow: false,
        noimageindex: true,
      },
    },
  };
}
