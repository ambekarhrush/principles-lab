// Plain-language messages for the Ask box (used only in a build with a live analyst server).

export function errorText(status: number, retry: string | null, detail: string): string {
  if (status === 429) {
    // Retry-After says how long; the limit's window is shown under the box.
    const mins = retry ? Math.ceil(Number(retry) / 60) : null;
    return `You have reached the question limit.${mins ? ` Try again in about ${mins} minute${mins === 1 ? "" : "s"}.` : ""}`;
  }
  if (status === 413) return "That question is too long.";
  if (status === 400) return "Please type a question first.";
  return detail || "The research agent could not answer just now. Please try again later.";
}

/** 3600 -> "an hour", 1800 -> "30 minutes". */
export const windowText = (seconds: number) =>
  seconds === 3600 ? "an hour" : seconds % 3600 === 0 ? `${seconds / 3600} hours` : `${Math.round(seconds / 60)} minutes`;
