import type { Metadata } from "next";
import Link from "next/link";
import Image from "next/image";
import {
  Layers,
  Cpu,
  CheckCircle2,
  Phone,
  Mail,
  MapPin,
  Clock,
  ExternalLink,
  ShieldCheck,
  Truck,
  User,
  ChevronRight,
  Sparkles,
  Wrench,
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
  CONTACT_PHONE_E164,
  DEFAULT_DESCRIPTION,
  DEFAULT_TITLE,
  FACEBOOK_URL,
  SITE_LOCATIONS,
  SITE_NAME,
  SITE_URL,
  WHATSAPP_URL,
  buildPageMetadata,
} from "@/lib/seo";

export const metadata: Metadata = buildPageMetadata({
  title: DEFAULT_TITLE,
  description: DEFAULT_DESCRIPTION,
  path: "/",
  absoluteTitle: true,
  keywords: [
    "3D printing Sri Lanka",
    "FDM 3D printing",
    "3D printing services",
    "CAD design Sri Lanka",
    "3D modelling",
    "PCB design Sri Lanka",
    "PCB prototyping",
    "electronics prototyping",
    "engineering projects",
    "robotics and embedded systems",
  ],
});

const services = [
  {
    title: "3D Printing Services",
    image: "/images/showcase_3dprint.webp",
    imageAlt:
      "Precision FDM 3D printed mechanical gears and prototype assembly made in Sri Lanka",
    tag: "3D Printing",
    description:
      "Reliable FDM 3D printing services in Sri Lanka for functional prototypes, mechanical replacement parts, and low-volume batches in PLA+, PETG, ABS, and TPU filaments.",
    detailHref: "/services/3d-printing",
    detailLabel: "Explore 3D Printing",
    toolHref: "/3d-printing",
    toolLabel: "Launch 3D Slicer",
    bullets: [
      "Rapid prototyping for engineering & student projects",
      "Functional parts in 0.1mm and 0.2mm layer heights",
      "Multi-material support: PLA+, PETG, ABS, and TPU",
    ],
  },
  {
    title: "PCB Fabrication & Prototyping",
    image: "/images/showcase_pcb.webp",
    imageAlt:
      "Single-sided copper-clad PCB milled for rapid electronics prototyping in Sri Lanka",
    tag: "Hardware Prototyping",
    description:
      "Single-sided PCB prototyping and isolation milling on copper-clad boards with Excellon drill hole processing for faster local electronics testing.",
    detailHref: "/services/pcb-design",
    detailLabel: "Explore PCB Services",
    toolHref: "/pcb-printing",
    toolLabel: "PCB Printing Studio",
    bullets: [
      "CNC copper-clad board isolation routing",
      "Excellon drill holes & slot toolpath processing",
      "Gerber upload & 3D board preview before quoting",
    ],
  },
  {
    title: "Custom Enclosures & Casings",
    image: "/images/showcase_enclosure.webp",
    imageAlt:
      "Custom 3D printed electronics enclosure designed for PCB and sensor integration",
    tag: "Product Packaging",
    description:
      "Custom enclosures fitted to your PCBs, sensors, relays, and IoT nodes with screw mounts, snap-fits, and port cutouts designed for real-world assembly.",
    detailHref: "/services/3d-design",
    detailLabel: "Explore Enclosure Design",
    toolHref: "/portal",
    toolLabel: "Request Enclosure Quote",
    bullets: [
      "Tolerance-matched fit for custom circuit boards & displays",
      "Material selection for indoor or outdoor environments",
      "Cutouts for USB, DC jacks, switches, and ventilation",
    ],
  },
  {
    title: "Electronics & Engineering Projects",
    image: "/images/showcase_electronics.webp",
    imageAlt:
      "Embedded systems and electronics prototyping project with microcontroller circuitry",
    tag: "Embedded Systems",
    description:
      "End-to-end electronics prototyping and engineering projects covering robotics, IoT nodes, embedded systems, automation, and microcontroller integration.",
    detailHref: "/services/engineering-projects",
    detailLabel: "Explore Engineering Projects",
    toolHref: "/portal",
    toolLabel: "Discuss Your Project",
    bullets: [
      "Circuit design & breadboard validation",
      "Sensor integration, firmware & IoT telemetry",
      "Debugging, wiring, and enclosure integration",
    ],
  },
  {
    title: "3D CAD Modelling & Design",
    image: "/images/showcase_cad.webp",
    imageAlt:
      "Parametric 3D CAD modelling and mesh preparation for additive manufacturing",
    tag: "CAD Engineering",
    description:
      "CAD design in Sri Lanka for parametric 3D modelling, reverse engineering from existing parts, STL mesh repair, and print-readiness optimisation.",
    detailHref: "/services/3d-design",
    detailLabel: "Explore CAD Design",
    toolHref: "/portal",
    toolLabel: "Submit CAD Inquiry",
    bullets: [
      "Parametric 3D solid modelling from sketches or dimensions",
      "STL mesh repair, wall-thickness checks & orientation",
      "Design adjustments for stronger, easier-to-print parts",
    ],
  },
  {
    title: "Models, Awards & Custom Prints",
    image: "/images/showcase_model.webp",
    imageAlt:
      "Custom 3D printed architectural scale model and decorative prototype",
    tag: "Custom Fabrication",
    description:
      "Detailed architectural scale models, customized nameplates, trophies, and creative 3D printed prototypes tailored to your concept and finish requirements.",
    detailHref: "/services/3d-printing",
    detailLabel: "View Printing Options",
    toolHref: "/portal",
    toolLabel: "Custom Print Quote",
    bullets: [
      "Architectural elevation & site scale models",
      "Custom branded items, displays, and presentation pieces",
      "Clean surface finish options for visual prototypes",
    ],
  },
];

const showcaseItems = [
  {
    title: "Custom Sensor Housing & Enclosure",
    category: "Custom Enclosure",
    image: "/images/custom_enclosures.webp",
    alt: "Custom 3D printed sensor housing and enclosure produced by Vision Craft",
  },
  {
    title: "Electronic Hardware Development",
    category: "Electronics",
    image: "/images/electronic_projects.webp",
    alt: "Custom electronics prototyping and embedded hardware assembly",
  },
  {
    title: "Single-Sided PCB Prototyping",
    category: "PCB Fabrication",
    image: "/images/pcb_services.webp",
    alt: "Fabricated single-sided PCB prototype prepared for through-hole soldering",
  },
  {
    title: "Functional 3D Printed Prototype",
    category: "3D Printing",
    image: "/images/3d_printing_services.webp",
    alt: "Functional FDM 3D printed prototype component",
  },
  {
    title: "CAD Mesh Optimisation & Design",
    category: "CAD Design",
    image: "/images/design_assistance.webp",
    alt: "3D CAD modelling and design assistance for print-ready parts",
  },
  {
    title: "Architectural & Creative Model",
    category: "Custom Models",
    image: "/images/crafts_decorative_prints.webp",
    alt: "3D printed architectural and decorative scale model",
  },
];

const homepageJsonLd = [
  {
    "@context": "https://schema.org",
    "@type": "Organization",
    name: SITE_NAME,
    url: SITE_URL,
    logo: `${SITE_URL}/logo.png`,
    email: CONTACT_EMAIL,
    telephone: CONTACT_PHONE_E164,
    description: DEFAULT_DESCRIPTION,
    areaServed: {
      "@type": "Country",
      name: "Sri Lanka",
    },
    sameAs: [FACEBOOK_URL],
    contactPoint: {
      "@type": "ContactPoint",
      telephone: CONTACT_PHONE_E164,
      email: CONTACT_EMAIL,
      contactType: "customer service",
      areaServed: "LK",
      availableLanguage: ["English", "Sinhala"],
    },
  },
  {
    "@context": "https://schema.org",
    "@type": "WebSite",
    name: SITE_NAME,
    url: SITE_URL,
    description: DEFAULT_DESCRIPTION,
    inLanguage: "en-LK",
  },
];

export default function HomePage() {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans selection:bg-blue-600 selection:text-white">
      <JsonLd data={homepageJsonLd} />
      <FloatingWhatsAppButton />
      <PublicHeader onHomepage />

      <main>
        {/* Hero Section */}
        <section className="relative overflow-hidden pt-16 pb-24 md:pt-24 md:pb-32">
          <div className="absolute top-1/4 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[700px] h-[450px] bg-blue-600/20 blur-[140px] rounded-full pointer-events-none" />
          <div className="absolute bottom-10 right-10 w-[400px] h-[300px] bg-indigo-600/10 blur-[120px] rounded-full pointer-events-none" />

          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 relative z-10 text-center">
            <div className="inline-flex items-center space-x-2 px-3.5 py-1.5 rounded-full bg-blue-500/10 border border-blue-500/30 text-blue-400 text-xs font-semibold mb-6 shadow-sm">
              <Sparkles className="w-3.5 h-3.5 text-blue-400" aria-hidden="true" />
              <span>Rapid Prototyping &amp; Engineering Services in Sri Lanka</span>
            </div>

            <h1 className="text-4xl sm:text-5xl md:text-6xl font-black tracking-tight text-white max-w-4xl mx-auto leading-tight">
              <span className="text-transparent bg-clip-text bg-gradient-to-r from-blue-400 via-blue-500 to-indigo-400">
                3D Printing
              </span>
              ,{" "}
              <span className="text-transparent bg-clip-text bg-gradient-to-r from-emerald-400 via-emerald-500 to-teal-400">
                PCB Design
              </span>{" "}
              &amp; Engineering Solutions in Sri Lanka
            </h1>

            <p className="mt-4 text-base sm:text-lg font-medium text-slate-300 max-w-2xl mx-auto">
              FDM 3D printing services, CAD modelling, single-sided PCB prototyping, and
              custom electronics projects built for individuals, students, startups,
              engineers, and businesses across Sri Lanka.
            </p>

            <p className="mt-2 text-xs sm:text-sm text-slate-400 max-w-xl mx-auto">
              Upload an STL model for an instant estimate, preview your PCB Gerber files,
              or message our team to start a robotics, IoT, or custom engineering project.
            </p>

            <div className="mt-8 flex flex-wrap justify-center items-center gap-3">
              <Link
                href="/3d-printing"
                className="px-6 py-3.5 bg-blue-600 hover:bg-blue-500 text-white font-semibold text-xs sm:text-sm rounded-xl shadow-lg shadow-blue-600/25 transition flex items-center space-x-2"
              >
                <Layers className="w-4 h-4" aria-hidden="true" />
                <span>Instant 3D Slicer &amp; Quoting</span>
              </Link>

              <Link
                href="/pcb-printing"
                className="px-6 py-3.5 bg-slate-900 hover:bg-slate-800 text-slate-200 font-semibold text-xs sm:text-sm rounded-xl border border-slate-700 transition flex items-center space-x-2"
              >
                <Cpu className="w-4 h-4 text-emerald-400" aria-hidden="true" />
                <span>PCB Printing Studio</span>
              </Link>

              <Link
                href="/register"
                className="px-6 py-3.5 bg-slate-800 hover:bg-slate-700 text-slate-300 font-semibold text-xs sm:text-sm rounded-xl border border-slate-700 transition flex items-center space-x-2"
              >
                <User className="w-4 h-4 text-blue-400" aria-hidden="true" />
                <span>Customer Portal Sign Up</span>
              </Link>
            </div>

            <div className="mt-16 grid grid-cols-2 md:grid-cols-4 gap-4 max-w-4xl mx-auto pt-8 border-t border-slate-800/80">
              <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/70">
                <span className="text-2xl font-black text-white block">3 Hubs</span>
                <span className="text-xs text-slate-400 block mt-0.5">
                  Wadduwa • Rathmalana • Galle
                </span>
              </div>
              <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/70">
                <span className="text-2xl font-black text-blue-400 block">0.1 - 0.2mm</span>
                <span className="text-xs text-slate-400 block mt-0.5">
                  Selectable Layer Heights
                </span>
              </div>
              <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/70">
                <span className="text-2xl font-black text-emerald-400 block">4 Materials</span>
                <span className="text-xs text-slate-400 block mt-0.5">
                  PLA+ • PETG • ABS • TPU
                </span>
              </div>
              <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/70">
                <span className="text-2xl font-black text-indigo-400 block">Sri Lanka</span>
                <span className="text-xs text-slate-400 block mt-0.5">
                  Local Pickup &amp; Courier Delivery
                </span>
              </div>
            </div>
          </div>
        </section>

        {/* Showcase Gallery */}
        <section id="showcase" className="py-20 bg-slate-900/60 border-t border-slate-800">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="text-center max-w-2xl mx-auto mb-16">
              <span className="text-xs font-bold text-blue-400 uppercase tracking-wider block mb-2">
                Portfolio
              </span>
              <h2 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
                Manufactured Works Showcase
              </h2>
              <p className="mt-2 text-xs sm:text-sm text-slate-400">
                A sample of client parts, electronics enclosures, PCB prototypes, and custom
                models produced by Vision Craft.
              </p>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-6">
              {showcaseItems.map((item) => (
                <div
                  key={item.title}
                  className="group relative rounded-2xl overflow-hidden bg-slate-950 border border-slate-800 shadow-md hover:border-slate-700 transition"
                >
                  <div className="relative h-64 w-full">
                    <Image
                      src={item.image}
                      alt={item.alt}
                      fill
                      loading="lazy"
                      sizes="(max-width: 640px) 100vw, (max-width: 1024px) 50vw, 33vw"
                      className="object-cover group-hover:scale-105 transition-transform duration-500"
                    />
                    <div className="absolute inset-0 bg-gradient-to-t from-slate-950 via-slate-950/20 to-transparent" />
                    <div className="absolute bottom-4 left-4 right-4">
                      <span className="text-[10px] font-bold uppercase tracking-wider text-blue-400 bg-blue-950/80 px-2 py-0.5 rounded border border-blue-800/60 inline-block mb-1">
                        {item.category}
                      </span>
                      <h3 className="text-sm font-bold text-white block">{item.title}</h3>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Services Section */}
        <section
          id="services"
          className="py-20 bg-slate-900/50 border-t border-b border-slate-800/80"
        >
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="text-center max-w-2xl mx-auto mb-16">
              <span className="text-xs font-bold text-blue-400 uppercase tracking-wider block mb-2">
                Engineering Capabilities
              </span>
              <h2 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
                Our Professional Services
              </h2>
              <p className="mt-2 text-xs sm:text-sm text-slate-400">
                Practical 3D printing, CAD design, PCB prototyping, and embedded systems
                support under one roof in Sri Lanka.
              </p>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-8">
              {services.map((svc) => (
                <article
                  key={svc.title}
                  className="bg-slate-900 border border-slate-800 rounded-2xl overflow-hidden hover:border-blue-500/60 hover:shadow-xl hover:shadow-blue-600/10 transition-all duration-300 flex flex-col group"
                >
                  <Link
                    href={svc.detailHref}
                    className="relative h-52 w-full overflow-hidden bg-slate-950 border-b border-slate-800 block"
                  >
                    <Image
                      src={svc.image}
                      alt={svc.imageAlt}
                      fill
                      loading="lazy"
                      sizes="(max-width: 768px) 100vw, (max-width: 1024px) 50vw, 33vw"
                      className="object-cover group-hover:scale-105 transition-transform duration-500"
                    />
                    <div className="absolute top-3 right-3 bg-slate-950/80 backdrop-blur-md px-2.5 py-1 rounded-md text-[10px] font-bold text-blue-400 border border-slate-700">
                      {svc.tag}
                    </div>
                  </Link>

                  <div className="p-6 flex-1 flex flex-col justify-between">
                    <div>
                      <h3 className="text-lg font-bold text-white mb-2 group-hover:text-blue-400 transition-colors">
                        <Link href={svc.detailHref}>{svc.title}</Link>
                      </h3>
                      <p className="text-xs text-slate-400 leading-relaxed mb-4">
                        {svc.description}
                      </p>

                      <div className="space-y-1.5 mb-6">
                        {svc.bullets.map((b) => (
                          <div
                            key={b}
                            className="flex items-start space-x-2 text-[11px] text-slate-300"
                          >
                            <CheckCircle2
                              className="w-3.5 h-3.5 text-blue-500 shrink-0 mt-0.5"
                              aria-hidden="true"
                            />
                            <span>{b}</span>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div className="space-y-2">
                      <Link
                        href={svc.detailHref}
                        className="w-full py-2.5 px-4 bg-slate-800 hover:bg-blue-600 text-slate-200 hover:text-white rounded-xl text-xs font-semibold transition flex items-center justify-center space-x-1.5"
                      >
                        <span>{svc.detailLabel}</span>
                        <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
                      </Link>
                      <Link
                        href={svc.toolHref}
                        className="w-full py-1.5 text-center text-[11px] font-medium text-slate-400 hover:text-blue-400 transition block"
                      >
                        {svc.toolLabel} &rarr;
                      </Link>
                    </div>
                  </div>
                </article>
              ))}
            </div>

            <div className="mt-12 text-center">
              <Link
                href="/services"
                className="inline-flex items-center space-x-2 px-6 py-3 bg-slate-900 hover:bg-slate-800 text-slate-100 border border-slate-700 hover:border-blue-500/60 rounded-xl text-xs sm:text-sm font-semibold transition"
              >
                <span>View All Services</span>
                <ChevronRight className="w-4 h-4 text-blue-400" aria-hidden="true" />
              </Link>
            </div>
          </div>
        </section>

        {/* Capabilities & Engineering Materials Section */}
        <section id="capabilities" className="py-20 bg-slate-950">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-12 items-center">
              <div>
                <span className="text-xs font-bold text-blue-400 uppercase tracking-wider block mb-2">
                  Materials &amp; Capabilities
                </span>
                <h2 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight mb-4">
                  Engineering Materials &amp; Fabrication Capabilities
                </h2>
                <p className="text-xs sm:text-sm text-slate-400 leading-relaxed mb-6">
                  Vision Craft helps you choose the right thermopolymer, infill density,
                  and PCB prototyping approach for your mechanical strength, temperature,
                  or outdoor durability requirements—whether you are building a university
                  project, startup prototype, or custom enclosure.
                </p>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="p-4 bg-slate-900 border border-slate-800 rounded-xl">
                    <div className="flex items-center space-x-2 text-blue-400 font-bold text-xs mb-1">
                      <Layers className="w-4 h-4" aria-hidden="true" />
                      <span>Thermopolymers</span>
                    </div>
                    <p className="text-[11px] text-slate-400">
                      PLA+ for prototypes and display parts, PETG for moisture and outdoor
                      durability, ABS for higher heat resistance, and TPU for flexible parts.
                    </p>
                  </div>

                  <div className="p-4 bg-slate-900 border border-slate-800 rounded-xl">
                    <div className="flex items-center space-x-2 text-emerald-400 font-bold text-xs mb-1">
                      <Cpu className="w-4 h-4" aria-hidden="true" />
                      <span>PCB Fabrication</span>
                    </div>
                    <p className="text-[11px] text-slate-400">
                      Single-sided isolation routing for copper-clad boards with Excellon
                      drill hole processing for through-hole electronics prototyping.
                    </p>
                  </div>

                  <div className="p-4 bg-slate-900 border border-slate-800 rounded-xl">
                    <div className="flex items-center space-x-2 text-indigo-400 font-bold text-xs mb-1">
                      <Wrench className="w-4 h-4" aria-hidden="true" />
                      <span>Hardware Integration</span>
                    </div>
                    <p className="text-[11px] text-slate-400">
                      Enclosure mounting bosses, sensor brackets, and brass threaded
                      insert options for robotics and embedded systems assemblies.
                    </p>
                  </div>

                  <div className="p-4 bg-slate-900 border border-slate-800 rounded-xl">
                    <div className="flex items-center space-x-2 text-amber-400 font-bold text-xs mb-1">
                      <Truck className="w-4 h-4" aria-hidden="true" />
                      <span>Pickup &amp; Delivery</span>
                    </div>
                    <p className="text-[11px] text-slate-400">
                      Direct collection from Wadduwa, Rathmalana, or Galle, with protective
                      packaging for courier dispatch across Sri Lanka.
                    </p>
                  </div>
                </div>
              </div>

              <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 sm:p-8">
                <h3 className="text-base font-bold text-white mb-4 flex items-center space-x-2">
                  <ShieldCheck className="w-5 h-5 text-blue-500" aria-hidden="true" />
                  <span>Supported 3D Printing Materials</span>
                </h3>

                <div className="space-y-4 text-xs">
                  <div>
                    <div className="flex justify-between font-semibold text-slate-200 mb-1">
                      <span>PLA+ (Polylactic Acid+)</span>
                      <span className="text-blue-400">General Prototypes</span>
                    </div>
                    <div className="w-full bg-slate-800 h-2 rounded-full overflow-hidden">
                      <div className="bg-blue-500 h-full w-[85%]" />
                    </div>
                    <span className="text-[10px] text-slate-500 block mt-1">
                      Clean surface finish, crisp details, and reliable dimensional accuracy.
                    </span>
                  </div>

                  <div>
                    <div className="flex justify-between font-semibold text-slate-200 mb-1">
                      <span>PETG (Glycol-Modified PET)</span>
                      <span className="text-emerald-400">Outdoor &amp; Functional</span>
                    </div>
                    <div className="w-full bg-slate-800 h-2 rounded-full overflow-hidden">
                      <div className="bg-emerald-500 h-full w-[90%]" />
                    </div>
                    <span className="text-[10px] text-slate-500 block mt-1">
                      Strong layer adhesion, moisture resistance, and improved toughness.
                    </span>
                  </div>

                  <div>
                    <div className="flex justify-between font-semibold text-slate-200 mb-1">
                      <span>ABS (Acrylonitrile Butadiene Styrene)</span>
                      <span className="text-indigo-400">Heat &amp; Impact</span>
                    </div>
                    <div className="w-full bg-slate-800 h-2 rounded-full overflow-hidden">
                      <div className="bg-indigo-500 h-full w-[80%]" />
                    </div>
                    <span className="text-[10px] text-slate-500 block mt-1">
                      Good heat and impact resistance for enclosures and mechanical housings.
                    </span>
                  </div>

                  <div>
                    <div className="flex justify-between font-semibold text-slate-200 mb-1">
                      <span>TPU (Thermoplastic Polyurethane)</span>
                      <span className="text-amber-400">Flexible Parts</span>
                    </div>
                    <div className="w-full bg-slate-800 h-2 rounded-full overflow-hidden">
                      <div className="bg-amber-500 h-full w-[95%]" />
                    </div>
                    <span className="text-[10px] text-slate-500 block mt-1">
                      Flexible rubber-like filament suitable for gaskets, dampers, and bumpers.
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Locations Section */}
        <section id="locations" className="py-20 bg-slate-950 border-t border-slate-800">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div className="text-center max-w-2xl mx-auto mb-16">
              <span className="text-xs font-bold text-blue-400 uppercase tracking-wider block mb-2">
                Physical Presence
              </span>
              <h2 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight">
                Our Locations Across Sri Lanka
              </h2>
              <p className="mt-2 text-xs sm:text-sm text-slate-400">
                Pick up prototypes in person or contact our regional representatives directly.
              </p>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
              {SITE_LOCATIONS.map((loc) => (
                <div
                  key={loc.name}
                  className="bg-slate-900 border border-slate-800 rounded-2xl p-6 shadow-md flex flex-col justify-between"
                >
                  <div>
                    <div className="flex items-center space-x-2 text-slate-400 text-xs font-bold uppercase tracking-wider mb-2">
                      <MapPin className="w-4 h-4 text-blue-400" aria-hidden="true" />
                      <span>{loc.regionLabel}</span>
                    </div>
                    <h3 className="text-xl font-extrabold text-white mb-2">{loc.name}</h3>
                    <p
                      className={`text-xs text-slate-300 ${
                        loc.mapEmbedUrl ? "mb-4" : "mb-6"
                      }`}
                    >
                      {loc.address}
                    </p>

                    {loc.mapEmbedUrl ? (
                      <div className="h-44 w-full rounded-xl overflow-hidden mb-4 border border-slate-700">
                        <iframe
                          title={`Vision Craft ${loc.name} Location Map`}
                          src={loc.mapEmbedUrl}
                          className="w-full h-full border-0"
                          allowFullScreen
                          loading="lazy"
                          referrerPolicy="strict-origin-when-cross-origin"
                        />
                      </div>
                    ) : (
                      <div className="space-y-3 bg-slate-950 p-4 rounded-xl border border-slate-800/80 mb-6 text-xs text-slate-400">
                        {loc.details?.map((detail) => (
                          <div key={detail.text} className="flex items-center space-x-2">
                            {detail.icon === "clock" ? (
                              <Clock
                                className="w-4 h-4 text-blue-400"
                                aria-hidden="true"
                              />
                            ) : (
                              <Truck
                                className="w-4 h-4 text-emerald-400"
                                aria-hidden="true"
                              />
                            )}
                            <span>{detail.text}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <a
                    href={`https://wa.me/${loc.phoneRaw}?text=${encodeURIComponent(loc.whatsappText)}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="w-full py-2.5 px-4 bg-emerald-600 hover:bg-emerald-500 text-white rounded-xl text-xs font-semibold transition flex items-center justify-center space-x-2"
                  >
                    <Phone className="w-3.5 h-3.5" aria-hidden="true" />
                    <span>{loc.phoneDisplay} (WhatsApp)</span>
                  </a>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Contact & CTA Section */}
        <section
          id="contact"
          className="py-20 bg-gradient-to-b from-slate-900 to-slate-950 border-t border-slate-800"
        >
          <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 text-center">
            <h2 className="text-3xl sm:text-4xl font-extrabold text-white tracking-tight mb-4">
              Ready to Build Your Engineering Prototype?
            </h2>
            <p className="text-xs sm:text-sm text-slate-400 max-w-xl mx-auto mb-8">
              Upload your STL models for instant pricing, preview your PCB designs, or
              message our engineers directly to request a custom quote.
            </p>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mb-10">
              <div className="bg-slate-900 p-5 rounded-2xl border border-slate-800 text-center">
                <Mail className="w-6 h-6 text-blue-400 mx-auto mb-2" aria-hidden="true" />
                <span className="text-xs font-bold text-white block">Email Direct</span>
                <a
                  href={`mailto:${CONTACT_EMAIL}`}
                  className="text-xs text-blue-400 hover:underline break-all"
                >
                  {CONTACT_EMAIL}
                </a>
              </div>

              <div className="bg-slate-900 p-5 rounded-2xl border border-slate-800 text-center">
                <Phone
                  className="w-6 h-6 text-emerald-400 mx-auto mb-2"
                  aria-hidden="true"
                />
                <span className="text-xs font-bold text-white block">
                  WhatsApp Hotline
                </span>
                <a
                  href={WHATSAPP_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-xs text-emerald-400 font-mono hover:underline"
                >
                  {CONTACT_PHONE_DISPLAY}
                </a>
              </div>

              <div className="bg-slate-900 p-5 rounded-2xl border border-slate-800 text-center">
                <ExternalLink
                  className="w-6 h-6 text-indigo-400 mx-auto mb-2"
                  aria-hidden="true"
                />
                <span className="text-xs font-bold text-white block">
                  Facebook Community
                </span>
                <a
                  href={FACEBOOK_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-xs text-indigo-400 hover:underline"
                >
                  Vision Craft Page
                </a>
              </div>
            </div>

            <div className="flex flex-wrap justify-center items-center gap-3">
              <Link
                href="/register"
                className="px-6 py-3 bg-blue-600 hover:bg-blue-500 text-white font-semibold text-xs sm:text-sm rounded-xl shadow-lg shadow-blue-600/25 transition"
              >
                Register Customer Account
              </Link>
              <a
                href={`${WHATSAPP_URL}?text=Hi%20Vision%20Craft!%20I'd%20like%20to%20discuss%20a%20new%20project.`}
                target="_blank"
                rel="noopener noreferrer"
                className="px-6 py-3 bg-emerald-600 hover:bg-emerald-500 text-white font-semibold text-xs sm:text-sm rounded-xl shadow-lg transition flex items-center space-x-2"
              >
                <Image
                  src="/images/whatsapp.webp"
                  alt=""
                  width={18}
                  height={18}
                  className="brightness-0 invert object-contain"
                />
                <span>Chat Directly on WhatsApp</span>
              </a>
            </div>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}
