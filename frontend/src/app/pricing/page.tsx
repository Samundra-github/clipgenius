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
          Free verified accounts get 1 AI analysis per day and 1 free clip
          export. Upgrade to Basic ($3) or Premium ($7) for more exports and
          unlimited daily analysis.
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
              {status.total_exports_available} export
              {status.total_exports_available === 1 ? "" : "s"} available now
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <div className="px-3 py-2 rounded-xl bg-zinc-900 border border-zinc-800">
              Daily Analysis:{" "}
              <span className="text-blue-300 font-semibold">
                {status.paid_credits > 0
                  ? "Unlimited"
                  : `${status.daily_analysis_remaining}/${status.daily_analysis_limit}`}
              </span>
            </div>
            <div className="px-3 py-2 rounded-xl bg-zinc-900 border border-zinc-800">
              Free Export:{" "}
              <span className="text-emerald-400 font-semibold">
                {status.free_exports_remaining}/{status.free_exports_limit}
              </span>
            </div>
            <div className="px-3 py-2 rounded-xl bg-zinc-900 border border-zinc-800">
              Paid Exports:{" "}
              <span className="text-violet-300 font-semibold">
                {status.paid_credits}
              </span>
            </div>
          </div>
        </div>
      ) : (
        <div className="bg-panel border border-borderSubtle rounded-2xl p-5 flex items-center justify-between gap-4">
          <div className="text-sm text-zinc-300">
            Sign in with Google to claim your{" "}
            <strong>1 AI analysis/day + 1 free export</strong>.
          </div>
          <Link
            href="/login"
            className="px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-sm font-semibold"
          >
            Sign In with Google
          </Link>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Free Tier */}
        <div className="bg-panel border border-borderSubtle rounded-2xl p-6 flex flex-col justify-between space-y-6">
          <div className="space-y-3">
            <div className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-400">
              <Sparkles className="w-3.5 h-3.5" /> Free
            </div>
            <div className="text-3xl font-bold text-white">$0</div>
            <p className="text-xs text-zinc-400">
              {plans?.daily_free.description ||
                "1 free AI analysis every day + 1 free clip export total"}
            </p>
            <ul className="space-y-2 pt-2 text-xs text-zinc-300">
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-emerald-400" /> 1 AI analysis per day
              </li>
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-emerald-400" /> 1 free clip export total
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
            {status ? "Included Free" : "Verify with Google"}
          </Link>
        </div>

        {/* Basic $3 */}
        <div className="bg-panel border border-borderSubtle rounded-2xl p-6 flex flex-col justify-between space-y-6">
          <div className="space-y-3">
            <div className="inline-flex items-center gap-1.5 text-xs font-medium text-blue-400">
              <Zap className="w-3.5 h-3.5" /> Basic
            </div>
            <div className="text-3xl font-bold text-white">
              $3 <span className="text-sm font-normal text-zinc-400">/ 10 exports</span>
            </div>
            <p className="text-xs text-zinc-400">
              10 clip exports + unlimited daily AI analysis — credits never expire.
            </p>
            <ul className="space-y-2 pt-2 text-xs text-zinc-300">
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-blue-400" /> 10 clip export credits
              </li>
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-blue-400" /> Unlimited daily AI analysis
              </li>
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-blue-400" /> Works on Web & Android APK
              </li>
            </ul>
          </div>
          <button
            type="button"
            disabled={busyPack === "basic"}
            onClick={() => handleBuy("basic")}
            className="w-full py-2.5 rounded-xl bg-blue-600 hover:bg-blue-500 disabled:opacity-50 text-sm font-semibold text-white inline-flex items-center justify-center gap-2"
          >
            <CreditCard className="w-4 h-4" />
            {busyPack === "basic" ? "Opening Checkout..." : "Buy Basic ($3)"}
          </button>
        </div>

        {/* Premium $7 */}
        <div className="bg-panel border border-violet-500/50 rounded-2xl p-6 flex flex-col justify-between space-y-6 shadow-lg shadow-violet-900/15">
          <div className="space-y-3">
            <div className="inline-flex items-center gap-1.5 text-xs font-medium text-violet-300">
              <Sparkles className="w-3.5 h-3.5" /> Premium
            </div>
            <div className="text-3xl font-bold text-white">
              $7 <span className="text-sm font-normal text-zinc-400">/ 30 exports</span>
            </div>
            <p className="text-xs text-zinc-400">
              30 clip exports + unlimited daily AI analysis — best value for creators.
            </p>
            <ul className="space-y-2 pt-2 text-xs text-zinc-300">
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-violet-400" /> 30 clip export credits
              </li>
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-violet-400" /> Unlimited daily AI analysis
              </li>
              <li className="flex items-center gap-2">
                <Check className="w-4 h-4 text-violet-400" /> Works on Web & Android APK
              </li>
            </ul>
          </div>
          <button
            type="button"
            disabled={busyPack === "premium"}
            onClick={() => handleBuy("premium")}
            className="w-full py-2.5 rounded-xl bg-violet-600 hover:bg-violet-500 disabled:opacity-50 text-sm font-semibold text-white inline-flex items-center justify-center gap-2"
          >
            <CreditCard className="w-4 h-4" />
            {busyPack === "premium" ? "Opening Checkout..." : "Buy Premium ($7)"}
          </button>
        </div>
      </div>
    </div>
  );
}
