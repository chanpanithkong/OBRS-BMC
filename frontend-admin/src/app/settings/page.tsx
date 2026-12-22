"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Bell,
  Building2,
  Bus,
  Database,
  Download,
  FileSearch,
  Globe2,
  Save,
  Send,
  Settings,
  Shield,
  Upload,
  Users,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import {
  Badge,
  Button,
  FieldLabel,
  Input,
  PageHeader,
  PillSwitch,
  Section,
  StatCard,
  statusToTone,
  TableEmpty,
  Th,
  revealMessage,
} from "@/components/ui";
import { RbacMatrixPanel } from "@/components/settings/rbac-matrix-panel";
import { apiFetch, downloadFile } from "@/lib/api";

type SettingsTab =
  | "profile"
  | "users"
  | "stations"
  | "notifications"
  | "fleet"
  | "rbac"
  | "tenants"
  | "system"
  | "audit";

export default function SettingsWorkspacePage() {
  const router = useRouter();
  const { operator, stations, tr, trStatus, refreshProfile } = useAuth();

  const [tab, setTab] = useState<SettingsTab>("profile");
  const [health, setHealth] = useState<any | null>(null);
  const [staffList, setStaffList] = useState<any[]>([]);
  const [policies, setPolicies] = useState<any[]>([]);
  const [messages, setMessages] = useState<any[]>([]);
  const [vehicles, setVehicles] = useState<any[]>([]);
  const [operatorsList, setOperatorsList] = useState<any[]>([]);
  const [audits, setAudits] = useState<any[]>([]);
  const [telegramCfg, setTelegramCfg] = useState<any | null>(null);
  const [telegramTestNote, setTelegramTestNote] = useState("");
  const [sendingTelegram, setSendingTelegram] = useState(false);
  const [facebookCfg, setFacebookCfg] = useState<any | null>(null);
  const [facebookTestMsg, setFacebookTestMsg] = useState("Phnom Penh to Siem Reap");
  const [facebookTestReply, setFacebookTestReply] = useState<string | null>(null);
  const [sendingFacebook, setSendingFacebook] = useState(false);
  const [backupsList, setBackupsList] = useState<any[]>([]);
  const [runningBackup, setRunningBackup] = useState(false);

  const [profileForm, setProfileForm] = useState({
    display_name: "",
    display_name_km: "",
    default_zone: "Asia/Phnom_Penh",
    exchange_rate_khr: "4000",
    tax_rate_pct: "0",
    hold_ttl_seconds: "600",
    sales_enabled: true,
    phone: "",
    email: "",
    address: "",
  });
  const [saving, setSaving] = useState(false);
  const [banner, setBanner] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const [uploadResult, setUploadResult] = useState<any | null>(null);

  useEffect(() => {
    if (operator) {
      setProfileForm({
        display_name: operator.display_name || "",
        display_name_km: operator.display_name_km || "",
        default_zone: operator.default_zone || "Asia/Phnom_Penh",
        exchange_rate_khr: String(Number(operator.exchange_rate_khr || 4000)),
        tax_rate_pct: String(Number(operator.tax_rate_pct || 0)),
        hold_ttl_seconds: String(operator.hold_ttl_seconds || 600),
        sales_enabled: operator.sales_enabled !== false,
        phone: operator.phone || "",
        email: operator.email || "",
        address: operator.address || "",
      });
    }
  }, [operator]);

  useEffect(() => {
    apiFetch("/system/health").then(setHealth).catch(() => {});
    apiFetch("/staff?page_size=50").then((r) => setStaffList(r.items || [])).catch(() => {});
    apiFetch("/policies?page_size=20").then((r) => setPolicies(r.items || [])).catch(() => {});
    apiFetch("/messages?page_size=30").then((r) => setMessages(r.items || [])).catch(() => {});
    apiFetch("/vehicles?page_size=30").then((r) => setVehicles(r.items || [])).catch(() => {});
    apiFetch("/operators?page_size=20").then((r) => setOperatorsList(r.items || [])).catch(() => {});
    apiFetch("/audit-events?page_size=40").then((r) => setAudits(r.items || [])).catch(() => {});
    apiFetch("/settings/telegram").then(setTelegramCfg).catch(() => {});
    apiFetch("/settings/facebook").then(setFacebookCfg).catch(() => {});
    apiFetch("/system/backups").then((r) => setBackupsList(r.items || [])).catch(() => {});
  }, []);

  const runFullBackupNow = async () => {
    setRunningBackup(true);
    setBanner(null);
    try {
      const res = await apiFetch("/system/backups/run", { method: "POST", body: JSON.stringify({}) });
      const [bk, h] = await Promise.all([
        apiFetch("/system/backups").catch(() => null),
        apiFetch("/system/health").catch(() => null),
      ]);
      if (bk) setBackupsList(bk.items || []);
      if (h) setHealth(h);
      setBanner({ tone: "success", text: `${tr("Full backup archive created")}: ${res.filename}` });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || tr("Failed to run backup (MFA required)") });
    } finally {
      setRunningBackup(false);
    }
  };

  const sendTelegramTest = async () => {
    setSendingTelegram(true);
    setBanner(null);
    try {
      const res = await apiFetch("/settings/telegram/test", {
        method: "POST",
        body: JSON.stringify({ message: telegramTestNote.trim() || undefined }),
      });
      const [tg, msgRes] = await Promise.all([
        apiFetch("/settings/telegram").catch(() => null),
        apiFetch("/messages?page_size=30").catch(() => null),
      ]);
      if (tg) setTelegramCfg(tg);
      if (msgRes) setMessages(msgRes.items || []);
      if (res.delivered) {
        setTelegramTestNote("");
        setBanner({
          tone: "success",
          text:
            res.mode === "telegram_live"
              ? tr("Test message delivered to Telegram group")
              : tr("Simulated Telegram test recorded in outbox (configure TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID for live delivery)"),
        });
      } else {
        setBanner({ tone: "danger", text: res.error || tr("Telegram delivery failed") });
      }
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || tr("Telegram delivery failed") });
    } finally {
      setSendingTelegram(false);
    }
  };

  const sendFacebookTest = async () => {
    setSendingFacebook(true);
    setBanner(null);
    setFacebookTestReply(null);
    try {
      const res = await apiFetch("/settings/facebook/test", {
        method: "POST",
        body: JSON.stringify({ message: facebookTestMsg.trim() || "routes" }),
      });
      const [fb, msgRes] = await Promise.all([
        apiFetch("/settings/facebook").catch(() => null),
        apiFetch("/messages?page_size=30").catch(() => null),
      ]);
      if (fb) setFacebookCfg(fb);
      if (msgRes) setMessages(msgRes.items || []);
      if (res.reply_text) setFacebookTestReply(res.reply_text);
      if (res.delivered) {
        setBanner({
          tone: "success",
          text:
            res.mode === "facebook_live"
              ? tr("Facebook Messenger auto-reply sent via Meta Graph API")
              : tr("Simulated Facebook Messenger reply recorded in outbox"),
        });
      } else {
        setBanner({ tone: "danger", text: res.error || tr("Facebook Messenger delivery failed") });
      }
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || tr("Facebook Messenger delivery failed") });
    } finally {
      setSendingFacebook(false);
    }
  };

  const saveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setBanner(null);
    try {
      await apiFetch("/settings/profile", {
        method: "PATCH",
        body: JSON.stringify({
          ...profileForm,
          hold_ttl_seconds: Number(profileForm.hold_ttl_seconds),
        }),
      });
      await refreshProfile();
      setBanner({ tone: "success", text: tr("Operator profile, currency, and hold TTL updated") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: err?.message || "Failed to save profile" });
    } finally {
      setSaving(false);
    }
  };

  const handleEvidenceUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBanner(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      fd.append("entity_type", "settings_verification");
      fd.append("entity_id", operator?.id || "op");
      const att = await apiFetch("/attachments", { method: "POST", body: fd });
      const pres = await apiFetch(`/attachments/${att.id}/presigned`);
      setUploadResult({ ...att, presigned_url: pres.presigned_url });
      setBanner({ tone: "success", text: tr("Magic-byte signature verified & 15-min SigV4 URL generated") });
    } catch (err: any) {
      setBanner({ tone: "danger", text: `${err?.code || "ERROR"}: ${err?.message}` });
    }
  };

  const navItems: { id: SettingsTab; label: string; count?: number; icon: React.ReactNode }[] = [
    { id: "profile", label: "Operator Profile", icon: <Globe2 className="h-4 w-4" /> },
    { id: "users", label: "Users & Accounts", count: staffList.length, icon: <Users className="h-4 w-4" /> },
    { id: "stations", label: "Stations & Policies", count: stations.length, icon: <Building2 className="h-4 w-4" /> },
    { id: "notifications", label: "Notifications", count: messages.length, icon: <Bell className="h-4 w-4" /> },
    { id: "fleet", label: "Fleet & Catalogs", count: vehicles.length, icon: <Bus className="h-4 w-4" /> },
    { id: "rbac", label: "RBAC Matrix", count: 12, icon: <Shield className="h-4 w-4" /> },
    { id: "tenants", label: "Tenants", count: operatorsList.length, icon: <Globe2 className="h-4 w-4" /> },
    { id: "system", label: "System & Backup", icon: <Database className="h-4 w-4" /> },
    { id: "audit", label: "Audit Trail", count: audits.length, icon: <FileSearch className="h-4 w-4" /> },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        icon={<Settings className="h-5 w-5" />}
        title="Platform Governance & Settings"
        subtitle="Operator configuration, dual-currency FX, 3-view RBAC Matrix, MinIO/pg_backup health, and Audit Trail"
      />

      {/* Top 4-Card KPI Strip */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label="Active Operator Tenant"
          value={operator?.operator_code || "PP01"}
          subvalue={operator?.display_name || "ICT BMC"}
          accent="primary"
        />
        <StatCard
          label="Exchange Rate & Hold TTL"
          value={`៛${Number(operator?.exchange_rate_khr || 4000).toLocaleString("en-US")}`}
          subvalue={`Hold Lock: ${operator?.hold_ttl_seconds || 600}s`}
          accent="info"
        />
        <StatCard
          label="Provisioned Staff & Roles"
          value={`${staffList.length} · 12 Roles`}
          subvalue="173 Resource Permissions"
          accent="success"
        />
        <StatCard
          label="Database & Storage Health"
          value={health?.status === "healthy" ? tr("HEALTHY") : tr("ONLINE")}
          subvalue={`${health?.total_tables || 66} Normalized Tables`}
          accent="success"
        />
      </div>

      {banner && (
        <div
          key={banner.text}
          ref={revealMessage}
          role="status"
          className={`khmer-safe rounded-xl border px-4 py-3 text-xs font-semibold ${
            banner.tone === "success"
              ? "border-success/25 bg-success-soft text-success"
              : "border-danger/25 bg-danger-soft text-danger"
          }`}
        >
          {banner.text}
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        {/* Categorized Icon Rail */}
        <div className="space-y-1 lg:col-span-3">
          {navItems.map((item) => {
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id)}
                className={`khmer-safe flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-left text-xs font-semibold transition-colors ${
                  active
                    ? "bg-primary text-primary-fg shadow-xs"
                    : "border border-transparent text-foreground hover:bg-card hover:border-border"
                }`}
              >
                <span className="flex min-w-0 items-center gap-2.5">
                  <span className="shrink-0">{item.icon}</span>
                  <span className="break-words">{tr(item.label)}</span>
                </span>
                {item.count !== undefined && (
                  <span
                    className={`ml-2 shrink-0 rounded-full px-2 py-0.5 text-[10px] font-bold tabular-nums ${
                      active ? "bg-white/20 text-white" : "bg-muted text-muted-fg"
                    }`}
                  >
                    {item.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {/* Settings Tab Body */}
        <div className="lg:col-span-9">
          {tab === "profile" && (
            <Section
              title="Operator Profile, Dual Currency & Hold Cutoff"
              description="Configure controlling currency, exchange rate, tax, and sales enablement"
            >
              <form onSubmit={saveProfile} className="space-y-5">
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  <div>
                    <FieldLabel required>Display Name (English)</FieldLabel>
                    <Input
                      required
                      value={profileForm.display_name}
                      onChange={(e) => setProfileForm((p) => ({ ...p, display_name: e.target.value }))}
                    />
                  </div>
                  <div>
                    <FieldLabel>Display Name (Khmer)</FieldLabel>
                    <Input
                      value={profileForm.display_name_km}
                      onChange={(e) => setProfileForm((p) => ({ ...p, display_name_km: e.target.value }))}
                    />
                  </div>
                  <div>
                    <FieldLabel required>Default Time Zone</FieldLabel>
                    <Input
                      required
                      value={profileForm.default_zone}
                      onChange={(e) => setProfileForm((p) => ({ ...p, default_zone: e.target.value }))}
                    />
                  </div>
                  <div>
                    <FieldLabel required>KHR per 1 USD Rate Snapshot</FieldLabel>
                    <Input
                      type="number"
                      required
                      value={profileForm.exchange_rate_khr}
                      onChange={(e) => setProfileForm((p) => ({ ...p, exchange_rate_khr: e.target.value }))}
                    />
                  </div>
                  <div>
                    <FieldLabel required>Seat Hold TTL (Seconds)</FieldLabel>
                    <Input
                      type="number"
                      required
                      value={profileForm.hold_ttl_seconds}
                      onChange={(e) => setProfileForm((p) => ({ ...p, hold_ttl_seconds: e.target.value }))}
                    />
                  </div>
                  <div>
                    <FieldLabel>Service Tax Rate (%)</FieldLabel>
                    <Input
                      type="number"
                      value={profileForm.tax_rate_pct}
                      onChange={(e) => setProfileForm((p) => ({ ...p, tax_rate_pct: e.target.value }))}
                    />
                  </div>
                  <div>
                    <FieldLabel>Support Phone</FieldLabel>
                    <Input
                      value={profileForm.phone}
                      onChange={(e) => setProfileForm((p) => ({ ...p, phone: e.target.value }))}
                    />
                  </div>
                  <div>
                    <FieldLabel>Operations Email</FieldLabel>
                    <Input
                      value={profileForm.email}
                      onChange={(e) => setProfileForm((p) => ({ ...p, email: e.target.value }))}
                    />
                  </div>
                </div>

                <div className="rounded-xl border border-border bg-muted/30 p-4">
                  <PillSwitch
                    label="Enable Public & Counter Ticket Sales"
                    description="Disabling suspends new seat holds while preserving existing travel and boarding"
                    checked={profileForm.sales_enabled}
                    onChange={(v) => setProfileForm((p) => ({ ...p, sales_enabled: v }))}
                  />
                </div>

                <Button type="submit" variant="primary" disabled={saving}>
                  <Save className="h-4 w-4" />
                  {saving ? tr("Saving...") : tr("Save Configuration")}
                </Button>
              </form>
            </Section>
          )}

          {tab === "rbac" && <RbacMatrixPanel />}

          {tab === "users" && (
            <Section
              title="Operator Staff & Role Accounts"
              description="Manage accounts, 2FA status, and access activation"
              flush
              actions={
                <Button variant="primary" size="sm" onClick={() => router.push("/ops/staff")}>
                  {tr("Open Full Staff Module")}
                </Button>
              }
            >
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr>
                      <Th>Name</Th>
                      <Th>Email</Th>
                      <Th>Role</Th>
                      <Th>2FA</Th>
                      <Th>Status</Th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {staffList.map((s) => (
                      <tr key={s.id} className="hover:bg-card-hover">
                        <td className="khmer-safe px-4 py-3 font-semibold">{s.full_name}</td>
                        <td className="px-4 py-3 font-mono text-muted-fg">{s.email}</td>
                        <td className="px-4 py-3">
                          <Badge tone="primary">{s.role_code}</Badge>
                        </td>
                        <td className="px-4 py-3">
                          <Badge tone={s.totp_enabled ? "success" : "neutral"}>
                            {s.totp_enabled ? "Enabled" : "Optional"}
                          </Badge>
                        </td>
                        <td className="px-4 py-3">
                          <Badge tone={s.enabled ? "success" : "danger"} dot>
                            {s.enabled ? "Active" : "Disabled"}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Section>
          )}

          {tab === "stations" && (
            <div className="space-y-6">
              <Section
                title="Terminal Stations & Time Zones"
                flush
                actions={
                  <Button variant="outline" size="sm" onClick={() => router.push("/ops/stations")}>
                    {tr("Manage Stations")}
                  </Button>
                }
              >
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr>
                        <Th>Code</Th>
                        <Th>Terminal Name</Th>
                        <Th>Boarding Address</Th>
                        <Th>Time Zone</Th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {stations.map((st) => (
                        <tr key={st.id}>
                          <td className="px-4 py-3 font-mono font-bold text-primary">{st.code}</td>
                          <td className="khmer-safe px-4 py-3 font-semibold">{st.display_name}</td>
                          <td className="khmer-safe px-4 py-3 text-muted-fg">{st.boarding_address}</td>
                          <td className="px-4 py-3 font-mono">{st.zone}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Section>

              <Section
                title="Versioned Cancellation Policies"
                flush
                actions={
                  <Button variant="outline" size="sm" onClick={() => router.push("/ops/policies")}>
                    {tr("Manage Policies")}
                  </Button>
                }
              >
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr>
                        <Th>Version</Th>
                        <Th>Boarding Cutoff (Mins)</Th>
                        <Th>Penalty</Th>
                        <Th>Currency</Th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {policies.map((p) => (
                        <tr key={p.id}>
                          <td className="px-4 py-2.5 font-bold">v{p.version}</td>
                          <td className="px-4 py-2.5 tabular-nums">{p.cutoff_minutes}m</td>
                          <td className="px-4 py-2.5 font-semibold tabular-nums">${p.penalty}</td>
                          <td className="px-4 py-2.5 font-mono">{p.currency}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Section>
            </div>
          )}

          {tab === "notifications" && (
            <div className="space-y-6">
              <Section
                title="Telegram Group Activity & Log Alerts"
                description="Stream bookings, payments, boarding, disruptions, finance, and security events to your operations Telegram group"
                actions={
                  <Badge tone={telegramCfg?.configured ? "success" : "warning"} dot>
                    {telegramCfg?.configured ? tr("Live Bot Connected") : tr("Simulated Outbox")}
                  </Badge>
                }
              >
                <div className="grid gap-4 md:grid-cols-3">
                  <div className="rounded-xl border border-border bg-muted/40 p-3.5">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-muted-fg">
                      {tr("Target Group Chat ID")}
                    </div>
                    <div className="mt-1 font-mono text-sm font-bold text-fg">
                      {telegramCfg?.chat_id || tr("Not configured")}
                    </div>
                  </div>
                  <div className="rounded-xl border border-border bg-muted/40 p-3.5">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-muted-fg">
                      {tr("Forum Topic Thread")}
                    </div>
                    <div className="mt-1 font-mono text-sm font-bold text-fg">
                      {telegramCfg?.thread_id || tr("Main group chat")}
                    </div>
                  </div>
                  <div className="rounded-xl border border-border bg-muted/40 p-3.5">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-muted-fg">
                      {tr("Delivery Mode")}
                    </div>
                    <div className="mt-1 font-mono text-sm font-bold text-fg">
                      {telegramCfg?.mode || "simulated_outbox"}
                    </div>
                  </div>
                </div>

                <div className="mt-4">
                  <div className="mb-2 text-xs font-semibold text-muted-fg">{tr("Active Activity Categories")}</div>
                  <div className="flex flex-wrap gap-2">
                    {(telegramCfg?.all_events || ["bookings", "payments", "boarding", "disruptions", "finance", "security", "alerts"]).map(
                      (ev: string) => {
                        const active = (telegramCfg?.enabled_events || []).includes(ev);
                        return (
                          <Badge key={ev} tone={active ? "info" : "neutral"} dot={active}>
                            {ev.toUpperCase()}
                          </Badge>
                        );
                      }
                    )}
                  </div>
                </div>

                <div className="mt-4 flex flex-col gap-3 rounded-xl border border-border bg-muted/30 p-3.5 sm:flex-row sm:items-end">
                  <div className="flex-1">
                    <FieldLabel>Test Message Note</FieldLabel>
                    <Input
                      value={telegramTestNote}
                      onChange={(e) => setTelegramTestNote(e.target.value)}
                      placeholder={tr("Optional note to verify Telegram group delivery")}
                    />
                  </div>
                  <Button
                    type="button"
                    variant="primary"
                    size="sm"
                    disabled={sendingTelegram}
                    onClick={sendTelegramTest}
                  >
                    <Send className="h-3.5 w-3.5" />
                    {sendingTelegram ? tr("Sending...") : tr("Send Test to Telegram")}
                  </Button>
                </div>

                <p className="mt-3 text-xs text-muted-fg">
                  {tr("Configure TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, and optional TELEGRAM_THREAD_ID in your deployment .env file to enable live Telegram Bot API delivery.")}
                </p>
              </Section>

              <Section
                title="Facebook Messenger Webhook & Auto-Reply"
                description="Verify Meta webhooks, auto-reply live routes and fares, and escalate support requests to Customer Care"
                actions={
                  <Badge tone={facebookCfg?.configured ? "success" : "warning"} dot>
                    {facebookCfg?.configured ? tr("Live Webhook Connected") : tr("Simulated Outbox")}
                  </Badge>
                }
              >
                <div className="grid gap-4 md:grid-cols-3">
                  <div className="rounded-xl border border-border bg-muted/40 p-3.5">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-muted-fg">
                      {tr("Webhook Callback Path")}
                    </div>
                    <div className="mt-1 font-mono text-xs font-bold text-fg">
                      {facebookCfg?.webhook_path || "/api/v1/webhooks/facebook"}
                    </div>
                  </div>
                  <div className="rounded-xl border border-border bg-muted/40 p-3.5">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-muted-fg">
                      {tr("Graph API Version")}
                    </div>
                    <div className="mt-1 font-mono text-sm font-bold text-fg">
                      {facebookCfg?.graph_version || "v21.0"}
                    </div>
                  </div>
                  <div className="rounded-xl border border-border bg-muted/40 p-3.5">
                    <div className="text-[11px] font-semibold uppercase tracking-wide text-muted-fg">
                      {tr("Configured Secrets")}
                    </div>
                    <div className="mt-1 flex flex-wrap gap-1.5">
                      <Badge tone={facebookCfg?.has_app_secret ? "success" : "neutral"}>App Secret</Badge>
                      <Badge tone={facebookCfg?.has_verify_token ? "success" : "neutral"}>Verify Token</Badge>
                      <Badge tone={facebookCfg?.has_page_token ? "success" : "neutral"}>Page Token</Badge>
                    </div>
                  </div>
                </div>

                <div className="mt-4 flex flex-col gap-3 rounded-xl border border-border bg-muted/30 p-3.5 sm:flex-row sm:items-end">
                  <div className="flex-1">
                    <FieldLabel>Simulate Customer Messenger Inquiry</FieldLabel>
                    <Input
                      value={facebookTestMsg}
                      onChange={(e) => setFacebookTestMsg(e.target.value)}
                      placeholder={tr("Try: Phnom Penh to Siem Reap, my trips, or support")}
                    />
                  </div>
                  <Button
                    type="button"
                    variant="primary"
                    size="sm"
                    disabled={sendingFacebook}
                    onClick={sendFacebookTest}
                  >
                    <Send className="h-3.5 w-3.5" />
                    {sendingFacebook ? tr("Testing...") : tr("Test Facebook Webhook")}
                  </Button>
                </div>

                {facebookTestReply && (
                  <div className="mt-3 whitespace-pre-line rounded-xl border border-primary/25 bg-accent/60 p-3.5 text-xs text-fg">
                    {facebookTestReply}
                  </div>
                )}

                <p className="mt-3 text-xs text-muted-fg">
                  {tr("Configure FACEBOOK_APP_SECRET, FACEBOOK_VERIFY_TOKEN, and FACEBOOK_PAGE_ACCESS_TOKEN in .env, then subscribe your Meta App to messages on your public HTTPS webhook URL.")}
                </p>
              </Section>

              <Section
                title="Service & Disruption Message Outbox"
                description="Deduplicated notification outbox isolated from checkout confirmation"
                flush
                actions={
                  <Button variant="outline" size="sm" onClick={() => router.push("/ops/messages")}>
                    {tr("Open Outbox")}
                  </Button>
                }
              >
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr>
                        <Th>Purpose</Th>
                        <Th>Channel</Th>
                        <Th>State</Th>
                        <Th>Preview</Th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {messages.length === 0 ? (
                        <tr>
                          <td colSpan={4}>
                            <TableEmpty message="No messages queued" />
                          </td>
                        </tr>
                      ) : (
                        messages.map((m) => (
                          <tr key={m.id}>
                            <td className="px-4 py-2.5">
                              <Badge tone="info">{m.purpose_code}</Badge>
                            </td>
                            <td className="px-4 py-2.5 uppercase">{m.channel}</td>
                            <td className="px-4 py-2.5">
                              <Badge tone={statusToTone(m.delivery_state)} dot>
                                {trStatus(m.delivery_state)}
                              </Badge>
                            </td>
                            <td className="khmer-safe px-4 py-2.5 text-muted-fg">{m.body_preview}</td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </Section>
            </div>
          )}

          {tab === "fleet" && (
            <Section
              title="Fleet Coaches & Seating Layouts"
              flush
              actions={
                <Button variant="outline" size="sm" onClick={() => router.push("/ops/vehicles")}>
                  {tr("Manage Fleet")}
                </Button>
              }
            >
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr>
                      <Th>Fleet No</Th>
                      <Th>Registration</Th>
                      <Th>Capacity</Th>
                      <Th>Available</Th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {vehicles.map((v) => (
                      <tr key={v.id}>
                        <td className="px-4 py-2.5 font-mono font-bold text-primary">{v.fleet_no}</td>
                        <td className="px-4 py-2.5">{v.registration}</td>
                        <td className="px-4 py-2.5 tabular-nums">{v.capacity}</td>
                        <td className="px-4 py-2.5">
                          <Badge tone={v.available ? "success" : "danger"}>
                            {v.available ? "Available" : "Retired"}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Section>
          )}

          {tab === "tenants" && (
            <Section
              title="Tenant Operator Boundary"
              description="Database row-level isolation scopes records strictly by operator tenant"
              flush
            >
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr>
                      <Th>Operator Code</Th>
                      <Th>Display Name</Th>
                      <Th>Time Zone</Th>
                      <Th>Sales Enabled</Th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {operatorsList.map((op) => (
                      <tr key={op.id}>
                        <td className="px-4 py-3 font-mono font-bold text-primary">{op.operator_code}</td>
                        <td className="khmer-safe px-4 py-3 font-semibold">{op.display_name}</td>
                        <td className="px-4 py-3 font-mono">{op.default_zone}</td>
                        <td className="px-4 py-3">
                          <Badge tone={op.sales_enabled ? "success" : "danger"} dot>
                            {op.sales_enabled ? "Enabled" : "Suspended"}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Section>
          )}

          {tab === "system" && (
            <div className="space-y-6">
              <Section
                title="Infrastructure Integrations & Automated pg_backup"
                description="Live status of MinIO private storage, daily pg_dump sidecar, and tenant backup export"
                actions={
                  <div className="flex flex-wrap gap-2">
                    <Button variant="outline" size="sm" disabled={runningBackup} onClick={runFullBackupNow}>
                      <Database className="h-3.5 w-3.5" />
                      {runningBackup ? tr("Running Backup...") : tr("Run Full Backup Now")}
                    </Button>
                    <Button
                      variant="primary"
                      size="sm"
                      onClick={() => downloadFile("/system/backup/export", "obrs_tenant_snapshot.json.gz")}
                    >
                      <Download className="h-3.5 w-3.5" />
                      {tr("Export Tenant Snapshot (.gz)")}
                    </Button>
                  </div>
                }
              >
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {Object.entries(health?.integrations || {}).map(([name, info]: [string, any]) => (
                    <div key={name} className="rounded-xl border border-border bg-muted/20 p-4">
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-xs font-bold text-foreground">{name}</span>
                        <Badge tone="success" dot>
                          {info?.status || "healthy"}
                        </Badge>
                      </div>
                      <p className="mt-1.5 font-mono text-[11px] text-muted-fg">
                        {info?.latest_archive || info?.endpoint || info?.merchant || "Connected"}
                      </p>
                    </div>
                  ))}
                </div>
              </Section>

              <Section
                title="Full PostgreSQL Backup Archives (.dump.gz)"
                description="Daily automated and on-demand full database backups (MFA required to create or download)"
                flush
              >
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr>
                        <Th>Archive File</Th>
                        <Th>Size</Th>
                        <Th>Created</Th>
                        <Th>Action</Th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {backupsList.length === 0 ? (
                        <tr>
                          <td colSpan={4}>
                            <TableEmpty message="No .dump.gz archives found yet" />
                          </td>
                        </tr>
                      ) : (
                        backupsList.map((b) => (
                          <tr key={b.filename}>
                            <td className="px-4 py-2.5 font-mono font-semibold text-primary">{b.filename}</td>
                            <td className="px-4 py-2.5 tabular-nums text-muted-fg">
                              {(Number(b.size_bytes || 0) / 1024).toFixed(1)} KB
                            </td>
                            <td className="px-4 py-2.5 font-mono text-muted-fg">{b.modified_at}</td>
                            <td className="px-4 py-2.5">
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => downloadFile(`/system/backups/${b.filename}/download`, b.filename)}
                              >
                                <Download className="h-3.5 w-3.5" />
                                {tr("Download")}
                              </Button>
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </Section>

              <Section
                title="Document Verification & Temporary Download Links"
                description="Validates file signatures (.jpg, .png, .webp, .pdf) and issues 15-minute signed links"
              >
                <div className="space-y-3">
                  <label className="khmer-safe inline-flex cursor-pointer items-center gap-2 rounded-xl border border-primary/30 bg-accent px-4 py-2.5 text-xs font-semibold text-primary hover:opacity-90">
                    <Upload className="h-4 w-4" />
                    <span>{tr("Upload Evidence Document (.pdf / .png / .jpg)")}</span>
                    <input type="file" className="hidden" onChange={handleEvidenceUpload} />
                  </label>
                  {uploadResult && (
                    <div className="rounded-xl border border-border bg-muted/30 p-3 text-xs">
                      <p className="font-semibold text-foreground">
                        {uploadResult.filename} ({uploadResult.size_bytes} bytes)
                      </p>
                      <p className="mt-1 break-all font-mono text-[11px] text-primary">
                        {uploadResult.presigned_url}
                      </p>
                    </div>
                  )}
                </div>
              </Section>
            </div>
          )}

          {tab === "audit" && (
            <Section
              title="Security & Operational Audit Trail"
              description="Immutable operational and security activity log"
              flush
            >
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr>
                      <Th>Occurred At</Th>
                      <Th>Event</Th>
                      <Th>Actor</Th>
                      <Th>Target</Th>
                      <Th>Reason</Th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {audits.map((a) => (
                      <tr key={a.id} className="hover:bg-card-hover">
                        <td className="px-4 py-2.5 text-muted-fg tabular-nums">
                          {new Date(a.occurred_at).toLocaleString()}
                        </td>
                        <td className="px-4 py-2.5">
                          <Badge tone="info">{a.event_type}</Badge>
                        </td>
                        <td className="px-4 py-2.5 font-mono">{a.actor_ref}</td>
                        <td className="px-4 py-2.5 font-mono text-primary">{a.target_ref}</td>
                        <td className="khmer-safe px-4 py-2.5 text-muted-fg">{a.reason_text || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Section>
          )}
        </div>
      </div>
    </div>
  );
}
