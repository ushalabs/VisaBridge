import type { Metadata } from "next";
import "./globals.css";
import { SessionProvider } from "@/lib/session";
import { APP_VERSION } from "@/lib/version";

export const metadata: Metadata = {
  title: "VisaBridge — Immigration case and financial readiness workspace",
  description: "Case tracking, sponsor financial planning and source-backed information for US family-sponsored consular immigration.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" dir="ltr">
      <body>
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:bg-white focus:p-2">Skip to content</a>
        <SessionProvider>{children}</SessionProvider>
        <footer className="py-4 text-center text-xs text-gray-500">App Version: {APP_VERSION}</footer>
      </body>
    </html>
  );
}
