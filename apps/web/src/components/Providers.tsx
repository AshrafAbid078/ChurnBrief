"use client";

import { QueryClient, QueryClientProvider, useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { setUnauthorizedHandler } from "@/lib/api/client";

function UnauthorizedRedirectBridge() {
  const router = useRouter();
  const pathname = usePathname();
  const queryClient = useQueryClient();

  useEffect(() => {
    setUnauthorizedHandler(() => {
      queryClient.removeQueries({ queryKey: ["auth", "me"] });
      if (pathname !== "/login") {
        router.replace(
          `/login?next=${encodeURIComponent(pathname + window.location.search)}`
        );
      }
    });
    return () => {
      setUnauthorizedHandler(null);
    };
  }, [pathname, queryClient, router]);

  return null;
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            refetchOnWindowFocus: false,
            retry: 1,
          },
        },
      })
  );

  return (
    <QueryClientProvider client={queryClient}>
      <Suspense fallback={null}>
        <UnauthorizedRedirectBridge />
      </Suspense>
      {children}
    </QueryClientProvider>
  );
}
