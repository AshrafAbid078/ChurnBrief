"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ApiRequestError } from "@/lib/api/client";
import { useCurrentUser, useLogoutMutation, useReadiness } from "@/lib/api/queries";
import { RoleBadge } from "./ui/Badges";
import {
  BatchesIcon,
  CampaignsIcon,
  CloseIcon,
  CustomersIcon,
  DashboardIcon,
  MenuIcon,
  ModelIcon,
  SegmentsIcon,
} from "./ui/Icons";
import { KpiRowSkeleton, PanelSkeleton, StatePanel, formatApiErrorMessage } from "./ui/States";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Dashboard", icon: DashboardIcon },
  { href: "/customers", label: "Customers", icon: CustomersIcon },
  { href: "/segments", label: "Segments", icon: SegmentsIcon },
  { href: "/batches", label: "Batches", icon: BatchesIcon },
  { href: "/campaigns", label: "Campaigns", icon: CampaignsIcon },
  { href: "/model", label: "Model Info", icon: ModelIcon },
];

function WorkspaceLinks({ pathname, onNavigate }: { pathname: string; onNavigate?: () => void }) {
  return NAV_ITEMS.map(({ href, label, icon: Icon }) => {
    const active = pathname === href || pathname.startsWith(`${href}/`);
    return (
      <Link
        key={href}
        href={href}
        onClick={onNavigate}
        aria-current={active ? "page" : undefined}
        className={`flex min-h-11 items-center gap-3 rounded-[6px] px-3 text-sm font-medium transition-colors ${
          active
            ? "bg-[var(--accent-soft)] font-semibold text-[var(--accent-primary)]"
            : "text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--ink-primary)]"
        }`}
      >
        <Icon className="h-[18px] w-[18px] shrink-0" />
        {label}
      </Link>
    );
  });
}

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
  const menuButton = useRef<HTMLButtonElement>(null);
  const userQuery = useCurrentUser(true);
  const readyQuery = useReadiness(userQuery.isSuccess);
  const logout = useLogoutMutation();
  const sessionExpired = userQuery.error instanceof ApiRequestError && userQuery.error.status === 401;

  useEffect(() => {
    if (sessionExpired) {
      const destination = pathname + window.location.search;
      router.replace(`/login?next=${encodeURIComponent(destination)}`);
    }
  }, [pathname, router, sessionExpired]);

  function handleSignOut() {
    logout.mutate(undefined, { onSuccess: () => router.replace("/login") });
  }

  if (userQuery.isPending) {
    return (
      <div className="min-h-screen p-6" aria-label="Loading workspace" aria-busy="true">
        <div className="mx-auto max-w-7xl space-y-6">
          <div className="h-12 w-64 animate-pulse rounded bg-[var(--bg-chrome)]" />
          <KpiRowSkeleton />
          <PanelSkeleton />
        </div>
      </div>
    );
  }

  if (!userQuery.data || sessionExpired) {
    return (
      <main className="mx-auto max-w-xl p-6">
        {sessionExpired ? (
          <StatePanel variant="unavailable" title="Redirecting to sign in" description="Your session has ended." />
        ) : (
          <StatePanel
            variant="error"
            title="Workspace unavailable"
            description={formatApiErrorMessage(userQuery.error).description}
            onRetry={() => void userQuery.refetch()}
          />
        )}
      </main>
    );
  }

  const user = userQuery.data;
  const readyData = readyQuery.data;
  const model = readyData?.checks?.model;
  const ready = readyData?.status === "ready";
  const degraded = readyQuery.isError || (readyData && !ready);

  return (
    <div className="min-h-screen lg:flex">
      <a href="#workspace-content" className="skip-link">Skip to content</a>
      <aside className="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col border-r border-[var(--border-subtle)] bg-[var(--bg-surface)] lg:flex">
        <Link href="/dashboard" className="workspace-brand flex h-14 items-center gap-3 px-5">
          <span className="brand-mark" aria-hidden="true">CB</span>
          <span translate="no">ChurnBrief</span>
        </Link>
        <nav aria-label="Primary navigation" className="space-y-1 px-3 pt-4">
          <WorkspaceLinks pathname={pathname} />
        </nav>
      </aside>

      <div className="min-w-0 flex-1">
        <header
          className="sticky top-0 z-20 border-b border-[var(--border-subtle)] bg-[var(--bg-surface)]"
          onKeyDown={(event) => {
            if (event.key === "Escape" && mobileMenuOpen) {
              setMobileMenuOpen(false);
              menuButton.current?.focus();
            }
          }}
        >
          <div className="mx-auto flex h-14 max-w-[96rem] items-center justify-between gap-2 px-4 sm:px-6 lg:px-8">
            <div className="flex items-center gap-2.5 lg:hidden">
              <button
                ref={menuButton}
                type="button"
                aria-label={mobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
                aria-expanded={mobileMenuOpen}
                aria-controls="mobile-navigation"
                onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
                className="inline-flex size-11 items-center justify-center rounded-[6px] text-[var(--ink-secondary)] hover:bg-[var(--bg-hover)]"
              >
                {mobileMenuOpen ? <CloseIcon className="size-5" /> : <MenuIcon className="size-5" />}
              </button>
              <Link href="/dashboard" className="workspace-brand text-sm" translate="no">ChurnBrief</Link>
            </div>

            <div className="hidden items-center gap-2 text-xs font-medium text-[var(--ink-secondary)] lg:flex" role="status">
              <span className={`size-2 rounded-full ${ready ? "bg-[#15803d]" : degraded ? "bg-[#b45309]" : "bg-[#64748b]"}`} aria-hidden="true" />
              {ready ? `Model ${model?.loaded_version ?? "active"} ready` : degraded ? "API readiness degraded" : "Checking readiness…"}
            </div>

            <div className="flex min-w-0 items-center gap-2 sm:gap-3">
              <span className="hidden truncate text-xs text-[var(--ink-secondary)] sm:inline" title={user.email}>{user.email}</span>
              <RoleBadge role={user.role} />
              <button
                type="button"
                onClick={handleSignOut}
                disabled={logout.isPending}
                className="workspace-button shrink-0"
              >
                {logout.isPending ? "Signing out…" : "Sign out"}
              </button>
            </div>
          </div>

          <nav
            id="mobile-navigation"
            aria-label="Mobile navigation"
            hidden={!mobileMenuOpen}
            className="border-t border-[var(--border-subtle)] px-4 py-2 lg:hidden"
          >
            <WorkspaceLinks pathname={pathname} onNavigate={() => setMobileMenuOpen(false)} />
          </nav>
        </header>

        <main id="workspace-content" tabIndex={-1} className="mx-auto w-full max-w-[96rem] px-4 py-6 sm:px-6 lg:px-8 lg:py-8">
          {degraded && (
            <div className="mb-5">
              <StatePanel
                variant="unavailable"
                title="API readiness degraded"
                description={readyData
                  ? `Database ${readyData.checks.database?.ok ? "connected" : "unavailable"}. Model expected ${model?.expected_version ?? "unknown"}, loaded ${model?.loaded_version ?? "none"}.`
                  : "The readiness check could not reach the API."}
                onRetry={() => void readyQuery.refetch()}
              />
            </div>
          )}

          {logout.isError && (
            <div className="mb-5">
              <StatePanel
                variant="error"
                title="Could not sign out"
                description={formatApiErrorMessage(logout.error).description}
                onRetry={handleSignOut}
              />
            </div>
          )}

          <div className="mb-6 flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
            <div className="min-w-0">
              <h1 className="workspace-heading">{title}</h1>
              {subtitle && <p className="mt-1.5 max-w-[70ch] text-sm leading-6 text-[var(--ink-muted)]">{subtitle}</p>}
            </div>
            {actions && <div className="flex min-w-0 flex-wrap items-center gap-2">{actions}</div>}
          </div>

          {children}
        </main>
      </div>
    </div>
  );
}
