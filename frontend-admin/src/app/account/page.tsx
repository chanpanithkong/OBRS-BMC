"use client";

import React, { useEffect, useState } from "react";
import QRCode from "qrcode";
import { KeyRound, LogOut, ShieldCheck, Smartphone, UserCircle2 } from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import {
  Badge,
  Button,
  FieldLabel,
  Input,
  PageHeader,
  PillSwitch,
  Section,
  Select,
  TableEmpty,
  Th,
} from "@/components/ui";
import { apiFetch } from "@/lib/api";

export default function MyAccountPage() {
  const {
    authenticated,
    principalType,
    roleCode,
    mfaVerified,
    user,
    locale,
    setLocale,
    tr,
    refreshProfile,
  } = useAuth();

  const [sessions, setSessions] = useState<any[]>([]);
  const [currentSessionId, setCurrentSessionId] = useState("");
  const [loginHistory, setLoginHistory] = useState<any[]>([]);

  // Password form
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");

  // TOTP 2FA setup
  const [totpSecret, setTotpSecret] = useState("");
  const [totpQr, setTotpQr] = useState("");
  const [totpCode, setTotpCode] = useState("");

  // Passenger communication preferences (UI-CUS-17, FR-058)
  const [prefs, setPrefs] = useState<any[]>([]);
  const [notice, setNotice] = useState<{ tone: "success" | "danger"; text: string } | null>(null);

  const loadAccountData = async () => {
    try {
      const sRes = await apiFetch("/auth/sessions");
      setSessions(sRes.items || []);
      setCurrentSessionId(sRes.current_session_id || "");
      setLoginHistory(sRes.login_history || []);
      if (principalType === "passenger") {
        const pRes = await apiFetch("/preferences?page_size=20");
        setPrefs(pRes.items || []);
      }
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    if (authenticated) loadAccountData();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authenticated, principalType]);

  const handlePasswordChange = async (e: React.FormEvent) => {
    e.preventDefault();
    setNotice(null);
    try {
      await apiFetch("/auth/password", {
        method: "POST",
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      setCurrentPassword("");
      setNewPassword("");
      setNotice({ tone: "success", text: tr("Password updated successfully") });
    } catch (err: any) {
      setNotice({ tone: "danger", text: err?.message || "Password update failed" });
    }
  };

  const startTotpSetup = async () => {
    setNotice(null);
    try {
      const res = await apiFetch("/auth/2fa/setup", { method: "POST" });
      setTotpSecret(res.secret);
      const qr = await QRCode.toDataURL(res.otpauth_uri, { width: 180, margin: 2 });
      setTotpQr(qr);
    } catch (err: any) {
      setNotice({ tone: "danger", text: err?.message || "2FA setup failed" });
    }
  };

  const enableTotp = async () => {
    setNotice(null);
    try {
      await apiFetch("/auth/2fa/enable", {
        method: "POST",
        body: JSON.stringify({ code: totpCode }),
      });
      setTotpSecret("");
      setTotpQr("");
      setTotpCode("");
      await refreshProfile();
      setNotice({ tone: "success", text: tr("Two-factor authentication enabled and session elevated") });
    } catch (err: any) {
      setNotice({ tone: "danger", text: err?.message || "Invalid 6-digit authenticator code" });
    }
  };

  const disableTotp = async () => {
    try {
      await apiFetch("/auth/2fa/disable", { method: "POST", body: JSON.stringify({ code: totpCode.trim() }) });
      setTotpCode("");
      await refreshProfile();
      setNotice({ tone: "success", text: tr("Two-factor authentication disabled") });
    } catch (err: any) {
      setNotice({ tone: "danger", text: err?.message || "Could not disable 2FA" });
    }
  };

  const revokeSession = async (sid: string) => {
    try {
      await apiFetch(`/sessions/${sid}/logout`, { method: "POST", body: JSON.stringify({}) });
      loadAccountData();
    } catch {
      // ignore
    }
  };

  const togglePreference = async (pref: any) => {
    try {
      await apiFetch(`/preferences/${pref.id}`, {
        method: "PATCH",
        body: JSON.stringify({ allowed: !pref.allowed, row_version: pref.row_version }),
      });
      loadAccountData();
    } catch {
      // ignore
    }
  };

  const pwStrength =
    newPassword.length >= 12 ? "Strong" : newPassword.length >= 8 ? "Good" : newPassword.length > 0 ? "Weak" : "";

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<UserCircle2 className="h-5 w-5" />}
        title="My Account, Security & Preferences"
        subtitle="Manage your profile, language preferences, two-factor authentication, and active sessions"
      />

      {notice && (
        <div
          className={`khmer-safe rounded-xl border px-4 py-3 text-xs font-semibold ${
            notice.tone === "success"
              ? "border-success/25 bg-success-soft text-success"
              : "border-danger/25 bg-danger-soft text-danger"
          }`}
        >
          {notice.text}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Left Column: Identity, Language & Consent Preferences, Password */}
        <div className="space-y-6 lg:col-span-6">
          <Section title="Identity & Language Profile">
            <div className="space-y-4">
              <div className="flex items-center gap-4">
                <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-primary text-xl font-black text-primary-fg">
                  {(user?.full_name || user?.email || "U")[0].toUpperCase()}
                </div>
                <div>
                  <h2 className="khmer-safe text-base font-bold text-foreground">
                    {user?.full_name || "Authenticated Principal"}
                  </h2>
                  <p className="font-mono text-xs text-muted-fg">{user?.email}</p>
                  <div className="mt-1.5 flex items-center gap-2">
                    <Badge tone="primary">{roleCode}</Badge>
                    {mfaVerified && (
                      <Badge tone="success" dot>
                        MFA Verified
                      </Badge>
                    )}
                  </div>
                </div>
              </div>

              <div>
                <FieldLabel>Interface & Notification Language</FieldLabel>
                <Select
                  value={locale}
                  onChange={(v) => setLocale(v as "en" | "km" | "zh")}
                  options={[
                    { value: "en", label: "English (EN)" },
                    { value: "km", label: "ភាសាខ្មែរ (KM)" },
                    { value: "zh", label: "中文 (ZH)" },
                  ]}
                />
              </div>

              {principalType === "passenger" && prefs.length > 0 && (
                <div className="space-y-3 border-t border-border pt-4">
                  <p className="khmer-safe text-xs font-bold text-foreground">
                    {tr("Communication & Alert Preferences")}
                  </p>
                  {prefs.map((p) => (
                    <PillSwitch
                      key={p.id}
                      label={p.purpose === "service" ? "Service & Disruption Alerts" : "Promotional Fare Offers"}
                      description={`Channel: ${p.channel.toUpperCase()}`}
                      checked={Boolean(p.allowed)}
                      onChange={() => togglePreference(p)}
                    />
                  ))}
                </div>
              )}
            </div>
          </Section>

          {principalType !== "guest" && (
            <Section title="Update Password" description="Argon2id hashed credential update">
              <form onSubmit={handlePasswordChange} className="space-y-4">
                <div>
                  <FieldLabel required>Current Password</FieldLabel>
                  <Input
                    type="password"
                    required
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                    placeholder="Current password"
                  />
                </div>
                <div>
                  <FieldLabel required>New Password (Min 8 Characters)</FieldLabel>
                  <Input
                    type="password"
                    required
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    placeholder="New strong password"
                  />
                  {pwStrength && (
                    <div className="mt-1.5">
                      <Badge
                        tone={pwStrength === "Strong" ? "success" : pwStrength === "Good" ? "info" : "warning"}
                      >
                        {pwStrength}
                      </Badge>
                    </div>
                  )}
                </div>
                <Button type="submit" variant="primary">
                  <KeyRound className="h-4 w-4" />
                  {tr("Update Password")}
                </Button>
              </form>
            </Section>
          )}
        </div>

        {/* Right Column: TOTP 2FA Wizard, Active Sessions & Login History */}
        <div className="space-y-6 lg:col-span-6">
          {principalType === "staff" && (
            <Section
              title="Authenticator Two-Factor Security (TOTP 2FA)"
              description="Required for operator administration, refund approvals, and supervisor overrides"
              actions={
                <Badge tone={user?.totp_enabled ? "success" : "warning"} dot>
                  {user?.totp_enabled ? "2FA Active" : "Not Enabled"}
                </Badge>
              }
            >
              <div className="space-y-4">
                {!totpSecret ? (
                  user?.totp_enabled ? (
                    <div className="space-y-2.5">
                      <p className="khmer-safe text-xs text-muted-fg">
                        {tr("Enter your current authenticator code to turn off 2FA. To use a new device, turn it off and set it up again.")}
                      </p>
                      <div className="flex flex-wrap items-center gap-2.5">
                        <Input
                          value={totpCode}
                          onChange={(e) => setTotpCode(e.target.value)}
                          placeholder="Enter 6-digit code"
                          maxLength={6}
                          inputMode="numeric"
                          className="max-w-[180px]"
                        />
                        <Button
                          variant="danger"
                          size="sm"
                          disabled={totpCode.trim().length !== 6}
                          onClick={disableTotp}
                        >
                          {tr("Disable 2FA")}
                        </Button>
                      </div>
                    </div>
                  ) : (
                    <Button variant="primary" size="sm" onClick={startTotpSetup}>
                      <Smartphone className="h-4 w-4" />
                      {tr("Set Up Authenticator 2FA")}
                    </Button>
                  )
                ) : (
                  <div className="space-y-4 rounded-xl border border-border bg-muted/20 p-4">
                    <div className="flex flex-col items-center gap-4 sm:flex-row">
                      {totpQr && (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                          src={totpQr}
                          alt="TOTP QR"
                          className="h-36 w-36 rounded-xl border border-border bg-white p-2"
                        />
                      )}
                      <div className="space-y-2 text-xs">
                        <p className="khmer-safe font-semibold text-foreground">
                          {tr("Scan with Google Authenticator or Authy")}
                        </p>
                        <p className="font-mono text-[11px] text-primary">Secret: {totpSecret}</p>
                        <Input
                          value={totpCode}
                          onChange={(e) => setTotpCode(e.target.value)}
                          placeholder="Enter 6-digit code"
                          maxLength={6}
                        />
                        <Button variant="primary" size="sm" onClick={enableTotp}>
                          <ShieldCheck className="h-3.5 w-3.5" />
                          {tr("Verify & Enable 2FA")}
                        </Button>
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </Section>
          )}

          <Section title="Active & Recent Sessions" description="Devices currently signed in to your account" flush>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr>
                    <Th>Scope</Th>
                    <Th>IP Address</Th>
                    <Th>Status</Th>
                    <Th align="right">Action</Th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {sessions.map((s) => {
                    const isCur = s.id === currentSessionId;
                    const revoked = Boolean(s.revoked_at);
                    return (
                      <tr key={s.id}>
                        <td className="px-4 py-2.5 font-semibold">
                          {s.scope_code} {isCur && <Badge tone="primary">Current</Badge>}
                        </td>
                        <td className="px-4 py-2.5 font-mono text-muted-fg">{s.ip_address || "127.0.0.1"}</td>
                        <td className="px-4 py-2.5">
                          <Badge tone={revoked ? "danger" : "success"} dot>
                            {revoked ? "Revoked" : "Active"}
                          </Badge>
                        </td>
                        <td className="px-4 py-2.5 text-right">
                          {!revoked && !isCur && (
                            <Button variant="danger" size="sm" onClick={() => revokeSession(s.id)}>
                              <LogOut className="h-3 w-3" />
                              {tr("Revoke")}
                            </Button>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Section>

          <Section title="Recent Security & Sign-In Activity" flush>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr>
                    <Th>Event</Th>
                    <Th>Target</Th>
                    <Th>Timestamp</Th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {loginHistory.length === 0 ? (
                    <tr>
                      <td colSpan={3}>
                        <TableEmpty message="No recent sign-in audit entries" />
                      </td>
                    </tr>
                  ) : (
                    loginHistory.slice(0, 8).map((a) => (
                      <tr key={a.id}>
                        <td className="px-4 py-2.5">
                          <Badge tone="info">{a.event_type}</Badge>
                        </td>
                        <td className="px-4 py-2.5 font-mono text-muted-fg">{String(a.target_ref).slice(0, 20)}</td>
                        <td className="px-4 py-2.5 text-muted-fg tabular-nums">
                          {new Date(a.occurred_at).toLocaleString()}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </Section>
        </div>
      </div>
    </div>
  );
}
