"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { FileVideo, Link2, Loader2, UploadCloud } from "lucide-react";
import { api, formatBytes } from "@/lib/api";

export default function NewProjectPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"upload" | "url">("upload");
  const [projectName, setProjectName] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [quality, setQuality] = useState("720p");
  const [progress, setProgress] = useState(0);
  const [speed, setSpeed] = useState(0);
  const [uploadedBytes, setUploadedBytes] = useState(0);
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [error, setError] = useState<string | null>(null);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setError(null);
    setBusy(true);
    setProgress(0);
    setUploadedBytes(0);
    setStatusMsg("Uploading video in 64 MB parallel chunks...");

    try {
      const proj = await api.uploadFileChunked(
        file,
        projectName || file.name.replace(/\.[^/.]+$/, ""),
        (pct, mbps, bytes) => {
          setProgress(pct);
          setSpeed(mbps);
          setUploadedBytes(bytes);
          if (pct >= 95) setStatusMsg("Assembling file & extracting metadata with FFprobe...");
        }
      );
      router.push(`/projects/${proj.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Upload failed");
      setBusy(false);
    }
  };

  const handleUrlImport = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!url.trim()) return;
    setError(null);
    setBusy(true);
    setStatusMsg("Submitting authorized URL import...");

    try {
      const { project, task } = await api.importUrl(
        url.trim(),
        projectName || undefined,
        quality
      );
      let current = task;
      while (current.status === "queued" || current.status === "running") {
        setProgress(current.progress);
        setStatusMsg(`${current.stage}: ${current.message}`);
        await new Promise((r) => setTimeout(r, 1500));
        current = await api.getTask(current.id);
      }
      if (current.status === "failed") {
        throw new Error(current.error_message || "URL import failed");
      }
      router.push(`/projects/${project.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Import failed");
      setBusy(false);
    }
  };

  return (
    <div className="p-8 max-w-3xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">New Project</h1>
        <p className="text-sm text-zinc-400 mt-1">
          Upload a local recording (MP4, MOV, MKV, WebM) or import an authorized
          video URL. Large files stream cleanly in chunks.
        </p>
      </div>

      <div className="flex gap-2 bg-panel p-1.5 rounded-xl border border-borderSubtle w-fit">
        <button
          type="button"
          onClick={() => setMode("upload")}
          className={`px-4 py-2 rounded-lg text-sm font-medium flex items-center gap-2 transition ${
            mode === "upload"
              ? "bg-violet-600 text-white"
              : "text-zinc-400 hover:text-white"
          }`}
        >
          <UploadCloud className="w-4 h-4" /> Local Video Upload
        </button>
        <button
          type="button"
          onClick={() => setMode("url")}
          className={`px-4 py-2 rounded-lg text-sm font-medium flex items-center gap-2 transition ${
            mode === "url"
              ? "bg-violet-600 text-white"
              : "text-zinc-400 hover:text-white"
          }`}
        >
          <Link2 className="w-4 h-4" /> Import URL
        </button>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-red-950/40 border border-red-500/40 text-red-200 text-sm">
          {error}
        </div>
      )}

      {mode === "upload" ? (
        <form
          onSubmit={handleUpload}
          className="bg-panel border border-borderSubtle rounded-2xl p-6 space-y-5"
        >
          <div>
            <label className="block text-xs font-medium text-zinc-300 mb-1.5">
              Project Name (optional)
            </label>
            <input
              type="text"
              value={projectName}
              onChange={(e) => setProjectName(e.target.value)}
              placeholder="e.g., Valorant Ranked Stream #14"
              className="w-full px-3.5 py-2.5 rounded-xl bg-zinc-900 border border-zinc-800 text-sm text-white focus:outline-none focus:border-violet-500"
            />
          </div>

          <label className="block border-2 border-dashed border-zinc-700 hover:border-violet-500/70 rounded-2xl p-10 text-center cursor-pointer bg-zinc-900/40 transition">
            <input
              type="file"
              accept=".mp4,.mov,.mkv,.webm,.avi,.flv,.ts,.m4v,video/*"
              className="hidden"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
            />
            {file ? (
              <div className="space-y-2">
                <FileVideo className="w-10 h-10 text-violet-400 mx-auto" />
                <div className="text-sm font-semibold text-white">
                  {file.name}
                </div>
                <div className="text-xs text-zinc-400">
                  {formatBytes(file.size)} • Ready for 64 MB parallel chunked upload (up to 100 GB default)
                </div>
              </div>
            ) : (
              <div className="space-y-2">
                <UploadCloud className="w-10 h-10 text-zinc-500 mx-auto" />
                <div className="text-sm font-medium text-zinc-200">
                  Click to choose a video file
                </div>
                <div className="text-xs text-zinc-500">
                  Supports multi-hour recordings (100 GB limit, configurable unlimited) in MP4, MOV, MKV, WebM
                </div>
              </div>
            )}
          </label>

          {busy && (
            <div className="space-y-2">
              <div className="flex justify-between text-xs">
                <span className="text-zinc-300">{statusMsg}</span>
                <span className="text-violet-400 font-semibold">
                  {file ? `${formatBytes(uploadedBytes)} / ${formatBytes(file.size)} • ` : ""}
                  {progress}% {speed > 0 ? `(${speed.toFixed(1)} MB/s)` : ""}
                </span>
              </div>
              <div className="h-2 rounded-full bg-zinc-800 overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-violet-600 to-blue-500 transition-all"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>
          )}

          <button
            type="submit"
            disabled={!file || busy}
            className="w-full py-3 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 disabled:opacity-40 text-white font-semibold text-sm flex items-center justify-center gap-2 transition"
          >
            {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
            {busy ? "Uploading & Inspecting..." : "Create Project & Upload"}
          </button>
        </form>
      ) : (
        <form
          onSubmit={handleUrlImport}
          className="bg-panel border border-borderSubtle rounded-2xl p-6 space-y-5"
        >
          <div>
            <label className="block text-xs font-medium text-zinc-300 mb-1.5">
              Project Name (optional)
            </label>
            <input
              type="text"
              value={projectName}
              onChange={(e) => setProjectName(e.target.value)}
              placeholder="e.g., Stream Highlight Import"
              className="w-full px-3.5 py-2.5 rounded-xl bg-zinc-900 border border-zinc-800 text-sm text-white focus:outline-none focus:border-violet-500"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-zinc-300 mb-1.5">
              Video URL (Public / Authorized)
            </label>
            <input
              type="url"
              required
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://..."
              className="w-full px-3.5 py-2.5 rounded-xl bg-zinc-900 border border-zinc-800 text-sm text-white focus:outline-none focus:border-violet-500"
            />
            <p className="text-[11px] text-zinc-500 mt-1.5">
              Only authorized/public URLs are supported. Restricted or
              authenticated streams require local upload.
            </p>
          </div>

          <div>
            <label className="block text-xs font-medium text-zinc-300 mb-1.5">
              Download Quality
            </label>
            <select
              value={quality}
              onChange={(e) => setQuality(e.target.value)}
              className="w-full px-3.5 py-2.5 rounded-xl bg-zinc-900 border border-zinc-800 text-sm text-white focus:outline-none focus:border-violet-500"
            >
              <option value="720p">720p Fast (Recommended for 1h+ livestreams)</option>
              <option value="1080p">1080p HD (Larger file, slower import)</option>
              <option value="best">Best Available</option>
            </select>
          </div>

          {busy && (
            <div className="space-y-2">
              <div className="flex justify-between text-xs">
                <span className="text-zinc-300">{statusMsg}</span>
                <span className="text-violet-400 font-semibold">
                  {progress}%
                </span>
              </div>
              <div className="h-2 rounded-full bg-zinc-800 overflow-hidden">
                <div
                  className="h-full bg-gradient-to-r from-violet-600 to-blue-500 transition-all"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>
          )}

          <button
            type="submit"
            disabled={!url.trim() || busy}
            className="w-full py-3 rounded-xl bg-gradient-to-r from-violet-600 to-blue-600 hover:from-violet-500 hover:to-blue-500 disabled:opacity-40 text-white font-semibold text-sm flex items-center justify-center gap-2 transition"
          >
            {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
            {busy ? "Importing..." : "Import Video URL"}
          </button>
        </form>
      )}
    </div>
  );
}
