"use client";

import React from "react";

export function Skeleton({ className = "" }: { className?: string }) {
  return <div aria-hidden="true" className={`skeleton-shimmer rounded-lg ${className}`} />;
}

/* ─── 1. Public Storefront Homepage (/) Refresh Skeleton ─── */
export function StorefrontRefreshSkeleton() {
  return (
    <div role="status" aria-busy="true" aria-label="Loading" className="min-h-screen bg-background">
      {/* Sticky Single-Line Top Bar Skeleton */}
      <header className="sticky top-0 z-40 border-b border-border/80 bg-card/95 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-2.5">
            <Skeleton className="h-9 w-9 rounded-xl" />
            <Skeleton className="h-4 w-32" />
          </div>
          <div className="hidden items-center gap-5 lg:flex">
            {Array.from({ length: 6 }).map((_, i) => (
              <Skeleton key={i} className="h-3.5 w-16" />
            ))}
          </div>
          <div className="flex items-center gap-2">
            <Skeleton className="h-9 w-14 rounded-full" />
            <Skeleton className="h-9 w-9 rounded-lg" />
            <Skeleton className="hidden h-9 w-28 rounded-lg sm:block" />
          </div>
        </div>
      </header>

      {/* Hero Section Skeleton */}
      <div className="relative bg-slate-900/90 dark:bg-slate-950">
        <div className="mx-auto flex min-h-[380px] max-w-7xl flex-col justify-center px-4 pt-12 pb-24 sm:px-6 lg:px-8">
          <div className="max-w-2xl space-y-4">
            <Skeleton className="h-7 w-64 rounded-full opacity-40" />
            <Skeleton className="h-11 w-full max-w-xl rounded-xl opacity-45" />
            <Skeleton className="h-10 w-4/5 max-w-md rounded-xl opacity-40" />
            <Skeleton className="h-4 w-full max-w-lg opacity-30" />
            <div className="flex flex-wrap gap-4 pt-2">
              <Skeleton className="h-4 w-28 opacity-30" />
              <Skeleton className="h-4 w-32 opacity-30" />
              <Skeleton className="h-4 w-36 opacity-30" />
            </div>
          </div>
        </div>
      </div>

      {/* Overlapping Floating Search Card Skeleton */}
      <div className="relative z-20 mx-auto -mt-14 max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="rounded-2xl border border-border bg-card p-5 shadow-xl sm:p-6">
          <div className="mb-4 flex items-center gap-2">
            <Skeleton className="h-8 w-24 rounded-full" />
            <Skeleton className="h-8 w-24 rounded-full" />
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-12">
            <Skeleton className="h-11 rounded-xl lg:col-span-3" />
            <Skeleton className="h-11 rounded-xl lg:col-span-3" />
            <Skeleton className="h-11 rounded-xl lg:col-span-2" />
            <Skeleton className="h-11 rounded-xl lg:col-span-2" />
            <Skeleton className="h-11 rounded-xl lg:col-span-2" />
          </div>
        </div>
      </div>

      {/* Flash Sale & Highlights Grid Skeleton */}
      <div className="mx-auto max-w-7xl space-y-12 px-4 py-12 sm:px-6 lg:px-8">
        <div className="space-y-5">
          <div className="flex items-center justify-between">
            <div className="space-y-2">
              <Skeleton className="h-6 w-48" />
              <Skeleton className="h-4 w-72" />
            </div>
            <Skeleton className="h-9 w-28 rounded-xl" />
          </div>
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: 4 }).map((_, idx) => (
              <div key={idx} className="space-y-4 rounded-2xl border border-border bg-card p-5">
                <div className="flex items-center justify-between">
                  <Skeleton className="h-6 w-16 rounded-full" />
                  <Skeleton className="h-5 w-20 rounded-full" />
                </div>
                <div className="space-y-2">
                  <Skeleton className="h-5 w-40" />
                  <Skeleton className="h-3.5 w-28" />
                </div>
                <div className="flex items-end justify-between border-t border-border pt-3">
                  <div className="space-y-1.5">
                    <Skeleton className="h-6 w-20" />
                    <Skeleton className="h-3 w-24" />
                  </div>
                  <Skeleton className="h-9 w-24 rounded-xl" />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Destination Showcase Skeleton */}
        <div className="space-y-5">
          <div className="space-y-2">
            <Skeleton className="h-6 w-56" />
            <Skeleton className="h-4 w-80" />
          </div>
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {Array.from({ length: 3 }).map((_, idx) => (
              <Skeleton key={idx} className="h-56 w-full rounded-2xl" />
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

/* ─── 2. Passenger Login (/login) Refresh Skeleton ─── */
export function PassengerLoginRefreshSkeleton() {
  return (
    <div role="status" aria-busy="true" aria-label="Loading" className="grid min-h-screen grid-cols-1 bg-background lg:grid-cols-12">
      <div className="flex flex-col justify-between border-b border-border bg-card p-6 sm:p-10 lg:col-span-6 lg:border-b-0 lg:border-r">
        <div className="space-y-8">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <Skeleton className="h-11 w-11 rounded-2xl" />
              <div className="space-y-2">
                <Skeleton className="h-4 w-36" />
                <Skeleton className="h-3 w-28" />
              </div>
            </div>
            <Skeleton className="h-9 w-16 rounded-full" />
          </div>
          <div className="space-y-3">
            <Skeleton className="h-8 w-4/5" />
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-3/4" />
          </div>
          <div className="space-y-3">
            {Array.from({ length: 3 }).map((_, i) => (
              <div key={i} className="flex items-start gap-3.5 rounded-2xl border border-border p-4">
                <Skeleton className="h-10 w-10 shrink-0 rounded-xl" />
                <div className="w-full space-y-2">
                  <Skeleton className="h-4 w-48" />
                  <Skeleton className="h-3 w-full" />
                </div>
              </div>
            ))}
          </div>
        </div>
        <Skeleton className="mt-6 h-16 w-full rounded-2xl" />
      </div>

      <div className="flex items-center justify-center p-6 sm:p-10 lg:col-span-6">
        <div className="w-full max-w-md space-y-5 rounded-2xl border border-border bg-card p-7 shadow-sm">
          <div className="grid grid-cols-2 gap-2">
            <Skeleton className="h-10 rounded-xl" />
            <Skeleton className="h-10 rounded-xl" />
          </div>
          <div className="space-y-2">
            <Skeleton className="h-6 w-48" />
            <Skeleton className="h-3.5 w-64" />
          </div>
          <div className="space-y-4 pt-2">
            <div className="space-y-1.5">
              <Skeleton className="h-3.5 w-28" />
              <Skeleton className="h-11 w-full rounded-xl" />
            </div>
            <div className="space-y-1.5">
              <Skeleton className="h-3.5 w-24" />
              <Skeleton className="h-11 w-full rounded-xl" />
            </div>
            <Skeleton className="h-11 w-full rounded-xl" />
          </div>
        </div>
      </div>
    </div>
  );
}

/* ─── 3. Departure Search Trip Cards Skeleton ─── */
export function TripResultsSkeleton({ count = 3 }: { count?: number }) {
  return (
    <div role="status" aria-busy="true" className="space-y-4">
      {Array.from({ length: count }).map((_, idx) => (
        <div
          key={idx}
          className="flex flex-col justify-between gap-4 rounded-2xl border border-border bg-card p-5 shadow-xs sm:flex-row sm:items-center"
        >
          <div className="space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <Skeleton className="h-6 w-16 rounded-full" />
              <Skeleton className="h-4 w-48" />
              <Skeleton className="h-6 w-28 rounded-full" />
            </div>
            <div className="flex items-center gap-4">
              <Skeleton className="h-6 w-24" />
              <Skeleton className="h-4 w-6" />
              <Skeleton className="h-6 w-24" />
              <Skeleton className="h-4 w-16" />
            </div>
            <div className="flex flex-wrap gap-3">
              <Skeleton className="h-3.5 w-36" />
              <Skeleton className="h-3.5 w-32" />
            </div>
          </div>
          <div className="flex items-center justify-between gap-4 border-t border-border pt-3 sm:flex-col sm:items-end sm:border-t-0 sm:pt-0">
            <div className="space-y-1.5 sm:text-right">
              <Skeleton className="h-7 w-24" />
              <Skeleton className="h-3.5 w-28" />
            </div>
            <Skeleton className="h-10 w-32 rounded-xl" />
          </div>
        </div>
      ))}
    </div>
  );
}

/* ─── 4. Coach Deck & Accessible Seat List Skeleton ─── */
export function CoachSeatMapSkeleton() {
  return (
    <div role="status" aria-busy="true" className="grid grid-cols-1 gap-6 lg:grid-cols-12">
      <div className="rounded-2xl border border-border bg-card p-5 lg:col-span-6">
        <div className="mb-4 space-y-1.5">
          <Skeleton className="h-5 w-44" />
          <Skeleton className="h-3.5 w-56" />
        </div>
        <div className="mx-auto max-w-sm space-y-2.5 rounded-2xl border border-border bg-muted/30 p-4">
          {Array.from({ length: 9 }).map((_, r) => (
            <div key={r} className="grid grid-cols-5 gap-2">
              <Skeleton className="h-11 rounded-xl" />
              <Skeleton className="h-11 rounded-xl" />
              <div className="h-11" />
              <Skeleton className="h-11 rounded-xl" />
              <Skeleton className="h-11 rounded-xl" />
            </div>
          ))}
        </div>
      </div>

      <div className="rounded-2xl border border-border bg-card p-5 lg:col-span-6">
        <div className="mb-4 space-y-1.5">
          <Skeleton className="h-5 w-52" />
          <Skeleton className="h-3.5 w-64" />
        </div>
        <div className="space-y-2.5">
          {Array.from({ length: 7 }).map((_, i) => (
            <div key={i} className="flex items-center justify-between rounded-xl border border-border px-4 py-3">
              <div className="flex items-center gap-3">
                <Skeleton className="h-8 w-10 rounded-lg" />
                <div className="space-y-1.5">
                  <Skeleton className="h-4 w-28" />
                  <Skeleton className="h-3 w-20" />
                </div>
              </div>
              <Skeleton className="h-8 w-20 rounded-lg" />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

/* ─── 5. Mobile QR Boarding Pass Skeleton ─── */
export function BoardingPassSkeleton() {
  return (
    <div role="status" aria-busy="true" className="mx-auto max-w-2xl rounded-3xl border border-border bg-card p-6 shadow-sm">
      <div className="flex items-center justify-between border-b border-border pb-4">
        <div className="space-y-2">
          <Skeleton className="h-5 w-40" />
          <Skeleton className="h-3.5 w-28" />
        </div>
        <Skeleton className="h-7 w-24 rounded-full" />
      </div>
      <div className="my-6 flex flex-col items-center gap-4">
        <Skeleton className="h-56 w-56 rounded-2xl" />
        <Skeleton className="h-4 w-52" />
      </div>
      <div className="grid grid-cols-2 gap-4 border-t border-border pt-5 sm:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="space-y-1.5">
            <Skeleton className="h-3 w-16" />
            <Skeleton className="h-4 w-24" />
          </div>
        ))}
      </div>
      <Skeleton className="mt-6 h-11 w-full rounded-xl" />
    </div>
  );
}

/* ─── 6. Two-Column Checkout / My-Trips / Account Workspace Skeleton ─── */
export function CheckoutWorkspaceSkeleton() {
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
        <Skeleton className="h-9 w-28 rounded-xl" />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="space-y-4 rounded-2xl border border-border bg-card p-6 lg:col-span-7">
          <Skeleton className="h-5 w-48" />
          <Skeleton className="h-3.5 w-72 max-w-full" />
          <div className="space-y-4 pt-3">
            <Skeleton className="h-11 w-full rounded-xl" />
            <Skeleton className="h-11 w-full rounded-xl" />
            <Skeleton className="h-24 w-full rounded-xl" />
          </div>
        </div>
        <div className="space-y-4 rounded-2xl border border-border bg-card p-6 lg:col-span-5">
          <Skeleton className="h-5 w-40" />
          <div className="space-y-3 pt-2">
            <div className="flex justify-between">
              <Skeleton className="h-4 w-28" />
              <Skeleton className="h-4 w-16" />
            </div>
            <div className="flex justify-between">
              <Skeleton className="h-4 w-32" />
              <Skeleton className="h-4 w-16" />
            </div>
            <div className="flex justify-between border-t border-border pt-3">
              <Skeleton className="h-5 w-24" />
              <Skeleton className="h-6 w-24" />
            </div>
          </div>
          <Skeleton className="mt-4 h-11 w-full rounded-xl" />
        </div>
      </div>
    </div>
  );
}

/* ─── 7. Route-Aware Passenger Inner Workspace Skeleton ─── */
export function PassengerWorkspaceSkeleton({ pathname = "/search" }: { pathname?: string }) {
  if (pathname.startsWith("/seats")) {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Skeleton className="h-11 w-11 rounded-2xl" />
            <div className="space-y-2">
              <Skeleton className="h-6 w-48" />
              <Skeleton className="h-3.5 w-72" />
            </div>
          </div>
          <Skeleton className="h-9 w-32 rounded-xl" />
        </div>
        <Skeleton className="h-12 w-full rounded-2xl" />
        <CoachSeatMapSkeleton />
      </div>
    );
  }

  if (pathname.startsWith("/ticket")) {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Skeleton className="h-11 w-11 rounded-2xl" />
            <div className="space-y-2">
              <Skeleton className="h-6 w-48" />
              <Skeleton className="h-3.5 w-72" />
            </div>
          </div>
          <Skeleton className="h-9 w-32 rounded-xl" />
        </div>
        <BoardingPassSkeleton />
      </div>
    );
  }

  if (
    pathname.startsWith("/checkout") ||
    pathname.startsWith("/my-trips") ||
    pathname.startsWith("/account")
  ) {
    return <CheckoutWorkspaceSkeleton />;
  }

  // Default: /search layout
  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <Skeleton className="h-11 w-11 rounded-2xl" />
        <div className="space-y-2">
          <Skeleton className="h-6 w-52" />
          <Skeleton className="h-3.5 w-80 max-w-full" />
        </div>
      </div>
      <div className="rounded-2xl border border-border bg-card p-5">
        <div className="mb-4 space-y-1.5">
          <Skeleton className="h-5 w-36" />
          <Skeleton className="h-3.5 w-72 max-w-full" />
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-11 rounded-xl" />
          ))}
        </div>
      </div>
      <TripResultsSkeleton count={3} />
    </div>
  );
}
