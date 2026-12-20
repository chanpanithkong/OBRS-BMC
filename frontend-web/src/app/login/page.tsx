"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { Bus, CheckCircle2, Globe, KeyRound, QrCode, ShieldCheck, Ticket, UserCircle2 } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { LanguageFlagSwitcher } from "@/components/language-switcher";
import { Button, FieldLabel, Input } from "@/components/ui";
import { OperatorSelect } from "@/components/operator-select";
import { PasswordReset, useDemoMode } from "@/components/password-reset";
import { apiFetch } from "@/lib/api";

export default function PassengerLoginPage() {
  const router = useRouter();
  const { locale, setLocale, tr, applyAuthResponse } = useAuth();

  const [tab, setTab] = useState<"account" | "guest">("account");
  const demo = useDemoMode();
  const [resetting, setResetting] = useState(false);
  const [notice, setNotice] = useState("");
  const [operatorCode, setOperatorCode] = useState("PP01");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  // Guest retrieval challenge state
  const [guestPnr, setGuestPnr] = useState("");
  const [guestContact, setGuestContact] = useState("");
  const [challengeId, setChallengeId] = useState("");
  const [challengeCode, setChallengeCode] = useState("");
  const [previewHint, setPreviewHint] = useState("");

  const handleLogin = async (e?: React.FormEvent, overrideEmail?: string, overridePassword?: string) => {
    if (e) e.preventDefault();
    setErrorMsg("");
    setSubmitting(true);
    try {
      const res = await apiFetch("/auth/login", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({
          operator_code: operatorCode,
          email: overrideEmail || email,
          password: overridePassword || password,
        }),
      });
      if (res.principal_type === "staff") {
        setErrorMsg(tr("This account belongs to operator staff. Please sign in through the Operator Admin Console."));
        return;
      }
      applyAuthResponse(res);
      router.push("/my-trips");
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
          user: { email: guestContact, full_name: guestContact, role_code: "PAX" },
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
      {/* Left Consumer Travel Showcase */}
      <div className="flex flex-col justify-between border-b border-border bg-card p-6 sm:p-10 lg:col-span-6 lg:border-b-0 lg:border-r">
        <div>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[#0F172A] text-[#F97316] shadow-md dark:bg-[#EA580C] dark:text-white">
                <Bus className="h-6 w-6" />
              </div>
              <div>
                <h1 className="khmer-safe text-lg font-bold text-foreground">{tr("ICT BMC Express")}</h1>
                <button
                  type="button"
                  onClick={() => router.push("/")}
                  className="khmer-safe mt-0.5 text-xs font-medium text-[#EA580C] hover:underline"
                >
                  ← {tr("Back to Public Website")}
                </button>
              </div>
            </div>
            <LanguageFlagSwitcher />
          </div>

          <div className="mt-10 space-y-6">
            <div>
              <h2 className="khmer-safe text-2xl font-extrabold tracking-tight text-foreground sm:text-3xl">
                {tr("Travel Across Cambodia in Comfort & Safety")}
              </h2>
              <p className="khmer-safe mt-2 text-sm leading-relaxed text-muted-fg">
                {tr("Sign in to your passenger account or retrieve any booking with your 6-character PNR to view digital QR boarding passes, download A4 PDF tickets, or exchange seats online.")}
              </p>
            </div>

            <div className="space-y-3">
              {[
                {
                  icon: QrCode,
                  title: "Instant Digital QR & A4 Boarding Passes",
                  desc: "Board directly from your phone or download printable PDF tickets anytime.",
                },
                {
                  icon: CheckCircle2,
                  title: "Flexible Seat Exchange & Partial Cancellation",
                  desc: "Change departures or cancel an individual traveler online before departure cutoff.",
                },
                {
                  icon: ShieldCheck,
                  title: "6-Digit Email & SMS Booking Protection",
                  desc: "Guest reservations are protected by one-time verification codes so your itinerary stays private.",
                },
              ].map((feat) => {
                const Icon = feat.icon;
                return (
                  <div
                    key={feat.title}
                    className="flex items-start gap-3.5 rounded-2xl border border-border bg-background p-4"
                  >
                    <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#EA580C]/12 text-[#EA580C]">
                      <Icon className="h-4 w-4" />
                    </div>
                    <div>
                      <p className="khmer-safe text-xs font-bold text-foreground">{tr(feat.title)}</p>
                      <p className="khmer-safe mt-0.5 text-xs text-muted-fg">{tr(feat.desc)}</p>
                    </div>
                  </div>
                );
              })}
            </div>

            {demo && (
            <div className="rounded-2xl border border-border bg-muted/30 p-4">
              <p className="khmer-safe text-xs font-semibold text-muted-fg">{tr("Sample Traveler Account")}</p>
              <button
                type="button"
                disabled={submitting}
                onClick={() => {
                  setTab("account");
                  setOperatorCode("PP01");
                  setEmail("passenger@pp01.obrs.kh");
                  setPassword("Obrs@2026!");
                  handleLogin(undefined, "passenger@pp01.obrs.kh", "Obrs@2026!");
                }}
                className="mt-2 flex w-full items-center justify-between rounded-xl border border-border bg-card px-3.5 py-2.5 text-left transition-colors hover:border-[#EA580C]"
              >
                <div className="flex items-center gap-2.5">
                  <UserCircle2 className="h-5 w-5 text-[#EA580C]" />
                  <div>
                    <p className="khmer-safe text-xs font-bold text-foreground">
                      {tr("Registered Passenger (Sok Dara)")}
                    </p>
                    <p className="font-mono text-[11px] text-muted-fg">passenger@pp01.obrs.kh</p>
                  </div>
                </div>
                <span className="khmer-safe text-xs font-semibold text-[#EA580C]">{tr("Sign In")} →</span>
              </button>
            </div>
            )}
          </div>
        </div>

        <div className="mt-8 flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4 text-xs text-muted-fg">
          <span className="khmer-safe">© 2026 {tr("ICT BMC Express")}</span>
          <button
            type="button"
            onClick={() => router.push("/search")}
            className="khmer-safe font-semibold text-[#EA580C] hover:underline"
          >
            {tr("Browse Public Timetable Without Signing In →")}
          </button>
        </div>
      </div>

      {/* Right Passenger Sign-In & Guest Retrieval Form */}
      <div className="flex items-center justify-center p-6 sm:p-10 lg:col-span-6">
        <div className="w-full max-w-md space-y-6 rounded-2xl border border-border bg-card p-6 shadow-xl sm:p-8">
          {resetting ? (
            <PasswordReset
              principalType="passenger"
              operatorCode={operatorCode}
              initialEmail={email}
              onBack={() => setResetting(false)}
              onDone={(changedEmail) => {
                setResetting(false);
                setTab("account");
                setEmail(changedEmail);
                setPassword("");
                setNotice("Password changed. Sign in with the new one.");
              }}
            />
          ) : (
          <>
          <div>
            <h2 className="khmer-safe text-xl font-bold text-foreground">{tr("Passenger Sign In")}</h2>
            <p className="khmer-safe mt-1 text-xs text-muted-fg">
              {tr("Access your saved trips or retrieve a guest booking with your PNR")}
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
              {tr("Passenger Account")}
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
              {tr("Find by PNR")}
            </button>
          </div>

          {notice && !errorMsg && (
            <div className="khmer-safe rounded-xl border border-success/25 bg-success-soft px-4 py-3 text-xs font-medium text-success">
              {tr(notice)}
            </div>
          )}

          {errorMsg && (
            <div className="khmer-safe rounded-xl border border-danger/25 bg-danger-soft px-4 py-3 text-xs font-medium text-danger">
              {errorMsg}
            </div>
          )}

          {tab === "account" ? (
            <form onSubmit={handleLogin} className="space-y-4">
              <OperatorSelect value={operatorCode} onChange={setOperatorCode} />
              <div>
                <FieldLabel required>Account Email</FieldLabel>
                <Input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="name@example.com"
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
                <button
                  type="button"
                  onClick={() => {
                    setErrorMsg("");
                    setNotice("");
                    setResetting(true);
                  }}
                  className="khmer-safe mt-1.5 text-xs font-semibold text-[#EA580C] hover:underline"
                >
                  {tr("Forgot password?")}
                </button>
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
                  placeholder="name@example.com"
                />
              </div>
              {challengeId && (
                <div>
                  <FieldLabel required>6-Digit Code</FieldLabel>
                  <Input
                    required
                    value={challengeCode}
                    onChange={(e) => setChallengeCode(e.target.value)}
                    placeholder="Enter 6-digit code"
                  />
                  {previewHint && (
                    <p className="khmer-safe mt-1 text-[11px] text-info">
                      {tr("Demo code")}: <strong className="font-mono">{previewHint}</strong>
                    </p>
                  )}
                </div>
              )}
              <Button type="submit" size="lg" disabled={submitting} className="w-full">
                {challengeId ? tr("Verify & Open Booking") : tr("Send Code")}
              </Button>
            </form>
          )}
          </>
          )}
        </div>
      </div>
    </div>
  );
}
