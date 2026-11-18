"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  useCurrentUser,
  useLogoutMutation,
  useReadiness,
} from "@/lib/api/queries";
import { RoleBadge } from "./ui/Badges";
import {
  BatchesIcon,
  CampaignsIcon,
  CloseIcon,
  CustomersIcon,
  DashboardIcon,
  MenuIcon,
  ModelIcon,
} from "./ui/Icons";
import { KpiRowSkeleton, PanelSkeleton, StatePanel } from "./ui/States";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<React.SVGProps<SVGSVGElement>>;
  tag?: string;
}

const NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: DashboardIcon },
  { href: "/customers", label: "Customers", icon: CustomersIcon },
  { href: "/batches", label: "Batches", icon: BatchesIcon, tag: "M2" },
  { href: "/campaigns", label: "Campaigns", icon: CampaignsIcon, tag: "M3" },
  { href: "/model", label: "Model Info", icon: ModelIcon },
];

export function AppShell({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const userQuery = useCurrentUser(true);
  const readyQuery = useReadiness(userQuery.isSuccess);
  const logout = useLogoutMutation();

  useEffect(() => {
    if (userQuery.isError) {
      router.replace(`/login?next=${encodeURIComponent(pathname || "/dashboard")}`);
    }
  }, [pathname, router, userQuery.isError]);

  async function handleSignOut() {
    try {
      await logout.mutateAsync();
    } finally {
      router.replace("/login");
    }
  }

  if (userQuery.isLoading || (!userQuery.data && !userQuery.isError)) {
    return (
      <div className="min-h-screen bg-[var(--bg-canvas)] p-6">
        <div className="mx-auto max-w-7xl space-y-6">
          <div className="h-12 w-64 animate-pulse rounded bg-[var(--bg-chrome)]" />
          <KpiRowSkeleton />
          <PanelSkeleton />
        </div>
      </div>
    );
  }

  if (userQuery.isError || !userQuery.data) {
    return (
      <div className="mx-auto max-w-xl p-6">
        <StatePanel
          variant="unavailable"
          title="Redirecting to sign in"
          description="Your session is not active. Redirecting to the login page."
        />
      </div>
    );
  }

  const user = userQuery.data;
  const readyData = readyQuery.data;
  const modelReady = readyData?.checks?.model?.ok ?? true;
  const modelVersion = readyData?.checks?.model?.loaded_version;

  return (
    <div className="min-h-screen bg-[var(--bg-canvas)] lg:flex">
      {/* Desktop navigation rail */}
      <aside
        aria-label="Primary navigation"
        className="hidden w-60 shrink-0 border-r border-[var(--border-subtle)] bg-[var(--bg-chrome)] lg:flex lg:flex-col"
      >
        <div className="flex h-14 items-center border-b border-[var(--border-subtle)] px-5">
          <Link
            href="/dashboard"
            className="flex items-center gap-2.5 font-semibold tracking-tight text-[var(--ink-primary)]"
          >
            <span
              className="flex h-7 w-7 items-center justify-center rounded-[6px] bg-[var(--accent-primary)] text-xs font-bold text-white"
              aria-hidden="true"
            >
              CB
            </span>
            <span className="text-[15px]">ChurnBrief</span>
          </Link>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {NAV_ITEMS.map((item) => {
            const active =
              pathname === item.href ||
              (item.href !== "/dashboard" && pathname.startsWith(`${item.href}/`));
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`flex items-center justify-between rounded-[6px] px-3 py-2 text-sm font-medium transition-colors duration-150 ${
                  active
                    ? "bg-[var(--bg-surface)] text-[var(--accent-primary)] shadow-xs ring-1 ring-[var(--border-strong)]"
                    : "text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--ink-primary)]"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </span>
                {item.tag && (
                  <span className="rounded bg-[var(--bg-canvas)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--ink-muted)]">
                    {item.tag}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-[var(--border-subtle)] p-4 text-xs text-[var(--ink-muted)]">
          <div className="font-medium text-[var(--ink-secondary)]">
            {user.role === "analyst"
              ? "Analyst workspace"
              : "Manager review workspace"}
          </div>
          <p className="mt-1">
            {user.role === "analyst"
              ? "Can inspect risk scores, upload batches (M2), and draft campaigns (M3)."
              : "Read-only risk exploration and campaign approval authority (M3)."}
          </p>
        </div>
      </aside>

      {/* Main workspace column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]">
          <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-3 px-4 sm:px-6">
            <div className="flex items-center gap-3 lg:hidden">
              <button
                type="button"
                aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
                aria-expanded={mobileMenuOpen}
                onClick={() => setMobileMenuOpen((prev) => !prev)}
                className="inline-flex h-10 w-10 items-center justify-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] text-[var(--ink-primary)] hover:bg-[var(--bg-hover)]"
              >
                {mobileMenuOpen ? (
                  <CloseIcon className="h-5 w-5" />
                ) : (
                  <MenuIcon className="h-5 w-5" />
                )}
              </button>
              <Link
                href="/dashboard"
                className="text-sm font-semibold tracking-tight text-[var(--ink-primary)]"
              >
                ChurnBrief
              </Link>
            </div>

            <div className="hidden items-center gap-3 text-xs text-[var(--ink-muted)] lg:flex">
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-medium ${
                  modelReady
                    ? "border-[#bbf7d0] bg-[#f0fdf4] text-[#166534]"
                    : "border-[#fcd34d] bg-[#fffbeb] text-[#92400e]"
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    modelReady ? "bg-[#16a34a]" : "bg-[#d97706]"
                  }`}
                  aria-hidden="true"
                />
                {modelReady
                  ? `Model ${modelVersion ?? "active"} ready`
                  : "Model readiness degraded"}
              </span>
            </div>

            <div className="flex items-center gap-2.5">
              <span className="hidden text-xs text-[var(--ink-secondary)] sm:inline">
                {user.email}
              </span>
              <RoleBadge role={user.role} />
              <button
                type="button"
                onClick={handleSignOut}
                disabled={logout.isPending}
                className="inline-flex h-9 items-center rounded-[6px] border border-[var(--border-strong)] bg-[var(--bg-surface)] px-3 text-xs font-medium text-[var(--ink-primary)] transition-colors duration-150 hover:bg-[var(--bg-hover)] disabled:opacity-60"
              >
                {logout.isPending ? "Signing out..." : "Sign out"}
              </button>
            </div>
          </div>

          {mobileMenuOpen && (
            <nav
              aria-label="Mobile navigation"
              className="border-t border-[var(--border-subtle)] bg-[var(--bg-chrome)] px-4 py-3 lg:hidden"
            >
              <div className="grid grid-cols-1 gap-1">
                {NAV_ITEMS.map((item) => {
                  const active =
                    pathname === item.href ||
                    (item.href !== "/dashboard" &&
                      pathname.startsWith(`${item.href}/`));
                  const Icon = item.icon;
                  return (
                    <Link
                      key={item.href}
                      href={item.href}
                      onClick={() => setMobileMenuOpen(false)}
                      className={`flex min-h-11 items-center justify-between rounded-[6px] px-3 py-2 text-sm font-medium ${
                        active
                          ? "bg-[var(--bg-surface)] text-[var(--accent-primary)] ring-1 ring-[var(--border-strong)]"
                          : "text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)]"
                      }`}
                    >
                      <span className="flex items-center gap-2.5">
                        <Icon className="h-4 w-4 shrink-0" />
                        <span>{item.label}</span>
                      </span>
                      {item.tag && (
                        <span className="rounded bg-[var(--bg-canvas)] px-1.5 py-0.5 text-[10px] text-[var(--ink-muted)]">
                          {item.tag}
                        </span>
                      )}
                    </Link>
                  );
                })}
              </div>
            </nav>
          )}
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6">
          {readyData && readyData.status !== "ready" && (
            <div className="mb-5">
              <StatePanel
                variant="unavailable"
                title="API readiness degraded"
                description={`Database: ${readyData.checks?.database?.ok ? "ok" : "unavailable"} · Model: ${readyData.checks?.model?.ok ? "ok" : "unavailable"} · Redis: ${readyData.checks?.redis?.ok ? "ok" : "unavailable"}.`}
              />
            </div>
          )}

          <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <h1 className="text-2xl font-semibold tracking-[-0.02em] text-[var(--ink-primary)]">
                {title}
              </h1>
              {subtitle && (
                <p className="mt-1 max-w-[75ch] text-sm text-[var(--ink-muted)]">
                  {subtitle}
                </p>
              )}
            </div>
            {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
          </div>

          {children}
        </main>
      </div>
    </div>
  );
}
