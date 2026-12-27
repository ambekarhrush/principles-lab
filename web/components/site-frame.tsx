// The public site's document: fonts, navigation, trust footer and tooltip. It is shared by the
// site's root layout and by the 404 page, which Next renders outside every layout once an app
// has more than one root layout (the other one is the dashboard, app/(desk)/layout.tsx).
import { Inter, Source_Serif_4 } from "next/font/google";
import Link from "next/link";
import { Nav, TipLayer } from "@/components/shell";
import { load } from "@/lib/data";

const sans = Inter({ variable: "--font-sans", subsets: ["latin"], display: "swap" });
const serif = Source_Serif_4({
  variable: "--font-serif", subsets: ["latin"], weight: ["400", "600", "700"], style: ["normal", "italic"],
  display: "swap",
});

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

export function SiteFrame({ children }: { children: React.ReactNode }) {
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
