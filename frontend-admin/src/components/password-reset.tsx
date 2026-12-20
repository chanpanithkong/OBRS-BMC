"use client";

import React, { useEffect, useState } from "react";
import { ArrowLeft, KeyRound } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Button, FieldLabel, Input } from "@/components/ui";
import { apiFetch } from "@/lib/api";

/** True only while the server runs with demo data; a production server refuses the demo helper. */
export function useDemoMode(): boolean {
  const [demo, setDemo] = useState(false);
  useEffect(() => {
    apiFetch("/auth/demo-totp", { skipAuth: true })
      .then(() => setDemo(true))
      .catch(() => setDemo(false));
  }, []);
  return demo;
}

/** Forgotten password in two steps: send a code to the account e-mail, then set a new password with it. */
export function PasswordReset({
  principalType,
  operatorCode,
  initialEmail,
  onBack,
  onDone,
}: {
  principalType: "staff" | "passenger";
  operatorCode: string;
  initialEmail: string;
  onBack: () => void;
  onDone: (email: string) => void;
}) {
  const { tr } = useAuth();
  const [email, setEmail] = useState(initialEmail);
  const [challengeId, setChallengeId] = useState("");
  const [preview, setPreview] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg("");
    if (challengeId && password !== repeat) {
      setErrorMsg(tr("The two passwords are not the same."));
      return;
    }
    setBusy(true);
    try {
      if (!challengeId) {
        const res = await apiFetch("/auth/password/forgot", {
          method: "POST",
          skipAuth: true,
          body: JSON.stringify({ operator_code: operatorCode, email: email.trim(), principal_type: principalType }),
        });
        setChallengeId(res.challenge_id);
        setPreview(res.challenge_code_preview || "");
      } else {
        await apiFetch("/auth/password/reset", {
          method: "POST",
          skipAuth: true,
          body: JSON.stringify({
            operator_code: operatorCode,
            challenge_id: challengeId,
            code: code.trim(),
            new_password: password,
          }),
        });
        onDone(email.trim());
      }
    } catch (err: any) {
      setErrorMsg(err?.message || tr("That did not work. Try again."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <div>
        <h2 className="khmer-safe text-xl font-bold text-foreground">{tr("Forgot Your Password?")}</h2>
        <p className="khmer-safe mt-1 text-xs text-muted-fg">
          {challengeId
            ? tr("If this email has an account, a 6-digit code is on its way. Enter it with your new password.")
            : tr("We send a 6-digit code to your account email.")}
        </p>
      </div>
      {errorMsg && (
        <div role="alert" className="khmer-safe rounded-xl border border-danger/25 bg-danger-soft px-4 py-3 text-xs font-medium text-danger">
          {errorMsg}
        </div>
      )}
      <div>
        <FieldLabel required>Account Email</FieldLabel>
        <Input
          type="email"
          required
          autoComplete="username"
          disabled={Boolean(challengeId)}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="name@example.com"
        />
      </div>
      {challengeId && (
        <>
          <div>
            <FieldLabel required>6-Digit Code</FieldLabel>
            <Input
              required
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
              placeholder="123456"
            />
            {preview && (
              <p className="khmer-safe mt-1 text-[11px] text-info">
                {tr("Demo code")}: <strong className="font-mono">{preview}</strong>
              </p>
            )}
          </div>
          <div>
            <FieldLabel required>New Password (8 characters or more)</FieldLabel>
            <Input
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>
          <div>
            <FieldLabel required>Repeat New Password</FieldLabel>
            <Input
              type="password"
              required
              minLength={8}
              autoComplete="new-password"
              value={repeat}
              onChange={(e) => setRepeat(e.target.value)}
            />
          </div>
        </>
      )}
      <Button type="submit" size="lg" disabled={busy || (Boolean(challengeId) && code.length !== 6)} className="w-full">
        <KeyRound className="h-4 w-4" />
        {busy ? tr("Please wait...") : challengeId ? tr("Save New Password") : tr("Send Code")}
      </Button>
      <button
        type="button"
        onClick={onBack}
        className="khmer-safe inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline"
      >
        <ArrowLeft className="h-3.5 w-3.5" />
        {tr("Back to Sign In")}
      </button>
    </form>
  );
}
