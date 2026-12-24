"use client";

import { useState, useEffect, useRef } from "react";
import Link from "next/link";
import Image from "next/image";
import { usePathname } from "next/navigation";
import {
  Bell,
  Search,
  Activity,
  Layers,
  Cpu,
  User,
  LogOut,
  LogIn,
  UserPlus,
  Home,
  CheckCircle2,
  ChevronDown,
  LayoutDashboard,
  Shield,
} from "lucide-react";
import { SystemResourcesModal } from "@/components/system/system-resources-modal";
import { getStoredUser, clearAuthSession, isFounder, AuthUser } from "@/lib/auth";

interface HeaderProps {
  currentPartner: string;
  onPartnerChange: (partner: string) => void;
}

export function Header({ currentPartner, onPartnerChange }: HeaderProps) {
  const pathname = usePathname();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [mounted, setMounted] = useState(false);
  const [isResourceModalOpen, setIsResourceModalOpen] = useState(false);
  const [quickStats, setQuickStats] = useState<{ cpu: number; ram: number } | null>(null);
  const [isProfileDropdownOpen, setIsProfileDropdownOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setMounted(true);
    setUser(getStoredUser());

    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsProfileDropdownOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);

    const fetchQuickStats = async () => {
      try {
        const res = await fetch("/api/v1/system/resources");
        if (res.ok) {
          const data = await res.json();
          setQuickStats({
            cpu: data.host?.cpu_load_percent ?? 0,
            ram: data.process?.current_rss_mb ?? 0,
          });
        }
      } catch (err) {
        // Silently skip if backend not reachable
      }
    };

    fetchQuickStats();
    const timer = setInterval(fetchQuickStats, 8000);
    return () => {
      clearInterval(timer);
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, []);

  const handleLogout = () => {
    clearAuthSession();
    setUser(null);
    setIsProfileDropdownOpen(false);
    window.location.href = "/";
  };

  // If user is NOT a founder (Guest or Customer), render the Public Studio Navigation
  if (mounted && !isFounder(user)) {
    return (
      <header className="h-16 border-b border-slate-800 bg-slate-900/95 backdrop-blur-md px-4 sm:px-6 flex items-center justify-between sticky top-0 z-30 shadow-md">
        {/* Brand & Studio Links */}
        <div className="flex items-center space-x-6">
          <Link href="/" className="flex items-center space-x-2.5 group">
            <div className="w-8 h-8 rounded-lg overflow-hidden bg-slate-800 flex items-center justify-center shrink-0 border border-slate-700 shadow-xs group-hover:scale-105 transition-transform">
              <Image
                src="/logo.jpg"
                alt="VisionCraft"
                width={32}
                height={32}
                className="object-contain"
                priority
              />
            </div>
            <div>
              <span className="font-bold text-sm tracking-tight text-white block leading-none">
                VisionCraft
              </span>
              <span className="text-[10px] text-blue-400 font-medium block mt-0.5">
                Engineering Studio
              </span>
            </div>
          </Link>

          {/* Navigation Links for Studio Visitors */}
          <nav className="hidden md:flex items-center space-x-1 text-xs">
            <Link
              href="/"
              className={`px-3 py-1.5 rounded-lg transition-colors flex items-center space-x-1.5 ${
                pathname === "/"
                  ? "bg-slate-800 text-white font-semibold"
                  : "text-slate-300 hover:text-white hover:bg-slate-800/60"
              }`}
            >
              <Home className="w-3.5 h-3.5" />
              <span>Home</span>
            </Link>

            <Link
              href="/3d-printing"
              className={`px-3 py-1.5 rounded-lg transition-colors flex items-center space-x-1.5 ${
                pathname === "/3d-printing"
                  ? "bg-blue-600 text-white font-semibold"
                  : "text-slate-300 hover:text-white hover:bg-slate-800/60"
              }`}
            >
              <Layers className="w-3.5 h-3.5 text-blue-400" />
              <span>3D Printing</span>
            </Link>

            <Link
              href="/engineering"
              className={`px-3 py-1.5 rounded-lg transition-colors flex items-center space-x-1.5 ${
                pathname === "/engineering"
                  ? "bg-emerald-600 text-white font-semibold"
                  : "text-slate-300 hover:text-white hover:bg-slate-800/60"
              }`}
            >
              <Cpu className="w-3.5 h-3.5 text-emerald-400" />
              <span>PCB Printing</span>
            </Link>
          </nav>
        </div>

        {/* Guest / Customer Actions */}
        <div className="flex items-center space-x-2.5">
          {user ? (
            <div className="flex items-center space-x-3">
              <Link
                href="/portal"
                className="px-3 py-1.5 rounded-lg bg-blue-600/20 text-blue-300 border border-blue-500/30 hover:bg-blue-600/30 text-xs font-semibold flex items-center space-x-1.5 transition"
              >
                <User className="w-3.5 h-3.5" />
                <span>My Portal</span>
              </Link>
              <span className="hidden sm:inline text-xs font-medium text-slate-300">
                {user.full_name}
              </span>
              <button
                type="button"
                onClick={handleLogout}
                className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-slate-800 transition"
                title="Log out"
              >
                <LogOut className="w-4 h-4" />
              </button>
            </div>
          ) : (
            <div className="flex items-center space-x-2">
              <Link
                href="/portal"
                className="hidden sm:flex items-center space-x-1 px-3 py-1.5 text-xs font-semibold text-slate-300 hover:text-white transition"
              >
                <User className="w-3.5 h-3.5 text-blue-400" />
                <span>Customer Portal</span>
              </Link>
              <Link
                href="/login"
                className="px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-200 hover:bg-slate-800 transition flex items-center space-x-1"
              >
                <LogIn className="w-3.5 h-3.5" />
                <span>Sign In</span>
              </Link>
              <Link
                href="/register"
                className="px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold shadow-sm transition flex items-center space-x-1"
              >
                <UserPlus className="w-3.5 h-3.5" />
                <span>Register</span>
              </Link>
            </div>
          )}
        </div>
      </header>
    );
  }

  // Authorized Founders Management Header
  return (
    <>
      <header className="h-16 border-b border-slate-200 bg-white px-6 flex items-center justify-between sticky top-0 z-30">
        <div className="flex items-center space-x-4">
          <div className="relative w-64 md:w-80">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="Search quotations, CAD models, stock, ledger..."
              className="w-full pl-9 pr-4 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500 text-slate-800"
            />
          </div>

          {/* Live System Resource Monitoring Pill */}
          <button
            type="button"
            onClick={() => setIsResourceModalOpen(true)}
            className="hidden sm:flex items-center space-x-2 text-xs font-medium text-slate-700 bg-slate-100 hover:bg-slate-200 px-2.5 py-1 rounded-full border border-slate-300 transition-all cursor-pointer shadow-xs"
            title="Inspect system & per-module computational resource consumption (/api/v1/system/resources)"
          >
            <Activity className="w-3.5 h-3.5 text-blue-600 animate-pulse" />
            <span className="font-mono text-[11px] font-semibold text-slate-800">
              {quickStats ? `CPU: ${quickStats.cpu}% • RAM: ${quickStats.ram}MB` : "Live Resources"}
            </span>
          </button>
        </div>

        <div className="flex items-center space-x-4">
          {/* Partner Switcher */}
          <div className="flex items-center space-x-2">
            <span className="text-xs text-slate-500 font-medium hidden sm:inline">
              Active Partner:
            </span>
            <select
              value={currentPartner}
              onChange={(e) => onPartnerChange(e.target.value)}
              className="text-xs font-semibold bg-slate-100 border border-slate-300 rounded-md px-2.5 py-1 text-slate-800 focus:outline-none focus:ring-2 focus:ring-blue-500 cursor-pointer"
            >
              <option value="Janitha">Janitha (Founder)</option>
              <option value="Lalitha">Lalitha (Founder)</option>
              <option value="Thakshila">Thakshila (Founder)</option>
              <option value="Melanka">Melanka (Founder)</option>
              <option value="Super Administrator">Super Admin</option>
            </select>
          </div>

          <button className="text-slate-400 hover:text-slate-600 p-1.5 rounded-full hover:bg-slate-100 transition-colors">
            <Bell className="w-4 h-4" />
          </button>

          {/* User Profile / Avatar Dropdown at Top-Right Corner */}
          <div className="relative" ref={dropdownRef}>
            <button
              type="button"
              onClick={() => setIsProfileDropdownOpen(!isProfileDropdownOpen)}
              className="flex items-center space-x-2 p-1 rounded-full hover:ring-2 hover:ring-blue-500 transition focus:outline-none"
              title="User Account & Profile"
            >
              <div className="w-8 h-8 rounded-full bg-blue-600 text-white font-bold text-xs flex items-center justify-center shadow-xs overflow-hidden border border-blue-700">
                {currentPartner.charAt(0)}
              </div>
              <ChevronDown className="w-3.5 h-3.5 text-slate-500 hidden sm:block" />
            </button>

            {isProfileDropdownOpen && (
              <div className="absolute right-0 mt-2 w-64 bg-white rounded-xl shadow-xl border border-slate-200 py-2 z-50 animate-in fade-in slide-in-from-top-2 duration-150">
                <div className="px-4 py-3 border-b border-slate-100">
                  <div className="flex items-center space-x-2 mb-1">
                    <span className="font-semibold text-sm text-slate-900 truncate">
                      {user?.full_name || currentPartner}
                    </span>
                    <span className="text-[10px] bg-blue-100 text-blue-700 font-bold px-1.5 py-0.5 rounded-full">
                      Founder
                    </span>
                  </div>
                  <p className="text-xs text-slate-500 truncate">
                    {user?.email || `${currentPartner.toLowerCase().replace(/\s+/g, "")}@visioncraft.lk`}
                  </p>
                </div>

                <div className="py-1">
                  <Link
                    href="/admin"
                    onClick={() => setIsProfileDropdownOpen(false)}
                    className="flex items-center space-x-2.5 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-blue-600 transition"
                  >
                    <LayoutDashboard className="w-4 h-4 text-slate-400" />
                    <span>Executive Dashboard</span>
                  </Link>

                  <Link
                    href="/portal"
                    onClick={() => setIsProfileDropdownOpen(false)}
                    className="flex items-center space-x-2.5 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-blue-600 transition"
                  >
                    <User className="w-4 h-4 text-slate-400" />
                    <span>Customer Portal View</span>
                  </Link>

                  <Link
                    href="/system"
                    onClick={() => setIsProfileDropdownOpen(false)}
                    className="flex items-center space-x-2.5 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50 hover:text-blue-600 transition"
                  >
                    <Shield className="w-4 h-4 text-slate-400" />
                    <span>System Resources</span>
                  </Link>
                </div>

                <div className="border-t border-slate-100 pt-1 mt-1">
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="w-full flex items-center space-x-2.5 px-4 py-2 text-xs font-semibold text-rose-600 hover:bg-rose-50 transition text-left"
                  >
                    <LogOut className="w-4 h-4 text-rose-500" />
                    <span>Sign Out / Log Out</span>
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </header>

      {/* System Resources Modal */}
      <SystemResourcesModal
        isOpen={isResourceModalOpen}
        onClose={() => setIsResourceModalOpen(false)}
      />
    </>
  );
}
