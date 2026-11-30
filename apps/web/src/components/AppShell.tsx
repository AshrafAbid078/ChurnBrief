"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ApiRequestError } from "@/lib/api/client";
import { useCurrentUser, useLogoutMutation, useReadiness } from "@/lib/api/queries";
import { RoleBadge } from "./ui/Badges";
import { BrandIdentity } from "./ui/BrandIdentity";
import { ThemeToggle } from "./ui/ThemeToggle";
import {
  BatchesIcon,
  CampaignsIcon,
  CloseIcon,
  CustomersIcon,
  DashboardIcon,
  FeedbackIcon,
  HelpIcon,
  MenuIcon,
  ModelIcon,
  SegmentsIcon,
  SidebarChevronsIcon,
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
const FEEDBACK_NAV_ITEM = { href: "/feedback", label: "Feedback", icon: FeedbackIcon };

function WorkspaceLinks({
  pathname,
  collapsed = false,
  isManager,
  onNavigate,
}: {
  pathname: string;
  collapsed?: boolean;
  isManager: boolean;
  onNavigate?: () => void;
}) {
  const items = isManager ? [...NAV_ITEMS, FEEDBACK_NAV_ITEM] : NAV_ITEMS;
  return items.map(({ href, label, icon: Icon }) => {
    const active = pathname === href || pathname.startsWith(`${href}/`);
    return (
      <Link
        key={href}
        href={href}
        onClick={onNavigate}
        title={collapsed ? label : undefined}
        aria-current={active ? "page" : undefined}
        className="workspace-nav-item"
      >
        <Icon className="h-[18px] w-[18px] shrink-0" />
        <span className={collapsed ? "sr-only" : undefined}>{label}</span>
      </Link>
    );
  });
}

export function AppShell({
  title,
  subtitle,
  actions,
  compactHeader = false,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: React.ReactNode;
  compactHeader?: boolean;
  children: React.ReactNode;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try {
      return typeof window !== "undefined" && window.sessionStorage.getItem("churnbrief-sidebar-collapsed") === "true";
    } catch {
      return false;
    }
  });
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

  function toggleSidebar() {
    const collapsed = !sidebarCollapsed;
    setSidebarCollapsed(collapsed);
    try {
      window.sessionStorage.setItem("churnbrief-sidebar-collapsed", String(collapsed));
    } catch {
      // The sidebar still works for the current page.
    }
  }

  if (userQuery.isPending) {
    return (
      <div className="min-h-screen p-6" aria-label="Loading workspace" aria-busy="true">
        <div className="mx-auto max-w-7xl space-y-6">
          <div className="h-12 w-64 animate-pulse rounded bg-[var(--bg-chrome)]" />
          <KpiRowSkeleton compact={compactHeader} />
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
    <div className="workspace-shell min-h-screen lg:flex">
      <a href="#workspace-content" className="skip-link">Skip to content</a>
      <aside className="workspace-sidebar sticky top-0 hidden h-dvh shrink-0 flex-col lg:flex" data-collapsed={sidebarCollapsed}>
        <Link href="/dashboard" className="workspace-sidebar-brand" title={sidebarCollapsed ? "ChurnBrief" : undefined}>
          <BrandIdentity wordmarkClassName={sidebarCollapsed ? "sr-only" : undefined} />
        </Link>
        <nav id="workspace-navigation" aria-label="Primary navigation" className="min-h-0 space-y-1 overflow-y-auto px-2.5 py-2">
          <WorkspaceLinks pathname={pathname} collapsed={sidebarCollapsed} isManager={user.role === "manager"} />
        </nav>
        <div className="workspace-sidebar-footer mt-auto space-y-1 px-2.5 py-2">
          <button
            type="button"
            className="workspace-nav-item w-full"
            aria-controls="workspace-navigation"
            aria-expanded={!sidebarCollapsed}
            onClick={toggleSidebar}
            title={sidebarCollapsed ? "Expand sidebar" : undefined}
          >
            <SidebarChevronsIcon className={`size-[18px] shrink-0 ${sidebarCollapsed ? "rotate-180" : ""}`} />
            <span className={sidebarCollapsed ? "sr-only" : undefined}>
              {sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
            </span>
          </button>
          <Link href="/documentation" className="workspace-nav-item" title={sidebarCollapsed ? "Help / Docs" : undefined}>
            <HelpIcon className="size-[18px] shrink-0" />
            <span className={sidebarCollapsed ? "sr-only" : undefined}>Help / Docs</span>
          </Link>
          <div className="workspace-sidebar-account" title={user.email}>
            <span className="workspace-account-initial" aria-hidden="true">{user.email.slice(0, 1).toUpperCase()}</span>
            <span className={sidebarCollapsed ? "sr-only" : "truncate"}>{user.email}</span>
          </div>
        </div>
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
          <div className="mx-auto flex h-14 max-w-[96rem] items-center justify-between gap-2 px-3 sm:px-6 lg:justify-end lg:px-8">
            <div className="flex items-center gap-1 lg:hidden">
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
              <Link href="/dashboard" className="workspace-brand workspace-mobile-brand flex items-center gap-1.5 text-sm" aria-label="ChurnBrief dashboard">
                <BrandIdentity wordmarkClassName="hidden min-[390px]:inline" />
              </Link>
            </div>

            <div className="flex min-w-0 items-center gap-2 sm:gap-3">
              <span className="hidden truncate text-xs text-[var(--ink-secondary)] md:inline" title={user.email}>{user.email}</span>
              <div className="hidden sm:flex"><RoleBadge role={user.role} /></div>
              <ThemeToggle />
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
            className="workspace-mobile-nav max-h-[calc(100dvh-3.5rem)] space-y-1 overflow-y-auto border-t border-[var(--border-subtle)] px-4 py-2 lg:hidden"
          >
            <WorkspaceLinks pathname={pathname} isManager={user.role === "manager"} onNavigate={() => setMobileMenuOpen(false)} />
            <Link href="/documentation" className="workspace-nav-item" onClick={() => setMobileMenuOpen(false)}>
              <HelpIcon className="size-[18px] shrink-0" />
              Help / Docs
            </Link>
          </nav>
        </header>

        <main id="workspace-content" tabIndex={-1} className={`mx-auto w-full px-4 sm:px-6 lg:px-8 ${compactHeader ? "max-w-[72rem] py-4 sm:py-5" : "max-w-[96rem] py-6 lg:py-8"}`}>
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

          {compactHeader ? (
            <>
              <h1 className="sr-only">{title}</h1>
              {actions && <div className="mb-4">{actions}</div>}
            </>
          ) : (
            <div className="mb-6 flex flex-col gap-4 border-b border-[var(--border-subtle)] pb-5 lg:mb-7 lg:pb-6 xl:flex-row xl:items-end xl:justify-between">
              <div className="min-w-0">
                <h1 className="workspace-heading">{title}</h1>
                {subtitle && <p className="workspace-intro">{subtitle}</p>}
              </div>
              {actions && <div className="flex min-w-0 flex-wrap items-center gap-2">{actions}</div>}
            </div>
          )}

          {children}
        </main>
      </div>
    </div>
  );
}
