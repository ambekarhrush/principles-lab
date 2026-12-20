"use client";
// The parts of the frame that need the browser: the navigation (to mark the current page)
// and one shared tooltip for every chart mark that carries a data-tip attribute.
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

// The morning brief joins this list in Step 11 (approved Step 10 decision 4).
export const PAGES: [string, string][] = [
  ["/", "Overview"],
  ["/construction", "Construction"],
  ["/risk", "Risk room"],
  ["/regimes", "Regimes"],
  ["/attribution", "Attribution"],
  ["/quality", "Data quality"],
  ["/ask", "Ask the portfolio"],
  ["/evaluation", "Evaluation"],
  ["/principles", "Principles"],
];

export function Nav() {
  const path = usePathname().replace(/\/$/, "") || "/";
  return (
    <nav className="top" aria-label="Pages">
      <div className="wrap">
        <Link className="brand" href="/">Principles Lab</Link>
        <div className="scroll">
          {PAGES.map(([href, name]) => (
            <Link key={href} href={href} aria-current={path === href ? "page" : undefined}>
              {name}
            </Link>
          ))}
        </div>
      </div>
    </nav>
  );
}

/** One tooltip for the page. Any element with data-tip shows its text on hover or tap. */
export function TipLayer() {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const tip = ref.current;
    if (!tip) return;
    const move = (e: PointerEvent) => {
      const el = (e.target as Element | null)?.closest?.("[data-tip]");
      const text = el?.getAttribute("data-tip");
      if (!text) {
        tip.style.opacity = "0";
        return;
      }
      tip.textContent = text;
      tip.style.opacity = "1";
      const w = tip.offsetWidth;
      tip.style.left = `${Math.max(8, Math.min(innerWidth - w - 8, e.clientX + 14))}px`;
      tip.style.top = `${e.clientY + 14}px`;
    };
    const hide = () => { tip.style.opacity = "0"; };
    document.addEventListener("pointermove", move);
    document.addEventListener("pointerdown", move);
    document.addEventListener("scroll", hide, { passive: true });
    return () => {
      document.removeEventListener("pointermove", move);
      document.removeEventListener("pointerdown", move);
      document.removeEventListener("scroll", hide);
    };
  }, []);
  return <div ref={ref} className="tip" role="tooltip" aria-hidden="true" />;
}
