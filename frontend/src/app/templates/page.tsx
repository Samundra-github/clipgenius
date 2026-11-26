"use client";

import { useEffect, useState } from "react";
import { Layers, Plus, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import type { TemplateRecord } from "@/lib/types";

export default function TemplatesPage() {
  const [templates, setTemplates] = useState<TemplateRecord[]>([]);
  const [name, setName] = useState("");
  const [layout, setLayout] = useState("facecam_top_gameplay_bottom");
  const [splitPreset, setSplitPreset] = useState("40/60");
  const [subtitlePreset, setSubtitlePreset] = useState("gaming");

  const load = () => {
    api.listTemplates().then(setTemplates).catch(console.error);
  };
  useEffect(() => {
    load();
  }, []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    const ratioMap: Record<string, number> = {
      "50/50": 0.5,
      "40/60": 0.4,
      "60/40": 0.6,
      "35/65": 0.35,
      "65/35": 0.65,
    };
    await api.createTemplate({
      name: name.trim(),
      description: `Custom ${layout} (${splitPreset})`,
      layout,
      aspect_ratio: "9:16",
      split_preset: splitPreset,
      split_ratio: ratioMap[splitPreset] ?? 0.4,
      subtitle_preset: subtitlePreset,
    });
    setName("");
    load();
  };

  return (
    <div className="p-8 max-w-6xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Templates</h1>
        <p className="text-sm text-zinc-400 mt-1">
          Reusable layout, split ratio, and caption presets for one-click
          clipping workflows.
        </p>
      </div>

      <form
        onSubmit={handleCreate}
        className="bg-panel border border-borderSubtle rounded-2xl p-5 grid grid-cols-1 md:grid-cols-5 gap-3 items-end"
      >
        <div className="md:col-span-2">
          <label className="block text-xs text-zinc-400 mb-1">
            Template Name
          </label>
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g., My Apex Shorts Preset"
            className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-sm text-white"
          />
        </div>
        <div>
          <label className="block text-xs text-zinc-400 mb-1">Layout</label>
          <select
            value={layout}
            onChange={(e) => setLayout(e.target.value)}
            className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-sm text-white"
          >
            <option value="facecam_top_gameplay_bottom">Facecam Top</option>
            <option value="gameplay_top_facecam_bottom">Gameplay Top</option>
            <option value="facecam_left_gameplay_right">Facecam Left</option>
            <option value="gameplay_left_facecam_right">Gameplay Left</option>
            <option value="facecam_overlay_gameplay">Overlay PiP</option>
          </select>
        </div>
        <div>
          <label className="block text-xs text-zinc-400 mb-1">Split</label>
          <select
            value={splitPreset}
            onChange={(e) => setSplitPreset(e.target.value)}
            className="w-full px-3 py-2 rounded-lg bg-zinc-900 border border-zinc-800 text-sm text-white"
          >
            <option value="40/60">40 / 60</option>
            <option value="50/50">50 / 50</option>
            <option value="60/40">60 / 40</option>
            <option value="35/65">35 / 65</option>
            <option value="65/35">65 / 35</option>
          </select>
        </div>
        <button
          type="submit"
          className="px-4 py-2 rounded-lg bg-violet-600 hover:bg-violet-500 text-white text-sm font-medium inline-flex items-center justify-center gap-1.5"
        >
          <Plus className="w-4 h-4" /> Save
        </button>
      </form>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {templates.map((t) => (
          <div
            key={t.id}
            className="bg-panel border border-borderSubtle rounded-2xl p-5 space-y-2"
          >
            <div className="flex items-start justify-between">
              <div className="flex items-center gap-2 font-semibold text-white">
                <Layers className="w-4 h-4 text-violet-400" />
                {t.name}
              </div>
              {!t.is_builtin && (
                <button
                  onClick={async () => {
                    await api.deleteTemplate(t.id);
                    load();
                  }}
                  className="text-zinc-500 hover:text-red-400"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              )}
            </div>
            <p className="text-xs text-zinc-400">{t.description}</p>
            <div className="flex flex-wrap gap-1.5 pt-2">
              <span className="text-[11px] px-2 py-0.5 rounded bg-zinc-800 text-zinc-300">
                {t.aspect_ratio}
              </span>
              <span className="text-[11px] px-2 py-0.5 rounded bg-zinc-800 text-zinc-300">
                {t.split_preset}
              </span>
              <span className="text-[11px] px-2 py-0.5 rounded bg-zinc-800 text-zinc-300">
                {t.subtitle_preset} captions
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
