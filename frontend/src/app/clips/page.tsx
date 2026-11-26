"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { FolderOpen, Sparkles } from "lucide-react";
import { api, formatTime } from "@/lib/api";
import type { Project } from "@/lib/types";

export default function ClipsIndexPage() {
  const [projects, setProjects] = useState<Project[]>([]);

  useEffect(() => {
    api.listProjects().then(setProjects).catch(console.error);
  }, []);

  return (
    <div className="p-8 max-w-6xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">AI Clips</h1>
        <p className="text-sm text-zinc-400 mt-1">
          Select a project to inspect AI-detected viral highlights or generate
          new clips.
        </p>
      </div>
      {projects.length === 0 ? (
        <div className="p-10 text-center bg-panel border border-borderSubtle rounded-2xl space-y-3">
          <Sparkles className="w-8 h-8 text-violet-400 mx-auto" />
          <p className="text-sm text-zinc-400">
            Upload a video first to run AI viral moment detection.
          </p>
          <Link
            href="/projects/new"
            className="inline-block px-4 py-2 rounded-xl bg-violet-600 text-white text-sm font-medium"
          >
            New Project
          </Link>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {projects.map((p) => (
            <Link
              key={p.id}
              href={`/projects/${p.id}`}
              className="p-5 rounded-2xl bg-panel border border-borderSubtle hover:border-violet-500/40 transition space-y-2"
            >
              <div className="font-semibold text-white truncate">{p.name}</div>
              <div className="text-xs text-zinc-400">
                {formatTime(p.duration_sec)} • {p.highlight_count} AI highlights
              </div>
              <div className="text-xs text-violet-400 inline-flex items-center gap-1 pt-2">
                <FolderOpen className="w-3.5 h-3.5" /> Open AI Highlights
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
