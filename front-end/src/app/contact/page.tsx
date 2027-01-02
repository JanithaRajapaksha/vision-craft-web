import type { Metadata } from "next";
import Link from "next/link";
import {
  Mail,
  Phone,
  MapPin,
  Clock,
  Truck,
  ExternalLink,
  ChevronRight,
  Layers,
  Cpu,
  Box,
  Wrench,
  MessageSquare,
  ArrowRight,
  Sparkles,
} from "lucide-react";
import { PublicHeader } from "@/components/layout/public-header";
import {
  FloatingWhatsAppButton,
  PublicFooter,
} from "@/components/layout/public-footer";
import { JsonLd } from "@/components/seo/json-ld";
import { ContactInquiryForm } from "@/components/contact/contact-inquiry-form";
import {
  CONTACT_EMAIL,
  CONTACT_PHONE_DISPLAY,
  CONTACT_PHONE_E164,
  FACEBOOK_URL,
  SITE_LOCATIONS,
  SITE_NAME,
  SITE_URL,
  WHATSAPP_URL,
  absoluteUrl,
  buildPageMetadata,
} from "@/lib/seo";

const CONTACT_DESCRIPTION =
  "Contact Vision Craft in Sri Lanka for FDM 3D printing, PCB design and prototyping, 3D CAD modelling, and custom engineering projects. Reach our hubs in Wadduwa, Rathmalana, and Galle.";

export const metadata: Metadata = buildPageMetadata({
  title: "Contact Vision Craft | 3D Printing & Engineering Services",
  description: CONTACT_DESCRIPTION,
  path: "/contact",
  absoluteTitle: true,
  keywords: [
    "contact Vision Craft",
    "3D printing Sri Lanka contact",
    "PCB prototyping Sri Lanka quote",
    "3D CAD modelling Sri Lanka",
    "engineering project inquiry Sri Lanka",
    "Vision Craft Wadduwa Rathmalana Galle",
  ],
});

const SERVICE_QUICK_LINKS = [
  {
    title: "3D Printing Services",
    description:
      "Functional FDM prototypes and enclosures in PLA+, PETG, ABS, and TPU.",
    href: "/services/3d-printing",
    icon: Layers,
    accent: "text-blue-400",
  },
  {
    title: "3D CAD Design & Modelling",
    description:
      "Parametric CAD modelling, reverse engineering, and print-ready mesh optimization.",
    href: "/services/3d-design",
    icon: Box,
    accent: "text-indigo-400",
  },
  {
    title: "PCB Design & Prototyping",
    description:
      "Single-sided CNC copper-clad isolation routing, drilling, and Gerber verification.",
    href: "/services/pcb-design",
    icon: Cpu,
    accent: "text-emerald-400",
  },
  {
    title: "Engineering Projects & IoT",
    description:
      "End-to-end robotics, embedded systems, sensor integration, and custom enclosures.",
    href: "/services/engineering-projects",
    icon: Wrench,
    accent: "text-sky-400",
  },
];

const contactJsonLd = [
  {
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
        name: "Contact Us",
        item: absoluteUrl("/contact"),
      },
    ],
  },
  {
    "@context": "https://schema.org",
    "@type": "ContactPage",
    name: "Contact Vision Craft | 3D Printing & Engineering Services",
    description: CONTACT_DESCRIPTION,
    url: absoluteUrl("/contact"),
    mainEntity: {
      "@type": "Organization",
      name: SITE_NAME,
      url: SITE_URL,
      email: CONTACT_EMAIL,
      telephone: CONTACT_PHONE_E164,
      sameAs: [FACEBOOK_URL],
      areaServed: {
        "@type": "Country",
        name: "Sri Lanka",
      },
      contactPoint: {
        "@type": "ContactPoint",
        telephone: CONTACT_PHONE_E164,
        email: CONTACT_EMAIL,
        contactType: "customer service",
        areaServed: "LK",
        availableLanguage: ["English", "Sinhala"],
      },
    },
  },
];

export default function ContactPage() {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans selection:bg-blue-600 selection:text-white">
      <JsonLd data={contactJsonLd} />
      <FloatingWhatsAppButton />
      <PublicHeader />

      <main className="flex-1">
        {/* A. Page Introduction & Breadcrumb */}
        <section className="relative overflow-hidden pt-10 pb-14 md:pt-14 md:pb-16 border-b border-slate-800/80">
          <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[650px] h-[340px] bg-blue-600/15 blur-[140px] rounded-full pointer-events-none" />
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 relative z-10">
            <nav aria-label="Breadcrumb" className="mb-6">
              <ol className="flex flex-wrap items-center gap-1.5 text-xs text-slate-400">
                <li>
                  <Link href="/" className="hover:text-white transition">
                    Home
                  </Link>
                </li>
                <li aria-hidden="true">
                  <ChevronRight className="w-3.5 h-3.5 text-slate-600" />
                </li>
                <li className="text-slate-200 font-medium" aria-current="page">
                  Contact Us
                </li>
              </ol>
            </nav>

            <div className="max-w-3xl">
              <div className="inline-flex items-center space-x-2 px-3 py-1 rounded-full bg-blue-500/10 border border-blue-500/30 text-blue-400 text-xs font-semibold mb-4">
                <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
                <span>3D Printing • PCB Prototyping • Engineering Support</span>
              </div>

              <h1 className="text-3xl sm:text-4xl md:text-5xl font-black tracking-tight text-white leading-tight">
                Let&apos;s Build Something Together
              </h1>

              <p className="mt-4 text-sm sm:text-base text-slate-300 leading-relaxed max-w-2xl">
                Contact Vision Craft for FDM 3D printing, single-sided PCB design and
                prototyping, 3D CAD modelling, and custom engineering projects across
                Sri Lanka. Whether you have finished production files or an early
                concept, our team is ready to help.
              </p>
            </div>
          </div>
        </section>

        {/* B & C. Inquiry Form + Direct Contact Information */}
        <section className="py-14 md:py-16">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-8 items-start">
              {/* Inquiry Form */}
              <div className="lg:col-span-7">
                <ContactInquiryForm />
              </div>

              {/* Direct Contact Channels & Custom Project Guidance */}
              <div className="lg:col-span-5 space-y-6">
                <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-5">
                  <div>
                    <span className="text-xs font-bold uppercase tracking-wider text-blue-400 block mb-1">
                      Direct Channels
                    </span>
                    <h2 className="text-lg font-extrabold text-white">
                      Contact Information
                    </h2>
                    <p className="text-xs text-slate-400 mt-1">
                      Reach our engineering and production coordinators directly via
                      email, phone, WhatsApp, or Facebook.
                    </p>
                  </div>

                  <div className="space-y-3">
                    <a
                      href={`mailto:${CONTACT_EMAIL}`}
                      className="flex items-start space-x-3 p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 hover:border-blue-500/50 transition group"
                    >
                      <Mail
                        className="w-5 h-5 text-blue-400 shrink-0 mt-0.5"
                        aria-hidden="true"
                      />
                      <div className="min-w-0">
                        <span className="text-xs font-bold text-white block">
                          Email
                        </span>
                        <span className="text-xs text-blue-400 group-hover:underline break-all">
                          {CONTACT_EMAIL}
                        </span>
                      </div>
                    </a>

                    <div className="flex items-start space-x-3 p-3.5 rounded-xl bg-slate-950/70 border border-slate-800">
                      <Phone
                        className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5"
                        aria-hidden="true"
                      />
                      <div className="min-w-0 flex-1">
                        <span className="text-xs font-bold text-white block">
                          Telephone &amp; WhatsApp Hotline
                        </span>
                        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mt-0.5">
                          <a
                            href={`tel:${CONTACT_PHONE_E164}`}
                            className="text-xs font-mono text-slate-200 hover:text-white hover:underline"
                          >
                            {CONTACT_PHONE_DISPLAY}
                          </a>
                          <span className="text-slate-600" aria-hidden="true">
                            •
                          </span>
                          <a
                            href={`${WHATSAPP_URL}?text=${encodeURIComponent(
                              "Hi Vision Craft! I'd like to discuss a project."
                            )}`}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-xs font-semibold text-emerald-400 hover:underline inline-flex items-center space-x-1"
                          >
                            <MessageSquare className="w-3 h-3" aria-hidden="true" />
                            <span>Chat on WhatsApp</span>
                          </a>
                        </div>
                      </div>
                    </div>

                    <a
                      href={FACEBOOK_URL}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="flex items-start space-x-3 p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 hover:border-indigo-500/50 transition group"
                    >
                      <ExternalLink
                        className="w-5 h-5 text-indigo-400 shrink-0 mt-0.5"
                        aria-hidden="true"
                      />
                      <div className="min-w-0">
                        <span className="text-xs font-bold text-white block">
                          Facebook
                        </span>
                        <span className="text-xs text-indigo-400 group-hover:underline">
                          Vision Craft Official Page
                        </span>
                      </div>
                    </a>
                  </div>
                </div>

                {/* D1. Custom Projects Encouragement */}
                <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 space-y-3">
                  <span className="text-xs font-bold uppercase tracking-wider text-emerald-400 block">
                    Custom Projects Welcome
                  </span>
                  <h2 className="text-lg font-extrabold text-white">
                    Have a Custom Engineering Idea?
                  </h2>
                  <p className="text-xs text-slate-300 leading-relaxed">
                    You do not need a finished CAD model or schematic to start a
                    conversation. Tell us what you are building—from university
                    robotics builds and IoT sensor housings to custom replacement
                    brackets and small-batch enclosures.
                  </p>
                  <ul className="space-y-1.5 text-xs text-slate-400 pt-1">
                    <li>• Share rough dimensions, reference sketches, or photos</li>
                    <li>• Tell us your operating environment (indoor, outdoor, heat)</li>
                    <li>• Pick up in Wadduwa, Rathmalana, or Galle, or arrange courier delivery island-wide</li>
                  </ul>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* B2. Physical Hubs Across Sri Lanka */}
        <section className="py-14 bg-slate-900/40 border-t border-slate-800/80">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="max-w-2xl mb-10">
              <span className="text-xs font-bold uppercase tracking-wider text-blue-400 block mb-1.5">
                Workshop &amp; Pickup Hubs
              </span>
              <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
                Our Locations Across Sri Lanka
              </h2>
              <p className="text-xs sm:text-sm text-slate-400 mt-1.5">
                Coordinate local pickup, drop-off, or regional inquiries with any of our
                three hubs.
              </p>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {SITE_LOCATIONS.map((loc) => (
                <div
                  key={loc.name}
                  className="bg-slate-900 border border-slate-800 rounded-2xl p-6 flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-center space-x-2 text-slate-400 text-xs font-bold uppercase tracking-wider mb-2">
                      <MapPin className="w-4 h-4 text-blue-400" aria-hidden="true" />
                      <span>{loc.regionLabel}</span>
                    </div>
                    <h3 className="text-lg font-extrabold text-white mb-1.5">
                      {loc.name}
                    </h3>
                    <p className="text-xs text-slate-300 leading-relaxed mb-4">
                      {loc.address}
                    </p>

                    {loc.details && (
                      <div className="space-y-2 bg-slate-950/70 p-3.5 rounded-xl border border-slate-800/80 mb-5 text-xs text-slate-400">
                        {loc.details.map((detail) => (
                          <div
                            key={detail.text}
                            className="flex items-center space-x-2"
                          >
                            {detail.icon === "clock" ? (
                              <Clock
                                className="w-4 h-4 text-blue-400 shrink-0"
                                aria-hidden="true"
                              />
                            ) : (
                              <Truck
                                className="w-4 h-4 text-emerald-400 shrink-0"
                                aria-hidden="true"
                              />
                            )}
                            <span>{detail.text}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <a
                      href={`https://wa.me/${loc.phoneRaw}?text=${encodeURIComponent(
                        loc.whatsappText
                      )}`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="flex-1 py-2.5 px-3 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl text-xs font-semibold transition flex items-center justify-center space-x-2"
                    >
                      <Phone className="w-3.5 h-3.5" aria-hidden="true" />
                      <span>{loc.phoneDisplay} (WhatsApp)</span>
                    </a>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* D2. Relevant Service Links */}
        <section className="py-14 border-t border-slate-800/80">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-8">
              <div>
                <span className="text-xs font-bold uppercase tracking-wider text-blue-400 block mb-1.5">
                  Engineering Capabilities
                </span>
                <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
                  Explore Our Services
                </h2>
              </div>
              <Link
                href="/services"
                className="text-xs font-semibold text-blue-400 hover:text-blue-300 inline-flex items-center space-x-1"
              >
                <span>View All Services</span>
                <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
              </Link>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
              {SERVICE_QUICK_LINKS.map((svc) => {
                const Icon = svc.icon;
                return (
                  <Link
                    key={svc.href}
                    href={svc.href}
                    className="bg-slate-900 border border-slate-800 hover:border-blue-500/50 rounded-2xl p-5 transition group flex flex-col justify-between"
                  >
                    <div>
                      <Icon
                        className={`w-5 h-5 mb-3 ${svc.accent}`}
                        aria-hidden="true"
                      />
                      <h3 className="text-sm font-bold text-white group-hover:text-blue-400 transition mb-1.5">
                        {svc.title}
                      </h3>
                      <p className="text-xs text-slate-400 leading-relaxed mb-4">
                        {svc.description}
                      </p>
                    </div>
                    <span className="text-xs font-semibold text-blue-400 inline-flex items-center space-x-1">
                      <span>Learn more</span>
                      <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
                    </span>
                  </Link>
                );
              })}
            </div>
          </div>
        </section>

        {/* D3. Bottom Call to Action */}
        <section className="py-16 border-t border-slate-800/80 bg-gradient-to-b from-slate-900/60 to-slate-950">
          <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
            <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight mb-3">
              Already Have Ready-to-Manufacture Files?
            </h2>
            <p className="text-xs sm:text-sm text-slate-400 max-w-xl mx-auto mb-7">
              Upload your STL model for an instant filament weight and print-time
              estimate, or inspect your PCB Gerber package in our online studios.
            </p>
            <div className="flex flex-wrap justify-center gap-3">
              <Link
                href="/3d-printing"
                className="px-6 py-3 bg-blue-600 hover:bg-blue-500 text-white font-semibold text-xs sm:text-sm rounded-xl shadow-lg shadow-blue-600/20 transition inline-flex items-center space-x-2"
              >
                <Layers className="w-4 h-4" aria-hidden="true" />
                <span>Open 3D Slicer Tool</span>
              </Link>
              <Link
                href="/pcb-printing"
                className="px-6 py-3 bg-slate-900 hover:bg-slate-800 text-slate-200 font-semibold text-xs sm:text-sm rounded-xl border border-slate-700 transition inline-flex items-center space-x-2"
              >
                <Cpu className="w-4 h-4 text-emerald-400" aria-hidden="true" />
                <span>Open PCB Printing Studio</span>
              </Link>
              <a
                href={`${WHATSAPP_URL}?text=${encodeURIComponent(
                  "Hi Vision Craft! I'd like to discuss a custom project."
                )}`}
                target="_blank"
                rel="noopener noreferrer"
                className="px-6 py-3 bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-xs sm:text-sm rounded-xl transition inline-flex items-center space-x-2"
              >
                <Phone className="w-4 h-4" aria-hidden="true" />
                <span>WhatsApp {CONTACT_PHONE_DISPLAY}</span>
              </a>
            </div>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}
