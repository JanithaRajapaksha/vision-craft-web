"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import Image from "next/image";
import { usePathname } from "next/navigation";
import {
  Cpu,
  Layers,
  Activity,
  ShoppingBag,
  Server,
  Globe,
  UserCheck,
  ChevronLeft,
  ChevronRight,
  ShieldCheck,
  PlusCircle,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { getStoredUser, isFounder } from "@/lib/auth";

const founderNavigation = [
  { name: "Executive Dashboard", href: "/admin", icon: Activity },
  { name: "3D Printing (FDM)", href: "/3d-printing", icon: Layers },
  { name: "PCB Printing (CNC)", href: "/engineering", icon: Cpu },
  { name: "Orders & Production", href: "/orders", icon: ShoppingBag },
  { name: "System & Resources", href: "/system", icon: Server },
  { name: "Customer Portal", href: "/portal", icon: UserCheck },
  { name: "Public Website", href: "/", icon: Globe },
];

interface SidebarProps {
  onOpenQuickExpense: () => void;
}

export function Sidebar({ onOpenQuickExpense }: SidebarProps) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [user, setUser] = useState<any>(null);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
    const currentUser = getStoredUser();
    setUser(currentUser);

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

  // Only render for authenticated founders/admins
  if (!mounted) return null;
  if (!isFounder(user)) {
    return null; // Guests and non-founder customers do NOT see the internal management sidebar
  }

  return (
    <aside
      className={cn(
        "hidden md:flex border-r border-slate-800 bg-slate-900 text-slate-100 flex-col justify-between shrink-0 min-h-screen transition-all duration-300 relative z-30",
        collapsed ? "w-16" : "w-64"
      )}
    >
      <div>
        {/* Brand Header */}
        <div className="h-16 flex items-center justify-between px-3.5 border-b border-slate-800">
          <Link href="/admin" className="flex items-center space-x-2.5 overflow-hidden">
            <div className="w-9 h-9 rounded-lg overflow-hidden bg-slate-800 flex items-center justify-center shrink-0 border border-slate-700 shadow-sm">
              <Image
                src="/logo-icon.png"
                alt="VisionCraft"
                width={36}
                height={36}
                className="object-contain"
                priority
              />
            </div>
            {!collapsed && (
              <div className="overflow-hidden whitespace-nowrap animate-in fade-in duration-200">
                <span className="font-bold text-base tracking-tight text-white block leading-none">
                  VisionCraft
                </span>
                <span className="text-[10px] text-blue-400 font-medium block mt-1">
                  Management Hub
                </span>
              </div>
            )}
          </Link>

          {/* Collapse Toggle Button */}
          <button
            type="button"
            onClick={toggleCollapse}
            className="p-1 rounded-md text-slate-400 hover:text-white hover:bg-slate-800 transition"
            title={collapsed ? "Expand Sidebar" : "Collapse Sidebar"}
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        {/* Quick Action */}
        <div className="p-3">
          <button
            onClick={onOpenQuickExpense}
            className={cn(
              "w-full flex items-center justify-center bg-blue-600 hover:bg-blue-500 text-white font-medium rounded-lg shadow-sm transition-all text-xs",
              collapsed ? "py-2 px-0" : "py-2 px-3 space-x-2"
            )}
            title="Record Business Expense"
          >
            <PlusCircle className="w-4 h-4 shrink-0" />
            {!collapsed && <span>Record Expense</span>}
          </button>
        </div>

        {/* Navigation Items */}
        <nav className="px-2 space-y-1">
          {founderNavigation.map((item) => {
            const isActive = pathname === item.href || (item.href.includes("#") && pathname === item.href.split("#")[0]);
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

      {/* Partners Footer Card */}
      <div className="p-3 border-t border-slate-800">
        {!collapsed && (
          <div className="bg-slate-800/80 rounded-lg p-2.5 text-xs mb-2 animate-in fade-in duration-200">
            <div className="flex items-center justify-between mb-1">
              <span className="font-semibold text-slate-200 text-[11px]">4 Co-Founders</span>
              <ShieldCheck className="w-3.5 h-3.5 text-blue-400" />
            </div>
            <div className="grid grid-cols-2 gap-0.5 text-slate-400 text-[10px] font-medium">
              <span>• Janitha</span>
              <span>• Lalitha</span>
              <span>• Thakshila</span>
              <span>• Melanka</span>
            </div>
            <div className="mt-1.5 text-[9px] text-blue-400 uppercase tracking-wider font-bold">
              Currency: LKR (Rs.)
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}
