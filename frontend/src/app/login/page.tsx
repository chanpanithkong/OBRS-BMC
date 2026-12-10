"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { Bus, Globe, KeyRound, ShieldCheck, Sparkles, Ticket } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Badge, Button, FieldLabel, Input, Select } from "@/components/ui";
import { apiFetch } from "@/lib/api";

const DEMO_ACCOUNTS = [
  { role: "SYS", label: "Operations Director (All 15 Modules)", email: "director@pp01.obrs.kh", mfa: true },
  { role: "ADM", label: "Operator Administrator (M01 IAM)", email: "admin@pp01.obrs.kh", mfa: true },
  { role: "SUP", label: "Station Supervisor (Overrides & Variance)", email: "supervisor@pp01.obrs.kh", mfa: true },
  { role: "PLAN", label: "Service Planner (Routes, Fleet, Schedule)", email: "planner@pp01.obrs.kh", mfa: false },
  { role: "PRICE", label: "Pricing Manager (Fares & Promotions)", email: "pricing@pp01.obrs.kh", mfa: false },
  { role: "AGENT", label: "Counter Agent (PP Terminal POS & Shifts)", email: "agent@pp01.obrs.kh", mfa: false },
  { role: "FIN", label: "Finance Officer (Payments, Refunds, Journal)", email: "finance@pp01.obrs.kh", mfa: true },
  { role: "CREW", label: "Boarding Crew (Manifests & Gate Scans)", email: "crew@pp01.obrs.kh", mfa: false },
  { role: "CARE", label: "Customer Support (Travelers & Changes)", email: "support@pp01.obrs.kh", mfa: false },
  { role: "DISP", label: "Dispatcher (Holds, Incidents & Swaps)", email: "dispatch@pp01.obrs.kh", mfa: false },
  { role: "AUD", label: "Operations Auditor (Audit & 15 Reports)", email: "auditor@pp01.obrs.kh", mfa: false },
  { role: "PAX", label: "Verified Passenger (Sok Dara)", email: "passenger@pp01.obrs.kh", mfa: false },
];

export default function LoginPage() {
  const router = useRouter();
  const { locale, setLocale, tr, applyAuthResponse } = useAuth();

  const [tab, setTab] = useState<"account" | "guest">("account");
  const [operatorCode, setOperatorCode] = useState("PP01");
  const [email, setEmail] = useState("director@pp01.obrs.kh");
  const [password, setPassword] = useState("Obrs@2026!");
  const [totpCode, setTotpCode] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  // Guest retrieval challenge state (FR-060)
  const [guestPnr, setGuestPnr] = useState("");
  const [guestContact, setGuestContact] = useState("");
  const [challengeId, setChallengeId] = useState("");
  const [challengeCode, setChallengeCode] = useState("");
  const [previewHint, setPreviewHint] = useState("");

  const fillDemoTotp = async () => {
    try {
      const res = await apiFetch("/auth/demo-totp", { skipAuth: true });
      setTotpCode(res.current_code || "");
    } catch {
      // ignore
    }
  };

  const handleLogin = async (e?: React.FormEvent, overrideEmail?: string, useMfa?: boolean) => {
    if (e) e.preventDefault();
    setErrorMsg("");
    setSubmitting(true);
    try {
      let codeToSend = totpCode;
      if (useMfa && !codeToSend) {
        const hint = await apiFetch("/auth/demo-totp", { skipAuth: true });
        codeToSend = hint.current_code || "";
        setTotpCode(codeToSend);
      }
      const res = await apiFetch("/auth/login", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({
          operator_code: operatorCode,
          email: overrideEmail || email,
          password,
          totp_code: codeToSend || undefined,
        }),
      });
      applyAuthResponse(res);
      if (res.principal_type === "passenger") {
        router.push("/search");
      } else {
        router.push("/dashboard");
      }
    } catch (err: any) {
      setErrorMsg(err?.message || "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  const handleGuestChallenge = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg("");
    setSubmitting(true);
    try {
      if (!challengeId) {
        const res = await apiFetch("/auth/challenge", {
          method: "POST",
          skipAuth: true,
          body: JSON.stringify({
            operator_code: operatorCode,
            pnr: guestPnr.trim().toUpperCase(),
            contact_value: guestContact.trim(),
            action: "retrieve",
          }),
        });
        setChallengeId(res.challenge_id);
        if (res.challenge_code_preview) {
          setPreviewHint(res.challenge_code_preview);
          setChallengeCode(res.challenge_code_preview);
        }
      } else {
        const ver = await apiFetch("/auth/challenge", {
          method: "POST",
          skipAuth: true,
          body: JSON.stringify({
            operator_code: operatorCode,
            challenge_id: challengeId,
            code: challengeCode.trim(),
          }),
        });
        applyAuthResponse({
          ...ver,
          principal_type: "guest",
          user: { email: guestContact, full_name: "Verified Guest", role_code: "PAX" },
        });
        router.push(`/my-trips?pnr=${encodeURIComponent(guestPnr.trim().toUpperCase())}`);
      }
    } catch (err: any) {
      setErrorMsg(err?.message || "Verification failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid min-h-screen grid-cols-1 bg-background lg:grid-cols-12">
      {/* Left Brand & Demo Roles Showcase */}
      <div className="flex flex-col justify-between border-b border-border bg-card p-6 sm:p-10 lg:col-span-7 lg:border-b-0 lg:border-r">
        <div>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-primary text-primary-fg shadow-md">
                <Bus className="h-6 w-6" />
              </div>
              <div>
                <h1 className="khmer-safe text-lg font-bold text-foreground">
                  {tr("ICT BMC Online Bus Reservation System")}
                </h1>
                <button
                  type="button"
                  onClick={() => router.push("/")}
                  className="khmer-safe mt-0.5 text-xs font-medium text-primary hover:underline"
                >
                  ← {tr("Back to Public Website")}
                </button>
                <p className="khmer-safe text-xs text-muted-fg">
                  {tr("ISO/IEC/IEEE 29148 Enterprise Intercity Platform · v1.0")}
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setLocale(locale === "en" ? "km" : "en")}
              className="khmer-safe inline-flex items-center gap-1.5 rounded-full border border-border bg-muted/40 px-3 py-1.5 text-xs font-semibold text-foreground hover:bg-card-hover"
            >
              <Globe className="h-3.5 w-3.5 text-primary" />
              {locale === "en" ? "EN · ភាសាខ្មែរ" : "ភាសាខ្មែរ · EN"}
            </button>
          </div>

          <div className="mt-8">
            <div className="mb-3 flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-primary" />
              <h2 className="khmer-safe text-sm font-bold text-foreground">
                {tr("One-Click Role Sign-In (SRS Section 16 — All 12 Roles)")}
              </h2>
            </div>
            <p className="khmer-safe mb-4 text-xs text-muted-fg">
              {tr("Select any seeded role below to explore tenant-isolated permissions, MFA gates, counter POS, or passenger booking.")}
            </p>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.role}
                  type="button"
                  disabled={submitting}
                  onClick={() => {
                    setOperatorCode("PP01");
                    setEmail(acc.email);
                    setPassword("Obrs@2026!");
                    handleLogin(undefined, acc.email, acc.mfa);
                  }}
                  className="flex items-start justify-between gap-2 rounded-xl border border-border bg-background p-3 text-left transition-all hover:border-primary hover:bg-accent/40"
                >
                  <div className="min-w-0">
                    <p className="khmer-safe truncate text-xs font-bold text-foreground">
                      {tr(acc.label)}
                    </p>
                    <p className="mt-0.5 truncate font-mono text-[11px] text-muted-fg">{acc.email}</p>
                  </div>
                  <div className="flex shrink-0 flex-col items-end gap-1">
                    <Badge tone="primary">{acc.role}</Badge>
                    {acc.mfa && <Badge tone="success">2FA</Badge>}
                  </div>
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="mt-8 flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4 text-xs text-muted-fg">
          <span className="khmer-safe">{tr("15 Modules · 60 Tables · 294 APIs · USD & KHR Dual Currency")}</span>
          <button
            type="button"
            onClick={() => router.push("/search")}
            className="khmer-safe font-semibold text-primary hover:underline"
          >
            {tr("Browse Public Timetable Without Signing In →")}
          </button>
        </div>
      </div>

      {/* Right Authentication & Guest Retrieval Form (UI-AUT-01) */}
      <div className="flex items-center justify-center p-6 sm:p-10 lg:col-span-5">
        <div className="w-full max-w-md space-y-6 rounded-2xl border border-border bg-card p-6 shadow-xl sm:p-8">
          <div>
            <Badge tone="info">UI-AUT-01</Badge>
            <h2 className="khmer-safe mt-2 text-xl font-bold text-foreground">
              {tr("Sign In to OBRS")}
            </h2>
            <p className="khmer-safe mt-1 text-xs text-muted-fg">
              {tr("Open an operator-scoped staff, passenger, or verified guest session")}
            </p>
          </div>

          <div className="grid grid-cols-2 rounded-xl border border-border bg-muted p-1">
            <button
              type="button"
              onClick={() => {
                setTab("account");
                setErrorMsg("");
              }}
              className={`khmer-safe flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold ${
                tab === "account" ? "bg-card text-foreground shadow-xs" : "text-muted-fg"
              }`}
            >
              <KeyRound className="h-3.5 w-3.5" />
              {tr("Staff & Passenger")}
            </button>
            <button
              type="button"
              onClick={() => {
                setTab("guest");
                setErrorMsg("");
              }}
              className={`khmer-safe flex items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold ${
                tab === "guest" ? "bg-card text-foreground shadow-xs" : "text-muted-fg"
              }`}
            >
              <Ticket className="h-3.5 w-3.5" />
              {tr("Guest PNR Challenge")}
            </button>
          </div>

          {errorMsg && (
            <div className="khmer-safe rounded-xl border border-danger/25 bg-danger-soft px-4 py-3 text-xs font-medium text-danger">
              {errorMsg}
            </div>
          )}

          {tab === "account" ? (
            <form onSubmit={handleLogin} className="space-y-4">
              <div>
                <FieldLabel required>Operator Tenant</FieldLabel>
                <Select
                  value={operatorCode}
                  onChange={setOperatorCode}
                  options={[
                    { value: "PP01", label: "PP01 — ICT BMC Mekong Express Lines" },
                    { value: "SR02", label: "SR02 — Angkor Heritage Coach Co." },
                  ]}
                />
              </div>
              <div>
                <FieldLabel required>Account Email</FieldLabel>
                <Input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="director@pp01.obrs.kh"
                />
              </div>
              <div>
                <FieldLabel required>Password</FieldLabel>
                <Input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Enter password"
                />
              </div>
              <div>
                <div className="mb-1 flex items-center justify-between">
                  <span className="khmer-safe text-xs font-semibold text-foreground">
                    {tr("TOTP 2FA Code (Privileged Roles)")}
                  </span>
                  <button
                    type="button"
                    onClick={fillDemoTotp}
                    className="khmer-safe text-[11px] font-semibold text-primary hover:underline"
                  >
                    {tr("Auto-fill Demo 2FA")}
                  </button>
                </div>
                <Input
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  placeholder="6-digit authenticator code"
                  maxLength={6}
                />
              </div>

              <Button type="submit" size="lg" disabled={submitting} className="w-full">
                <ShieldCheck className="h-4 w-4" />
                {submitting ? tr("Verifying...") : tr("Sign In")}
              </Button>
            </form>
          ) : (
            <form onSubmit={handleGuestChallenge} className="space-y-4">
              <div>
                <FieldLabel required>Booking PNR</FieldLabel>
                <Input
                  required
                  value={guestPnr}
                  onChange={(e) => setGuestPnr(e.target.value.toUpperCase())}
                  placeholder="OB7K4M"
                />
              </div>
              <div>
                <FieldLabel required>Booking Contact (Email or Phone)</FieldLabel>
                <Input
                  required
                  value={guestContact}
                  onChange={(e) => setGuestContact(e.target.value)}
                  placeholder="passenger@pp01.obrs.kh"
                />
              </div>
              {challengeId && (
                <div>
                  <FieldLabel required>6-Digit Verification Challenge</FieldLabel>
                  <Input
                    required
                    value={challengeCode}
                    onChange={(e) => setChallengeCode(e.target.value)}
                    placeholder="Enter 6-digit code"
                  />
                  {previewHint && (
                    <p className="khmer-safe mt-1 text-[11px] text-info">
                      {tr("Sandbox Challenge Code")}: <strong className="font-mono">{previewHint}</strong>
                    </p>
                  )}
                </div>
              )}
              <Button type="submit" size="lg" disabled={submitting} className="w-full">
                {challengeId ? tr("Verify & Open Booking") : tr("Send Retrieval Challenge")}
              </Button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}
