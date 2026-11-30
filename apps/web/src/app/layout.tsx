import type { Metadata } from "next";
import { Suspense } from "react";
import { Providers } from "@/components/Providers";
import { themeBootstrap } from "@/lib/theme";
import "./globals.css";

export const metadata: Metadata = {
  title: "ChurnBrief | Customer Retention Decision Support",
  description:
    "See which customers are at risk, understand why, and compare retention plans in one workspace.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeBootstrap }} />
      </head>
      <body className="min-h-screen bg-[var(--bg-canvas)] text-[var(--ink-primary)] antialiased">
        <Providers>
          <Suspense
            fallback={
              <div className="min-h-screen bg-[var(--bg-canvas)] p-6">
                <div className="mx-auto max-w-7xl space-y-4">
                  <div className="h-10 w-56 animate-pulse rounded bg-[var(--bg-chrome)]" />
                  <div className="h-64 w-full animate-pulse rounded-[10px] border border-[var(--border-subtle)] bg-[var(--bg-surface)]" />
                </div>
              </div>
            }
          >
            {children}
          </Suspense>
        </Providers>
      </body>
    </html>
  );
}
