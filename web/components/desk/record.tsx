"use client";
// The whole record of one run, over the page: the native dialog keeps the focus inside, closes on
// Esc and gives the focus back to the stage, citation or link that opened it.
import { useEffect, useRef } from "react";
import type { Run } from "@/lib/desk";
import { Mechanism, STEP_RECORD } from "./mechanism";

export function Record({ run, question, step, closed }: { run: Run; question: boolean; step: number | null; closed: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    if (dialog.current?.open) return;
    dialog.current?.showModal();
    if (step !== null) document.getElementById(STEP_RECORD)?.focus(); // the step that was asked for
  }, [step]);
  return (
    <dialog ref={dialog} className="run" aria-labelledby="record" onClose={(e) => { if (e.target === dialog.current) closed(); }}
      onKeyDown={(e) => e.stopPropagation() /* Esc closes this and nothing behind it */}>
      <Mechanism run={run} question={question} first={step} close={() => dialog.current?.close()} />
    </dialog>
  );
}
