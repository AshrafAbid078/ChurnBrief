"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";
import { ApiRequestError } from "@/lib/api/client";
import { useCurrentUser, useLoginMutation } from "@/lib/api/queries";
import { BrandIdentity } from "@/components/ui/BrandIdentity";
import { EyeIcon } from "@/components/ui/Icons";
import { KpiRowSkeleton } from "@/components/ui/States";
import { ThemeToggle } from "@/components/ui/ThemeToggle";

function sanitizeNextPath(raw: string | null): string {
  const origin = "https://churnbrief.invalid";
  if (raw?.startsWith("/")) {
    try {
      const target = new URL(raw, origin);
      const path = decodeURIComponent(target.pathname);
      if (
        target.origin === origin &&
        path.startsWith("/") &&
        !path.startsWith("//") &&
        !path.includes("\\") &&
        path.replace(/\/+$/, "") !== "/login"
      ) {
        return target.pathname + target.search + target.hash;
      }
    } catch {
      // Invalid redirect destinations fall back to the dashboard.
    }
  }
  return "/dashboard";
}

function LoginFormContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const rawNextParam = searchParams.get("next");
  const nextPath = sanitizeNextPath(rawNextParam);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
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

    setShowPassword(false);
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
    <main className="grid min-h-dvh place-items-center px-4 py-10 sm:px-8">
      <div className="w-full max-w-md overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)]">
        <div className="flex items-center justify-between gap-3 border-b border-[var(--border-subtle)] px-6 py-4 sm:px-8">
          <Link href="/" aria-label="ChurnBrief home" className="workspace-brand flex items-center gap-2.5">
            <BrandIdentity />
          </Link>
          <ThemeToggle />
        </div>
        <div className="p-6 sm:p-8">
          <h1 className="font-display text-[2.75rem] leading-none text-balance">Sign in to ChurnBrief</h1>
          <p className="workspace-intro">Use your local account to open the workspace.</p>

          {errorText && (
            <div
              role="alert"
              className="mt-4 rounded-[8px] border border-[var(--control-border)] bg-[var(--bg-chrome)] px-3.5 py-2.5 text-sm text-[var(--ink-primary)]"
            >
              {errorText}
            </div>
          )}

          <form onSubmit={handleSubmit} className="mt-6 space-y-4" noValidate>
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
                spellCheck={false}
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-2 block h-12 w-full rounded-lg border border-[var(--control-border)] bg-[var(--bg-surface)] px-3 text-base text-[var(--ink-primary)]"
              />
            </div>

            <div>
              <label
                htmlFor="password"
                className="block text-sm font-medium text-[var(--ink-primary)]"
              >
                Password
              </label>
              <div className="relative mt-2">
                <input
                  id="password"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  autoCapitalize="none"
                  autoCorrect="off"
                  spellCheck={false}
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="block h-12 w-full rounded-lg border border-[var(--control-border)] bg-[var(--bg-surface)] ps-3 pe-13 text-base text-[var(--ink-primary)] [&::-ms-reveal]:hidden"
                />
                <button
                  type="button"
                  aria-controls="password"
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  title={showPassword ? "Hide password" : "Show password"}
                  onClick={() => setShowPassword(!showPassword)}
                  className="absolute inset-y-px end-px grid w-12 place-items-center rounded-e-lg text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] focus-visible:outline-offset-[-3px]"
                >
                  <EyeIcon hidden={showPassword} className="size-5" />
                </button>
              </div>
            </div>

            <button
              type="submit"
              disabled={login.isPending}
              className="inline-flex h-12 w-full items-center justify-center rounded-lg bg-[var(--accent-primary)] px-4 text-base font-semibold text-[var(--on-accent)] transition-colors duration-150 hover:bg-[var(--accent-primary-hover)] disabled:cursor-not-allowed disabled:opacity-60"
            >
              {login.isPending ? "Signing in…" : "Sign in"}
            </button>
          </form>
        </div>

        <div className="border-t border-[var(--border-subtle)] bg-[var(--bg-canvas)] px-6 py-5 text-xs text-[var(--ink-secondary)] sm:px-8">
          <div className="font-semibold text-[var(--ink-primary)]">
            Local demo accounts
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setEmail("analyst@churnbrief.local")}
              className="workspace-button"
            >
              Use analyst email
            </button>
            <button
              type="button"
              onClick={() => setEmail("manager@churnbrief.local")}
              className="workspace-button"
            >
              Use manager email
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
