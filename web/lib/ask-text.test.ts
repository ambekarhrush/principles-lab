// What a visitor reads when a live question cannot be answered (local builds with `make api`).
import { describe, expect, it } from "vitest";
import { errorText, windowText } from "./ask-text";

describe("ask messages", () => {
  it("says when to try again after the rate limit", () => {
    expect(errorText(429, "600", "")).toContain("Try again in about 10 minutes");
    expect(errorText(429, "60", "")).toContain("about 1 minute.");
    expect(errorText(429, null, "")).toBe("You have reached the question limit.");
  });
  it("names a too-long or empty question", () => {
    expect(errorText(413, null, "")).toBe("That question is too long.");
    expect(errorText(400, null, "")).toBe("Please type a question first.");
  });
  it("passes the server's own reason through, or a plain fallback", () => {
    expect(errorText(500, null, "Model unavailable")).toBe("Model unavailable");
    expect(errorText(500, null, "")).toContain("try again later");
  });
  it("writes the window in words", () => {
    expect(windowText(3600)).toBe("an hour");
    expect(windowText(7200)).toBe("2 hours");
    expect(windowText(1800)).toBe("30 minutes");
  });
});
