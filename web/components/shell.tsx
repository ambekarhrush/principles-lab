"use client";
// The parts of the frame that need the browser: the navigation (to mark the current page)
// and one shared tooltip for every chart mark that carries a data-tip attribute.
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";

/** The six sections a visitor chooses between. */
export const SECTIONS: [string, string][] = [
  ["/", "Overview"],
  ["/ask", "Research agent"],
  ["/dashboard", "Live dashboard"],
  ["/evaluation", "Evaluation"],
  ["/portfolio", "Portfolio"],
  ["/engineering", "How it's built"],
];

/** The analysis pages, grouped under Portfolio with their own row of links. */
export const PORTFOLIO: [string, string][] = [
  ["/portfolio", "Results"],
  ["/construction", "Construction"],
  ["/regimes", "Regimes"],
  ["/risk", "Risk"],
  ["/attribution", "Attribution"],
  ["/quality", "Data quality"],
  ["/brief", "Morning brief"],
];

const sectionOf = (path: string) =>
  PORTFOLIO.some(([href]) => href === path) ? "/portfolio" : path === "/principles" ? "/engineering" : path;

export function Nav() {
  const path = usePathname().replace(/\/$/, "") || "/";
  const section = sectionOf(path);
  return (
    <header className="top">
      <nav aria-label="Sections">
        <div className="wrap">
          <Link className="brand" href="/">Principles Lab</Link>
          <div className="scroll">
            {SECTIONS.map(([href, name]) => (
              <Link key={href} href={href} aria-current={section === href ? "page" : undefined}>
                {name}
              </Link>
            ))}
          </div>
        </div>
      </nav>
      {section === "/portfolio" ? (
        <nav className="subnav" aria-label="Portfolio pages">
          <div className="wrap scroll">
            {PORTFOLIO.map(([href, name]) => (
              <Link key={href} href={href} aria-current={path === href ? "page" : undefined}>
                {name}
              </Link>
            ))}
          </div>
        </nav>
      ) : null}
    </header>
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
