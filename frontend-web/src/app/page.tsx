"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Armchair,
  ArrowRight,
  ArrowUp,
  Bus,
  Calendar,
  CheckCircle2,
  Clock,
  Droplets,
  Globe,
  Headphones,
  LogIn,
  Mail,
  MapPin,
  Menu,
  Moon,
  Navigation,
  Phone,
  ShieldCheck,
  Smartphone,
  Sun,
  Ticket,
  Usb,
  Users,
  Wind,
  X,
  Zap,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { LanguageFlagSwitcher } from "@/components/language-switcher";
import { Input, Select } from "@/components/ui";
import { apiFetch, formatMoney } from "@/lib/api";

interface FlashDeal {
  id: string;
  routeTitle: string;
  corridorBadge: string;
  timeLabel: string;
  applyPeriod: string;
  saleUsd: number;
  origUsd: number;
  originCode: string;
  destCode: string;
  serviceCode?: string;
  pickupDate?: string;
  tripId?: string;
  fromCallId?: string;
  toCallId?: string;
  availableSeats?: number;
}

const FALLBACK_FLASH_DEALS: FlashDeal[] = [
  {
    id: "deal-pp-sr-0730",
    routeTitle: "Phnom Penh to Siem Reap",
    corridorBadge: "PP → SR",
    timeLabel: "07:30",
    applyPeriod: "2026-12-01 – 2026-12-31",
    saleUsd: 12,
    origUsd: 15,
    originCode: "PP",
    destCode: "SR",
    availableSeats: 18,
  },
  {
    id: "deal-pp-shv-0800",
    routeTitle: "Phnom Penh to Sihanoukville",
    corridorBadge: "PP → SHV",
    timeLabel: "08:00",
    applyPeriod: "2026-12-01 – 2026-12-31",
    saleUsd: 11,
    origUsd: 14,
    originCode: "PP",
    destCode: "SHV",
    availableSeats: 22,
  },
  {
    id: "deal-pp-btb-0900",
    routeTitle: "Phnom Penh to Battambang",
    corridorBadge: "PP → BTB",
    timeLabel: "09:00",
    applyPeriod: "2026-12-01 – 2026-12-31",
    saleUsd: 10,
    origUsd: 13,
    originCode: "PP",
    destCode: "BTB",
    availableSeats: 14,
  },
  {
    id: "deal-pp-sr-1400",
    routeTitle: "Phnom Penh to Siem Reap (VIP)",
    corridorBadge: "PP → SR",
    timeLabel: "14:00",
    applyPeriod: "2026-12-01 – 2026-12-31",
    saleUsd: 13,
    origUsd: 16,
    originCode: "PP",
    destCode: "SR",
    availableSeats: 11,
  },
];

const WHY_TRAVEL_WITH_US = [
  {
    icon: ShieldCheck,
    title: "Passenger Insurance",
    desc: "Comprehensive domestic and cross-border passenger liability coverage included on every ticket.",
  },
  {
    icon: Armchair,
    title: "VIP Reclining Seats",
    desc: "Ergonomic cabin seating with extra legroom and quiet suspension for long-distance comfort.",
  },
  {
    icon: Ticket,
    title: "Instant KHQR & E-Ticket",
    desc: "Seamless USD and KHR checkout with HMAC-verified digital QR boarding passes.",
  },
  {
    icon: Navigation,
    title: "GPS Tracking System",
    desc: "Live fleet telemetry, speed monitoring, and real-time dispatch oversight on every route.",
  },
  {
    icon: Usb,
    title: "Power & USB Charger",
    desc: "Dedicated USB-A and USB-C fast charging ports available at every passenger seat.",
  },
  {
    icon: Wind,
    title: "Air Conditioned Fleet",
    desc: "Modern climate-controlled coaches inspected daily by certified in-house mechanics.",
  },
  {
    icon: Clock,
    title: "Reliable Daily Schedule",
    desc: "Punctual morning, afternoon, and night departures linking Cambodia's major terminals.",
  },
  {
    icon: Droplets,
    title: "Complimentary Water",
    desc: "Chilled bottled water and refreshing cold towel provided on every intercity journey.",
  },
  {
    icon: Headphones,
    title: "24/7 Customer Service",
    desc: "Responsive Khmer and English passenger support available around the clock.",
  },
];

const FEATURED_PHOTO_DESTINATIONS = [
  {
    name: "Siem Reap",
    tag: "Most Popular",
    subtitle: "Angkor Wat & Cultural Heritage",
    duration: "5h 30m",
    fromUsd: 12,
    image: "/images/dest-siem-reap.jpg",
    destCode: "SR",
  },
  {
    name: "Kampot",
    tag: "Scenic Escape",
    subtitle: "Riverside Sunsets & Bokor Views",
    duration: "3h 15m",
    fromUsd: 9,
    image: "/images/dest-kampot.jpg",
    destCode: "KPT",
  },
];

const QUICK_DESTINATIONS = [
  { name: "Sihanoukville", subtitle: "Expressway Direct · Coastal Piers", duration: "2h 45m", fromUsd: 11, destCode: "SHV" },
  { name: "Battambang", subtitle: "Colonial Riverfront & Countryside", duration: "4h 45m", fromUsd: 10, destCode: "BTB" },
  { name: "Poipet", subtitle: "Western Border Express Corridor", duration: "6h 15m", fromUsd: 14, destCode: "PPT" },
  { name: "Kampong Cham", subtitle: "Mekong Riverside Gateway", duration: "2h 30m", fromUsd: 7, destCode: "KPC" },
];

const DOMESTIC_ROUTES = [
  { label: "Phnom Penh → Siem Reap", origin: "PP", dest: "SR" },
  { label: "Phnom Penh → Sihanoukville", origin: "PP", dest: "SHV" },
  { label: "Phnom Penh → Battambang", origin: "PP", dest: "BTB" },
  { label: "Phnom Penh → Kampot", origin: "PP", dest: "KPT" },
  { label: "Siem Reap → Phnom Penh", origin: "SR", dest: "PP" },
  { label: "Battambang → Siem Reap", origin: "BTB", dest: "SR" },
  { label: "Sihanoukville → Phnom Penh", origin: "SHV", dest: "PP" },
  { label: "Phnom Penh → Poipet", origin: "PP", dest: "PPT" },
  { label: "Phnom Penh → Kampong Cham", origin: "PP", dest: "KPC" },
  { label: "Phnom Penh → Kratie", origin: "PP", dest: "KRT" },
  { label: "Phnom Penh → Mondulkiri", origin: "PP", dest: "MDK" },
  { label: "Phnom Penh → Ratanakiri", origin: "PP", dest: "RTK" },
];

const REGIONAL_ROUTES = [
  { label: "Phnom Penh → Ho Chi Minh City", origin: "PP", dest: "SR" },
  { label: "Phnom Penh → Bangkok", origin: "PP", dest: "BTB" },
  { label: "Siem Reap → Bangkok", origin: "SR", dest: "BTB" },
  { label: "Phnom Penh → Bavet Border", origin: "PP", dest: "SHV" },
  { label: "Phnom Penh → Pakse (Laos)", origin: "PP", dest: "SR" },
  { label: "Phnom Penh → Vientiane", origin: "PP", dest: "SR" },
  { label: "Siem Reap → Ho Chi Minh City", origin: "SR", dest: "PP" },
  { label: "Sihanoukville → Trat Border", origin: "SHV", dest: "PP" },
];

const PAYMENT_BADGES = ["KHQR", "ABA Pay", "Wing", "Visa", "Mastercard", "Cash Counter"];

// Clean deterministic 13x13 QR-style matrix for the boarding pass preview
const QR_MATRIX = [
  "1111101011111",
  "1000100110001",
  "1010101010101",
  "1000101110001",
  "1111100011111",
  "0000001000000",
  "1011011101101",
  "0100100010010",
  "1111101101011",
  "1000100110100",
  "1010101011011",
  "1000101100101",
  "1111101011011",
];

function RealisticQrGraphic() {
  return (
    <svg viewBox="0 0 130 130" className="h-24 w-24" aria-hidden="true">
      <rect width="130" height="130" fill="#FFFFFF" rx="6" />
      {QR_MATRIX.map((row, r) =>
        row.split("").map((cell, c) =>
          cell === "1" ? (
            <rect
              key={`${r}-${c}`}
              x={8 + c * 8.8}
              y={8 + r * 8.8}
              width="7.8"
              height="7.8"
              rx="1"
              fill="#0F172A"
            />
          ) : null
        )
      )}
    </svg>
  );
}

export default function PublicStorefrontPage() {
  const router = useRouter();
  const { authenticated, principalType, locale, setLocale, theme, setTheme, tr } = useAuth();

  const todayIso = new Date().toISOString().slice(0, 10);
  const tomorrowIso = new Date(Date.now() + 86400 * 1000).toISOString().slice(0, 10);
  const addDaysIso = (baseIso: string, days: number) => {
    const dt = new Date(`${baseIso}T00:00:00Z`);
    if (Number.isNaN(dt.getTime())) return tomorrowIso;
    dt.setUTCDate(dt.getUTCDate() + days);
    return dt.toISOString().slice(0, 10);
  };

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [stations, setStations] = useState<any[]>([]);
  const [tripType, setTripType] = useState<"oneway" | "roundtrip">("oneway");
  const [origin, setOrigin] = useState("PP");
  const [destination, setDestination] = useState("SR");
  const [date, setDate] = useState(tomorrowIso);
  const [returnDate, setReturnDate] = useState("");
  const [travelers, setTravelers] = useState("1");
  const [flashDeals, setFlashDeals] = useState<FlashDeal[]>(FALLBACK_FLASH_DEALS);
  const [showScrollTop, setShowScrollTop] = useState(false);

  useEffect(() => {
    apiFetch("/public/stations", { skipAuth: true })
      .then((res) => {
        const list = res.items || [];
        if (list.length > 0) setStations(list);
      })
      .catch(() => {});

    apiFetch(`/trips/search?origin=PP&destination=SR&date=${tomorrowIso}&travelers=1`, { skipAuth: true })
      .then((res) => {
        const items: any[] = res.items || [];
        if (items.length > 0) {
          const liveDeals: FlashDeal[] = items.slice(0, 4).map((t, idx) => {
            const salePrice = Number(t.starting_fare || t.base_fare_usd || 12);
            const origPrice = Math.round((salePrice + 3) * 100) / 100;
            const depTime = t.revised_boarding_local_time || t.boarding_local_time || "08:00";
            const fromCode = t.from_station_code || "PP";
            const toCode = t.to_station_code || "SR";
            return {
              id: `${t.trip_id}-${idx}`,
              routeTitle: t.route_name || "Phnom Penh to Siem Reap",
              corridorBadge: `${fromCode} → ${toCode}`,
              timeLabel: depTime,
              applyPeriod: `${t.pickup_local_date || tomorrowIso} – 2026-12-31`,
              saleUsd: salePrice,
              origUsd: origPrice,
              originCode: fromCode,
              destCode: toCode,
              serviceCode: t.service_code || "T01",
              pickupDate: t.pickup_local_date || tomorrowIso,
              tripId: t.trip_id,
              fromCallId: t.from_call_id,
              toCallId: t.to_call_id,
              availableSeats: t.available_seats,
            };
          });
          if (liveDeals.length >= 4) {
            setFlashDeals(liveDeals);
          } else {
            setFlashDeals([...liveDeals, ...FALLBACK_FLASH_DEALS.slice(liveDeals.length)]);
          }
        }
      })
      .catch(() => {});
  }, [tomorrowIso]);

  useEffect(() => {
    const onScroll = () => setShowScrollTop(window.scrollY > 360);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  // Concise station labels so dropdown triggers never awkwardly truncate on desktop
  const stationOptions =
    stations.length > 0
      ? stations.map((s) => {
          const rawName = locale === "km" && s.display_name_km ? s.display_name_km : s.display_name;
          const cleanName = rawName.replace(/\s+(Central|Angkor|Express|Bus|Riverside|Coastal)?\s*(Terminal|Station)$/i, "").trim();
          const localizedName = locale === "km" ? cleanName : tr(cleanName);
          return {
            value: s.code,
            label: `${localizedName} (${s.code})`,
          };
        })
      : [
          { value: "PP", label: "Phnom Penh (PP)" },
          { value: "SR", label: "Siem Reap (SR)" },
          { value: "BTB", label: "Battambang (BTB)" },
          { value: "SHV", label: "Sihanoukville (SHV)" },
        ];

  const handleHeroSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const qs = new URLSearchParams({ origin, destination, date, travelers });
    if (returnDate) qs.set("return_date", returnDate);
    router.push(`/search?${qs.toString()}`);
  };

  const navigateRoute = (orig: string, dest: string) => {
    const qs = new URLSearchParams({ origin: orig, destination: dest, date, travelers });
    if (returnDate) qs.set("return_date", returnDate);
    router.push(`/search?${qs.toString()}`);
  };

  const handleBookDeal = (deal: FlashDeal) => {
    if (deal.tripId && deal.fromCallId && deal.toCallId) {
      const qs = new URLSearchParams({
        trip_id: deal.tripId,
        from_call_id: deal.fromCallId,
        to_call_id: deal.toCallId,
        pax: travelers,
        date: deal.pickupDate || date,
        svc: deal.serviceCode || "T01",
        orig: deal.originCode,
        dest: deal.destCode,
      });
      router.push(`/seats?${qs.toString()}`);
      return;
    }
    navigateRoute(deal.originCode, deal.destCode);
  };

  const platformHref = authenticated ? "/my-trips" : "/login";
  const platformCtaLabel = authenticated ? tr("My Trips") : tr("Sign in Account");

  return (
    <div className="min-h-screen overflow-x-hidden bg-background text-foreground">
      {/* 1. Clean Sticky Single-Line Navigation Bar */}
      <header className="sticky top-0 z-40 border-b border-border/80 bg-card/95 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl flex-nowrap items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
          <Link href="/" className="flex shrink-0 items-center gap-2.5 whitespace-nowrap">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#0F172A] text-white shadow-xs dark:bg-[#EA580C]">
              <Bus className="h-5 w-5 text-[#F97316] dark:text-white" />
            </div>
            <span className="khmer-safe whitespace-nowrap text-[15px] font-extrabold text-foreground">
              {tr("ICT BMC Express")}
            </span>
          </Link>

          <nav className="hidden flex-nowrap items-center gap-4 text-[13px] font-semibold text-muted-fg lg:flex xl:gap-6">
            <a href="#flash-sale" className="khmer-safe whitespace-nowrap py-1 transition-colors hover:text-foreground">
              {tr("Flash Sale")}
            </a>
            <a href="#why-choose-us" className="khmer-safe whitespace-nowrap py-1 transition-colors hover:text-foreground">
              {tr("Services")}
            </a>
            <a href="#destinations" className="khmer-safe whitespace-nowrap py-1 transition-colors hover:text-foreground">
              {tr("Destinations")}
            </a>
            <a href="#routes" className="khmer-safe whitespace-nowrap py-1 transition-colors hover:text-foreground">
              {tr("Routes")}
            </a>
            <Link href="/my-trips" className="khmer-safe whitespace-nowrap py-1 transition-colors hover:text-foreground">
              {tr("Manage Booking")}
            </Link>
            <Link href="/ticket" className="khmer-safe whitespace-nowrap py-1 transition-colors hover:text-foreground">
              {tr("Mobile Ticket")}
            </Link>
          </nav>

          <div className="flex shrink-0 flex-nowrap items-center gap-2">
            <LanguageFlagSwitcher />

            <button
              type="button"
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              aria-label={tr("Toggle Theme")}
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-border bg-card text-foreground transition-colors hover:bg-muted"
            >
              {theme === "dark" ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4 text-slate-600" />}
            </button>

            <Link
              href={platformHref}
              className="khmer-safe hidden h-9 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg bg-[#EA580C] px-3.5 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-[#C2410C] sm:inline-flex"
            >
              <LogIn className="h-3.5 w-3.5 shrink-0" />
              <span className="whitespace-nowrap">{platformCtaLabel}</span>
            </Link>

            <button
              type="button"
              onClick={() => setMobileMenuOpen((v) => !v)}
              aria-label={tr("Toggle Menu")}
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-border bg-card text-foreground lg:hidden"
            >
              {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </div>

        {mobileMenuOpen && (
          <div className="border-t border-border bg-card px-4 py-4 lg:hidden">
            <div className="flex flex-col space-y-1.5 text-sm font-medium">
              <a href="#flash-sale" onClick={() => setMobileMenuOpen(false)} className="khmer-safe rounded-lg px-3 py-2 hover:bg-muted">
                {tr("Flash Sale")}
              </a>
              <a href="#why-choose-us" onClick={() => setMobileMenuOpen(false)} className="khmer-safe rounded-lg px-3 py-2 hover:bg-muted">
                {tr("Why Travel With Us")}
              </a>
              <a href="#destinations" onClick={() => setMobileMenuOpen(false)} className="khmer-safe rounded-lg px-3 py-2 hover:bg-muted">
                {tr("Destinations")}
              </a>
              <a href="#routes" onClick={() => setMobileMenuOpen(false)} className="khmer-safe rounded-lg px-3 py-2 hover:bg-muted">
                {tr("Routes")}
              </a>
              <Link href="/my-trips" onClick={() => setMobileMenuOpen(false)} className="khmer-safe rounded-lg px-3 py-2 hover:bg-muted">
                {tr("Manage Booking")}
              </Link>
              <Link href="/ticket" onClick={() => setMobileMenuOpen(false)} className="khmer-safe rounded-lg px-3 py-2 hover:bg-muted">
                {tr("Mobile Ticket")}
              </Link>
              <Link
                href={platformHref}
                onClick={() => setMobileMenuOpen(false)}
                className="khmer-safe mt-2 inline-flex items-center justify-center gap-2 rounded-lg bg-[#EA580C] px-4 py-2.5 text-sm font-semibold text-white"
              >
                <LogIn className="h-4 w-4" />
                {platformCtaLabel}
              </Link>
            </div>
          </div>
        )}
      </header>

      {/* 2. Photographic Editorial Hero & Floating Booking Widget */}
      <section className="relative">
        <div className="relative w-full overflow-hidden bg-[#0B132B]">
          <img
            src="/images/dest-siem-reap.jpg"
            alt={tr("Cambodia Intercity Express Travel")}
            className="absolute inset-0 h-full w-full object-cover object-center opacity-55"
          />
          <div className="absolute inset-0 bg-gradient-to-r from-[#0B132B]/95 via-[#0F1B3D]/80 to-[#0B132B]/55" />
          <div className="absolute inset-0 bg-gradient-to-t from-[#0B132B]/85 via-transparent to-[#0B132B]/30" />

          <div className="relative z-10 mx-auto flex min-h-[390px] max-w-7xl flex-col justify-center px-4 pt-12 pb-24 sm:min-h-[420px] sm:px-6 sm:pt-14 sm:pb-28 lg:px-8">
            <div className="max-w-2xl">
              <div className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3.5 py-1.5 text-xs font-medium text-white/95 backdrop-blur-md">
                <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-[#F97316]" />
                <span className="khmer-safe">{tr("Cambodia's Trusted Intercity Bus Network")}</span>
              </div>
              <h1
                className={`khmer-safe mt-4 font-bold text-white ${
                  locale === "km"
                    ? "text-2xl sm:text-3xl lg:text-[36px]"
                    : "text-3xl tracking-tight sm:text-4xl lg:text-[44px] lg:leading-[1.15]"
                }`}
              >
                {tr("Travel Across Cambodia in Comfort & Safety")}
              </h1>
              <p className="khmer-safe mt-3 max-w-xl text-sm leading-relaxed text-slate-200 sm:text-base">
                {tr("Instant seat selection, real-time schedules, KHQR & card payments, and digital QR boarding passes.")}
              </p>

              {/* Subtle Trust Highlights */}
              <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs font-medium text-slate-200">
                <span className="khmer-safe inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#FB923C]" />
                  {tr("Instant QR Boarding Pass")}
                </span>
                <span className="khmer-safe inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#FB923C]" />
                  {tr("USD & KHR Dual Currency")}
                </span>
                <span className="khmer-safe inline-flex items-center gap-1.5">
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#FB923C]" />
                  {tr("24/7 Passenger Support")}
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* Floating Booking Search Card */}
        <div className="relative z-20 mx-auto -mt-14 max-w-6xl px-4 sm:px-6 lg:px-8">
          <form
            onSubmit={handleHeroSearch}
            className="rounded-2xl border border-border bg-card p-4 shadow-xl shadow-slate-950/10 sm:p-5"
          >
            {/* Trip Type Toggle & Travelers Strip */}
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-border/70 pb-3.5">
              <div className="inline-flex rounded-xl bg-muted p-1">
                <button
                  type="button"
                  onClick={() => {
                    setTripType("oneway");
                    setReturnDate("");
                  }}
                  className={`khmer-safe rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-all ${
                    tripType === "oneway"
                      ? "bg-card text-foreground shadow-2xs"
                      : "text-muted-fg hover:text-foreground"
                  }`}
                >
                  {tr("One-Way")}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setTripType("roundtrip");
                    if (!returnDate || returnDate < date) {
                      setReturnDate(addDaysIso(date, 2));
                    }
                  }}
                  className={`khmer-safe rounded-lg px-3.5 py-1.5 text-xs font-semibold transition-all ${
                    tripType === "roundtrip"
                      ? "bg-card text-foreground shadow-2xs"
                      : "text-muted-fg hover:text-foreground"
                  }`}
                >
                  {tr("Round-Trip")}
                </button>
              </div>

              <div className="flex items-center gap-2">
                <span className="khmer-safe flex items-center gap-1.5 whitespace-nowrap text-xs font-semibold text-muted-fg">
                  <Users className="h-3.5 w-3.5 shrink-0 text-[#EA580C]" />
                  {tr("Travelers")}
                </span>
                <div className="min-w-[155px]">
                  <Select
                    compact
                    value={travelers}
                    onChange={setTravelers}
                    options={[
                      { value: "1", label: "1 Traveler" },
                      { value: "2", label: "2 Travelers" },
                      { value: "3", label: "3 Travelers" },
                      { value: "4", label: "4 Travelers" },
                      { value: "5", label: "5 Travelers" },
                    ]}
                  />
                </div>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-12">
              <div className="flex flex-col justify-end lg:col-span-3">
                <span className="khmer-safe mb-1.5 flex items-center gap-1.5 whitespace-nowrap text-xs font-semibold text-muted-fg">
                  <Navigation className="h-3.5 w-3.5 shrink-0 text-[#EA580C]" />
                  {tr("Departing From")}
                </span>
                <Select value={origin} onChange={setOrigin} options={stationOptions} searchable />
              </div>

              <div className="flex flex-col justify-end lg:col-span-3">
                <span className="khmer-safe mb-1.5 flex items-center gap-1.5 whitespace-nowrap text-xs font-semibold text-muted-fg">
                  <MapPin className="h-3.5 w-3.5 shrink-0 text-[#EA580C]" />
                  {tr("Going To")}
                </span>
                <Select value={destination} onChange={setDestination} options={stationOptions} searchable />
              </div>

              <div className="flex flex-col justify-end lg:col-span-2">
                <span className="khmer-safe mb-1.5 flex items-center gap-1.5 whitespace-nowrap text-xs font-semibold text-muted-fg">
                  <Calendar className="h-3.5 w-3.5 shrink-0 text-[#EA580C]" />
                  {tr("Departure Date")}
                </span>
                <Input
                  type="date"
                  required
                  min={todayIso}
                  value={date}
                  onChange={(e) => {
                    const nextStart = e.target.value;
                    setDate(nextStart);
                    if (returnDate && nextStart && returnDate < nextStart) {
                      setReturnDate(nextStart);
                    }
                  }}
                />
              </div>

              <div className="flex flex-col justify-end lg:col-span-2">
                <div className="mb-1.5 flex items-center justify-between gap-1">
                  <span className="khmer-safe flex items-center gap-1.5 truncate text-xs font-semibold text-muted-fg">
                    <Calendar className="h-3.5 w-3.5 shrink-0 text-[#EA580C]" />
                    <span className="truncate">{tr("Return Date")}</span>
                  </span>
                  {returnDate && (
                    <button
                      type="button"
                      onClick={() => {
                        setReturnDate("");
                        setTripType("oneway");
                      }}
                      className="khmer-safe shrink-0 text-[11px] font-medium text-muted-fg hover:text-[#EA580C]"
                    >
                      {tr("Clear")}
                    </button>
                  )}
                </div>
                <Input
                  type="date"
                  min={date || todayIso}
                  value={returnDate}
                  required={tripType === "roundtrip"}
                  onChange={(e) => {
                    const val = e.target.value;
                    setReturnDate(val);
                    setTripType(val ? "roundtrip" : "oneway");
                  }}
                />
              </div>

              <div className="flex flex-col justify-end lg:col-span-2">
                <button
                  type="submit"
                  className="khmer-safe inline-flex min-h-[42px] w-full items-center justify-center gap-2 whitespace-nowrap rounded-xl bg-[#EA580C] px-4 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-[#C2410C]"
                >
                  {tr("Find Now")}
                  <ArrowRight className="h-4 w-4 shrink-0" />
                </button>
              </div>
            </div>
          </form>
        </div>
      </section>

      {/* 3. Flash Sale Section */}
      <section id="flash-sale" className="mx-auto max-w-7xl px-4 pt-12 pb-12 sm:px-6 lg:px-8">
        <div className="flex items-end justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="khmer-safe text-2xl font-bold tracking-tight text-foreground">
                {tr("Flash Sale")}
              </h2>
              <span className="inline-flex h-6 w-6 items-center justify-center rounded-md bg-[#EA580C]/10 text-[#EA580C]">
                <Zap className="h-3.5 w-3.5 fill-current" />
              </span>
            </div>
            <p className="khmer-safe mt-1 text-sm text-muted-fg">
              {tr("Limited promotional fares on daily express departures.")}
            </p>
          </div>
          <Link
            href="/search"
            className="khmer-safe inline-flex items-center gap-1 text-sm font-semibold text-[#EA580C] hover:text-[#C2410C]"
          >
            {tr("See More")}
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>

        <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {flashDeals.map((deal) => (
            <div
              key={deal.id}
              className="flex flex-col justify-between rounded-2xl border border-border bg-card p-5 shadow-2xs transition-all hover:border-[#EA580C]/50 hover:shadow-md"
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="rounded-md bg-muted px-2 py-0.5 font-mono text-[11px] font-bold text-foreground">
                    {deal.corridorBadge}
                  </span>
                  <span className="inline-flex items-center gap-1 text-xs font-semibold text-muted-fg tabular-nums">
                    <Clock className="h-3.5 w-3.5 text-[#EA580C]" />
                    {deal.timeLabel}
                  </span>
                </div>

                <h3 className="khmer-safe mt-3 text-[15px] font-bold leading-snug text-foreground">
                  {tr(deal.routeTitle)}
                </h3>
                <p className="khmer-safe mt-1.5 text-xs text-muted-fg">
                  {tr("Apply Period")}: <span className="font-mono">{deal.applyPeriod}</span>
                </p>

                <div className="mt-4 flex items-baseline gap-2 border-t border-border/70 pt-3.5">
                  <span className="text-xl font-bold text-[#EA580C] tabular-nums">
                    {formatMoney(deal.saleUsd, "USD")}
                  </span>
                  <span className="text-xs font-medium text-muted-fg line-through tabular-nums">
                    {formatMoney(deal.origUsd, "USD")}
                  </span>
                  <span className="ml-auto text-xs font-medium text-muted-fg tabular-nums">
                    ៛{Math.round(deal.saleUsd * 4000).toLocaleString("en-US")}
                  </span>
                </div>
              </div>

              <button
                type="button"
                onClick={() => handleBookDeal(deal)}
                className="khmer-safe mt-4 w-full rounded-xl border border-[#EA580C] bg-transparent py-2 text-sm font-semibold text-[#EA580C] transition-colors hover:bg-[#EA580C] hover:text-white"
              >
                {tr("Book Now")}
              </button>
            </div>
          ))}
        </div>
      </section>

      {/* 4. Why Travel With Us Section */}
      <section id="why-choose-us" className="border-y border-border/70 bg-muted/35 py-14">
        <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
          <div className="mx-auto max-w-2xl text-center">
            <h2 className="khmer-safe text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
              {tr("Why Travel With Us")}
            </h2>
            <p className="khmer-safe mt-2 text-sm text-muted-fg sm:text-base">
              {tr("Our schedule covers all major destinations across Cambodia with reliable express connections to neighboring countries.")}
            </p>
          </div>

          <div className="mt-10 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {WHY_TRAVEL_WITH_US.map((item) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.title}
                  className="flex items-start gap-4 rounded-2xl border border-border bg-card p-5 shadow-2xs transition-colors hover:border-[#EA580C]/40"
                >
                  <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#EA580C]/10 text-[#EA580C]">
                    <Icon className="h-5 w-5" />
                  </div>
                  <div className="min-w-0">
                    <h3 className="khmer-safe text-sm font-bold text-foreground">{tr(item.title)}</h3>
                    <p className="khmer-safe mt-1 text-xs leading-relaxed text-muted-fg">{tr(item.desc)}</p>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* 5. Refined Dark-Navy Digital Boarding Banner */}
      <section className="mx-auto max-w-7xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="relative overflow-hidden rounded-3xl bg-[#0F172A] px-6 py-10 text-white shadow-xl sm:px-10 lg:px-14 lg:py-12">
          <div className="pointer-events-none absolute -top-24 -right-24 h-72 w-72 rounded-full bg-[#EA580C]/25 blur-3xl" />
          <div className="pointer-events-none absolute -bottom-24 -left-24 h-72 w-72 rounded-full bg-blue-600/20 blur-3xl" />

          <div className="relative grid grid-cols-1 items-center gap-10 lg:grid-cols-12">
            {/* Left: Copy & High-Contrast CTAs */}
            <div className="space-y-4 lg:col-span-7">
              <span className="khmer-safe inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-xs font-semibold text-orange-300">
                <Smartphone className="h-3.5 w-3.5" />
                {tr("Paperless Express Experience")}
              </span>
              <h2 className="khmer-safe text-2xl font-bold tracking-tight text-white sm:text-3xl lg:text-4xl">
                {tr("ICT BMC Express Digital Boarding")}
              </h2>
              <p className="khmer-safe max-w-xl text-sm leading-relaxed text-slate-300 sm:text-base">
                {tr("Book seats in seconds, manage your itinerary, or scan your HMAC-verified QR ticket directly at the boarding gate—no paper printing required.")}
              </p>

              <div className="flex flex-wrap items-center gap-3 pt-2">
                <Link
                  href="/search"
                  className="khmer-safe inline-flex items-center gap-2 rounded-xl bg-[#EA580C] px-5 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-[#C2410C]"
                >
                  {tr("Book Online Now")}
                  <ArrowRight className="h-4 w-4" />
                </Link>
                <Link
                  href="/ticket"
                  className="khmer-safe inline-flex items-center gap-2 rounded-xl border border-white/25 bg-white/10 px-5 py-3 text-sm font-semibold text-white transition-colors hover:bg-white/20"
                >
                  <Ticket className="h-4 w-4" />
                  {tr("Open Mobile Ticket")}
                </Link>
              </div>
            </div>

            {/* Right: Crisp Boarding Pass Card with Realistic QR Matrix */}
            <div className="flex justify-center lg:col-span-5 lg:justify-end">
              <div className="w-full max-w-sm rounded-2xl border border-white/15 bg-white p-5 text-slate-900 shadow-2xl">
                <div className="flex items-center justify-between border-b border-slate-100 pb-3">
                  <div className="flex items-center gap-2">
                    <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#0F172A] text-[#F97316]">
                      <Bus className="h-4 w-4" />
                    </div>
                    <div>
                      <p className="khmer-safe text-xs font-bold text-slate-900">{tr("ICT BMC Express")}</p>
                      <p className="khmer-safe text-[10px] font-medium text-slate-500">{tr("E-Boarding Pass")}</p>
                    </div>
                  </div>
                  <span className="khmer-safe rounded-full bg-emerald-50 px-2.5 py-0.5 text-[10px] font-bold text-emerald-700">
                    {tr("VERIFIED")}
                  </span>
                </div>

                <div className="mt-4 flex items-center justify-between gap-4">
                  <div className="space-y-2.5">
                    <div>
                      <p className="khmer-safe text-[10px] font-semibold uppercase tracking-wider text-slate-400">{tr("Corridor")}</p>
                      <p className="text-base font-extrabold text-slate-900">PP → SR</p>
                      <p className="khmer-safe text-xs text-slate-500">{tr("Phnom Penh to Siem Reap")}</p>
                    </div>
                    <div className="flex items-center gap-4 text-xs">
                      <div>
                        <p className="khmer-safe text-[10px] font-semibold uppercase text-slate-400">{tr("Seat")}</p>
                        <p className="font-bold text-slate-900">2A · VIP</p>
                      </div>
                      <div>
                        <p className="khmer-safe text-[10px] font-semibold uppercase text-slate-400">{tr("Departure")}</p>
                        <p className="font-bold text-slate-900 tabular-nums">07:30</p>
                      </div>
                    </div>
                    <p className="font-mono text-[11px] font-semibold text-[#EA580C]">PNR: OBRS-2026-8841</p>
                  </div>

                  <div className="shrink-0 rounded-xl border border-slate-200 bg-slate-50 p-1.5">
                    <RealisticQrGraphic />
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 6. Explore Trending Destinations (100% Photographic + Crisp Metadata Cards) */}
      <section id="destinations" className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
        <div>
          <h2 className="khmer-safe text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
            {tr("Explore Trending Places")}
          </h2>
          <p className="khmer-safe mt-1 text-sm text-muted-fg">
            {tr("Click any destination to view live departures and available seats.")}
          </p>
        </div>

        {/* Featured 2-column Photography Showcase */}
        <div className="mt-6 grid grid-cols-1 gap-5 md:grid-cols-2">
          {FEATURED_PHOTO_DESTINATIONS.map((dest) => (
            <button
              key={dest.name}
              type="button"
              onClick={() => navigateRoute("PP", dest.destCode)}
              className="group relative h-72 overflow-hidden rounded-2xl border border-border text-left shadow-sm transition-all hover:shadow-lg"
            >
              <img
                src={dest.image}
                alt={dest.name}
                className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
              />
              {/* Strong bottom-and-top gradient scrim for guaranteed crisp text contrast */}
              <div className="absolute inset-0 bg-gradient-to-t from-slate-950/90 via-slate-950/30 to-slate-950/45" />

              <div className="absolute top-4 left-4">
                <span className="khmer-safe rounded-full bg-white/15 px-3 py-1 text-xs font-semibold text-white backdrop-blur-md">
                  {tr(dest.tag)}
                </span>
              </div>

              <div className="absolute inset-x-5 bottom-5 flex items-end justify-between gap-4">
                <div>
                  <h3 className="khmer-safe text-2xl font-bold text-white">{tr(dest.name)}</h3>
                  <p className="khmer-safe mt-0.5 text-xs font-medium text-slate-200">{tr(dest.subtitle)}</p>
                  <p className="mt-2 text-xs font-semibold text-orange-300 tabular-nums">
                    {dest.duration} · {tr("From")} {formatMoney(dest.fromUsd, "USD")}
                  </p>
                </div>
                <span className="khmer-safe inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-white px-3.5 py-2 text-xs font-bold text-slate-900 shadow-sm transition-transform group-hover:translate-x-0.5">
                  {tr("View Departures")}
                  <ArrowRight className="h-3.5 w-3.5 text-[#EA580C]" />
                </span>
              </div>
            </button>
          ))}
        </div>

        {/* Secondary 4-column Clean Destination Cards (No Clip-Art) */}
        <div className="mt-5 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {QUICK_DESTINATIONS.map((dest) => (
            <button
              key={dest.name}
              type="button"
              onClick={() => navigateRoute("PP", dest.destCode)}
              className="group flex flex-col justify-between rounded-2xl border border-border bg-card p-5 text-left shadow-2xs transition-all hover:border-[#EA580C]/50 hover:shadow-md"
            >
              <div>
                <div className="flex items-center justify-between">
                  <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-[#EA580C]/10 text-[#EA580C]">
                    <MapPin className="h-4 w-4" />
                  </span>
                  <span className="font-mono text-xs font-semibold text-muted-fg">{dest.duration}</span>
                </div>
                <h3 className="khmer-safe mt-3 text-base font-bold text-foreground group-hover:text-[#EA580C]">
                  {tr(dest.name)}
                </h3>
                <p className="khmer-safe mt-1 text-xs text-muted-fg">{tr(dest.subtitle)}</p>
              </div>
              <div className="mt-4 flex items-center justify-between border-t border-border/70 pt-3 text-xs font-semibold">
                <span className="text-foreground tabular-nums">
                  {tr("From")} <span className="text-[#EA580C]">{formatMoney(dest.fromUsd, "USD")}</span>
                </span>
                <ArrowRight className="h-3.5 w-3.5 text-muted-fg transition-transform group-hover:translate-x-0.5 group-hover:text-[#EA580C]" />
              </div>
            </button>
          ))}
        </div>
      </section>

      {/* 7. Route Directory Grids */}
      <section id="routes" className="mx-auto max-w-7xl space-y-10 px-4 py-12 sm:px-6 lg:px-8">
        <div>
          <h2 className="khmer-safe text-xl font-bold text-foreground sm:text-2xl">
            {tr("Domestic Routes — Cambodia")}
          </h2>
          <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {DOMESTIC_ROUTES.map((r) => (
              <button
                key={r.label}
                type="button"
                onClick={() => navigateRoute(r.origin, r.dest)}
                className="khmer-safe flex items-center justify-between rounded-xl border border-border bg-card px-4 py-3 text-left text-sm font-medium text-foreground transition-colors hover:border-[#EA580C]/50 hover:text-[#EA580C]"
              >
                <span>{tr(r.label)}</span>
                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-muted-fg" />
              </button>
            ))}
          </div>
        </div>

        <div>
          <h2 className="khmer-safe text-xl font-bold text-foreground sm:text-2xl">
            {tr("Regional & Cross-Border Routes")}
          </h2>
          <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {REGIONAL_ROUTES.map((r) => (
              <button
                key={r.label}
                type="button"
                onClick={() => navigateRoute(r.origin, r.dest)}
                className="khmer-safe flex items-center justify-between rounded-xl border border-border bg-card px-4 py-3 text-left text-sm font-medium text-foreground transition-colors hover:border-[#EA580C]/50 hover:text-[#EA580C]"
              >
                <span>{tr(r.label)}</span>
                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-muted-fg" />
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* 8. Clean Enterprise Footer & Copyright Bar */}
      <footer className="mt-6 border-t border-border bg-muted/40 text-foreground">
        <div className="mx-auto grid max-w-7xl grid-cols-1 gap-10 px-4 py-12 sm:px-6 lg:grid-cols-12 lg:px-8">
          <div className="space-y-3 lg:col-span-5">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0F172A] text-[#F97316] dark:bg-[#EA580C] dark:text-white">
                <Bus className="h-5 w-5" />
              </div>
              <span className="khmer-safe text-base font-bold text-foreground">
                {tr("ICT BMC Express")}
              </span>
            </div>
            <p className="khmer-safe max-w-sm text-sm leading-relaxed text-muted-fg">
              {tr("Enterprise Online Bus Reservation & Intercity Express Platform across Cambodia.")}
            </p>
            <div className="space-y-1.5 pt-1 text-sm">
              <p className="flex items-center gap-2 text-muted-fg">
                <Mail className="h-4 w-4 text-[#EA580C]" />
                <span className="khmer-safe">{tr("Email address")}:</span>
                <a href="mailto:support@obrs.kh" className="font-semibold text-foreground hover:text-[#EA580C]">
                  support@obrs.kh
                </a>
              </p>
              <p className="flex items-center gap-2 text-muted-fg">
                <Phone className="h-4 w-4 text-[#EA580C]" />
                <span className="khmer-safe">{tr("Phone number")}:</span>
                <span className="font-semibold text-foreground tabular-nums">(+855) 23 911 911</span>
              </p>
            </div>
          </div>

          <div className="space-y-3 lg:col-span-3">
            <h3 className="khmer-safe text-xs font-bold uppercase tracking-wider text-muted-fg">
              {tr("Platform Access")}
            </h3>
            <ul className="space-y-2 text-sm">
              <li>
                <Link href="/search" className="khmer-safe text-foreground/85 hover:text-[#EA580C]">
                  {tr("Find a Bus")}
                </Link>
              </li>
              <li>
                <Link href="/my-trips" className="khmer-safe text-foreground/85 hover:text-[#EA580C]">
                  {tr("Manage Booking")}
                </Link>
              </li>
              <li>
                <Link href="/ticket" className="khmer-safe text-foreground/85 hover:text-[#EA580C]">
                  {tr("Mobile Ticket")}
                </Link>
              </li>
              <li>
                <Link href="/account" className="khmer-safe font-semibold text-[#EA580C] hover:underline">
                  {tr("Passenger Account")}
                </Link>
              </li>
            </ul>
          </div>

          <div className="space-y-3 lg:col-span-4">
            <h3 className="khmer-safe text-xs font-bold uppercase tracking-wider text-muted-fg">
              {tr("We Accept")}
            </h3>
            {/* Clean balanced 3x2 grid — zero orphan badges */}
            <div className="grid grid-cols-3 gap-2">
              {PAYMENT_BADGES.map((p) => (
                <span
                  key={p}
                  className="khmer-safe flex items-center justify-center rounded-lg border border-border bg-card px-2.5 py-2 text-xs font-semibold text-foreground shadow-2xs"
                >
                  {tr(p)}
                </span>
              ))}
            </div>
          </div>
        </div>

        <div className="border-t border-border/80 bg-card/70">
          <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-2 px-4 py-4 text-xs text-muted-fg sm:flex-row sm:px-6 lg:px-8">
            <p className="khmer-safe">
              © 2026 ICT BMC Online Bus Reservation System (OBRS). {tr("All rights reserved.")}
            </p>
            <div className="flex items-center gap-4">
              <Link href="/login" className="khmer-safe hover:text-[#EA580C]">
                {tr("Sign in Account")}
              </Link>
              <span>·</span>
              <Link href="/search" className="khmer-safe hover:text-[#EA580C]">
                {tr("Book a Seat")}
              </Link>
            </div>
          </div>
        </div>
      </footer>

      {/* Floating Scroll-to-Top Button */}
      {showScrollTop && (
        <button
          type="button"
          onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
          aria-label={tr("Back to top")}
          className="fixed right-5 bottom-5 z-40 flex h-10 w-10 items-center justify-center rounded-full bg-[#0F172A] text-white shadow-lg transition-transform hover:scale-105 hover:bg-[#EA580C]"
        >
          <ArrowUp className="h-4 w-4" />
        </button>
      )}
    </div>
  );
}
