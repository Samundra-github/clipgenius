"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Check, CreditCard, Sparkles, Zap } from "lucide-react";
import { api, getAuthToken } from "@/lib/api";
import type { BillingPlansResponse, BillingStatus } from "@/lib/types";

export default function PricingPage() {
  const router = useRouter();
  const [plans, setPlans] = useState<BillingPlansResponse | null>(null);
  const [status, setStatus] = useState<BillingStatus | null>(null);
  const [busyPack, setBusyPack] = useState<string | null>(null);
  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    try {
      const p = await api.getBillingPlans();
      setPlans(p);
    } catch {
      // ignore
    }
    if (getAuthToken()) {
      try {
        const s = await api.getBillingStatus();
        setStatus(s);
      } catch {
        setStatus(null);
      }
    }
  };

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const st = params.get("status");
    const sessionId = params.get("session_id");

    if (st === "success" && sessionId && getAuthToken()) {
      api
        .verifyCheckoutSession(sessionId)
        .then((updated) => {
          setStatus(updated);
          setBanner("Payment confirmed! Your new export credits have been added.");
        })
        .catch((err) => {
          setError(err instanceof Error ? err.message : "Could not verify payment");
        })
        .finally(() => loadAll());
    } else {
      if (st === "cancelled") {
        setBanner("Checkout was cancelled. No charge was made.");
      }
      loadAll();
    }
  }, []);

  const handleBuy = async (packId: string) => {
    if (!getAuthToken()) {
      router.push("/login");
      return;
    }
    setError(null);
    setBusyPack(packId);
    try {
      const res = await api.createCheckout(packId);
      window.location.href = res.checkout_url;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Checkout failed");
      setBusyPack(null);
    }
  };

  return (
    <div className="p-8 max-w-5xl mx-auto space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-white">Pricing & Credits</h1>
        <p className="text-sm text-zinc-400 mt-1">
          Start free with 1 clip export every day, or top up with non-expiring
          credit packs whenever you need more.
        </p>
      </div>

      {banner && (
        <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-sm text-emerald-300">
          {banner}
        </div>
      )}

      {error && (
        <div className="p-4 rounded-xl bg-red-500/10 border border-red-500/30 text-sm text-red-300">
          {error}
        </div>
      )}

      {status ? (
        <div className="bg-panel border border-borderSubtle rounded-2xl p-5 flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="text-xs uppercase tracking-wider text-zinc-400">
              Your Current Balance
            </div>
            <div className="text-lg font-bold text-white">
              {status.total_available} export
              {status.total_available === 1 ? "" : "s"} available now
            </div>
          </div>
          <div className="flex items-center gap-4 text-xs">
            <div className="px-3 py-2 rounded-xl bg-zinc-900 border border-zinc-800">
              Daily Free:{" "}
              <span className="text-emerald-400 font-semibold">
                {status.daily_free_remaining}/{status.daily_free_limit}
              </span>
            </div>
            <div className="px-3 py-2 rounded-xl bg-zinc-900 border border-zinc-800">
              Paid Credits:{" "}
              <span className="text-violet-300 font-semibold">
                {status.paid_credits}
              </span>
            </div>
          </div>
        </div>
      ) : (
        <div className="bg-panel border border-borderSubtle rounded-2xl p-5 flex items-center justify-between gap-4">
          <div className="text-sm text-zinc-300">
            Sign in to claim your <strong>1 free export per day</strong> or
            purchase credit packs.
          </div>
          <Link
            href="/login"
            className="px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-sm font-semibold"
          >
            Sign In / Register
          </Link>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Free Daily */}
        <div className="bg-panel border border-borderSubtle rounded-2xl p-6 flex flex-col justify-between space-y-6">
          <div className="space-y-3">
            <div className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-400">
              <Sparkles className="w-3.5 h-3.5" /> Free Tier
            </div>
            <div className="text-3xl font-bold text-white">
              $0 <span className="text-sm font-normal text-zinc-400">/ day</span>
            </div>
            <p className="text-xs text-zinc-400">
              {plans?.daily_free.description ||
                "1 free clip export every day (resets daily at UTC midnight)"}
            </p>
            <ul className="space-y-2 pt-2 text-xs text-zinc-300">
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-emerald-400" /> 1 export every day
              </li>
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-emerald-400" /> AI viral highlight detection
              </li>
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-emerald-400" /> 8 layouts & interactive crop
              </li>
            </ul>
          </div>
          <Link
            href={status ? "/projects" : "/login"}
            className="w-full py-2.5 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-center text-sm font-semibold text-white"
          >
            {status ? "Included Free" : "Get Started Free"}
          </Link>
        </div>

        {/* $1 -> 5 uses */}
        <div className="bg-panel border border-borderSubtle rounded-2xl p-6 flex flex-col justify-between space-y-6">
          <div className="space-y-3">
            <div className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-400">
              <Zap className="w-3.5 h-3.5" /> Starter Pack
            </div>
            <div className="text-3xl font-bold text-white">
              $1 <span className="text-sm font-normal text-zinc-400">/ 5 uses</span>
            </div>
            <p className="text-xs text-zinc-400">
              5 extra clip exports — credits never expire and stack with your daily free use.
            </p>
            <ul className="space-y-2 pt-2 text-xs text-zinc-300">
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-blue-400" /> 5 clip export credits
              </li>
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-blue-400" /> Never expires
              </li>
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-blue-400" /> Works on Web & Android APK
              </li>
            </ul>
          </div>
          <button
            type="button"
            disabled={busyPack === "pack_5"}
            onClick={() => handleBuy("pack_5")}
            className="w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-sm font-semibold text-white inline-flex items-center justify-center gap-2"
          >
            <CreditCard className="w-4 h-4" />
            {busyPack === "pack_5" ? "Opening Checkout..." : "Buy 5 Uses ($1)"}
          </button>
        </div>

        {/* $5 -> 15 uses */}
        <div className="bg-panel border border-violet-500/50 rounded-2xl p-6 flex flex-col justify-between space-y-6 shadow-lg shadow-violet-900/15">
          <div className="space-y-3">
            <div className="inline-flex items-center gap-1.5 text-xs font-medium text-violet-300">
              <Sparkles className="w-3.5 h-3.5" /> Creator Pack
            </div>
            <div className="text-3xl font-bold text-white">
              $5 <span className="text-sm font-normal text-zinc-400">/ 15 uses</span>
            </div>
            <p className="text-xs text-zinc-400">
              15 extra clip exports — ideal for daily YouTube Shorts, TikTok & Reels creators.
            </p>
            <ul className="space-y-2 pt-2 text-xs text-zinc-300">
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-violet-400" /> 15 clip export credits
              </li>
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-violet-400" /> Never expires
              </li>
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-violet-400" /> Works on Web & Android APK
              </li>
            </ul>
          </div>
          <button
            type="button"
            disabled={busyPack === "pack_15"}
            onClick={() => handleBuy("pack_15")}
            className="w-full py-2.5 rounded-xl bg-violet-600 hover:bg-violet-500 disabled:opacity-50 text-sm font-semibold text-white inline-flex items-center justify-center gap-2"
          >
            <CreditCard className="w-4 h-4" />
            {busyPack === "pack_15" ? "Opening Checkout..." : "Buy 15 Uses ($5)"}
          </button>
        </div>
      </div>
    </div>
  );
}
