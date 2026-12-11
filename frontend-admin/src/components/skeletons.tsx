"use client";

import React from "react";

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" className={`skeleton-shimmer rounded-lg ${className}`} />;
}

/* ─── Reusable Table Body Shimmer Rows ─── */
export function TableRowsSkeleton({ columns = 6, rows = 7 }: { columns?: number; rows?: number }) {
  const widths = ["w-24", "w-36", "w-20", "w-28", "w-16", "w-32", "w-20"];
  return (
    <>
      {Array.from({ length: rows }).map((_, rIdx) => (
        <tr key={rIdx} className="border-b border-border/60 last:border-b-0">
          {Array.from({ length: columns }).map((__, cIdx) => (
            <td key={cIdx} className="px-4 py-3.5">
              <Skeleton
                className={`h-4 ${
                  cIdx === columns - 1 ? "ml-auto w-16 rounded-md" : widths[(rIdx + cIdx) % widths.length]
                }`}
              />
            </td>
          ))}
        </tr>
      ))}
    </>
  );
}

/* ─── 1. Staff Login (/login) Refresh Skeleton ─── */
export function AdminLoginRefreshSkeleton() {
  return (
    <div role="status" aria-busy="true" aria-label="Loading" className="grid min-h-screen grid-cols-1 bg-background lg:grid-cols-12">
      {/* Left 7-Col Role Directory Skeleton */}
      <div className="flex flex-col justify-between border-b border-border bg-card p-6 sm:p-10 lg:col-span-7 lg:border-b-0 lg:border-r">
        <div>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <Skeleton className="h-11 w-11 rounded-2xl" />
              <div className="space-y-2">
                <Skeleton className="h-5 w-56" />
                <Skeleton className="h-3.5 w-72 max-w-full" />
              </div>
            </div>
            <Skeleton className="h-9 w-16 rounded-full" />
          </div>

          <div className="mt-8 space-y-3">
            <Skeleton className="h-4 w-52" />
            <Skeleton className="h-3.5 w-96 max-w-full" />
            <div className="grid grid-cols-1 gap-2.5 pt-2 sm:grid-cols-2">
              {Array.from({ length: 10 }).map((_, idx) => (
                <div key={idx} className="flex items-start justify-between gap-2 rounded-xl border border-border bg-background p-3">
                  <div className="space-y-2">
                    <Skeleton className="h-4 w-44" />
                    <Skeleton className="h-3 w-36" />
                  </div>
                  <Skeleton className="h-5 w-12 rounded-full" />
                </div>
              ))}
            </div>
          </div>
        </div>
        <Skeleton className="mt-6 h-4 w-72 max-w-full" />
      </div>

      {/* Right 5-Col Sign-In Card Skeleton */}
      <div className="flex items-center justify-center p-6 sm:p-10 lg:col-span-5">
        <div className="w-full max-w-md space-y-5 rounded-2xl border border-border bg-card p-7 shadow-sm">
          <div className="space-y-2">
            <Skeleton className="h-6 w-52" />
            <Skeleton className="h-3.5 w-72 max-w-full" />
          </div>
          <div className="space-y-4 pt-2">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="space-y-1.5">
                <Skeleton className="h-3.5 w-28" />
                <Skeleton className="h-11 w-full rounded-xl" />
              </div>
            ))}
            <Skeleton className="h-11 w-full rounded-xl" />
          </div>
        </div>
      </div>
    </div>
  );
}

/* ─── 2. Executive Dashboard (/dashboard) Workspace Skeleton ─── */
export function DashboardContentSkeleton() {
  return (
    <div role="status" aria-busy="true" className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Skeleton className="h-11 w-11 rounded-2xl" />
          <div className="space-y-2">
            <Skeleton className="h-6 w-64" />
            <Skeleton className="h-3.5 w-96 max-w-full" />
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Skeleton className="h-9 w-24 rounded-lg" />
          <Skeleton className="h-9 w-28 rounded-lg" />
          <Skeleton className="h-9 w-36 rounded-lg" />
        </div>
      </div>

      {/* Welcome & Snapshot Freshness Banner Skeleton */}
      <div className="flex flex-col justify-between gap-3 rounded-2xl border border-border bg-card px-5 py-4 sm:flex-row sm:items-center">
        <div className="space-y-2">
          <Skeleton className="h-4 w-56" />
          <Skeleton className="h-3 w-72 max-w-full" />
        </div>
        <div className="flex items-center gap-2">
          <Skeleton className="h-6 w-24 rounded-full" />
          <Skeleton className="h-6 w-28 rounded-full" />
        </div>
      </div>

      {/* 5 Executive KPI Cards Skeleton */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        {Array.from({ length: 5 }).map((_, i) => (
          <div key={i} className="space-y-3 rounded-2xl border border-border bg-card p-5">
            <div className="flex items-center justify-between">
              <Skeleton className="h-3.5 w-28" />
              <Skeleton className="h-9 w-9 rounded-xl" />
            </div>
            <Skeleton className="h-7 w-28" />
            <Skeleton className="h-3 w-32" />
          </div>
        ))}
      </div>

      {/* Charts Grid Skeleton */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-4 rounded-2xl border border-border bg-card p-5 lg:col-span-8">
          <div className="space-y-1.5">
            <Skeleton className="h-5 w-60" />
            <Skeleton className="h-3.5 w-80 max-w-full" />
          </div>
          <div className="flex h-48 items-end gap-3 pt-4">
            {Array.from({ length: 7 }).map((_, i) => (
              <div key={i} className="flex flex-1 flex-col items-center gap-2">
                <Skeleton className={`w-full rounded-t-lg ${i % 2 === 0 ? "h-32" : "h-24"}`} />
                <Skeleton className="h-3 w-10" />
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-4 rounded-2xl border border-border bg-card p-5 lg:col-span-4">
          <div className="space-y-1.5">
            <Skeleton className="h-5 w-48" />
            <Skeleton className="h-3.5 w-56" />
          </div>
          <div className="space-y-4 pt-3">
            {Array.from({ length: 3 }).map((_, i) => (
              <div key={i} className="space-y-2">
                <div className="flex justify-between">
                  <Skeleton className="h-3.5 w-24" />
                  <Skeleton className="h-3.5 w-16" />
                </div>
                <Skeleton className="h-2.5 w-full rounded-full" />
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Bottom Operational Tables Skeleton */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="rounded-2xl border border-border bg-card p-5 lg:col-span-7">
          <Skeleton className="mb-4 h-5 w-52" />
          <div className="space-y-3">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-10 w-full rounded-xl" />
            ))}
          </div>
        </div>
        <div className="rounded-2xl border border-border bg-card p-5 lg:col-span-5">
          <Skeleton className="mb-4 h-5 w-44" />
          <div className="space-y-3">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-10 w-full rounded-xl" />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

/* ─── 3. Operational Resource Table (/ops/[resource]) Skeleton ─── */
export function OpsTableContentSkeleton() {
  return (
    <div role="status" aria-busy="true" className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Skeleton className="h-11 w-11 rounded-2xl" />
          <div className="space-y-2">
            <Skeleton className="h-6 w-56" />
            <Skeleton className="h-3.5 w-80 max-w-full" />
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Skeleton className="h-9 w-24 rounded-lg" />
          <Skeleton className="h-9 w-32 rounded-lg" />
        </div>
      </div>

      <div className="overflow-hidden rounded-2xl border border-border bg-card">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-5 py-4">
          <div className="space-y-1.5">
            <Skeleton className="h-5 w-44" />
            <Skeleton className="h-3 w-32" />
          </div>
          <Skeleton className="h-9 w-64 rounded-xl" />
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-border bg-muted/30">
                {Array.from({ length: 6 }).map((_, idx) => (
                  <th key={idx} className="px-4 py-3">
                    <Skeleton className="h-3.5 w-20" />
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              <TableRowsSkeleton columns={6} rows={7} />
            </tbody>
          </table>
        </div>
        <div className="flex items-center justify-between border-t border-border bg-muted/20 px-4 py-3">
          <Skeleton className="h-4 w-36" />
          <div className="flex items-center gap-2">
            <Skeleton className="h-8 w-20 rounded-lg" />
            <Skeleton className="h-4 w-12" />
            <Skeleton className="h-8 w-20 rounded-lg" />
          </div>
        </div>
      </div>
    </div>
  );
}

/* ─── 4. Record Detail (/ops/[resource]/[id]) Skeleton ─── */
export function DetailContentSkeleton() {
  return (
    <div role="status" aria-busy="true" className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-2">
          <Skeleton className="h-6 w-60" />
          <Skeleton className="h-3.5 w-80 max-w-full" />
        </div>
        <Skeleton className="h-9 w-28 rounded-lg" />
      </div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-4 rounded-2xl border border-border bg-card p-6 lg:col-span-6">
          <Skeleton className="h-5 w-44" />
          <div className="space-y-4 pt-2">
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="space-y-1.5">
                <Skeleton className="h-3.5 w-28" />
                <Skeleton className="h-10 w-full rounded-xl" />
              </div>
            ))}
          </div>
        </div>
        <div className="space-y-4 rounded-2xl border border-border bg-card p-6 lg:col-span-6">
          <Skeleton className="h-5 w-52" />
          <div className="space-y-3 pt-2">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-12 w-full rounded-xl" />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

/* ─── 5. Reports (/reports) Workspace Skeleton ─── */
export function ReportsContentSkeleton() {
  return (
    <div role="status" aria-busy="true" className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Skeleton className="h-11 w-11 rounded-2xl" />
          <div className="space-y-2">
            <Skeleton className="h-6 w-64" />
            <Skeleton className="h-3.5 w-96 max-w-full" />
          </div>
        </div>
        <div className="flex items-center gap-2">
          <Skeleton className="h-9 w-36 rounded-lg" />
          <Skeleton className="h-9 w-36 rounded-lg" />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-3 rounded-2xl border border-border bg-card p-5 lg:col-span-4">
          <Skeleton className="h-5 w-36" />
          <Skeleton className="h-10 w-full rounded-xl" />
          <div className="space-y-2 pt-2">
            {Array.from({ length: 7 }).map((_, i) => (
              <Skeleton key={i} className="h-12 w-full rounded-xl" />
            ))}
          </div>
        </div>
        <div className="space-y-4 rounded-2xl border border-border bg-card p-5 lg:col-span-8">
          <div className="flex items-center justify-between">
            <Skeleton className="h-5 w-48" />
            <div className="flex gap-2">
              <Skeleton className="h-9 w-28 rounded-lg" />
              <Skeleton className="h-9 w-28 rounded-lg" />
            </div>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full">
              <tbody>
                <TableRowsSkeleton columns={5} rows={7} />
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}

/* ─── 6. Settings (/settings & /account) Workspace Skeleton ─── */
export function SettingsContentSkeleton() {
  return (
    <div role="status" aria-busy="true" className="space-y-6">
      <div className="flex items-center gap-3">
        <Skeleton className="h-11 w-11 rounded-2xl" />
        <div className="space-y-2">
          <Skeleton className="h-6 w-60" />
          <Skeleton className="h-3.5 w-96 max-w-full" />
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        {Array.from({ length: 7 }).map((_, i) => (
          <Skeleton key={i} className="h-9 w-28 rounded-xl" />
        ))}
      </div>

      <div className="rounded-2xl border border-border bg-card p-6">
        <Skeleton className="mb-4 h-5 w-52" />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="space-y-1.5">
              <Skeleton className="h-3.5 w-32" />
              <Skeleton className="h-10 w-full rounded-xl" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

/* ─── 7. Route-Aware Admin Workspace Content Skeleton ─── */
export function AdminWorkspaceSkeleton({ pathname = "/dashboard" }: { pathname?: string }) {
  if (pathname === "/" || pathname.startsWith("/dashboard")) {
    return <DashboardContentSkeleton />;
  }
  if (pathname.startsWith("/reports")) {
    return <ReportsContentSkeleton />;
  }
  if (pathname.startsWith("/settings") || pathname.startsWith("/account")) {
    return <SettingsContentSkeleton />;
  }
  if (/^\/ops\/[^/]+\/[^/]+/.test(pathname)) {
    return <DetailContentSkeleton />;
  }
  return <OpsTableContentSkeleton />;
}

/* ─── 8. Full AppShell (Sidebar + Single-Line Topbar + Main) Refresh Skeleton ─── */
export function AdminShellRefreshSkeleton({ pathname = "/dashboard" }: { pathname?: string }) {
  if (pathname === "/login") {
    return <AdminLoginRefreshSkeleton />;
  }

  return (
    <div role="status" aria-busy="true" aria-label="Loading" className="flex min-h-screen bg-background text-foreground">
      {/* Left Sticky 100vh Sidebar Skeleton */}
      <aside className="hidden h-screen w-72 shrink-0 flex-col border-r border-border bg-card lg:sticky lg:top-0 lg:flex xl:w-[300px]">
        <div className="flex h-16 items-center gap-2.5 border-b border-border px-4">
          <Skeleton className="h-9 w-9 rounded-xl" />
          <Skeleton className="h-4 w-32" />
          <Skeleton className="h-5 w-11 rounded-md" />
        </div>
        <div className="flex-1 space-y-6 overflow-hidden px-3 py-4">
          <div className="space-y-2">
            <Skeleton className="mx-2 h-3 w-20" />
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-9 w-full rounded-xl" />
            ))}
          </div>
          <div className="space-y-2">
            <Skeleton className="mx-2 h-3 w-28" />
            {Array.from({ length: 9 }).map((_, i) => (
              <Skeleton key={i} className="h-8 w-full rounded-xl" />
            ))}
          </div>
        </div>
        <div className="border-t border-border p-3">
          <Skeleton className="h-9 w-full rounded-xl" />
        </div>
      </aside>

      {/* Right Column: Sticky Single-Line Topbar + Route Content Skeleton */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-border bg-card/95 px-4 backdrop-blur-md sm:px-6">
          <div className="flex items-center gap-3">
            <Skeleton className="h-9 w-9 rounded-lg lg:hidden" />
            <Skeleton className="h-9 w-48 rounded-xl sm:w-64" />
          </div>
          <div className="flex items-center gap-2">
            <Skeleton className="hidden h-9 w-28 rounded-full sm:block" />
            <Skeleton className="hidden h-9 w-36 rounded-full md:block" />
            <Skeleton className="hidden h-9 w-28 rounded-full xl:block" />
            <Skeleton className="h-9 w-16 rounded-full" />
            <Skeleton className="h-9 w-9 rounded-full" />
            <Skeleton className="h-9 w-28 rounded-full" />
          </div>
        </header>

        <main className="mx-auto w-full max-w-[1600px] flex-1 p-4 sm:p-6">
          <AdminWorkspaceSkeleton pathname={pathname} />
        </main>
      </div>
    </div>
  );
}
