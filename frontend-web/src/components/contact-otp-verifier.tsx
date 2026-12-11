"use client";

import React, { useEffect, useState } from "react";
import { CheckCircle2, KeyRound, Mail, Phone, RefreshCw, ShieldCheck } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Badge, Button, FieldLabel, Input } from "@/components/ui";
import { apiFetch } from "@/lib/api";

export type OtpChannel = "email" | "sms";

interface ContactOtpVerifierProps {
  channel: OtpChannel;
  contactValue: string;
  verified: boolean;
  onChannelChange: (ch: OtpChannel) => void;
  onContactChange: (val: string) => void;
  onVerified: (result: { contactValue: string; channel: OtpChannel; authPayload?: any }) => void;
  onResetVerification: () => void;
}

export function ContactOtpVerifier({
  channel,
  contactValue,
  verified,
  onChannelChange,
  onContactChange,
  onVerified,
  onResetVerification,
}: ContactOtpVerifierProps) {
  const { tr } = useAuth();

  const [challengeId, setChallengeId] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [previewCode, setPreviewCode] = useState("");
  const [sending, setSending] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [cooldown, setCooldown] = useState(0);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    if (cooldown <= 0) return;
    const t = window.setInterval(() => setCooldown((c) => Math.max(c - 1, 0)), 1000);
    return () => window.clearInterval(t);
  }, [cooldown]);

  const validateContact = (): string | null => {
    const val = contactValue.trim();
    if (!val) return tr("Please enter your email address or phone number.");
    if (channel === "email") {
      if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(val)) {
        return tr("Please enter a valid email address.");
      }
    } else {
      const digits = val.replace(/\D/g, "");
      if (digits.length < 8) {
        return tr("Please enter a valid phone number (at least 8 digits).");
      }
    }
    return null;
  };

  const handleSendOtp = async () => {
    const validationErr = validateContact();
    if (validationErr) {
      setErrorMsg(validationErr);
      return;
    }
    setSending(true);
    setErrorMsg("");
    try {
      const res = await apiFetch("/auth/challenge", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({
          contact_value: contactValue.trim(),
          channel,
          action: "checkout",
        }),
      });
      setChallengeId(res.challenge_id || "");
      setPreviewCode(res.challenge_code_preview || "");
      setOtpCode("");
      setCooldown(30);
    } catch (err: any) {
      setErrorMsg(err?.message || tr("Failed to send verification code."));
    } finally {
      setSending(false);
    }
  };

  const handleVerifyOtp = async () => {
    if (!challengeId || otpCode.trim().length !== 6) {
      setErrorMsg(tr("Please enter the 6-digit verification code."));
      return;
    }
    setVerifying(true);
    setErrorMsg("");
    try {
      const ver = await apiFetch("/auth/challenge", {
        method: "POST",
        skipAuth: true,
        body: JSON.stringify({
          challenge_id: challengeId,
          code: otpCode.trim(),
        }),
      });
      onVerified({
        contactValue: contactValue.trim(),
        channel,
        authPayload: ver,
      });
    } catch (err: any) {
      setErrorMsg(err?.message || tr("Incorrect or expired verification code."));
    } finally {
      setVerifying(false);
    }
  };

  const switchChannel = (next: OtpChannel) => {
    if (next === channel) return;
    onChannelChange(next);
    setChallengeId("");
    setOtpCode("");
    setPreviewCode("");
    setErrorMsg("");
    onResetVerification();
  };

  if (verified) {
    return (
      <div className="rounded-xl border border-success/30 bg-success-soft p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <CheckCircle2 className="h-5 w-5 shrink-0 text-success" />
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <p className="khmer-safe text-sm font-bold text-foreground">
                  {channel === "email" ? tr("Email OTP Confirmed") : tr("Phone SMS OTP Confirmed")}
                </p>
                <Badge tone="success" dot>
                  Verified
                </Badge>
              </div>
              <p className="mt-0.5 font-mono text-xs text-muted-fg">{contactValue}</p>
            </div>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => {
              setChallengeId("");
              setOtpCode("");
              setPreviewCode("");
              setErrorMsg("");
              onResetVerification();
            }}
          >
            {tr("Change Contact")}
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4 rounded-xl border border-border bg-muted/20 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-primary" />
          <p className="khmer-safe text-sm font-bold text-foreground">
            {tr("Confirm Contact with 6-Digit OTP")}
          </p>
        </div>

        <div className="inline-flex rounded-lg bg-muted p-1">
          <button
            type="button"
            onClick={() => switchChannel("email")}
            className={`khmer-safe inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-semibold transition-all ${
              channel === "email"
                ? "bg-card text-foreground shadow-2xs"
                : "text-muted-fg hover:text-foreground"
            }`}
          >
            <Mail className="h-3.5 w-3.5" />
            {tr("Email OTP")}
          </button>
          <button
            type="button"
            onClick={() => switchChannel("sms")}
            className={`khmer-safe inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-semibold transition-all ${
              channel === "sms"
                ? "bg-card text-foreground shadow-2xs"
                : "text-muted-fg hover:text-foreground"
            }`}
          >
            <Phone className="h-3.5 w-3.5" />
            {tr("Phone SMS OTP")}
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="khmer-safe rounded-lg border border-danger/25 bg-danger-soft px-3 py-2 text-xs font-medium text-danger">
          {errorMsg}
        </div>
      )}

      <div>
        <FieldLabel required>
          {channel === "email" ? tr("Traveler Email Address") : tr("Traveler Phone Number")}
        </FieldLabel>
        <div className="flex flex-col gap-2 sm:flex-row">
          <Input
            type={channel === "email" ? "email" : "tel"}
            required
            value={contactValue}
            onChange={(e) => {
              onContactChange(e.target.value);
              if (challengeId) {
                setChallengeId("");
                setOtpCode("");
                setPreviewCode("");
              }
            }}
            placeholder={channel === "email" ? "traveler@obrs.kh" : "+855 12 345 678"}
          />
          <Button
            type="button"
            variant="secondary"
            disabled={sending || cooldown > 0}
            onClick={handleSendOtp}
            className="shrink-0"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${sending ? "animate-spin" : ""}`} />
            {cooldown > 0
              ? `${tr("Resend")} (${cooldown}s)`
              : challengeId
                ? tr("Resend OTP")
                : tr("Send OTP")}
          </Button>
        </div>
      </div>

      {challengeId && (
        <div className="space-y-3 rounded-xl border border-primary/25 bg-card p-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="khmer-safe text-muted-fg">
              {channel === "email"
                ? tr("Enter the 6-digit code sent to your email:")
                : tr("Enter the 6-digit code sent via SMS to your phone:")}
            </span>
            {previewCode && (
              <button
                type="button"
                onClick={() => setOtpCode(previewCode)}
                className="inline-flex items-center gap-1 rounded-md bg-info-soft px-2 py-0.5 font-mono text-[11px] font-bold text-info hover:underline"
              >
                {tr("Verification Code")}: {previewCode}
              </button>
            )}
          </div>

          <div className="flex flex-col gap-2 sm:flex-row">
            <Input
              inputMode="numeric"
              maxLength={6}
              value={otpCode}
              onChange={(e) => setOtpCode(e.target.value.replace(/\D/g, "").slice(0, 6))}
              placeholder="123456"
              className="font-mono tracking-[0.3em]"
            />
            <Button
              type="button"
              variant="primary"
              disabled={verifying || otpCode.trim().length !== 6}
              onClick={handleVerifyOtp}
              className="shrink-0"
            >
              <KeyRound className="h-3.5 w-3.5" />
              {verifying ? tr("Verifying...") : tr("Confirm OTP")}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
