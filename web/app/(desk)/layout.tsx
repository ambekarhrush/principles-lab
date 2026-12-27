// Root layout of the dashboard: its own document and stylesheet, without the site's navigation or
// footer. Being a separate root layout is what keeps styles from leaking either way.
import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./desk.css";

const sans = Inter({ variable: "--font-sans", subsets: ["latin"], display: "swap" });

export const metadata: Metadata = {
  title: "Live portfolio · Principles Lab",
  description: "A model portfolio, valued and edited live, with every step of the calculation on screen.",
  robots: { index: false }, // it only works beside the local server
};

export default function DeskLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={sans.variable}>
      <body>{children}</body>
    </html>
  );
}
