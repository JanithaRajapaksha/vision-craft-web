import type { Metadata } from "next";
import Link from "next/link";
import Image from "next/image";
import { ArrowRight, ChevronRight, Cpu, Layers, Mail, Phone, Sparkles } from "lucide-react";
import { PublicHeader } from "@/components/layout/public-header";
import { FloatingWhatsAppButton, PublicFooter } from "@/components/layout/public-footer";
import { JsonLd } from "@/components/seo/json-ld";
import {
  CONTACT_EMAIL,
  CONTACT_PHONE_DISPLAY,
  SITE_NAME,
  SITE_URL,
  WHATSAPP_URL,
  absoluteUrl,
  buildPageMetadata,
} from "@/lib/seo";
import { SERVICE_LIST } from "@/lib/services-data";

export const metadata: Metadata = buildPageMetadata({
  title: "Our Services – 3D Printing, CAD Design, PCB & Engineering",
  description:
    "Explore Vision Craft's 3D printing, 3D CAD modelling, single-sided PCB prototyping, and custom engineering project services in Sri Lanka.",
  path: "/services",
  keywords: [
    "Vision Craft services",
    "3D printing Sri Lanka",
    "CAD design Sri Lanka",
    "PCB design Sri Lanka",
    "engineering projects Sri Lanka",
  ],
});

const servicesPageJsonLd = [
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
        name: "Services",
        item: absoluteUrl("/services"),
      },
    ],
  },
  {
    "@context": "https://schema.org",
    "@type": "CollectionPage",
    name: `Services | ${SITE_NAME}`,
    url: absoluteUrl("/services"),
    description:
      "Overview of 3D printing, 3D CAD design, PCB prototyping, and custom engineering services offered by Vision Craft in Sri Lanka.",
    mainEntity: {
      "@type": "ItemList",
      itemListElement: SERVICE_LIST.map((service, index) => ({
        "@type": "ListItem",
        position: index + 1,
        name: service.h1,
        url: absoluteUrl(service.path),
      })),
    },
    publisher: {
      "@type": "Organization",
      name: SITE_NAME,
      url: SITE_URL,
    },
  },
];

const accentBadgeClass: Record<string, string> = {
  blue: "text-blue-400 border-blue-500/40 bg-blue-950/70",
  emerald: "text-emerald-400 border-emerald-500/40 bg-emerald-950/70",
  indigo: "text-indigo-400 border-indigo-500/40 bg-indigo-950/70",
};

const accentBtnClass: Record<string, string> = {
  blue: "bg-blue-600 hover:bg-blue-500 shadow-blue-600/20",
  emerald: "bg-emerald-600 hover:bg-emerald-500 shadow-emerald-600/20",
  indigo: "bg-indigo-600 hover:bg-indigo-500 shadow-indigo-600/20",
};

export default function ServicesLandingPage() {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans selection:bg-blue-600 selection:text-white">
      <JsonLd data={servicesPageJsonLd} />
      <FloatingWhatsAppButton />
      <PublicHeader />

      <main className="flex-1">
        {/* Hero */}
        <section className="relative overflow-hidden pt-10 pb-16 md:pt-14 md:pb-20 border-b border-slate-800/80">
          <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[650px] h-[350px] bg-blue-600/15 blur-[140px] rounded-full pointer-events-none" />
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
                  Services
                </li>
              </ol>
            </nav>

            <div className="max-w-3xl">
              <div className="inline-flex items-center space-x-2 px-3 py-1 rounded-full bg-blue-500/10 border border-blue-500/30 text-blue-400 text-xs font-semibold mb-4">
                <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Vision Craft Capabilities &bull; Sri Lanka</span>
              </div>

              <h1 className="text-3xl sm:text-4xl md:text-5xl font-black tracking-tight text-white leading-tight">
                3D Printing, CAD Design, PCB &amp; Engineering Services
              </h1>

              <p className="mt-4 text-sm sm:text-base text-slate-300 leading-relaxed">
                From single concept prototypes and custom enclosures to single-sided PCB
                fabrication and integrated electronics projects, explore how Vision Craft
                supports individuals, students, startups, engineers, and businesses across
                Sri Lanka.
              </p>

              <div className="mt-7 flex flex-wrap gap-3">
                <Link
                  href="/3d-printing"
                  className="px-5 py-2.5 bg-blue-600 hover:bg-blue-500 text-white font-semibold text-xs sm:text-sm rounded-xl shadow-lg shadow-blue-600/20 transition inline-flex items-center space-x-2"
                >
                  <Layers className="w-4 h-4" aria-hidden="true" />
                  <span>Open 3D Slicer</span>
                </Link>
                <Link
                  href="/pcb-printing"
                  className="px-5 py-2.5 bg-slate-900 hover:bg-slate-800 text-slate-200 font-semibold text-xs sm:text-sm rounded-xl border border-slate-700 transition inline-flex items-center space-x-2"
                >
                  <Cpu className="w-4 h-4 text-emerald-400" aria-hidden="true" />
                  <span>Open PCB Studio</span>
                </Link>
              </div>
            </div>
          </div>
        </section>

        {/* Four Core Service Cards */}
        <section className="py-16 md:py-20">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
              {SERVICE_LIST.map((service, idx) => (
                <article
                  key={service.slug}
                  className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden hover:border-blue-500/50 transition flex flex-col group"
                >
                  <Link
                    href={service.path}
                    className="relative h-56 sm:h-64 w-full overflow-hidden bg-slate-950 border-b border-slate-800 block"
                  >
                    <Image
                      src={service.heroImage}
                      alt={service.heroImageAlt}
                      fill
                      priority={idx < 2}
                      loading={idx < 2 ? undefined : "lazy"}
                      sizes="(max-width: 768px) 100vw, 50vw"
                      className="object-cover group-hover:scale-105 transition-transform duration-500"
                    />
                    <span
                      className={`absolute top-3 left-3 px-2.5 py-1 rounded-md border text-[10px] font-bold backdrop-blur-sm ${accentBadgeClass[service.accent]}`}
                    >
                      {service.breadcrumbName}
                    </span>
                  </Link>

                  <div className="p-6 sm:p-7 flex-1 flex flex-col justify-between">
                    <div>
                      <h2 className="text-xl font-extrabold text-white mb-2 group-hover:text-blue-400 transition-colors">
                        <Link href={service.path}>{service.h1}</Link>
                      </h2>
                      <p className="text-xs sm:text-sm text-slate-400 leading-relaxed mb-5">
                        {service.metaDescription}
                      </p>

                      <ul className="space-y-1.5 mb-6">
                        {service.offerings.slice(0, 3).map((offering) => (
                          <li
                            key={offering.title}
                            className="text-xs text-slate-300 flex items-start space-x-2"
                          >
                            <ChevronRight
                              className="w-3.5 h-3.5 text-blue-400 shrink-0 mt-0.5"
                              aria-hidden="true"
                            />
                            <span>{offering.title}</span>
                          </li>
                        ))}
                      </ul>
                    </div>

                    <div className="flex flex-wrap items-center gap-3">
                      <Link
                        href={service.path}
                        className={`px-5 py-2.5 text-white text-xs font-semibold rounded-xl shadow-md transition inline-flex items-center space-x-1.5 ${accentBtnClass[service.accent]}`}
                      >
                        <span>Explore {service.breadcrumbName}</span>
                        <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
                      </Link>
                      {!service.primaryCta.external && service.primaryCta.href !== service.path && (
                        <Link
                          href={service.primaryCta.href}
                          className="text-xs font-semibold text-slate-300 hover:text-white transition"
                        >
                          {service.primaryCta.label} &rarr;
                        </Link>
                      )}
                    </div>
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* Final Contact / Quotation CTA */}
        <section className="py-16 border-t border-slate-800/80 bg-gradient-to-b from-slate-900/60 to-slate-950">
          <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
            <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight mb-3">
              Not Sure Which Service Fits Your Project?
            </h2>
            <p className="text-xs sm:text-sm text-slate-400 max-w-xl mx-auto mb-7">
              Share your sketch, STL model, Gerber files, or project requirements with our
              team and we will help you pick the right approach. Local pickup available in
              Wadduwa, Rathmalana, and Galle.
            </p>
            <div className="flex flex-wrap justify-center gap-3">
              <a
                href={`${WHATSAPP_URL}?text=Hi%20Vision%20Craft!%20I'd%20like%20to%20request%20a%20quote%20for%20my%20project.`}
                target="_blank"
                rel="noopener noreferrer"
                className="px-6 py-3 bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-xs sm:text-sm rounded-xl transition inline-flex items-center space-x-2"
              >
                <Phone className="w-4 h-4" aria-hidden="true" />
                <span>WhatsApp {CONTACT_PHONE_DISPLAY}</span>
              </a>
              <a
                href={`mailto:${CONTACT_EMAIL}`}
                className="px-6 py-3 bg-slate-900 hover:bg-slate-800 text-slate-200 font-semibold text-xs sm:text-sm rounded-xl border border-slate-700 transition inline-flex items-center space-x-2"
              >
                <Mail className="w-4 h-4 text-blue-400" aria-hidden="true" />
                <span>{CONTACT_EMAIL}</span>
              </a>
              <Link
                href="/register"
                className="px-6 py-3 bg-blue-600 hover:bg-blue-500 text-white font-semibold text-xs sm:text-sm rounded-xl transition inline-flex items-center space-x-2"
              >
                <span>Request a Quote</span>
                <ArrowRight className="w-4 h-4" aria-hidden="true" />
              </Link>
            </div>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}
