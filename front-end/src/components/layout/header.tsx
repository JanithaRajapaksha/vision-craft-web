"use client";

import { useState, useEffect, useRef } from "react";
import Link from "next/link";
import Image from "next/image";
import { usePathname } from "next/navigation";
import {
  Activity,
  Bell,
  Layers,
  Cpu,
  User,
  LogOut,
  LogIn,
  UserPlus,
  Home,
  ChevronDown,
  Menu,
  X,
  ShoppingBag,
  FileText,
  Server,
  Wallet,
  KeyRound,
} from "lucide-react";
import { SystemResourcesModal } from "@/components/system/system-resources-modal";
import { ThemeToggle } from "@/components/theme/theme-toggle";
import { getStoredUser, getStoredToken, clearAuthSession, isFounder, AuthUser } from "@/lib/auth";

interface HeaderNotification {
  id: string;
  kind: "QUOTE_REQUEST" | "ORDER";
  reference: string;
  customer_name: string;
  title: string;
  detail: string;
  status: string;
  created_at: string;
  href: string;
}

const NOTIF_LAST_SEEN_KEY = "visioncraft_notifications_last_seen";

function timeAgo(iso: string): string {
  if (!iso) return "";
  const diffSec = Math.max(0, Math.floor((Date.now() - new Date(iso).getTime()) / 1000));
  if (diffSec < 60) return "just now";
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  const diffDay = Math.floor(diffHr / 24);
  return `${diffDay}d ago`;
}

interface HeaderProps {
  currentPartner: string;
  onPartnerChange?: (partner: string) => void;
}

const SHOW_SYSTEM_HEALTH = false;

const FOUNDER_NAV_ITEMS = [
  { name: "Accounts", href: "/admin", icon: Wallet },
  { name: "Orders", href: "/orders", icon: ShoppingBag },
  { name: "3D Printing", href: "/3d-printing", icon: Layers },
  { name: "PCB Printing", href: "/pcb-printing", icon: Cpu },
  ...(SHOW_SYSTEM_HEALTH ? [{ name: "System Health", href: "/system", icon: Server }] : []),
];

export function Header({ currentPartner }: HeaderProps) {
  const pathname = usePathname();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [mounted, setMounted] = useState(false);
  const [isResourceModalOpen, setIsResourceModalOpen] = useState(false);
  const [quickStats, setQuickStats] = useState<{ cpu: number; ram: number } | null>(null);
  const [isProfileDropdownOpen, setIsProfileDropdownOpen] = useState(false);
  const [isNotifOpen, setIsNotifOpen] = useState(false);
  const [notifications, setNotifications] = useState<HeaderNotification[]>([]);
  const [lastSeenAt, setLastSeenAt] = useState<number>(0);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const dropdownRef = useRef<HTMLDivElement>(null);
  const notifRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    setMounted(true);
    const stored = getStoredUser();
    setUser(stored);
    try {
      const savedSeen = Number(localStorage.getItem(NOTIF_LAST_SEEN_KEY) || "0");
      if (!Number.isNaN(savedSeen)) setLastSeenAt(savedSeen);
    } catch {
      // ignore storage errors
    }

    const handleClickOutside = (event: MouseEvent) => {
      if (dropdownRef.current && !dropdownRef.current.contains(event.target as Node)) {
        setIsProfileDropdownOpen(false);
      }
      if (notifRef.current && !notifRef.current.contains(event.target as Node)) {
        setIsNotifOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);

    // Only poll live system telemetry & founder notifications for authorized founders
    let statsTimer: ReturnType<typeof setInterval> | null = null;
    let notifTimer: ReturnType<typeof setInterval> | null = null;
    if (isFounder(stored)) {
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
        } catch {
          // Silently skip if backend not reachable
        }
      };

      const fetchNotifications = async () => {
        try {
          const token = getStoredToken();
          if (!token) return;
          const res = await fetch("/api/v1/commercial/notifications?limit=15", {
            headers: { Authorization: `Bearer ${token}` },
          });
          if (res.ok) {
            const data = await res.json();
            setNotifications(Array.isArray(data.items) ? data.items : []);
          }
        } catch {
          // Silently skip if backend not reachable
        }
      };

      if (SHOW_SYSTEM_HEALTH) {
        fetchQuickStats();
        statsTimer = setInterval(fetchQuickStats, 10000);
      }
      fetchNotifications();
      notifTimer = setInterval(fetchNotifications, 30000);
    }

    return () => {
      if (statsTimer) clearInterval(statsTimer);
      if (notifTimer) clearInterval(notifTimer);
      document.removeEventListener("mousedown", handleClickOutside);
    };
  }, []);

  const unreadCount = notifications.filter((n) => {
    const t = new Date(n.created_at).getTime();
    return !Number.isNaN(t) && t > lastSeenAt;
  }).length;

  const toggleNotifications = () => {
    const next = !isNotifOpen;
    setIsNotifOpen(next);
    setIsProfileDropdownOpen(false);
    if (next) {
      const now = Date.now();
      setLastSeenAt(now);
      try {
        localStorage.setItem(NOTIF_LAST_SEEN_KEY, String(now));
      } catch {
        // ignore storage errors
      }
    }
  };

  // Close mobile menu when navigating
  useEffect(() => {
    setMobileMenuOpen(false);
  }, [pathname]);

  const handleLogout = () => {
    clearAuthSession();
    setUser(null);
    setIsProfileDropdownOpen(false);
    setMobileMenuOpen(false);
    window.location.href = "/";
  };

  // Public / Customer Header
  if (mounted && !isFounder(user)) {
    return (
      <header className="border-b border-slate-800 bg-slate-900/95 backdrop-blur-md sticky top-0 z-30 shadow-md">
        <div className="h-16 px-4 sm:px-6 flex items-center justify-between">
          {/* Brand & Studio Links */}
          <div className="flex items-center space-x-6">
            <Link href="/" className="flex items-center space-x-2.5 group">
              <div className="w-8 h-8 rounded-lg overflow-hidden bg-slate-800 flex items-center justify-center shrink-0 border border-slate-700">
                <Image
                  src="/logo-icon.png"
                  alt="Vision Craft"
                  width={32}
                  height={32}
                  className="object-contain"
                  priority
                />
              </div>
              <span className="font-bold text-sm tracking-tight text-white">
                Vision Craft
              </span>
            </Link>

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
                <Layers className="w-3.5 h-3.5" />
                <span>3D Printing</span>
              </Link>
              <Link
                href="/pcb-printing"
                className={`px-3 py-1.5 rounded-lg transition-colors flex items-center space-x-1.5 ${
                  pathname === "/pcb-printing"
                    ? "bg-emerald-600 text-white font-semibold"
                    : "text-slate-300 hover:text-white hover:bg-slate-800/60"
                }`}
              >
                <Cpu className="w-3.5 h-3.5" />
                <span>PCB Printing</span>
              </Link>
            </nav>
          </div>

          {/* Right Actions + Mobile Toggle */}
          <div className="flex items-center space-x-2">
            <ThemeToggle variant="dark" />
            {user ? (
              <div className="hidden sm:flex items-center space-x-2">
                <Link
                  href="/portal"
                  className="px-3 py-1.5 rounded-lg bg-blue-600/20 text-blue-300 border border-blue-500/30 hover:bg-blue-600/30 text-xs font-semibold flex items-center space-x-1.5 transition"
                >
                  <User className="w-3.5 h-3.5" />
                  <span>My Portal</span>
                </Link>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-slate-800 transition cursor-pointer"
                  title="Sign out"
                >
                  <LogOut className="w-4 h-4" />
                </button>
              </div>
            ) : (
              <div className="hidden sm:flex items-center space-x-2">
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

            <button
              type="button"
              onClick={() => setMobileMenuOpen((v) => !v)}
              className="md:hidden p-2 rounded-lg text-slate-300 hover:text-white hover:bg-slate-800 cursor-pointer"
              aria-label="Toggle navigation menu"
            >
              {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>
          </div>
        </div>

        {/* Mobile Public Menu */}
        {mobileMenuOpen && (
          <div className="md:hidden border-t border-slate-800 bg-slate-900 px-4 py-3 space-y-1 text-sm">
            <Link href="/" className="flex items-center space-x-2.5 px-3 py-2 rounded-lg text-slate-200 hover:bg-slate-800">
              <Home className="w-4 h-4 text-slate-400" />
              <span>Home</span>
            </Link>
            <Link href="/3d-printing" className="flex items-center space-x-2.5 px-3 py-2 rounded-lg text-slate-200 hover:bg-slate-800">
              <Layers className="w-4 h-4 text-blue-400" />
              <span>3D Printing</span>
            </Link>
            <Link href="/pcb-printing" className="flex items-center space-x-2.5 px-3 py-2 rounded-lg text-slate-200 hover:bg-slate-800">
              <Cpu className="w-4 h-4 text-emerald-400" />
              <span>PCB Printing</span>
            </Link>
            <div className="pt-2 mt-2 border-t border-slate-800 flex items-center gap-2">
              {user ? (
                <>
                  <Link href="/portal" className="flex-1 text-center py-2 rounded-lg bg-blue-600 text-white text-xs font-semibold">
                    My Portal
                  </Link>
                  <button
                    type="button"
                    onClick={handleLogout}
                    className="px-3 py-2 rounded-lg bg-slate-800 text-rose-400 text-xs font-semibold cursor-pointer"
                  >
                    Sign Out
                  </button>
                </>
              ) : (
                <>
                  <Link href="/login" className="flex-1 text-center py-2 rounded-lg bg-slate-800 text-white text-xs font-semibold">
                    Sign In
                  </Link>
                  <Link href="/register" className="flex-1 text-center py-2 rounded-lg bg-blue-600 text-white text-xs font-semibold">
                    Register
                  </Link>
                </>
              )}
            </div>
          </div>
        )}
      </header>
    );
  }

  // Founder Management Header
  return (
    <>
      <header className="border-b border-slate-200 bg-white sticky top-0 z-30">
        <div className="h-16 px-4 sm:px-6 flex items-center justify-between gap-3">
          <div className="flex items-center space-x-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen((v) => !v)}
              className="md:hidden p-2 -ml-2 rounded-lg text-slate-600 hover:bg-slate-100 cursor-pointer"
              aria-label="Toggle navigation menu"
            >
              {mobileMenuOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>

            <Link href="/" className="md:hidden font-bold text-sm tracking-tight text-slate-900 shrink-0">
              Vision Craft
            </Link>

            {/* Live System Resource Pill (hidden when SHOW_SYSTEM_HEALTH is false) */}
            {SHOW_SYSTEM_HEALTH && (
              <button
                type="button"
                onClick={() => setIsResourceModalOpen(true)}
                className="hidden sm:flex items-center space-x-2 text-xs font-medium text-slate-600 bg-slate-100 hover:bg-slate-200 px-3 py-1.5 rounded-full border border-slate-200 transition-colors cursor-pointer"
                title="Inspect live CPU and RAM usage"
              >
                <Activity className="w-3.5 h-3.5 text-blue-600" />
                <span className="font-mono text-[11px] font-semibold text-slate-700">
                  {quickStats ? `CPU ${quickStats.cpu}% · RAM ${quickStats.ram} MB` : "System status"}
                </span>
              </button>
            )}
          </div>

          <div className="flex items-center space-x-2 shrink-0">
            <ThemeToggle variant="light" />

            {/* Founder Notifications Bell */}
            <div className="relative" ref={notifRef}>
              <button
                type="button"
                onClick={toggleNotifications}
                className="relative p-2 rounded-lg text-slate-600 hover:text-slate-900 hover:bg-slate-100 transition cursor-pointer"
                title="Customer orders & quote notifications"
                aria-label="Notifications"
              >
                <Bell className="w-4 h-4" />
                {unreadCount > 0 && (
                  <span className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-1 rounded-full bg-rose-600 text-white text-[10px] font-bold flex items-center justify-center">
                    {unreadCount > 9 ? "9+" : unreadCount}
                  </span>
                )}
              </button>

              {isNotifOpen && (
                <div className="absolute right-0 mt-2 w-80 bg-white rounded-xl shadow-xl border border-slate-200 overflow-hidden z-50">
                  <div className="px-4 py-2.5 border-b border-slate-100 flex items-center justify-between">
                    <span className="text-xs font-bold text-slate-900">Notifications</span>
                    <span className="text-[10px] text-slate-500">Recent orders &amp; quotes</span>
                  </div>
                  <div className="max-h-80 overflow-y-auto divide-y divide-slate-100">
                    {notifications.length === 0 ? (
                      <p className="px-4 py-6 text-xs text-slate-500 text-center">
                        No recent customer orders or quote requests.
                      </p>
                    ) : (
                      notifications.map((item) => (
                        <Link
                          key={item.id}
                          href={item.href}
                          onClick={() => setIsNotifOpen(false)}
                          className="flex items-start gap-2.5 px-4 py-3 hover:bg-slate-50 transition text-xs"
                        >
                          <div
                            className={`p-1.5 rounded-lg shrink-0 mt-0.5 ${
                              item.kind === "ORDER"
                                ? "bg-emerald-50 text-emerald-600"
                                : "bg-blue-50 text-blue-600"
                            }`}
                          >
                            {item.kind === "ORDER" ? (
                              <ShoppingBag className="w-3.5 h-3.5" />
                            ) : (
                              <FileText className="w-3.5 h-3.5" />
                            )}
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-semibold text-slate-900 truncate">
                                {item.customer_name}
                              </span>
                              <span className="text-[10px] text-slate-400 shrink-0">
                                {timeAgo(item.created_at)}
                              </span>
                            </div>
                            <p className="text-[11px] text-slate-600 truncate">
                              {item.title} · <span className="font-mono">{item.reference}</span>
                            </p>
                            {item.detail && (
                              <p className="text-[10px] text-slate-400 truncate mt-0.5">
                                {item.detail}
                              </p>
                            )}
                          </div>
                        </Link>
                      ))
                    )}
                  </div>
                  <div className="px-4 py-2 border-t border-slate-100 bg-slate-50 text-center">
                    <Link
                      href="/orders"
                      onClick={() => setIsNotifOpen(false)}
                      className="text-[11px] font-semibold text-blue-600 hover:underline"
                    >
                      View all orders
                    </Link>
                  </div>
                </div>
              )}
            </div>

            {/* Top-right profile dropdown */}
            <div className="relative" ref={dropdownRef}>
              <button
                type="button"
                onClick={() => setIsProfileDropdownOpen((v) => !v)}
                className="flex items-center space-x-2 py-1 pl-1 pr-2 rounded-full hover:bg-slate-100 transition focus:outline-none cursor-pointer"
                title="Account menu"
              >
                <div className="w-8 h-8 rounded-full bg-blue-600 text-white font-bold text-xs flex items-center justify-center shrink-0">
                  {(user?.full_name || currentPartner).charAt(0)}
                </div>
                <span className="text-xs font-semibold text-slate-700 hidden sm:inline">
                  {user?.full_name || currentPartner}
                </span>
                <ChevronDown className="w-3.5 h-3.5 text-slate-500 hidden sm:block" />
              </button>

              {isProfileDropdownOpen && (
                <div className="absolute right-0 mt-2 w-60 bg-white rounded-xl shadow-xl border border-slate-200 py-2 z-50">
                  <div className="px-4 py-2.5 border-b border-slate-100">
                    <div className="flex items-center space-x-2">
                      <span className="font-semibold text-sm text-slate-900 truncate">
                        {user?.full_name || currentPartner}
                      </span>
                      <span className="text-[10px] bg-blue-100 text-blue-700 font-bold px-1.5 py-0.5 rounded-full">
                        Founder
                      </span>
                    </div>
                    {user?.email && (
                      <p className="text-xs text-slate-500 truncate mt-0.5">{user.email}</p>
                    )}
                  </div>

                  <div className="py-1">
                    <Link
                      href="/admin"
                      onClick={() => setIsProfileDropdownOpen(false)}
                      className="flex items-center space-x-2.5 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Wallet className="w-4 h-4 text-slate-400" />
                      <span>Accounts</span>
                    </Link>
                    <Link
                      href="/account"
                      onClick={() => setIsProfileDropdownOpen(false)}
                      className="flex items-center space-x-2.5 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <KeyRound className="w-4 h-4 text-slate-400" />
                      <span>Password &amp; Security</span>
                    </Link>
                    {SHOW_SYSTEM_HEALTH && (
                      <Link
                        href="/system"
                        onClick={() => setIsProfileDropdownOpen(false)}
                        className="flex items-center space-x-2.5 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <Server className="w-4 h-4 text-slate-400" />
                        <span>System Health</span>
                      </Link>
                    )}
                  </div>

                  <div className="border-t border-slate-100 pt-1 mt-1">
                    <button
                      type="button"
                      onClick={handleLogout}
                      className="w-full flex items-center space-x-2.5 px-4 py-2 text-xs font-semibold text-rose-600 hover:bg-rose-50 transition text-left cursor-pointer"
                    >
                      <LogOut className="w-4 h-4 text-rose-500" />
                      <span>Sign Out</span>
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Mobile Founder Navigation Drawer */}
        {mobileMenuOpen && (
          <nav className="md:hidden border-t border-slate-200 bg-white px-3 py-2 space-y-0.5 text-xs">
            {FOUNDER_NAV_ITEMS.map((item) => {
              const isActive =
                pathname === item.href ||
                (item.href === "/admin" && pathname.startsWith("/admin"));
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center space-x-2.5 px-3 py-2.5 rounded-lg font-medium ${
                    isActive
                      ? "bg-blue-50 text-blue-700 font-semibold"
                      : "text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <item.icon className="w-4 h-4 shrink-0" />
                  <span>{item.name}</span>
                </Link>
              );
            })}
          </nav>
        )}
      </header>

      <SystemResourcesModal
        isOpen={isResourceModalOpen}
        onClose={() => setIsResourceModalOpen(false)}
      />
    </>
  );
}
