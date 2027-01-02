import Link from "next/link";
import Image from "next/image";
import { WHATSAPP_URL } from "@/lib/seo";

export function FloatingWhatsAppButton() {
  return (
    <a
      href={`${WHATSAPP_URL}?text=Hi%20Vision%20Craft!%20I'm%20interested%20in%20your%203D%20printing%20and%20engineering%20services.`}
      target="_blank"
      rel="noopener noreferrer"
      aria-label="Chat with Vision Craft on WhatsApp"
      className="fixed bottom-6 right-6 z-50 flex items-center space-x-2 bg-emerald-600 hover:bg-emerald-500 text-white p-3.5 sm:px-5 sm:py-3.5 rounded-full shadow-2xl hover:scale-105 transition-all duration-300 border-2 border-emerald-400/40 group"
      title="Chat with Vision Craft on WhatsApp"
    >
      <div className="relative w-7 h-7 flex items-center justify-center">
        <Image
          src="/images/whatsapp.webp"
          alt=""
          width={28}
          height={28}
          className="object-contain filter brightness-0 invert"
        />
      </div>
      <span className="hidden sm:inline font-bold text-xs tracking-wide">
        Quick WhatsApp Chat
      </span>
    </a>
  );
}

export function PublicFooter() {
  return (
    <footer className="bg-slate-950 border-t border-slate-800/80 py-12 text-slate-400 text-xs">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8 pb-8 border-b border-slate-800/80">
          <div className="flex items-start space-x-3">
            <div className="w-9 h-9 rounded-lg bg-slate-900 border border-slate-700/80 p-1 flex items-center justify-center shrink-0">
              <Image
                src="/logo-icon.png"
                alt="Vision Craft logo"
                width={28}
                height={28}
                className="rounded object-contain"
              />
            </div>
            <div>
              <span className="font-bold text-sm text-white block">Vision Craft</span>
              <p className="text-[11px] text-slate-500 mt-1 leading-relaxed max-w-xs">
                3D printing, CAD modelling, PCB prototyping, and custom engineering
                projects for students, startups, engineers, and businesses in Sri Lanka.
              </p>
            </div>
          </div>

          <div>
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-200 mb-3">
              <Link href="/services" className="hover:text-white transition">
                Services
              </Link>
            </h2>
            <ul className="space-y-2 text-xs">
              <li>
                <Link href="/services" className="text-blue-400 hover:text-blue-300 transition font-medium">
                  View All Services
                </Link>
              </li>
              <li>
                <Link href="/services/3d-printing" className="hover:text-white transition">
                  3D Printing Services
                </Link>
              </li>
              <li>
                <Link href="/services/3d-design" className="hover:text-white transition">
                  3D CAD Design &amp; Modelling
                </Link>
              </li>
              <li>
                <Link href="/services/pcb-design" className="hover:text-white transition">
                  PCB Design &amp; Prototyping
                </Link>
              </li>
              <li>
                <Link
                  href="/services/engineering-projects"
                  className="hover:text-white transition"
                >
                  Engineering Projects &amp; IoT
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-200 mb-3">
              Tools &amp; Portal
            </h2>
            <ul className="space-y-2 text-xs">
              <li>
                <Link href="/3d-printing" className="hover:text-white transition">
                  3D Slicer &amp; Instant Quote
                </Link>
              </li>
              <li>
                <Link href="/pcb-printing" className="hover:text-white transition">
                  PCB Gerber Viewer &amp; Quote
                </Link>
              </li>
              <li>
                <Link href="/portal" className="hover:text-white transition">
                  Customer Portal
                </Link>
              </li>
              <li>
                <Link href="/contact" className="hover:text-white transition">
                  Contact Us
                </Link>
              </li>
              <li>
                <Link href="/login" className="hover:text-white transition">
                  Sign In / Register
                </Link>
              </li>
            </ul>
          </div>
        </div>

        <div className="pt-6 flex flex-col sm:flex-row items-center justify-between gap-3 text-[11px] text-slate-500">
          <p>&copy; {new Date().getFullYear()} Vision Craft. All rights reserved.</p>
          <p>Serving customers across Sri Lanka</p>
        </div>
      </div>
    </footer>
  );
}
