"use client";

import { useEffect, useState } from "react";
import { Check, Cpu, Globe, RotateCcw, Save } from "lucide-react";
import {
  api,
  getApiBase,
  getApiBaseOverride,
  setApiBaseOverride,
} from "@/lib/api";
import type { AppSettings } from "@/lib/types";

export default function SettingsPage() {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [apiUrlInput, setApiUrlInput] = useState("");
  const [apiSaved, setApiSaved] = useState(false);

  const loadSettings = () => {
    setLoadError(null);
    api
      .getSettings()
      .then(setSettings)
      .catch((err) => {
        setLoadError(err instanceof Error ? err.message : "Backend unreachable");
      });
  };

  useEffect(() => {
    setApiUrlInput(getApiBaseOverride());
    loadSettings();
  }, []);

  const handleSaveApiUrl = (e: React.FormEvent) => {
    e.preventDefault();
    setApiBaseOverride(apiUrlInput);
    setApiSaved(true);
    setTimeout(() => setApiSaved(false), 2000);
    loadSettings();
  };

  const handleResetApiUrl = () => {
    setApiUrlInput("");
    setApiBaseOverride("");
    setApiSaved(true);
    setTimeout(() => setApiSaved(false), 2000);
    loadSettings();
  };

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

  return (
    <div className="p-8 max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Settings</h1>
        <p className="text-sm text-zinc-400 mt-1">
          Configure backend server connection, AI speech & scoring providers,
          FFmpeg hardware acceleration, and defaults.
        </p>
      </div>

      <form
        onSubmit={handleSaveApiUrl}
        className="bg-panel border border-borderSubtle rounded-2xl p-6 space-y-4"
      >
        <div className="flex items-center gap-2 text-sm font-semibold text-white">
          <Globe className="w-4 h-4 text-violet-400" /> Backend Server URL
        </div>
        <p className="text-xs text-zinc-400">
          Point this web UI at any deployed ClipGenius AI backend (for example{" "}
          <code className="text-zinc-200">https://your-backend.onrender.com</code>{" "}
          or <code className="text-zinc-200">http://127.0.0.1:8010</code>).
          Leave blank to use same-origin <code className="text-zinc-200">/api</code>{" "}
          proxy or <code className="text-zinc-200">NEXT_PUBLIC_API_URL</code>.
          Active base:{" "}
          <code className="text-violet-300">{getApiBase() || "(same-origin)"}</code>
        </p>
        <div className="flex flex-col sm:flex-row gap-3">
          <input
            type="url"
            placeholder="https://your-clipgenius-backend.onrender.com"
            value={apiUrlInput}
            onChange={(e) => setApiUrlInput(e.target.value)}
            className="flex-1 px-3 py-2 rounded-xl bg-zinc-900 border border-zinc-800 text-sm text-white placeholder:text-zinc-500"
          />
          <button
            type="submit"
            className="px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-sm font-semibold inline-flex items-center justify-center gap-2"
          >
            {apiSaved ? <Check className="w-4 h-4" /> : <Save className="w-4 h-4" />}
            {apiSaved ? "Applied" : "Apply URL"}
          </button>
          <button
            type="button"
            onClick={handleResetApiUrl}
            className="px-4 py-2 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-200 text-sm font-medium inline-flex items-center justify-center gap-2"
          >
            <RotateCcw className="w-4 h-4" /> Reset
          </button>
        </div>
      </form>

      {!settings ? (
        <div className="bg-panel border border-borderSubtle rounded-2xl p-6 text-sm text-zinc-400">
          {loadError
            ? `Could not connect to backend (${loadError}). Set your Backend Server URL above or start the local backend on port 8010.`
            : "Loading backend settings..."}
        </div>
      ) : (
        <>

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
        </>
      )}
    </div>
  );
}
