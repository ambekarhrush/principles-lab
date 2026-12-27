"use client";
import { useLayoutEffect, useRef } from "react";

const MILLISECONDS = 700;

/**
 * Slide each row from where it was to where it is now, once the new data is already in place.
 * Both ends are real positions, so nothing is staged. `changed` is the data that decides the order:
 * the rows slide only when it changes, not when the reader filters the list. Someone who asks the
 * system for less motion sees the new order at once. Returns the ref to put on the list.
 */
export function useReorder(changed: unknown) {
  const list = useRef<HTMLOListElement>(null);
  const last = useRef<{ changed: unknown; tops: Map<string, number> } | null>(null);
  useLayoutEffect(() => {
    if (!list.current?.offsetHeight) return; // not on screen: keep the positions last seen
    const rows = [...list.current.children] as HTMLElement[];
    const tops = new Map(rows.map((row) => [row.dataset.id!, row.offsetTop]));
    const before = last.current;
    last.current = { changed, tops };
    if (!before || before.changed === changed) return;
    // Back to the top of the list, where a change of order matters most.
    const scrolled = list.current.scrollTop;
    list.current.scrollTo(0, 0);
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    for (const row of rows) {
      const from = before.tops.get(row.dataset.id!), to = tops.get(row.dataset.id!)!;
      if (from === undefined || from - scrolled === to) continue;
      // A row on its way up passes in front of those on their way down.
      const zIndex = from - scrolled > to ? 1 : 0;
      row.animate([{ transform: `translateY(${from - scrolled - to}px)`, zIndex }, { transform: "none", zIndex }],
        { duration: MILLISECONDS, easing: "cubic-bezier(0.3, 0, 0.2, 1)" });
    }
  });
  return list;
}
