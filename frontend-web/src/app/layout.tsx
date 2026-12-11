import type { Metadata } from "next";
import "./globals.css";
import { AuthProvider } from "@/components/auth-provider";
import { PassengerShell } from "@/components/passenger-shell";

export const metadata: Metadata = {
  title: "ICT BMC Express — Online Bus Booking & E-Tickets",
  description:
    "Book intercity express bus tickets across Cambodia with live VIP & Standard seat selection, KHQR checkout, and digital QR boarding passes.",
};

const THEME_INIT_SCRIPT = `(function(){try{var d=document.documentElement;var t=localStorage.getItem("obrs_theme");if(t==="dark")d.classList.add("dark");var a=localStorage.getItem("obrs_accent");if(a)d.setAttribute("data-accent",a);var s=localStorage.getItem("obrs_text_size");if(s)d.setAttribute("data-text-size",s);var l=localStorage.getItem("obrs_locale");if(l==="en"||l==="km"||l==="zh"){d.setAttribute("lang",l);d.setAttribute("data-locale",l);}}catch(e){}})();`;

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Kantumruy+Pro:wght@400;500;600;700&family=Noto+Sans+Khmer:wght@400;500;600;700;800&family=Noto+Sans+SC:wght@400;500;600;700&display=swap"
          rel="stylesheet"
        />
      </head>
      <body className="min-h-screen bg-background font-sans text-foreground antialiased">
        <AuthProvider>
          <PassengerShell>{children}</PassengerShell>
        </AuthProvider>
      </body>
    </html>
  );
}
