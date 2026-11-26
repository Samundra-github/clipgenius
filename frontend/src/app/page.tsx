"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  Download,
  Film,
  FolderOpen,
  HardDrive,
  Plus,
  Scissors,
  Sparkles,
  Upload,
} from "lucide-react";
import { api, formatBytes, formatTime, mediaUrl } from "@/lib/api";
import type { DashboardStats } from "@/lib/types";

export default function DashboardPage() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    api
      .dashboard()
      .then(setStats)
      .catch((e) => setError(e.message));
  };

  useEffect(() => {
    load();
    const timer = setInterval(load, 4000);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white tracking-tight">
            Dashboard
          </h1>
          <p className="text-sm text-zinc-400 mt-1">
            Upload long-form streams, detect viral moments, customize crops, and
            render crisp vertical shorts.
          </p>
        </div>
        <Link
          href="/projects/new"
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 text-white text-sm font-semibold shadow-lg shadow-violet-600/20 transition"
        >
          <Upload className="w-4 h-4" />
          Upload Video
        </Link>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-red-950/40 border border-red-500/30 text-red-300 text-sm">
          Backend connection error: {error}. Ensure FastAPI server is running on{" "}
          <code>127.0.0.1:8010</code>.
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="Total Projects"
          value={stats ? String(stats.total_projects) : "—"}
          icon={Film}
          accent="text-violet-400"
        />
        <StatCard
          label="Total Clips & Exports"
          value={
            stats ? `${stats.total_clips} / ${stats.total_exports}` : "—"
          }
          icon={Scissors}
          accent="text-blue-400"
        />
        <StatCard
          label="Processing Queue"
          value={stats ? `${stats.active_tasks} active` : "—"}
          icon={Activity}
          accent="text-emerald-400"
        />
        <StatCard
          label="Storage Usage"
          value={stats ? formatBytes(stats.storage_used_bytes) : "—"}
          icon={HardDrive}
          accent="text-amber-400"
        />
      </div>

      {stats && stats.active_task_list.length > 0 && (
        <section className="bg-panel border border-borderSubtle rounded-2xl p-5 space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-white">
            <Activity className="w-4 h-4 text-violet-400 animate-pulse" />
            Active Processing Queue
          </div>
          <div className="space-y-3">
            {stats.active_task_list.map((t) => (
              <div
                key={t.id}
                className="p-3 rounded-xl bg-zinc-900/70 border border-zinc-800 space-y-1.5"
              >
                <div className="flex justify-between text-xs">
                  <span className="font-medium text-zinc-200">
                    {t.task_type} — {t.stage}
                  </span>
                  <span className="text-violet-400 font-semibold">
                    {t.progress}%
                  </span>
                </div>
                <div className="h-1.5 w-full rounded-full bg-zinc-800 overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-violet-600 to-blue-500 transition-all"
                    style={{ width: `${t.progress}%` }}
                  />
                </div>
                {t.message && (
                  <p className="text-[11px] text-zinc-400">{t.message}</p>
                )}
              </div>
            ))}
          </div>
        </section>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <section className="lg:col-span-2 bg-panel border border-borderSubtle rounded-2xl p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-white">
              Recent Projects
            </h2>
            <Link
              href="/projects"
              className="text-xs text-violet-400 hover:text-violet-300"
            >
              View all
            </Link>
          </div>

          {!stats || stats.recent_projects.length === 0 ? (
            <div className="py-12 text-center border border-dashed border-zinc-800 rounded-xl space-y-3">
              <Sparkles className="w-8 h-8 text-violet-400 mx-auto" />
              <p className="text-sm text-zinc-400">
                No projects yet. Upload a gaming livestream or video to begin.
              </p>
              <Link
                href="/projects/new"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-violet-600 hover:bg-violet-500 text-xs font-medium text-white"
              >
                <Plus className="w-3.5 h-3.5" /> Create Project
              </Link>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {stats.recent_projects.map((p) => (
                <Link
                  key={p.id}
                  href={`/projects/${p.id}`}
                  className="p-4 rounded-xl bg-zinc-900/60 hover:bg-panelHover border border-zinc-800/90 hover:border-violet-500/40 transition flex flex-col justify-between gap-3"
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div className="font-medium text-white truncate">
                        {p.name}
                      </div>
                      <span className="text-[11px] px-2 py-0.5 rounded-full bg-zinc-800 text-zinc-300 shrink-0">
                        {p.status}
                      </span>
                    </div>
                    <div className="text-xs text-zinc-400 mt-1.5 flex flex-wrap gap-x-3 gap-y-1">
                      <span>{formatTime(p.duration_sec)}</span>
                      <span>
                        {p.width && p.height ? `${p.width}×${p.height}` : "—"}
                      </span>
                      <span>{p.fps ? `${p.fps} fps` : ""}</span>
                      <span>{formatBytes(p.file_size_bytes)}</span>
                    </div>
                  </div>
                  <div className="flex items-center justify-between text-xs text-zinc-500 pt-2 border-t border-zinc-800/70">
                    <span>{p.highlight_count} highlights</span>
                    <span className="text-violet-400 inline-flex items-center gap-1">
                      <FolderOpen className="w-3.5 h-3.5" /> Open
                    </span>
                  </div>
                </Link>
              ))}
            </div>
          )}
        </section>

        <section className="bg-panel border border-borderSubtle rounded-2xl p-5 space-y-4">
          <h2 className="text-base font-semibold text-white">Recent Exports</h2>
          {!stats || stats.recent_exports.length === 0 ? (
            <div className="py-12 text-center border border-dashed border-zinc-800 rounded-xl text-xs text-zinc-500">
              Rendered vertical MP4 clips will appear here.
            </div>
          ) : (
            <div className="space-y-3">
              {stats.recent_exports.map((ex) => (
                <div
                  key={ex.id}
                  className="p-3 rounded-xl bg-zinc-900/60 border border-zinc-800 flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-medium text-zinc-100 truncate">
                      {ex.preset.toUpperCase()} • {ex.resolution}
                    </div>
                    <div className="text-[11px] text-zinc-400 mt-0.5">
                      {formatTime(ex.duration_sec)} •{" "}
                      {formatBytes(ex.file_size_bytes)}
                    </div>
                  </div>
                  {ex.download_url && (
                    <a
                      href={mediaUrl(ex.download_url)}
                      className="p-2 rounded-lg bg-violet-600/20 text-violet-300 hover:bg-violet-600/30"
                      title="Download MP4"
                    >
                      <Download className="w-4 h-4" />
                    </a>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

function StatCard({
  label,
  value,
  icon: Icon,
  accent,
}: {
  label: string;
  value: string;
  icon: React.ComponentType<{ className?: string }>;
  accent: string;
}) {
  return (
    <div className="bg-panel border border-borderSubtle rounded-2xl p-5 flex items-center justify-between">
      <div>
        <div className="text-xs text-zinc-400">{label}</div>
        <div className="text-2xl font-bold text-white mt-1">{value}</div>
      </div>
      <div className="w-10 h-10 rounded-xl bg-zinc-900 border border-zinc-800 flex items-center justify-center">
        <Icon className={`w-5 h-5 ${accent}`} />
      </div>
    </div>
  );
}
