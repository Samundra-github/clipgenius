"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Clapperboard,
  CreditCard,
  FolderKanban,
  LayoutDashboard,
  Layers,
  LogIn,
  LogOut,
  PlusCircle,
  Scissors,
  Settings,
  Sparkles,
  User as UserIcon,
} from "lucide-react";
import { api, getAuthToken, setAuthToken } from "@/lib/api";
import type { BillingStatus, User } from "@/lib/types";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/projects/new", label: "New Project", icon: PlusCircle },
  { href: "/projects", label: "My Projects", icon: FolderKanban },
  { href: "/clips", label: "AI Clips", icon: Sparkles },
  { href: "/editor", label: "Video Editor", icon: Scissors },
  { href: "/templates", label: "Templates", icon: Layers },
  { href: "/pricing", label: "Pricing & Credits", icon: CreditCard },
  { href: "/settings", label: "Settings", icon: Settings },
];

export default function Sidebar() {
  const pathname = usePathname();
  const router = useRouter();
  const [user, setUser] = useState<User | null>(null);
  const [billing, setBilling] = useState<BillingStatus | null>(null);

  useEffect(() => {
    const syncUser = () => {
      if (!getAuthToken()) {
        setUser(null);
        setBilling(null);
        return;
      }
      api
        .me()
        .then((u) => {
          setUser(u);
          api.getBillingStatus().then(setBilling).catch(() => setBilling(null));
        })
        .catch(() => {
          setUser(null);
          setBilling(null);
        });
    };
    syncUser();
    window.addEventListener("clipgenius-auth-change", syncUser);
    return () => window.removeEventListener("clipgenius-auth-change", syncUser);
  }, []);

  const handleLogout = async () => {
    await api.logout();
    setAuthToken(null);
    setUser(null);
    router.push("/login");
  };

  return (
    <aside className="w-64 shrink-0 border-r border-borderSubtle bg-[#0c0c12] flex flex-col min-h-screen">
      <div className="p-5 border-b border-borderSubtle flex items-center gap-3">
        <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-violet-600 to-blue-500 flex items-center justify-center shadow-lg shadow-violet-600/20">
          <Clapperboard className="w-5 h-5 text-white" />
        </div>
        <div>
          <div className="font-bold tracking-tight text-white text-base">
            ClipGenius <span className="text-violet-400">AI</span>
          </div>
          <div className="text-[11px] text-zinc-400">Viral Clipping Studio</div>
        </div>
      </div>

      <nav className="flex-1 p-3 space-y-1">
        {NAV_ITEMS.map((item) => {
          const active =
            item.href === "/"
              ? pathname === "/"
              : pathname === item.href ||
                (item.href !== "/projects/new" &&
                  pathname.startsWith(item.href + "/"));
          const Icon = item.icon;
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                active
                  ? "bg-gradient-to-r from-violet-600/20 to-blue-600/15 text-white border border-violet-500/30"
                  : "text-zinc-400 hover:text-zinc-100 hover:bg-zinc-900/70"
              }`}
            >
              <Icon
                className={`w-4 h-4 ${active ? "text-violet-400" : "text-zinc-500"}`}
              />
              {item.label}
            </Link>
          );
        })}
      </nav>

      <div className="p-4 border-t border-borderSubtle space-y-3 text-xs text-zinc-500">
        {user ? (
          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-zinc-900/80 border border-zinc-800">
              <div className="flex items-center gap-2 min-w-0">
                <div className="w-7 h-7 rounded-lg bg-violet-600/25 flex items-center justify-center shrink-0">
                  <UserIcon className="w-3.5 h-3.5 text-violet-300" />
                </div>
                <div className="min-w-0">
                  <div className="text-zinc-100 font-medium truncate">
                    {user.name}
                  </div>
                  <div className="text-[10px] text-zinc-400 truncate">
                    {user.email}
                  </div>
                </div>
              </div>
              <button
                type="button"
                onClick={handleLogout}
                title="Sign Out"
                className="p-1.5 rounded-lg text-zinc-400 hover:text-white hover:bg-zinc-800"
              >
                <LogOut className="w-3.5 h-3.5" />
              </button>
            </div>
            {billing && (
              <Link
                href="/pricing"
                className="flex items-center justify-between px-2.5 py-1.5 rounded-lg bg-zinc-900/50 border border-zinc-800/80 text-[11px] text-zinc-300 hover:border-violet-500/40"
              >
                <span>Exports Left</span>
                <span className="text-violet-300 font-semibold">
                  {billing.total_exports_available} ({billing.free_exports_remaining} free +{" "}
                  {billing.paid_credits} paid)
                </span>
              </Link>
            )}
          </div>
        ) : (
          <Link
            href="/login"
            className="flex items-center justify-center gap-2 w-full py-2 px-3 rounded-xl bg-violet-600/20 hover:bg-violet-600/30 border border-violet-500/30 text-violet-200 font-medium transition-colors"
          >
            <LogIn className="w-3.5 h-3.5" />
            Sign In / Register
          </Link>
        )}
        <div className="flex items-center justify-between">
          <span>Engine</span>
          <span className="text-emerald-400 font-medium">FFmpeg + AI</span>
        </div>
      </div>
    </aside>
  );
}
