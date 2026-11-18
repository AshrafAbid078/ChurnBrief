"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { useCurrentUser } from "@/lib/api/queries";
import { KpiRowSkeleton } from "@/components/ui/States";

export default function HomePage() {
  const router = useRouter();
  const me = useCurrentUser(true);

  useEffect(() => {
    if (me.isSuccess) {
      router.replace("/dashboard");
    } else if (me.isError) {
      router.replace("/login");
    }
  }, [me.isError, me.isSuccess, router]);

  return (
    <main className="mx-auto max-w-5xl p-8">
      <div className="mb-6 h-8 w-48 animate-pulse rounded bg-[var(--bg-chrome)]" />
      <KpiRowSkeleton />
    </main>
  );
}
