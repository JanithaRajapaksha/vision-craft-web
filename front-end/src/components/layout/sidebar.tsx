"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import Image from "next/image";
import { usePathname } from "next/navigation";
import {
  Cpu,
  Layers,
  Wallet,
  ShoppingBag,
  Server,
  Globe,
  UserCheck,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { getStoredUser, isFounder } from "@/lib/auth";

const founderNavigation = [
  { name: "Accounts", href: "/admin", icon: Wallet },
  { name: "Orders & Quotes", href: "/orders", icon: ShoppingBag },
  { name: "3D Printing", href: "/3d-printing", icon: Layers },
  { name: "PCB Printing", href: "/engineering", icon: Cpu },
  { name: "System Health", href: "/system", icon: Server },
  { name: "Customer Portal", href: "/portal", icon: UserCheck },
  { name: "Public Site", href: "/", icon: Globe },
];

interface SidebarProps {
  onOpenQuickExpense?: () => void;
}

export function Sidebar({ onOpenQuickExpense: _onOpenQuickExpense }: SidebarProps) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [user, setUser] = useState<any>(null);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
    setUser(getStoredUser());
    const savedState = localStorage.getItem("visioncraft_sidebar_collapsed");
    if (savedState !== null) {
      setCollapsed(savedState === "true");
    }
  }, []);

  const toggleCollapse = () => {
    const next = !collapsed;
    setCollapsed(next);
    localStorage.setItem("visioncraft_sidebar_collapsed", String(next));
  };

  if (!mounted || !isFounder(user)) {
    return null;
  }

  return (
    <aside
      className={cn(
        "hidden md:flex border-r border-slate-800 bg-slate-900 text-slate-100 flex-col justify-between shrink-0 min-h-screen transition-all duration-300 relative z-30",
        collapsed ? "w-16" : "w-60"
      )}
    >
      <div>
        {/* Brand Header */}
        <div className="h-16 flex items-center justify-between px-3 border-b border-slate-800">
          <Link href="/admin" className="flex items-center space-x-2.5 overflow-hidden">
            <div className="w-8 h-8 rounded-lg overflow-hidden bg-slate-800 flex items-center justify-center shrink-0 border border-slate-700">
              <Image
                src="/logo-icon.png"
                alt="VisionCraft"
                width={32}
                height={32}
                className="object-contain"
                priority
              />
            </div>
            {!collapsed && (
              <span className="font-bold text-base tracking-tight text-white whitespace-nowrap">
                VisionCraft
              </span>
            )}
          </Link>

          <button
            type="button"
            onClick={toggleCollapse}
            className="p-1 rounded-md text-slate-400 hover:text-white hover:bg-slate-800 transition cursor-pointer"
            title={collapsed ? "Expand Sidebar" : "Collapse Sidebar"}
            aria-label={collapsed ? "Expand Sidebar" : "Collapse Sidebar"}
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        {/* Navigation Items */}
        <nav className="px-2 py-3 space-y-1">
          {founderNavigation.map((item) => {
            const isActive =
              pathname === item.href ||
              (item.href === "/admin" && pathname.startsWith("/admin"));
            return (
              <Link
                key={item.name}
                href={item.href}
                className={cn(
                  "flex items-center rounded-lg text-xs font-medium transition-colors",
                  collapsed ? "justify-center p-2.5" : "px-3 py-2 space-x-3",
                  isActive
                    ? "bg-slate-800 text-blue-400 font-semibold border-l-2 border-blue-500"
                    : "text-slate-300 hover:bg-slate-800 hover:text-white"
                )}
                title={collapsed ? item.name : undefined}
              >
                <item.icon className="w-4 h-4 shrink-0" />
                {!collapsed && <span className="truncate">{item.name}</span>}
              </Link>
            );
          })}
        </nav>
      </div>
    </aside>
  );
}
