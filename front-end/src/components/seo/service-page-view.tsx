import Link from "next/link";
import Image from "next/image";
import {
  CheckCircle2,
  ChevronRight,
  ArrowRight,
  Mail,
  Phone,
  Sparkles,
} from "lucide-react";
import { PublicHeader } from "@/components/layout/public-header";
import {
  FloatingWhatsAppButton,
  PublicFooter,
} from "@/components/layout/public-footer";
import { JsonLd } from "@/components/seo/json-ld";
import {
  CONTACT_EMAIL,
  CONTACT_PHONE_DISPLAY,
  SITE_NAME,
  SITE_URL,
  WHATSAPP_URL,
  absoluteUrl,
} from "@/lib/seo";
import { SERVICE_PAGES, ServicePageData } from "@/lib/services-data";

interface ServicePageViewProps {
  service: ServicePageData;
}

const accentStyles = {
  blue: {
    badge: "bg-blue-500/10 border-blue-500/30 text-blue-400",
    primaryBtn: "bg-blue-600 hover:bg-blue-500 shadow-blue-600/25",
    check: "text-blue-400",
    label: "text-blue-400",
    stepNum: "bg-blue-600/20 text-blue-400 border-blue-500/40",
    hoverBorder: "hover:border-blue-500/50",
  },
  emerald: {
    badge: "bg-emerald-500/10 border-emerald-500/30 text-emerald-400",
    primaryBtn: "bg-emerald-600 hover:bg-emerald-500 shadow-emerald-600/25",
    check: "text-emerald-400",
    label: "text-emerald-400",
    stepNum: "bg-emerald-600/20 text-emerald-400 border-emerald-500/40",
    hoverBorder: "hover:border-emerald-500/50",
  },
  indigo: {
    badge: "bg-indigo-500/10 border-indigo-500/30 text-indigo-400",
    primaryBtn: "bg-indigo-600 hover:bg-indigo-500 shadow-indigo-600/25",
    check: "text-indigo-400",
    label: "text-indigo-400",
    stepNum: "bg-indigo-600/20 text-indigo-400 border-indigo-500/40",
    hoverBorder: "hover:border-indigo-500/50",
  },
};

export function ServicePageView({ service }: ServicePageViewProps) {
  const styles = accentStyles[service.accent];
  const related = service.relatedSlugs
    .map((slug) => SERVICE_PAGES[slug])
    .filter(Boolean);

  const structuredData = [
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
          item: `${SITE_URL}/#services`,
        },
        {
          "@type": "ListItem",
          position: 3,
          name: service.breadcrumbName,
          item: absoluteUrl(service.path),
        },
      ],
    },
    {
      "@context": "https://schema.org",
      "@type": "Service",
      name: service.h1,
      description: service.metaDescription,
      url: absoluteUrl(service.path),
      image: absoluteUrl(service.heroImage),
      provider: {
        "@type": "Organization",
        name: SITE_NAME,
        url: SITE_URL,
      },
      areaServed: {
        "@type": "Country",
        name: "Sri Lanka",
      },
      serviceType: service.breadcrumbName,
    },
  ];

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans selection:bg-blue-600 selection:text-white">
      <JsonLd data={structuredData} />
      <FloatingWhatsAppButton />
      <PublicHeader />

      <main className="flex-1">
        {/* Breadcrumb + Hero */}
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
                <li>
                  <Link href="/#services" className="hover:text-white transition">
                    Services
                  </Link>
                </li>
                <li aria-hidden="true">
                  <ChevronRight className="w-3.5 h-3.5 text-slate-600" />
                </li>
                <li className="text-slate-200 font-medium" aria-current="page">
                  {service.breadcrumbName}
                </li>
              </ol>
            </nav>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-10 items-center">
              <div>
                <div
                  className={`inline-flex items-center space-x-2 px-3 py-1 rounded-full border text-xs font-semibold mb-4 ${styles.badge}`}
                >
                  <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>{service.badge}</span>
                </div>

                <h1 className="text-3xl sm:text-4xl md:text-5xl font-black tracking-tight text-white leading-tight">
                  {service.h1}
                </h1>

                <p className="mt-4 text-sm sm:text-base text-slate-300 leading-relaxed max-w-xl">
                  {service.intro}
                </p>

                <div className="mt-8 flex flex-wrap gap-3">
                  {service.primaryCta.external ? (
                    <a
                      href={service.primaryCta.href}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={`px-6 py-3 text-white font-semibold text-xs sm:text-sm rounded-xl shadow-lg transition inline-flex items-center space-x-2 ${styles.primaryBtn}`}
                    >
                      <span>{service.primaryCta.label}</span>
                      <ArrowRight className="w-4 h-4" aria-hidden="true" />
                    </a>
                  ) : (
                    <Link
                      href={service.primaryCta.href}
                      className={`px-6 py-3 text-white font-semibold text-xs sm:text-sm rounded-xl shadow-lg transition inline-flex items-center space-x-2 ${styles.primaryBtn}`}
                    >
                      <span>{service.primaryCta.label}</span>
                      <ArrowRight className="w-4 h-4" aria-hidden="true" />
                    </Link>
                  )}

                  {service.secondaryCta.external ? (
                    <a
                      href={service.secondaryCta.href}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="px-6 py-3 bg-slate-900 hover:bg-slate-800 text-slate-200 font-semibold text-xs sm:text-sm rounded-xl border border-slate-700 transition inline-flex items-center space-x-2"
                    >
                      <span>{service.secondaryCta.label}</span>
                    </a>
                  ) : (
                    <Link
                      href={service.secondaryCta.href}
                      className="px-6 py-3 bg-slate-900 hover:bg-slate-800 text-slate-200 font-semibold text-xs sm:text-sm rounded-xl border border-slate-700 transition inline-flex items-center space-x-2"
                    >
                      <span>{service.secondaryCta.label}</span>
                    </Link>
                  )}
                </div>
              </div>

              <div className="relative h-72 sm:h-80 lg:h-96 w-full rounded-2xl overflow-hidden border border-slate-800 bg-slate-900 shadow-2xl">
                <Image
                  src={service.heroImage}
                  alt={service.heroImageAlt}
                  fill
                  priority
                  sizes="(max-width: 1024px) 100vw, 50vw"
                  className="object-cover"
                />
                <div className="absolute inset-0 bg-gradient-to-t from-slate-950/60 via-transparent to-transparent" />
              </div>
            </div>
          </div>
        </section>

        {/* Detailed Offerings */}
        <section className="py-16 bg-slate-900/40">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight mb-8">
              {service.offeringsHeading}
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {service.offerings.map((item) => (
                <div
                  key={item.title}
                  className="bg-slate-900 border border-slate-800 rounded-2xl p-6"
                >
                  <h3 className={`text-base font-bold mb-2 ${styles.label}`}>
                    {item.title}
                  </h3>
                  <p className="text-xs sm:text-sm text-slate-400 leading-relaxed">
                    {item.description}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Highlights + Secondary Image */}
        <section className="py-16 border-t border-slate-800/80">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-10 items-center">
              <div className="relative h-64 sm:h-80 w-full rounded-2xl overflow-hidden border border-slate-800 bg-slate-900">
                <Image
                  src={service.secondaryImage}
                  alt={service.secondaryImageAlt}
                  fill
                  loading="lazy"
                  sizes="(max-width: 1024px) 100vw, 50vw"
                  className="object-cover"
                />
              </div>

              <div>
                <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight mb-5">
                  {service.highlightsHeading}
                </h2>
                <ul className="space-y-3">
                  {service.highlights.map((point) => (
                    <li
                      key={point}
                      className="flex items-start space-x-3 text-xs sm:text-sm text-slate-300"
                    >
                      <CheckCircle2
                        className={`w-4 h-4 shrink-0 mt-0.5 ${styles.check}`}
                        aria-hidden="true"
                      />
                      <span>{point}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </section>

        {/* Use Cases */}
        <section className="py-16 bg-slate-900/40 border-t border-slate-800/80">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight mb-8">
              {service.useCasesHeading}
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              {service.useCases.map((uc) => (
                <div
                  key={uc.title}
                  className="bg-slate-900 border border-slate-800 rounded-2xl p-6"
                >
                  <h3 className="text-base font-bold text-white mb-2">
                    {uc.title}
                  </h3>
                  <p className="text-xs sm:text-sm text-slate-400 leading-relaxed">
                    {uc.description}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Process Steps */}
        <section className="py-16 border-t border-slate-800/80">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight mb-8">
              {service.howToOrderHeading}
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              {service.steps.map((step, index) => (
                <div
                  key={step.title}
                  className="bg-slate-900 border border-slate-800 rounded-2xl p-6"
                >
                  <span
                    className={`inline-flex items-center justify-center w-8 h-8 rounded-full border text-xs font-bold mb-3 ${styles.stepNum}`}
                  >
                    {index + 1}
                  </span>
                  <h3 className="text-base font-bold text-white mb-2">
                    {step.title}
                  </h3>
                  <p className="text-xs sm:text-sm text-slate-400 leading-relaxed">
                    {step.description}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Related Services (Internal Links) */}
        <section className="py-16 bg-slate-900/40 border-t border-slate-800/80">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <h2 className="text-2xl font-extrabold text-white tracking-tight mb-6">
              Explore Related Services
            </h2>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              {related.map((item) => (
                <Link
                  key={item.slug}
                  href={item.path}
                  className={`bg-slate-900 border border-slate-800 rounded-2xl p-6 transition group ${styles.hoverBorder}`}
                >
                  <h3 className="text-sm font-bold text-white group-hover:text-blue-400 transition mb-2">
                    {item.h1}
                  </h3>
                  <p className="text-xs text-slate-400 leading-relaxed line-clamp-3 mb-3">
                    {item.metaDescription}
                  </p>
                  <span className="text-xs font-semibold text-blue-400 inline-flex items-center space-x-1">
                    <span>Learn more</span>
                    <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
                  </span>
                </Link>
              ))}
            </div>
          </div>
        </section>

        {/* Contact CTA */}
        <section className="py-16 border-t border-slate-800/80 bg-gradient-to-b from-slate-900/60 to-slate-950">
          <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
            <h2 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight mb-3">
              Ready to Start Your Project?
            </h2>
            <p className="text-xs sm:text-sm text-slate-400 max-w-xl mx-auto mb-6">
              Send your files, dimensions, or project requirements to get a quote
              from Vision Craft. Serving customers across Sri Lanka with local
              pickup in Wadduwa, Rathmalana, and Galle.
            </p>
            <div className="flex flex-wrap justify-center gap-3">
              <a
                href={`${WHATSAPP_URL}?text=${encodeURIComponent(service.whatsappPrefill)}`}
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
            </div>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}
