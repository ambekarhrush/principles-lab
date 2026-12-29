"use client";
// A button that explains itself: pointing at it, or reaching it with the keyboard, opens a small box
// beside it. The box is a browser popover, so no scrolling panel can cut it off. The pointer can move
// onto it without closing it, and Esc closes it.
import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";

interface Props extends Omit<React.ComponentProps<"button">, "content"> {
  content: React.ReactNode;
  /** A box with a table in it, not one line of help: it is announced as a region, and stays on click. */
  panel?: string;
}
const GAP = 8, LEAVE = 120; // pixels, milliseconds

export function Hint({ content, panel, children, onClick, ...button }: Props) {
  const [open, setOpen] = useState(false);
  const id = useId(), trigger = useRef<HTMLButtonElement>(null), box = useRef<HTMLDivElement>(null);
  const leaving = useRef<ReturnType<typeof setTimeout>>(undefined);
  const enter = () => { clearTimeout(leaving.current); setOpen(true); };
  const leave = () => { clearTimeout(leaving.current); leaving.current = setTimeout(() => setOpen(false), LEAVE); };
  useEffect(() => () => clearTimeout(leaving.current), []);

  // After every render, because what is inside can grow while it is open.
  useLayoutEffect(() => {
    if (!open || !box.current || !trigger.current) return;
    if (!box.current.matches(":popover-open")) box.current.showPopover();
    const at = trigger.current.getBoundingClientRect(), b = box.current.getBoundingClientRect();
    const left = Math.min(at.left + at.width / 2 - b.width / 2, document.documentElement.clientWidth - b.width - GAP);
    const above = at.top - b.height - GAP;
    box.current.style.left = `${Math.max(GAP, left)}px`;
    box.current.style.top = `${above > GAP && at.top > innerHeight / 2 ? above : at.bottom + GAP}px`;
  });
  useEffect(() => {
    if (!open) return;
    // Before any other use of Esc, which would close something behind it as well.
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") { e.stopPropagation(); e.preventDefault(); setOpen(false); } };
    // A finger does not leave a button as a pointer does: touching anywhere else closes the box.
    const outside = (e: PointerEvent) => { if (![trigger, box].some((r) => r.current?.contains(e.target as Node))) setOpen(false); };
    document.addEventListener("keydown", key, true);
    document.addEventListener("pointerdown", outside, true);
    return () => {
      document.removeEventListener("keydown", key, true);
      document.removeEventListener("pointerdown", outside, true);
    };
  }, [open]);

  return (
    <>
      <button {...button} ref={trigger} type="button" aria-describedby={open && !panel ? id : undefined}
        {...(panel ? { "aria-expanded": open, "aria-controls": open ? id : undefined } : {})}
        onPointerEnter={(e) => { if (e.pointerType === "mouse") enter(); }} onPointerLeave={leave}
        onFocus={(e) => { if (e.target.matches(":focus-visible")) enter(); }} onBlur={leave}
        onClick={(e) => { if (panel) enter(); else setOpen(false); onClick?.(e); }}>{children}</button>
      {open ? (
        <div ref={box} id={id} popover="manual" className={panel ? "tip wide" : "tip"} role={panel ? "region" : "tooltip"} aria-label={panel}
          tabIndex={panel ? 0 : undefined} onFocus={enter} onBlur={leave} // the keyboard can reach a table, to scroll it
          onPointerEnter={enter} onPointerLeave={leave}>{content}</div>
      ) : null}
    </>
  );
}
