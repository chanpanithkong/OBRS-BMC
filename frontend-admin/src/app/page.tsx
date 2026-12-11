"use client";

import React, { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/components/auth-provider";
import { DashboardContentSkeleton } from "@/components/skeletons";

export default function AdminRootRedirectPage() {
  const router = useRouter();
  const { loading, authenticated, principalType } = useAuth();

  useEffect(() => {
    if (loading) return;
    if (authenticated && principalType === "staff") {
      router.replace("/dashboard");
    } else {
      router.replace("/login");
    }
  }, [loading, authenticated, principalType, router]);

  return <DashboardContentSkeleton />;
}
