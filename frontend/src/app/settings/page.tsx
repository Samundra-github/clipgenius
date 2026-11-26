"use client";

import { useEffect, useState } from "react";
import { Check, Cpu, Save } from "lucide-react";
import { api } from "@/lib/api";
import type { AppSettings } from "@/lib/types";

export default function SettingsPage() {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api.getSettings().then(setSettings).catch(console.error);
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    const updated = await api.updateSettings({
      whisper_model: settings.whisper_model,
      prefer_hw_accel: settings.prefer_hw_accel,
      default_export_preset: settings.default_export_preset,
      ai_llm_provider: settings.ai_llm_provider,
    });
    setSettings(updated);
    setSaved(true);
    setTimeout(() => setSaved(false), 2000);
  };

  if (!settings) {
    return <div className="p-8 text-sm text-zinc-400">Loading settings...</div>;
  }

  return (
    <div className="p-8 max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Settings</h1>
        <p className="text-sm text-zinc-400 mt-1">
          Configure AI speech & scoring providers, FFmpeg hardware acceleration,
          and defaults. API secrets are loaded solely from environment
          variables.
        </p>
      </div>

      <form
        onSubmit={handleSave}
        className="bg-panel border border-borderSubtle rounded-2xl p-6 space-y-5"
      >
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs text-zinc-400 mb-1.5">
              Whisper Speech Model
            </label>
            <select
              value={settings.whisper_model}
              onChange={(e) =>
                setSettings({ ...settings, whisper_model: e.target.value })
              }
              className="w-full px-3 py-2 rounded-xl bg-zinc-900 border border-zinc-800 text-sm text-white"
            >
              <option value="tiny">tiny (Fastest on CPU)</option>
              <option value="base">base (Balanced)</option>
              <option value="small">small (Higher accuracy)</option>
              <option value="medium">medium (Best accuracy, slower)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-1.5">
              Default Export Preset
            </label>
            <select
              value={settings.default_export_preset}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  default_export_preset: e.target.value,
                })
              }
              className="w-full px-3 py-2 rounded-xl bg-zinc-900 border border-zinc-800 text-sm text-white"
            >
              <option value="standard">Standard (1080×1920, 30fps)</option>
              <option value="high">High Quality (1080×1920, 60fps)</option>
              <option value="ultra">Ultra Quality (1440×2560)</option>
            </select>
          </div>

          <div>
            <label className="block text-xs text-zinc-400 mb-1.5">
              AI Contextual Scoring Provider
            </label>
            <select
              value={settings.ai_llm_provider}
              onChange={(e) =>
                setSettings({ ...settings, ai_llm_provider: e.target.value })
              }
              className="w-full px-3 py-2 rounded-xl bg-zinc-900 border border-zinc-800 text-sm text-white"
            >
              <option value="auto">Auto (Use configured LLM or Local)</option>
              <option value="local">Local Multi-Modal Engine</option>
              <option value="openai">OpenAI (via OPENAI_API_KEY)</option>
              <option value="gemini">Gemini (via GEMINI_API_KEY)</option>
              <option value="anthropic">Anthropic (via ANTHROPIC_API_KEY)</option>
              <option value="ollama">Ollama (via OLLAMA_HOST)</option>
            </select>
          </div>

          <div className="flex items-center gap-3 pt-5">
            <input
              id="hwaccel"
              type="checkbox"
              checked={settings.prefer_hw_accel}
              onChange={(e) =>
                setSettings({ ...settings, prefer_hw_accel: e.target.checked })
              }
              className="w-4 h-4 accent-violet-600"
            />
            <label htmlFor="hwaccel" className="text-sm text-zinc-200">
              Prefer hardware video acceleration when available
            </label>
          </div>
        </div>

        <button
          type="submit"
          className="px-5 py-2.5 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-sm font-semibold inline-flex items-center gap-2"
        >
          {saved ? <Check className="w-4 h-4" /> : <Save className="w-4 h-4" />}
          {saved ? "Saved" : "Save Preferences"}
        </button>
      </form>

      <div className="bg-panel border border-borderSubtle rounded-2xl p-6 space-y-4">
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Cpu className="w-4 h-4 text-blue-400" /> System Capabilities
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div>
            <div className="text-zinc-400 mb-1">Detected FFmpeg Encoders</div>
            <div className="flex flex-wrap gap-1.5">
              {settings.detected_encoders.map((enc) => (
                <span
                  key={enc}
                  className="px-2 py-0.5 rounded bg-zinc-900 border border-zinc-800 text-zinc-200"
                >
                  {enc}
                </span>
              ))}
            </div>
          </div>
          <div className="space-y-1.5">
            <div className="text-zinc-400">
              Database Dialect:{" "}
              <span className="text-zinc-100">{settings.database_dialect}</span>
            </div>
            <div className="text-zinc-400">
              Worker Backend:{" "}
              <span className="text-zinc-100">{settings.worker_backend}</span>
            </div>
            <div className="text-zinc-400">
              Env LLM Keys:{" "}
              {Object.entries(settings.configured_providers)
                .map(([k, v]) => `${k}:${v ? "set" : "unset"}`)
                .join(" • ")}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
