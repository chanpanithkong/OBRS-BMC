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
  QrCode,
  ShieldCheck,
  Smartphone,
  Sun,
  Tag,
  Ticket,
  Usb,
  Users,
  Wind,
  X,
  Zap,
} from "lucide-react";
import { useAuth } from "@/components/auth-provider";
import { Input, Select } from "@/components/ui";
import { apiFetch, formatMoney } from "@/lib/api";

interface FlashDeal {
  id: string;
  routeTitle: string;
  timeLabel: string;
  applyPeriod: string;
  saleUsd: number;
  origUsd: number;
  originCode: string;
  destCode: string;
  tripId?: string;
  fromCallId?: string;
  toCallId?: string;
  availableSeats?: number;
}

const FALLBACK_FLASH_DEALS: FlashDeal[] = [
  {
    id: "deal-pp-sr-0730",
    routeTitle: "Phnom Penh to Siem Reap (VIP Express)",
    timeLabel: "07:30",
    applyPeriod: "2026-12-01 to 2026-12-31",
    saleUsd: 12,
    origUsd: 15,
    originCode: "PP",
    destCode: "SR",
  },
  {
    id: "deal-pp-shv-0800",
    routeTitle: "Phnom Penh to Sihanoukville (Expressway)",
    timeLabel: "08:00",
    applyPeriod: "2026-12-01 to 2026-12-31",
    saleUsd: 11,
    origUsd: 14,
    originCode: "PP",
    destCode: "SHV",
  },
  {
    id: "deal-pp-btb-0900",
    routeTitle: "Phnom Penh to Battambang (Direct Coach)",
    timeLabel: "09:00",
    applyPeriod: "2026-12-01 to 2026-12-31",
    saleUsd: 10,
    origUsd: 13,
    originCode: "PP",
    destCode: "BTB",
  },
  {
    id: "deal-pp-sr-1400",
    routeTitle: "Phnom Penh to Siem Reap (Afternoon VIP)",
    timeLabel: "14:00",
    applyPeriod: "2026-12-01 to 2026-12-31",
    saleUsd: 13,
    origUsd: 16,
    originCode: "PP",
    destCode: "SR",
  },
];

const WHY_CHOOSE_US = [
  {
    icon: Droplets,
    title: "Complimentary Water",
    desc: "Fresh chilled bottled water and refreshing cold towel provided on every intercity departure.",
  },
  {
    icon: ShieldCheck,
    title: "Passenger Insurance",
    desc: "Comprehensive domestic and cross-border passenger liability coverage included in every ticket.",
  },
  {
    icon: Usb,
    title: "Power & USB Charger",
    desc: "Individual high-speed USB-A and USB-C charging ports at every reclining passenger seat.",
  },
  {
    icon: Headphones,
    title: "24/7 Customer Service",
    desc: "Dedicated Khmer and English travel support team available day and night via phone and chat.",
  },
  {
    icon: Wind,
    title: "Air Conditioned Fleet",
    desc: "Modern climate-controlled coaches inspected daily by certified in-house fleet engineers.",
  },
  {
    icon: QrCode,
    title: "Instant KHQR & E-Ticket",
    desc: "Pay seamlessly in USD or KHR via KHQR, card, or station counter with instant QR boarding passes.",
  },
  {
    icon: Armchair,
    title: "VIP Reclining Seats",
    desc: "Spacious ergonomic cabin layouts with generous legroom for comfortable long-distance travel.",
  },
  {
    icon: Navigation,
    title: "GPS Tracking System",
    desc: "Real-time fleet telemetry, speed monitoring, and live dispatch oversight across every route.",
  },
  {
    icon: Clock,
    title: "Reliable Daily Schedule",
    desc: "Frequent morning, afternoon, and night departures connecting major Cambodian provinces and borders.",
  },
];

const TRENDING_DESTINATIONS = [
  {
    name: "Siem Reap",
    subtitle: "Angkor Wat & Cultural Heritage",
    image: "/images/dest-siem-reap.jpg",
    destCode: "SR",
  },
  {
    name: "Sihanoukville",
    subtitle: "Coastal Beaches & Island Piers",
    image: "/images/dest-sihanoukville.svg",
    destCode: "SHV",
  },
  {
    name: "Battambang",
    subtitle: "Colonial Riverfront & Countryside",
    image: "/images/dest-battambang.svg",
    destCode: "BTB",
  },
  {
    name: "Kampot",
    subtitle: "Riverside Sunsets & Bokor Views",
    image: "/images/dest-kampot.jpg",
    destCode: "KPT",
  },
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

export default function PublicStorefrontPage() {
  const router = useRouter();
  const { authenticated, principalType, locale, setLocale, theme, setTheme, tr } = useAuth();

  const tomorrowIso = new Date(Date.now() + 86400 * 1000).toISOString().slice(0, 10);

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [stations, setStations] = useState<any[]>([]);
  const [origin, setOrigin] = useState("PP");
  const [destination, setDestination] = useState("SR");
  const [date, setDate] = useState(tomorrowIso);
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
            const basePrice = Number(t.base_fare_usd || t.fare_usd || 14);
            const salePrice = Math.max(8, Math.round(basePrice * 0.9 * 100) / 100);
            const depTime = t.departure_time
              ? new Date(t.departure_time).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false })
              : "08:00";
            return {
              id: `${t.trip_id}-${idx}`,
              routeTitle: `${t.route_name || "Phnom Penh to Siem Reap"} (${depTime})`,
              timeLabel: depTime,
              applyPeriod: `${tomorrowIso} to 2026-12-31`,
              saleUsd: salePrice,
              origUsd: Math.max(basePrice, salePrice + 2),
              originCode: "PP",
              destCode: "SR",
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

  const stationOptions =
    stations.length > 0
      ? stations.map((s) => ({
          value: s.code,
          label: `${s.code} — ${locale === "km" && s.display_name_km ? s.display_name_km : s.display_name}`,
        }))
      : [
          { value: "PP", label: "PP — Phnom Penh" },
          { value: "SR", label: "SR — Siem Reap" },
          { value: "BTB", label: "BTB — Battambang" },
          { value: "SHV", label: "SHV — Sihanoukville" },
        ];

  const handleHeroSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const qs = new URLSearchParams({
      origin,
      destination,
      date,
      travelers,
    });
    router.push(`/search?${qs.toString()}`);
  };

  const navigateRoute = (orig: string, dest: string) => {
    const qs = new URLSearchParams({
      origin: orig,
      destination: dest,
      date,
      travelers,
    });
    router.push(`/search?${qs.toString()}`);
  };

  const handleBookDeal = (deal: FlashDeal) => {
    if (deal.tripId && deal.fromCallId && deal.toCallId) {
      const qs = new URLSearchParams({
        trip_id: deal.tripId,
        from_call_id: deal.fromCallId,
        to_call_id: deal.toCallId,
        travelers: "1",
      });
      router.push(`/seats?${qs.toString()}`);
      return;
    }
    navigateRoute(deal.originCode, deal.destCode);
  };

  const platformHref = authenticated ? (principalType === "staff" ? "/dashboard" : "/my-trips") : "/login";
  const platformCtaLabel = authenticated
    ? principalType === "staff"
      ? tr("Open Platform")
      : tr("My Trips")
    : tr("Sign in Account");

  return (
    <div className="min-h-screen bg-background text-foreground">
      {/* 1. Sticky Top Navigation Bar */}
      <header className="sticky top-0 z-40 border-b border-border/80 bg-card/95 backdrop-blur-md">
        <div className="mx-auto flex h-[72px] max-w-7xl items-center justify-between gap-4 px-4 sm:px-6 lg:px-8">
          {/* Brand Logo */}
          <Link href="/" className="flex items-center gap-3">
            <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-[#EA580C] to-[#1E2952] text-white shadow-md">
              <Bus className="h-6 w-6" />
            </div>
            <div className="leading-tight">
              <p className="khmer-safe text-base font-extrabold tracking-tight text-[#1E2952] dark:text-white">
                {tr("ICT BMC Express")}
              </p>
              <p className="khmer-safe text-[11px] font-medium text-[#EA580C]">
                {tr("Online Bus Reservation")}
              </p>
            </div>
          </Link>

          {/* Center Navigation Links */}
          <nav className="hidden items-center gap-6 text-sm font-medium text-foreground/85 lg:flex">
            <a href="#flash-sale" className="khmer-safe transition-colors hover:text-[#EA580C]">
              {tr("Flash Sale")}
            </a>
            <a href="#why-choose-us" className="khmer-safe transition-colors hover:text-[#EA580C]">
              {tr("Why Choose Us")}
            </a>
            <a href="#destinations" className="khmer-safe transition-colors hover:text-[#EA580C]">
              {tr("Destinations")}
            </a>
            <a href="#routes" className="khmer-safe transition-colors hover:text-[#EA580C]">
              {tr("Routes")}
            </a>
            <Link href="/my-trips" className="khmer-safe transition-colors hover:text-[#EA580C]">
              {tr("Manage Booking")}
            </Link>
            <Link href="/ticket" className="khmer-safe transition-colors hover:text-[#EA580C]">
              {tr("Mobile Ticket")}
            </Link>
          </nav>

          {/* Right Utilities & Primary Orange CTA */}
          <div className="flex items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => setLocale(locale === "en" ? "km" : "en")}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-border bg-card px-2.5 text-xs font-semibold text-foreground transition-colors hover:bg-muted"
              title={tr("Switch Language")}
            >
              <Globe className="h-3.5 w-3.5 text-[#EA580C]" />
              <span>{locale === "en" ? "EN" : "ខ្មែរ"}</span>
            </button>

            <button
              type="button"
              onClick={() => setTheme(theme === "dark" ? "light" : "dark")}
              aria-label={tr("Toggle Theme")}
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-border bg-card text-foreground transition-colors hover:bg-muted"
            >
              {theme === "dark" ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4 text-slate-600" />}
            </button>

            <Link
              href={platformHref}
              className="khmer-safe hidden items-center gap-2 rounded-lg bg-[#EA580C] px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition-all hover:bg-[#C2410C] sm:inline-flex"
            >
              <LogIn className="h-4 w-4" />
              {platformCtaLabel}
            </Link>

            <button
              type="button"
              onClick={() => setMobileMenuOpen((v) => !v)}
              aria-label={tr("Toggle Menu")}
              className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-border bg-card text-foreground lg:hidden"
            >
              {mobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
            </button>
          </div>
        </div>

        {/* Mobile Drawer */}
        {mobileMenuOpen && (
          <div className="border-t border-border bg-card px-4 py-4 lg:hidden">
            <div className="flex flex-col space-y-2.5 text-sm font-medium">
              <a
                href="#flash-sale"
                onClick={() => setMobileMenuOpen(false)}
                className="khmer-safe rounded-lg px-3 py-2 hover:bg-muted"
              >
                {tr("Flash Sale")}
              </a>
              <a
                href="#why-choose-us"
                onClick={() => setMobileMenuOpen(false)}
                className="khmer-safe rounded-lg px-3 py-2 hover:bg-muted"
              >
                {tr("Why Choose Us")}
              </a>
              <a
                href="#destinations"
                onClick={() => setMobileMenuOpen(false)}
                className="khmer-safe rounded-lg px-3 py-2 hover:bg-muted"
              >
                {tr("Destinations")}
              </a>
              <a
                href="#routes"
                onClick={() => setMobileMenuOpen(false)}
                className="khmer-safe rounded-lg px-3 py-2 hover:bg-muted"
              >
                {tr("Routes")}
              </a>
              <Link
                href="/my-trips"
                onClick={() => setMobileMenuOpen(false)}
                className="khmer-safe rounded-lg px-3 py-2 hover:bg-muted"
              >
                {tr("Manage Booking")}
              </Link>
              <Link
                href="/ticket"
                onClick={() => setMobileMenuOpen(false)}
                className="khmer-safe rounded-lg px-3 py-2 hover:bg-muted"
              >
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

      {/* 2. Panoramic Hero Banner & Floating Booking Search Widget */}
      <section className="relative overflow-hidden">
        <div className="relative h-[440px] w-full sm:h-[480px] lg:h-[520px]">
          <img
            src="/images/hero-bus-cambodia.svg"
            alt={tr("ICT BMC Express Luxury Coach in Cambodia")}
            className="h-full w-full object-cover object-center"
          />
          <div className="absolute inset-0 bg-gradient-to-b from-[#0F172A]/60 via-[#0F172A]/35 to-[#0F172A]/75" />

          {/* Hero Copy */}
          <div className="absolute inset-0 mx-auto flex max-w-7xl flex-col justify-center px-4 pb-28 sm:px-6 lg:px-8">
            <div className="max-w-2xl">
              <span className="khmer-safe inline-flex items-center gap-1.5 rounded-full bg-white/15 px-3.5 py-1 text-xs font-semibold text-amber-200 backdrop-blur-sm">
                <ShieldCheck className="h-3.5 w-3.5" />
                {tr("Cambodia's Trusted Intercity Bus Network")}
              </span>
              <h1 className="khmer-safe mt-3 text-3xl font-extrabold tracking-tight text-white drop-shadow sm:text-4xl lg:text-5xl">
                {tr("Travel Across Cambodia in Comfort & Safety")}
              </h1>
              <p className="khmer-safe mt-3 text-sm text-white/90 sm:text-base">
                {tr("Instant seat selection, real-time schedules, KHQR & card payments, and digital QR boarding passes.")}
              </p>
            </div>
          </div>
        </div>

        {/* Floating Booking Search Bar (overlapping bottom of hero) */}
        <div className="relative z-20 mx-auto -mt-24 max-w-6xl px-4 sm:-mt-20 sm:px-6 lg:px-8">
          <form
            onSubmit={handleHeroSearch}
            className="rounded-2xl border border-border bg-card p-4 shadow-xl sm:p-5"
          >
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-12">
              <div className="lg:col-span-3">
                <span className="khmer-safe mb-1 flex items-center gap-1.5 text-xs font-semibold text-muted-fg">
                  <Navigation className="h-3.5 w-3.5 text-[#EA580C]" />
                  {tr("Departing From")}
                </span>
                <Select value={origin} onChange={setOrigin} options={stationOptions} searchable />
              </div>

              <div className="lg:col-span-3">
                <span className="khmer-safe mb-1 flex items-center gap-1.5 text-xs font-semibold text-muted-fg">
                  <MapPin className="h-3.5 w-3.5 text-[#EA580C]" />
                  {tr("Going To")}
                </span>
                <Select value={destination} onChange={setDestination} options={stationOptions} searchable />
              </div>

              <div className="lg:col-span-2">
                <span className="khmer-safe mb-1 flex items-center gap-1.5 text-xs font-semibold text-muted-fg">
                  <Calendar className="h-3.5 w-3.5 text-[#EA580C]" />
                  {tr("Departure Date")}
                </span>
                <Input type="date" required value={date} onChange={(e) => setDate(e.target.value)} />
              </div>

              <div className="lg:col-span-2">
                <span className="khmer-safe mb-1 flex items-center gap-1.5 text-xs font-semibold text-muted-fg">
                  <Users className="h-3.5 w-3.5 text-[#EA580C]" />
                  {tr("Travelers")}
                </span>
                <Select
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

              <div className="flex items-end lg:col-span-2">
                <button
                  type="submit"
                  className="khmer-safe inline-flex h-10 w-full items-center justify-center gap-2 rounded-xl bg-[#EA580C] px-4 text-sm font-bold text-white shadow-sm transition-all hover:bg-[#C2410C]"
                >
                  {tr("Find Now")}
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          </form>
        </div>
      </section>

      {/* 3. Flash Sale Section */}
      <section id="flash-sale" className="mx-auto max-w-7xl px-4 pt-14 pb-10 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <h2 className="khmer-safe text-2xl font-extrabold tracking-tight text-[#1E2952] dark:text-white sm:text-3xl">
              {tr("Flash Sale")}
            </h2>
            <Zap className="h-6 w-6 fill-[#1E2952] text-[#1E2952] dark:fill-amber-400 dark:text-amber-400" />
          </div>
          <Link
            href="/search"
            className="khmer-safe inline-flex items-center gap-1 text-sm font-semibold text-[#EA580C] hover:underline"
          >
            {tr("See More")}
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>

        <div className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {flashDeals.map((deal) => (
            <div
              key={deal.id}
              className="flex flex-col justify-between rounded-2xl border border-border bg-card p-5 shadow-sm transition-all hover:-translate-y-0.5 hover:border-[#EA580C]/50 hover:shadow-md"
            >
              <div>
                <div className="flex items-start gap-2.5">
                  <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#EA580C]/10 text-[#EA580C]">
                    <Bus className="h-4 w-4" />
                  </div>
                  <h3 className="khmer-safe text-sm font-bold leading-snug text-foreground">
                    {deal.routeTitle}
                  </h3>
                </div>
                <p className="khmer-safe mt-3 text-xs text-muted-fg">
                  {tr("Apply Period")}: <span className="font-mono">{deal.applyPeriod}</span>
                </p>
                <div className="mt-3 flex items-baseline gap-2.5">
                  <Tag className="h-4 w-4 text-muted-fg" />
                  <span className="text-lg font-extrabold text-[#EA580C] tabular-nums">
                    {formatMoney(deal.saleUsd, "USD")}
                  </span>
                  <span className="text-xs font-medium text-muted-fg line-through tabular-nums">
                    {formatMoney(deal.origUsd, "USD")}
                  </span>
                  <span className="text-[11px] text-muted-fg tabular-nums">
                    (៛{Math.round(deal.saleUsd * 4000).toLocaleString("en-US")})
                  </span>
                </div>
              </div>

              <button
                type="button"
                onClick={() => handleBookDeal(deal)}
                className="khmer-safe mt-4 w-full rounded-xl border-2 border-[#EA580C] bg-transparent py-2 text-sm font-bold text-[#EA580C] transition-colors hover:bg-[#EA580C] hover:text-white"
              >
                {tr("Book Now")}
              </button>
            </div>
          ))}
        </div>
      </section>

      {/* 4. Why Choose Us! Section */}
      <section id="why-choose-us" className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="mx-auto max-w-2xl text-center">
          <h2 className="khmer-safe text-2xl font-extrabold tracking-tight text-foreground sm:text-3xl">
            {tr("Why Choose Us")}
            <span className="text-[#EA580C]">!</span>
          </h2>
          <p className="khmer-safe mt-2.5 text-sm text-muted-fg sm:text-base">
            {tr("Our schedule covers all major destinations across Cambodia with reliable express connections to neighboring countries.")}
          </p>
        </div>

        <div className="mt-10 grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {WHY_CHOOSE_US.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.title}
                className="flex items-start gap-4 rounded-2xl border border-border bg-card p-5 shadow-xs transition-all hover:border-[#EA580C]/40"
              >
                <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-[#EA580C] text-white shadow-sm">
                  <Icon className="h-6 w-6" />
                </div>
                <div className="min-w-0">
                  <h3 className="khmer-safe text-base font-bold text-foreground">{tr(item.title)}</h3>
                  <p className="khmer-safe mt-1 text-xs leading-relaxed text-muted-fg">{tr(item.desc)}</p>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* 5. Mobile Experience & Digital Boarding Promo Banner */}
      <section className="my-6 bg-gradient-to-r from-[#EA580C] via-[#C2410C] to-[#1E2952] text-white">
        <div className="mx-auto grid max-w-7xl grid-cols-1 items-center gap-8 px-4 py-12 sm:px-6 lg:grid-cols-12 lg:px-8">
          {/* Left: Stylized Phone Preview */}
          <div className="flex justify-center lg:col-span-5">
            <div className="relative flex items-end gap-4">
              {/* Phone 1: Boarding QR Pass */}
              <div className="w-48 rounded-[26px] border-4 border-white/25 bg-slate-950 p-3.5 shadow-2xl">
                <div className="mx-auto mb-2.5 h-1.5 w-12 rounded-full bg-slate-700" />
                <div className="rounded-2xl bg-gradient-to-br from-[#EA580C] to-amber-500 p-3 text-white">
                  <div className="flex items-center justify-between text-[10px] font-bold">
                    <span>ICT BMC OBRS</span>
                    <span>VIP</span>
                  </div>
                  <p className="mt-1 text-xs font-extrabold">PP → SR</p>
                  <p className="text-[10px] text-white/85">Seat 2A · 07:30</p>
                </div>
                <div className="mt-3 flex flex-col items-center rounded-xl bg-white p-3 text-slate-900">
                  <QrCode className="h-16 w-16 text-[#1E2952]" />
                  <span className="mt-1 font-mono text-[10px] font-bold">OBRS-2026-8841</span>
                </div>
              </div>

              {/* Phone 2: Live Express Search */}
              <div className="hidden w-44 rounded-[26px] border-4 border-white/20 bg-white p-3 text-slate-900 shadow-xl sm:block">
                <div className="mx-auto mb-2 h-1.5 w-10 rounded-full bg-slate-200" />
                <div className="flex items-center gap-1.5 text-xs font-extrabold text-[#1E2952]">
                  <Bus className="h-4 w-4 text-[#EA580C]" />
                  <span>OBRS Express</span>
                </div>
                <div className="mt-2.5 space-y-2">
                  <div className="rounded-lg bg-slate-100 px-2.5 py-1.5 text-[10px] font-semibold">
                    Phnom Penh → Siem Reap
                  </div>
                  <div className="rounded-lg bg-slate-100 px-2.5 py-1.5 text-[10px] font-semibold">
                    Phnom Penh → Sihanoukville
                  </div>
                  <div className="rounded-lg bg-[#EA580C] px-2.5 py-1.5 text-center text-[10px] font-bold text-white">
                    Instant KHQR Checkout
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* Right: Copy, CTAs & QR */}
          <div className="space-y-4 text-center lg:col-span-7 lg:text-left">
            <p className="khmer-safe text-sm font-semibold uppercase tracking-widest text-amber-200">
              {tr("Experience")}
            </p>
            <h2 className="khmer-safe text-3xl font-extrabold tracking-tight sm:text-4xl">
              {tr("ICT BMC Express Digital Boarding")}
            </h2>
            <p className="khmer-safe max-w-xl text-sm text-white/90 sm:text-base">
              {tr("Book seats in seconds, manage your itinerary, or scan your HMAC-verified QR ticket directly at the boarding gate—no paper printing required.")}
            </p>
            <div className="flex flex-wrap items-center justify-center gap-3 pt-2 lg:justify-start">
              <Link
                href="/search"
                className="khmer-safe inline-flex items-center gap-2 rounded-xl bg-white px-5 py-3 text-sm font-bold text-[#1E2952] shadow-md transition-transform hover:-translate-y-0.5"
              >
                <Smartphone className="h-4 w-4 text-[#EA580C]" />
                {tr("Book Online Now")}
              </Link>
              <Link
                href="/ticket"
                className="khmer-safe inline-flex items-center gap-2 rounded-xl border border-white/40 bg-white/10 px-5 py-3 text-sm font-bold text-white backdrop-blur-sm transition-colors hover:bg-white/20"
              >
                <Ticket className="h-4 w-4" />
                {tr("Open Mobile Ticket")}
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* 6. Explore Trending Destinations (2x2 Grid) */}
      <section id="destinations" className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="flex items-end justify-between gap-4">
          <div>
            <h2 className="khmer-safe text-2xl font-extrabold tracking-tight text-foreground sm:text-3xl">
              {tr("Explore Trending Places")}
            </h2>
            <p className="khmer-safe mt-1 text-sm text-muted-fg">
              {tr("Click any destination to view live departures and available seats.")}
            </p>
          </div>
        </div>

        <div className="mt-6 grid grid-cols-1 gap-5 sm:grid-cols-2">
          {TRENDING_DESTINATIONS.map((dest) => (
            <button
              key={dest.name}
              type="button"
              onClick={() => navigateRoute("PP", dest.destCode)}
              className="group relative h-60 overflow-hidden rounded-2xl border border-border text-left shadow-sm transition-all hover:shadow-lg sm:h-68"
            >
              <img
                src={dest.image}
                alt={dest.name}
                className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
              />
              <div className="absolute inset-0 bg-gradient-to-t from-slate-950/75 via-slate-950/20 to-slate-950/40" />
              <div className="absolute top-5 left-5">
                <h3 className="khmer-safe text-2xl font-extrabold text-white drop-shadow">{tr(dest.name)}</h3>
                <p className="khmer-safe mt-0.5 text-xs font-medium text-white/90">{tr(dest.subtitle)}</p>
              </div>
              <div className="absolute right-5 bottom-5 inline-flex items-center gap-1.5 rounded-full bg-white/90 px-3.5 py-1.5 text-xs font-bold text-[#1E2952] shadow-sm transition-transform group-hover:translate-x-1">
                {tr("View Departures")}
                <ArrowRight className="h-3.5 w-3.5 text-[#EA580C]" />
              </div>
            </button>
          ))}
        </div>
      </section>

      {/* 7. Route Directory Grids */}
      <section id="routes" className="mx-auto max-w-7xl space-y-10 px-4 py-10 sm:px-6 lg:px-8">
        <div>
          <h2 className="khmer-safe text-xl font-extrabold text-[#1E2952] dark:text-white sm:text-2xl">
            {tr("Local Route - Cambodia")}
          </h2>
          <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {DOMESTIC_ROUTES.map((r) => (
              <button
                key={r.label}
                type="button"
                onClick={() => navigateRoute(r.origin, r.dest)}
                className="khmer-safe flex items-center justify-between rounded-xl border border-border bg-card px-4 py-3 text-left text-sm font-medium text-foreground transition-colors hover:border-[#EA580C]/50 hover:text-[#EA580C]"
              >
                <span>{r.label}</span>
                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-muted-fg" />
              </button>
            ))}
          </div>
        </div>

        <div>
          <h2 className="khmer-safe text-xl font-extrabold text-[#1E2952] dark:text-white sm:text-2xl">
            {tr("International Route - Thailand & Vietnam & Laos")}
          </h2>
          <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {REGIONAL_ROUTES.map((r) => (
              <button
                key={r.label}
                type="button"
                onClick={() => navigateRoute(r.origin, r.dest)}
                className="khmer-safe flex items-center justify-between rounded-xl border border-border bg-card px-4 py-3 text-left text-sm font-medium text-foreground transition-colors hover:border-[#EA580C]/50 hover:text-[#EA580C]"
              >
                <span>{r.label}</span>
                <ArrowRight className="h-3.5 w-3.5 shrink-0 text-muted-fg" />
              </button>
            ))}
          </div>
        </div>
      </section>

      {/* 8. Warm Peach Upper Footer & Copyright Bar */}
      <footer className="mt-10 border-t border-border bg-[#FFF7ED] text-slate-800 dark:bg-card dark:text-foreground">
        <div className="mx-auto grid max-w-7xl grid-cols-1 gap-8 px-4 py-12 sm:px-6 lg:grid-cols-12 lg:px-8">
          {/* Left: Brand & Contact */}
          <div className="space-y-3 lg:col-span-5">
            <div className="flex items-center gap-3">
              <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-[#EA580C] to-[#1E2952] text-white">
                <Bus className="h-5 w-5" />
              </div>
              <span className="khmer-safe text-lg font-extrabold text-[#1E2952] dark:text-white">
                {tr("ICT BMC Express")}
              </span>
            </div>
            <p className="khmer-safe text-sm text-slate-600 dark:text-muted-fg">
              {tr("Enterprise Online Bus Reservation & Intercity Express Platform across Cambodia.")}
            </p>
            <div className="space-y-1.5 pt-1 text-sm">
              <p className="flex items-center gap-2">
                <Mail className="h-4 w-4 text-[#EA580C]" />
                <span className="khmer-safe font-medium">{tr("Email address")}:</span>
                <a href="mailto:support@obrs.kh" className="font-semibold text-[#1976D2] hover:underline">
                  support@obrs.kh
                </a>
              </p>
              <p className="flex items-center gap-2">
                <Phone className="h-4 w-4 text-[#EA580C]" />
                <span className="khmer-safe font-medium">{tr("Phone number")}:</span>
                <span className="font-semibold tabular-nums">(+855) 23 911 911</span>
              </p>
            </div>
          </div>

          {/* Center: Quick Platform Links */}
          <div className="space-y-3 lg:col-span-3">
            <h3 className="khmer-safe text-sm font-extrabold uppercase tracking-wider text-[#1E2952] dark:text-white">
              {tr("Platform Access")}
            </h3>
            <ul className="space-y-2 text-sm">
              <li>
                <Link href="/search" className="khmer-safe hover:text-[#EA580C]">
                  {tr("Find a Bus")}
                </Link>
              </li>
              <li>
                <Link href="/my-trips" className="khmer-safe hover:text-[#EA580C]">
                  {tr("Manage Booking")}
                </Link>
              </li>
              <li>
                <Link href="/ticket" className="khmer-safe hover:text-[#EA580C]">
                  {tr("Mobile Ticket")}
                </Link>
              </li>
              <li>
                <Link href="/login" className="khmer-safe font-semibold text-[#EA580C] hover:underline">
                  {tr("Staff & Operator Portal")}
                </Link>
              </li>
            </ul>
          </div>

          {/* Right: We Accept Payments */}
          <div className="space-y-3 lg:col-span-4">
            <h3 className="khmer-safe text-sm font-extrabold uppercase tracking-wider text-[#1E2952] dark:text-white">
              {tr("We Accept")}
            </h3>
            <div className="flex flex-wrap gap-2">
              {PAYMENT_BADGES.map((p) => (
                <span
                  key={p}
                  className="rounded-lg border border-orange-200 bg-white px-3 py-1.5 text-xs font-bold text-[#1E2952] shadow-2xs dark:border-border dark:bg-muted dark:text-foreground"
                >
                  {p}
                </span>
              ))}
            </div>
          </div>
        </div>

        <div className="border-t border-orange-200/70 bg-white/70 dark:border-border dark:bg-background/60">
          <div className="mx-auto flex max-w-7xl flex-col items-center justify-between gap-2 px-4 py-4 text-xs text-slate-600 sm:flex-row sm:px-6 lg:px-8 dark:text-muted-fg">
            <p className="khmer-safe">
              © 2026 ICT BMC Online Bus Reservation System (OBRS). {tr("All rights reserved.")}
            </p>
            <div className="flex items-center gap-4">
              <Link href="/login" className="khmer-safe hover:text-[#EA580C]">
                {tr("Sign in Account")}
              </Link>
              <span>|</span>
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
          className="fixed right-5 bottom-5 z-40 flex h-11 w-11 items-center justify-center rounded-full bg-[#EA580C] text-white shadow-lg transition-transform hover:scale-105 hover:bg-[#C2410C]"
        >
          <ArrowUp className="h-5 w-5" />
        </button>
      )}
    </div>
  );
}
