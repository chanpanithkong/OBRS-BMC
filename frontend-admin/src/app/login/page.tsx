"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { Bus, Globe, ShieldCheck, Sparkles } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { LanguageFlagSwitcher } from "@/components/language-switcher";
import { Badge, Button, FieldLabel, Input } from "@/components/ui";
import { OperatorSelect } from "@/components/operator-select";
import { PasswordReset, useDemoMode } from "@/components/password-reset";
import { apiFetch } from "@/lib/api";

const DEMO_PASSWORD = "Obrs@2026!";
const STAFF_ACCOUNTS = [
  { role: "SYS", label: "Operations Director", email: "director@pp01.obrs.kh", mfa: true },
  { role: "ADM", label: "Operator Administrator", email: "admin@pp01.obrs.kh", mfa: true },
  { role: "SUP", label: "Station Supervisor", email: "supervisor@pp01.obrs.kh", mfa: true },
  { role: "PLAN", label: "Service Planner", email: "planner@pp01.obrs.kh", mfa: false },
  { role: "PRICE", label: "Pricing Manager", email: "pricing@pp01.obrs.kh", mfa: false },
  { role: "AGENT", label: "Counter Sales Agent", email: "agent@pp01.obrs.kh", mfa: false },
  { role: "FIN", label: "Finance Officer", email: "finance@pp01.obrs.kh", mfa: true },
  { role: "CREW", label: "Boarding Crew", email: "crew@pp01.obrs.kh", mfa: false },
  { role: "CARE", label: "Customer Support", email: "support@pp01.obrs.kh", mfa: false },
  { role: "DISP", label: "Operations Dispatcher", email: "dispatch@pp01.obrs.kh", mfa: false },
  { role: "AUD", label: "Internal Auditor", email: "auditor@pp01.obrs.kh", mfa: false },
];

export default function AdminLoginPage() {
  const router = useRouter();
  const { locale, setLocale, tr, applyAuthResponse } = useAuth();

  const [operatorCode, setOperatorCode] = useState("PP01");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const demo = useDemoMode();
  const [resetting, setResetting] = useState(false);
  const [notice, setNotice] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const syncTotp = async () => {
    try {
      const res = await apiFetch("/auth/demo-totp", { skipAuth: true });
      setTotpCode(res.current_code || "");
    } catch {
      // ignore
    }
  };

  const handleLogin = async (e?: React.FormEvent, demoEmail?: string, useMfa?: boolean) => {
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
          operator_code: demoEmail ? "PP01" : operatorCode,
          email: demoEmail || email,
          password: demoEmail ? DEMO_PASSWORD : password,
          totp_code: codeToSend || undefined,
        }),
      });
      if (res.principal_type !== "staff") {
        setErrorMsg(tr("Passenger accounts cannot access the Operator Console. Please use the Passenger Web App."));
        return;
      }
      applyAuthResponse(res);
      router.push("/dashboard");
    } catch (err: any) {
      setErrorMsg(err?.message || "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="grid min-h-screen grid-cols-1 bg-background lg:grid-cols-12">
      {/* Left Operator Staff Workspace Directory */}
      <div className="flex flex-col justify-between border-b border-border bg-card p-6 sm:p-10 lg:col-span-7 lg:border-b-0 lg:border-r">
        <div>
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-primary text-primary-fg shadow-md">
                <Bus className="h-6 w-6" />
              </div>
              <div>
                <h1 className="khmer-safe text-lg font-bold text-foreground">
                  {tr("ICT BMC OBRS · Operator Console")}
                </h1>
                <p className="khmer-safe text-xs text-muted-fg">
                  {tr("Station Administration, Dispatch, Counter POS, Boarding & Finance")}
                </p>
              </div>
            </div>
            <LanguageFlagSwitcher />
          </div>

          {demo && (
          <div className="mt-8">
            <div className="mb-3 flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-primary" />
              <h2 className="khmer-safe text-sm font-bold text-foreground">
                {tr("Quick Staff Workspace Switcher")}
              </h2>
            </div>
            <p className="khmer-safe mb-4 text-xs text-muted-fg">
              {tr("Select an authorized staff role account below to open its dedicated station, dispatch, boarding, or finance workspace.")}
            </p>
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
              {STAFF_ACCOUNTS.map((acc) => (
                <button
                  key={acc.role}
                  type="button"
                  disabled={submitting}
                  onClick={() => {
                    setOperatorCode("PP01");
                    setEmail(acc.email);
                    setPassword(DEMO_PASSWORD);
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
          )}
        </div>

        <div className="mt-8 flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4 text-xs text-muted-fg">
          <span className="khmer-safe">{tr("Authorized Operator Staff Only · Multi-Station RBAC & 2FA")}</span>
          <span className="font-mono text-[11px]">OBRS Admin Console</span>
        </div>
      </div>

      {/* Right Staff Authentication Form */}
      <div className="flex items-center justify-center p-6 sm:p-10 lg:col-span-5">
        <div className="w-full max-w-md space-y-6 rounded-2xl border border-border bg-card p-6 shadow-xl sm:p-8">
          {resetting ? (
            <PasswordReset
              principalType="staff"
              operatorCode={operatorCode}
              initialEmail={email}
              onBack={() => setResetting(false)}
              onDone={(changedEmail) => {
                setResetting(false);
                setEmail(changedEmail);
                setPassword("");
                setNotice("Password changed. Sign in with the new one.");
              }}
            />
          ) : (
          <>
          <div>
            <h2 className="khmer-safe text-xl font-bold text-foreground">
              {tr("Staff & Operator Sign In")}
            </h2>
            <p className="khmer-safe mt-1 text-xs text-muted-fg">
              {tr("Sign in with your assigned operator credentials and authenticator code")}
            </p>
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

          <form onSubmit={handleLogin} className="space-y-4">
            <OperatorSelect value={operatorCode} onChange={setOperatorCode} />
            <div>
              <FieldLabel required>Staff Email</FieldLabel>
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
                className="khmer-safe mt-1.5 text-xs font-semibold text-primary hover:underline"
              >
                {tr("Forgot password?")}
              </button>
            </div>
            <div>
              <div className="mb-1 flex items-center justify-between">
                <span className="khmer-safe text-xs font-semibold text-foreground">
                  {tr("6-digit code from your authenticator app")}
                </span>
                {demo && (
                  <button
                    type="button"
                    onClick={syncTotp}
                    className="khmer-safe text-[11px] font-semibold text-primary hover:underline"
                  >
                    {tr("Fill in demo code")}
                  </button>
                )}
              </div>
              <Input
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value)}
                placeholder="Only if your account uses one"
                maxLength={6}
              />
            </div>

            <Button type="submit" size="lg" disabled={submitting} className="w-full">
              <ShieldCheck className="h-4 w-4" />
              {submitting ? tr("Verifying...") : tr("Sign In to Console")}
            </Button>
          </form>
          </>
          )}
        </div>
      </div>
    </div>
  );
}
