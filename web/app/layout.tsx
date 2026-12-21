import type { Metadata } from "next";
import { Inter, Source_Serif_4 } from "next/font/google";
import Link from "next/link";
import { Nav, TipLayer } from "@/components/shell";
import { load } from "@/lib/data";
import "./globals.css";

const sans = Inter({ variable: "--font-sans", subsets: ["latin"], display: "swap" });
const serif = Source_Serif_4({
  variable: "--font-serif", subsets: ["latin"], weight: ["400", "600", "700"], style: ["normal", "italic"],
  display: "swap",
});

export const metadata: Metadata = {
  title: { default: "Principles Lab", template: "%s · Principles Lab" },
  description:
    "An All Weather-style multi-asset back-test against 60/40, with risk, regimes, attribution, " +
    "data-quality checks and an AI research agent that cites every number.",
};

/** The trust footer on every page (P10): which snapshot, which date, where the method is. */
function Trust() {
  const { meta } = load("overview");
  return (
    <footer className="trust">
      <div className="wrap">
        <span>Snapshot <code>{meta.snapshot}</code></span>
        <span>Prices to {meta.as_of}</span>
        <span>Back-test results, not live returns</span>
        <span>Method: <code>{meta.methodology}</code> and <Link href="/principles">the twelve principles</Link></span>
        <span>Public data only; the reconciliation file is synthetic</span>
      </div>
    </footer>
  );
}

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${sans.variable} ${serif.variable}`}>
      <body>
        <a className="skip" href="#main">Skip to content</a>
        <Nav />
        <main id="main">{children}</main>
        <Trust />
        <TipLayer />
      </body>
    </html>
  );
}
