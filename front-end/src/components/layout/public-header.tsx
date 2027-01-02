"use client";

import { useState, useEffect, useRef } from "react";
import Link from "next/link";
import Image from "next/image";
import { usePathname } from "next/navigation";
import { getStoredUser, clearAuthSession, AuthUser, isFounder } from "@/lib/auth";
import {
  Layers,
  Cpu,
  ChevronDown,
  Menu,
  X,
  User,
  LogOut,
  Box,
  Wrench,
  ArrowRight,
} from "lucide-react";

interface PublicHeaderProps {
  onHomepage?: boolean;
}

const SERVICE_NAV_ITEMS = [
  { label: "3D Printing", href: "/services/3d-printing", icon: Layers, accent: "text-blue-400" },
  { label: "3D Design", href: "/services/3d-design", icon: Box, accent: "text-indigo-400" },
  { label: "PCB Design", href: "/services/pcb-design", icon: Cpu, accent: "text-emerald-400" },
  {
    label: "Engineering Projects",
    href: "/services/engineering-projects",
    icon: Wrench,
    accent: "text-sky-400",
  },
];

export function PublicHeader({ onHomepage = false }: PublicHeaderProps) {
  const pathname = usePathname();
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [servicesOpen, setServicesOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    setCurrentUser(getStoredUser());
  }, []);

  // Close menus whenever route changes
  useEffect(() => {
    setServicesOpen(false);
    setMobileMenuOpen(false);
  }, [pathname]);

  // Close dropdown on outside click or Escape
  useEffect(() => {
    if (!servicesOpen) return;

    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setServicesOpen(false);
      }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setServicesOpen(false);
        triggerRef.current?.focus();
      }
    };

    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [servicesOpen]);

  const handleLogout = () => {
    clearAuthSession();
    setCurrentUser(null);
    window.location.reload();
  };

  const sectionHref = (hash: string) => (onHomepage ? `#${hash}` : `/#${hash}`);

  return (
    <header className="sticky top-0 z-40 bg-slate-950/85 backdrop-blur-md border-b border-slate-800/80">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-20 flex items-center justify-between">
        {/* Logo & Brand Identity */}
        <Link href="/" className="flex items-center space-x-3 group shrink-0">
          <div className="w-11 h-11 rounded-xl bg-slate-900 border border-slate-700/80 p-1 flex items-center justify-center shadow-lg group-hover:border-blue-500 transition-colors shrink-0">
            <Image
              src="/logo-icon.png"
              alt="Vision Craft logo"
              width={36}
              height={36}
              priority
              className="rounded-lg object-contain"
            />
          </div>
          <div>
            <span className="text-xl font-extrabold tracking-tight text-white block leading-none">
              Vision <span className="text-blue-500">Craft</span>
            </span>
            <span className="text-[10px] text-slate-400 font-medium block mt-1 leading-tight max-w-[210px]">
              3D Printing, PCB Design &amp; Engineering Projects | Sri Lanka
            </span>
          </div>
        </Link>

        {/* Desktop Navigation Links */}
        <nav
          aria-label="Primary navigation"
          className="hidden lg:flex items-center space-x-5 xl:space-x-7 text-sm font-medium text-slate-300"
        >
          {/* Services Dropdown */}
          <div
            ref={dropdownRef}
            className="relative"
            onMouseEnter={() => setServicesOpen(true)}
            onMouseLeave={() => setServicesOpen(false)}
            onBlur={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
                setServicesOpen(false);
              }
            }}
          >
            <button
              ref={triggerRef}
              type="button"
              onClick={() => setServicesOpen((prev) => !prev)}
              aria-expanded={servicesOpen}
              aria-haspopup="menu"
              aria-controls="desktop-services-menu"
              className={`inline-flex items-center space-x-1 py-2 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 rounded-md ${
                pathname?.startsWith("/services")
                  ? "text-blue-400"
                  : "hover:text-blue-400"
              }`}
            >
              <span>Services</span>
              <ChevronDown
                className={`w-4 h-4 transition-transform duration-150 ${
                  servicesOpen ? "rotate-180 text-blue-400" : ""
                }`}
                aria-hidden="true"
              />
            </button>

            {servicesOpen && (
              <div
                id="desktop-services-menu"
                role="menu"
                aria-label="Services menu"
                className="absolute left-0 top-full pt-2 w-64 z-50"
              >
                <div className="bg-slate-900 border border-slate-800 rounded-xl shadow-2xl p-2 space-y-0.5">
                  {SERVICE_NAV_ITEMS.map((item) => {
                    const Icon = item.icon;
                    const isActive = pathname === item.href;
                    return (
                      <Link
                        key={item.href}
                        href={item.href}
                        role="menuitem"
                        onClick={() => setServicesOpen(false)}
                        className={`flex items-center space-x-2.5 px-3 py-2.5 rounded-lg text-xs font-semibold transition focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
                          isActive
                            ? "bg-blue-600/15 text-blue-300"
                            : "text-slate-200 hover:bg-slate-800 hover:text-white"
                        }`}
                      >
                        <Icon className={`w-4 h-4 shrink-0 ${item.accent}`} aria-hidden="true" />
                        <span>{item.label}</span>
                      </Link>
                    );
                  })}
                  <div className="my-1 border-t border-slate-800" />
                  <Link
                    href="/services"
                    role="menuitem"
                    onClick={() => setServicesOpen(false)}
                    className={`flex items-center justify-between px-3 py-2.5 rounded-lg text-xs font-semibold transition focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500 ${
                      pathname === "/services"
                        ? "bg-blue-600/15 text-blue-300"
                        : "text-blue-400 hover:bg-slate-800 hover:text-blue-300"
                    }`}
                  >
                    <span>View All Services</span>
                    <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
                  </Link>
                </div>
              </div>
            )}
          </div>

          <a href={sectionHref("capabilities")} className="hover:text-blue-400 transition-colors">
            Capabilities
          </a>
          <a href={sectionHref("showcase")} className="hover:text-blue-400 transition-colors">
            Showcase
          </a>
          <a href={sectionHref("locations")} className="hover:text-blue-400 transition-colors">
            Locations
          </a>
          <Link
            href="/contact"
            className={`transition-colors ${
              pathname === "/contact" ? "text-blue-400" : "hover:text-blue-400"
            }`}
          >
            Contact
          </Link>
          <Link
            href="/3d-printing"
            className="text-blue-400 hover:text-blue-300 transition-colors flex items-center space-x-1"
          >
            <Layers className="w-4 h-4" aria-hidden="true" />
            <span>3D Slicer</span>
          </Link>
          <Link
            href="/pcb-printing"
            className="text-emerald-400 hover:text-emerald-300 transition-colors flex items-center space-x-1"
          >
            <Cpu className="w-4 h-4" aria-hidden="true" />
            <span>PCB Printing</span>
          </Link>
        </nav>

        {/* Authentication & Portal Actions */}
        <div className="hidden sm:flex items-center space-x-3 shrink-0">
          {currentUser ? (
            <div className="flex items-center space-x-2">
              {isFounder(currentUser) ? (
                <Link
                  href="/admin"
                  className="px-3.5 py-2 bg-amber-500/20 text-amber-300 border border-amber-500/40 hover:bg-amber-500/30 rounded-xl text-xs font-semibold transition"
                >
                  Founder Admin Hub
                </Link>
              ) : (
                <Link
                  href="/portal"
                  className="px-3.5 py-2 bg-blue-600/20 text-blue-400 border border-blue-500/40 hover:bg-blue-600/30 rounded-xl text-xs font-semibold transition flex items-center space-x-1.5"
                >
                  <User className="w-3.5 h-3.5" aria-hidden="true" />
                  <span>My Portal</span>
                </Link>
              )}

              <button
                type="button"
                onClick={handleLogout}
                className="p-2 text-slate-400 hover:text-rose-400 rounded-lg hover:bg-slate-900 transition"
                title="Sign Out"
                aria-label="Sign Out"
              >
                <LogOut className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
          ) : (
            <>
              <Link
                href="/login"
                className="px-4 py-2 text-xs font-semibold text-slate-200 hover:text-white transition"
              >
                Sign In
              </Link>
              <Link
                href="/register"
                className="px-4 py-2 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-xl shadow-md transition shadow-blue-600/20"
              >
                Register Account
              </Link>
            </>
          )}
        </div>

        {/* Mobile menu trigger */}
        <div className="flex lg:hidden">
          <button
            type="button"
            onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
            className="p-2 text-slate-400 hover:text-white"
            aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
            aria-expanded={mobileMenuOpen}
          >
            {mobileMenuOpen ? (
              <X className="w-6 h-6" aria-hidden="true" />
            ) : (
              <Menu className="w-6 h-6" aria-hidden="true" />
            )}
          </button>
        </div>
      </div>

      {/* Mobile menu dropdown */}
      {mobileMenuOpen && (
        <nav
          aria-label="Mobile navigation"
          className="lg:hidden bg-slate-900 border-b border-slate-800 px-4 pt-3 pb-6 space-y-3"
        >
          <Link
            href="/services"
            onClick={() => setMobileMenuOpen(false)}
            className="block text-sm font-medium text-slate-200 py-2 border-b border-slate-800"
          >
            Services
          </Link>
          <Link
            href="/services/3d-printing"
            onClick={() => setMobileMenuOpen(false)}
            className="block text-xs font-medium text-slate-300 pl-3 py-1"
          >
            3D Printing
          </Link>
          <Link
            href="/services/3d-design"
            onClick={() => setMobileMenuOpen(false)}
            className="block text-xs font-medium text-slate-300 pl-3 py-1"
          >
            3D Design
          </Link>
          <Link
            href="/services/pcb-design"
            onClick={() => setMobileMenuOpen(false)}
            className="block text-xs font-medium text-slate-300 pl-3 py-1"
          >
            PCB Design
          </Link>
          <Link
            href="/services/engineering-projects"
            onClick={() => setMobileMenuOpen(false)}
            className="block text-xs font-medium text-slate-300 pl-3 py-1"
          >
            Engineering Projects
          </Link>
          <Link
            href="/services"
            onClick={() => setMobileMenuOpen(false)}
            className="block text-xs font-semibold text-blue-400 pl-3 py-1 border-b border-slate-800 pb-2"
          >
            View All Services &rarr;
          </Link>
          <a
            href={sectionHref("capabilities")}
            onClick={() => setMobileMenuOpen(false)}
            className="block text-sm font-medium text-slate-200 py-2 border-b border-slate-800"
          >
            Capabilities &amp; Materials
          </a>
          <a
            href={sectionHref("showcase")}
            onClick={() => setMobileMenuOpen(false)}
            className="block text-sm font-medium text-slate-200 py-2 border-b border-slate-800"
          >
            Gallery &amp; Showcase
          </a>
          <a
            href={sectionHref("locations")}
            onClick={() => setMobileMenuOpen(false)}
            className="block text-sm font-medium text-slate-200 py-2 border-b border-slate-800"
          >
            Locations
          </a>
          <Link
            href="/contact"
            onClick={() => setMobileMenuOpen(false)}
            className={`block text-sm font-medium py-2 border-b border-slate-800 ${
              pathname === "/contact" ? "text-blue-400" : "text-slate-200"
            }`}
          >
            Contact Us
          </Link>
          <div className="grid grid-cols-2 gap-2 pt-2">
            <Link
              href="/3d-printing"
              onClick={() => setMobileMenuOpen(false)}
              className="p-2.5 bg-blue-950/60 border border-blue-800/60 rounded-lg text-xs font-semibold text-blue-300 flex items-center space-x-1.5"
            >
              <Layers className="w-4 h-4" aria-hidden="true" />
              <span>3D Slicer Tool</span>
            </Link>
            <Link
              href="/pcb-printing"
              onClick={() => setMobileMenuOpen(false)}
              className="p-2.5 bg-emerald-950/60 border border-emerald-800/60 rounded-lg text-xs font-semibold text-emerald-300 flex items-center space-x-1.5"
            >
              <Cpu className="w-4 h-4" aria-hidden="true" />
              <span>PCB Gerber Tool</span>
            </Link>
          </div>
          <div className="pt-2 flex items-center space-x-2">
            {currentUser ? (
              <div className="flex w-full space-x-2">
                <Link
                  href={isFounder(currentUser) ? "/admin" : "/portal"}
                  className="flex-1 text-center py-2 bg-blue-600 rounded-lg text-xs font-semibold text-white"
                >
                  Open {isFounder(currentUser) ? "Founder Hub" : "Customer Portal"}
                </Link>
                <button
                  type="button"
                  onClick={handleLogout}
                  aria-label="Sign Out"
                  className="p-2 bg-slate-800 rounded-lg text-rose-400"
                >
                  <LogOut className="w-4 h-4" aria-hidden="true" />
                </button>
              </div>
            ) : (
              <div className="grid grid-cols-2 gap-2 w-full">
                <Link
                  href="/login"
                  className="text-center py-2 bg-slate-800 rounded-lg text-xs font-semibold text-white"
                >
                  Sign In
                </Link>
                <Link
                  href="/register"
                  className="text-center py-2 bg-blue-600 rounded-lg text-xs font-semibold text-white"
                >
                  Register
                </Link>
              </div>
            )}
          </div>
        </nav>
      )}
    </header>
  );
}
