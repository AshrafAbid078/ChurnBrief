"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";
import { ApiRequestError } from "@/lib/api/client";
import { useCurrentUser, useLoginMutation } from "@/lib/api/queries";
import { KpiRowSkeleton } from "@/components/ui/States";

function sanitizeNextPath(raw: string | null): string {
  if (!raw || !raw.startsWith("/") || raw.startsWith("//")) {
    return "/dashboard";
  }
  if (raw === "/login") {
    return "/dashboard";
  }
  return raw;
}

function LoginFormContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const rawNextParam = searchParams.get("next");
  const nextPath = sanitizeNextPath(rawNextParam);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [errorText, setErrorText] = useState<string | null>(null);

  // Skip probing /auth/me when AppShell just bounced here from a protected route.
  const currentUser = useCurrentUser(!rawNextParam);
  const login = useLoginMutation();

  useEffect(() => {
    if (currentUser.isSuccess) {
      router.replace(nextPath);
    }
  }, [currentUser.isSuccess, nextPath, router]);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setErrorText(null);
    if (!email.trim() || !password) {
      setErrorText("Enter both your email address and password.");
      return;
    }

    try {
      await login.mutateAsync({
        email: email.trim(),
        password,
      });
      router.replace(nextPath);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        if (err.status === 429) {
          setErrorText(
            "Too many failed sign-in attempts. Wait before trying again."
          );
          return;
        }
        setErrorText(err.message);
        return;
      }
      setErrorText("Unable to sign in. Check that the API server is running.");
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[var(--bg-canvas)] px-4 py-10">
      <div className="w-full max-w-md rounded-[12px] border border-[var(--border-strong)] bg-[var(--bg-surface)] p-6 sm:p-8">
        <div className="flex items-center gap-2.5">
          <span
            className="flex h-8 w-8 items-center justify-center rounded-[6px] bg-[var(--accent-primary)] text-xs font-bold text-white"
            aria-hidden="true"
          >
            CB
          </span>
          <div>
            <h1 className="text-xl font-semibold tracking-[-0.02em] text-[var(--ink-primary)]">
              Sign in to ChurnBrief
            </h1>
          </div>
        </div>

        <p className="mt-2 text-sm text-[var(--ink-muted)]">
          Calibrated customer churn risk scoring, annualized revenue exposure,
          and model explanations.
        </p>

        {errorText && (
          <div
            role="alert"
            className="mt-4 rounded-[8px] border border-[#fca5a5] bg-[#fef2f2] px-3.5 py-2.5 text-sm text-[#991b1b]"
          >
            {errorText}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-5 space-y-4" noValidate>
          <div>
            <label
              htmlFor="email"
              className="block text-sm font-medium text-[var(--ink-primary)]"
            >
              Email
            </label>
            <input
              id="email"
              name="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="analyst@churnbrief.local"
              className="mt-1.5 block h-10 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--ink-primary)] placeholder:text-[#64748b] focus:border-[var(--accent-primary)] focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="password"
              className="block text-sm font-medium text-[var(--ink-primary)]"
            >
              Password
            </label>
            <input
              id="password"
              name="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1.5 block h-10 w-full rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--ink-primary)] focus:border-[var(--accent-primary)] focus:outline-none"
            />
          </div>

          <button
            type="submit"
            disabled={login.isPending}
            className="inline-flex h-10 w-full items-center justify-center rounded-[6px] bg-[var(--accent-primary)] px-4 text-sm font-semibold text-white transition-colors duration-150 hover:bg-[var(--accent-primary-hover)] disabled:cursor-not-allowed disabled:opacity-60"
          >
            {login.isPending ? "Signing in..." : "Sign in"}
          </button>
        </form>

        <div className="mt-6 rounded-[8px] border border-[var(--border-subtle)] bg-[var(--bg-chrome)] p-3.5 text-xs text-[var(--ink-secondary)]">
          <div className="font-semibold text-[var(--ink-primary)]">
            Local demo accounts
          </div>
          <p className="mt-1">
            Seeded from your local <code className="font-mono">.env</code>{" "}
            configuration (<code className="font-mono">seed_users.py</code>):
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setEmail("analyst@churnbrief.local")}
              className="rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1 text-xs font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)]"
            >
              Use analyst@churnbrief.local
            </button>
            <button
              type="button"
              onClick={() => setEmail("manager@churnbrief.local")}
              className="rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-2.5 py-1 text-xs font-medium text-[var(--ink-primary)] hover:bg-[var(--bg-hover)]"
            >
              Use manager@churnbrief.local
            </button>
          </div>
        </div>
      </div>
    </main>
  );
}

export default function LoginPage() {
  return (
    <Suspense
      fallback={
        <main className="mx-auto max-w-4xl p-8">
          <KpiRowSkeleton />
        </main>
      }
    >
      <LoginFormContent />
    </Suspense>
  );
}
