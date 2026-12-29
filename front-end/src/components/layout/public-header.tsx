"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import Image from "next/image";
import { getStoredUser, clearAuthSession, AuthUser, isFounder } from "@/lib/auth";
import { Layers, Cpu, Menu, X, User, LogOut } from "lucide-react";

interface PublicHeaderProps {
  onHomepage?: boolean;
}

export function PublicHeader({ onHomepage = false }: PublicHeaderProps) {
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  useEffect(() => {
    setCurrentUser(getStoredUser());
  }, []);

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
          <a href={sectionHref("services")} className="hover:text-blue-400 transition-colors">
            Services
          </a>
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
          <a
            href={sectionHref("services")}
            onClick={() => setMobileMenuOpen(false)}
            className="block text-sm font-medium text-slate-200 py-2 border-b border-slate-800"
          >
            Services
          </a>
          <Link
            href="/services/3d-printing"
            onClick={() => setMobileMenuOpen(false)}
            className="block text-xs font-medium text-slate-300 pl-3 py-1"
          >
            3D Printing Services
          </Link>
          <Link
            href="/services/3d-design"
            onClick={() => setMobileMenuOpen(false)}
            className="block text-xs font-medium text-slate-300 pl-3 py-1"
          >
            3D CAD Design &amp; Modelling
          </Link>
          <Link
            href="/services/pcb-design"
            onClick={() => setMobileMenuOpen(false)}
            className="block text-xs font-medium text-slate-300 pl-3 py-1"
          >
            PCB Design &amp; Prototyping
          </Link>
          <Link
            href="/services/engineering-projects"
            onClick={() => setMobileMenuOpen(false)}
            className="block text-xs font-medium text-slate-300 pl-3 py-1 border-b border-slate-800 pb-2"
          >
            Engineering Projects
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
            Locations &amp; Contact
          </a>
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
