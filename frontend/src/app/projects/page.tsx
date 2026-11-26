"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Edit3, FolderOpen, Plus, Search, Trash2 } from "lucide-react";
import { api, formatBytes, formatTime } from "@/lib/api";
import type { Project } from "@/lib/types";

export default function ProjectsPage() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [search, setSearch] = useState("");
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameVal, setRenameVal] = useState("");

  const load = () => {
    api.listProjects().then(setProjects).catch(console.error);
  };

  useEffect(() => {
    load();
  }, []);

  const filtered = projects.filter((p) =>
    p.name.toLowerCase().includes(search.toLowerCase())
  );

  const handleRename = async (id: string) => {
    if (!renameVal.trim()) return;
    await api.renameProject(id, renameVal.trim());
    setRenamingId(null);
    load();
  };

  const handleDelete = async (id: string, name: string) => {
    if (!confirm(`Delete project "${name}" and all generated clips/exports?`)) {
      return;
    }
    await api.deleteProject(id);
    load();
  };

  return (
    <div className="p-8 max-w-6xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">My Projects</h1>
          <p className="text-sm text-zinc-400 mt-1">
            Manage recordings, resume editing, and access previous exports.
          </p>
        </div>
        <Link
          href="/projects/new"
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-sm font-semibold"
        >
          <Plus className="w-4 h-4" /> New Project
        </Link>
      </div>

      <div className="relative max-w-md">
        <Search className="w-4 h-4 text-zinc-500 absolute left-3.5 top-3" />
        <input
          type="text"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search projects..."
          className="w-full pl-10 pr-4 py-2 rounded-xl bg-panel border border-borderSubtle text-sm text-white focus:outline-none focus:border-violet-500"
        />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {filtered.map((p) => (
          <div
            key={p.id}
            className="bg-panel border border-borderSubtle rounded-2xl p-5 flex flex-col justify-between gap-4"
          >
            <div className="space-y-2">
              {renamingId === p.id ? (
                <div className="flex gap-2">
                  <input
                    value={renameVal}
                    onChange={(e) => setRenameVal(e.target.value)}
                    className="flex-1 px-2.5 py-1 rounded-lg bg-zinc-900 border border-violet-500 text-sm text-white"
                  />
                  <button
                    onClick={() => handleRename(p.id)}
                    className="px-2.5 py-1 rounded-lg bg-violet-600 text-xs text-white"
                  >
                    Save
                  </button>
                </div>
              ) : (
                <div className="flex items-start justify-between gap-2">
                  <h3 className="font-semibold text-white truncate">{p.name}</h3>
                  <span className="text-[11px] px-2 py-0.5 rounded-full bg-zinc-800 text-zinc-300 shrink-0">
                    {p.status}
                  </span>
                </div>
              )}

              <div className="text-xs text-zinc-400 space-y-1">
                <div>
                  {p.width && p.height ? `${p.width}×${p.height}` : "No media"} •{" "}
                  {p.fps ? `${p.fps} fps` : ""} • {formatTime(p.duration_sec)}
                </div>
                <div>
                  {formatBytes(p.file_size_bytes)} • {p.video_codec || "—"} /{" "}
                  {p.audio_codec || "no audio"}
                </div>
                <div className="text-zinc-500">
                  {p.highlight_count} highlights • {p.clip_count} clips •{" "}
                  {p.export_count} exports
                </div>
              </div>
            </div>

            <div className="flex items-center justify-between pt-3 border-t border-zinc-800">
              <div className="flex items-center gap-1">
                <button
                  onClick={() => {
                    setRenamingId(p.id);
                    setRenameVal(p.name);
                  }}
                  className="p-2 rounded-lg hover:bg-zinc-800 text-zinc-400 hover:text-white"
                  title="Rename"
                >
                  <Edit3 className="w-4 h-4" />
                </button>
                <button
                  onClick={() => handleDelete(p.id, p.name)}
                  className="p-2 rounded-lg hover:bg-red-950/60 text-zinc-400 hover:text-red-400"
                  title="Delete"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
              <Link
                href={`/projects/${p.id}`}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-violet-600/20 hover:bg-violet-600/30 text-violet-300 text-xs font-medium"
              >
                <FolderOpen className="w-3.5 h-3.5" /> Open Workspace
              </Link>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
