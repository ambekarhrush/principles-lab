// Root layout of the public site. The dashboard has its own: app/(desk)/layout.tsx.
import type { Metadata } from "next";
import { SiteFrame } from "@/components/site-frame";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Principles Lab", template: "%s · Principles Lab" },
  description:
    "An All Weather-style multi-asset back-test against 60/40, with risk, regimes, attribution, " +
    "data-quality checks and an AI research agent that cites every number.",
};

export default function SiteLayout({ children }: LayoutProps<"/">) {
  return <SiteFrame>{children}</SiteFrame>;
}
