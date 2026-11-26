"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Clapperboard,
  FolderKanban,
  LayoutDashboard,
  Layers,
  PlusCircle,
  Scissors,
  Settings,
  Sparkles,
} from "lucide-react";

const NAV_ITEMS = [
  { href: "/", label: "Dashboard", icon: LayoutDashboard },
  { href: "/projects/new", label: "New Project", icon: PlusCircle },
  { href: "/projects", label: "My Projects", icon: FolderKanban },
  { href: "/clips", label: "AI Clips", icon: Sparkles },
  { href: "/editor", label: "Video Editor", icon: Scissors },
  { href: "/templates", label: "Templates", icon: Layers },
  { href: "/settings", label: "Settings", icon: Settings },
];

export default function Sidebar() {
  const pathname = usePathname();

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

      <div className="p-4 border-t border-borderSubtle text-xs text-zinc-500">
        <div className="flex items-center justify-between">
          <span>Engine</span>
          <span className="text-emerald-400 font-medium">FFmpeg + AI</span>
        </div>
      </div>
    </aside>
  );
}
