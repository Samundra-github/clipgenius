"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Scissors } from "lucide-react";
import { api, formatTime } from "@/lib/api";
import type { Project } from "@/lib/types";

export default function EditorIndexPage() {
  const [projects, setProjects] = useState<Project[]>([]);

  useEffect(() => {
    api.listProjects().then(setProjects).catch(console.error);
  }, []);

  return (
    <div className="p-8 max-w-6xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Video Editor</h1>
        <p className="text-sm text-zinc-400 mt-1">
          Open a project workspace to select a highlight or create a clip and
          launch the interactive crop & timeline editor.
        </p>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {projects.map((p) => (
          <Link
            key={p.id}
            href={`/projects/${p.id}`}
            className="p-5 rounded-2xl bg-panel border border-borderSubtle hover:border-blue-500/40 transition space-y-2"
          >
            <div className="font-semibold text-white truncate">{p.name}</div>
            <div className="text-xs text-zinc-400">
              {formatTime(p.duration_sec)} • {p.clip_count} clips
            </div>
            <div className="text-xs text-blue-400 inline-flex items-center gap-1 pt-2">
              <Scissors className="w-3.5 h-3.5" /> Open in Workspace
            </div>
          </Link>
        ))}
      </div>
    </div>
  );
}
