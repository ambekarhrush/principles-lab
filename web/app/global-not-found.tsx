// The 404 page. With two root layouts there is no single one for Next to wrap a missing page in,
// so this file returns the site's whole document itself (`globalNotFound` in next.config.ts).
import type { Metadata } from "next";
import Link from "next/link";
import { SiteFrame } from "@/components/site-frame";
import "./(site)/globals.css";

export const metadata: Metadata = { title: "404: This page could not be found." };

export default function NotFound() {
  return (
    <SiteFrame>
      <section className="band">
        <div className="wrap">
          <h1>This page could not be found</h1>
          <p className="lede">The address may have changed. <Link href="/">Go to the overview</Link>.</p>
        </div>
      </section>
    </SiteFrame>
  );
}
