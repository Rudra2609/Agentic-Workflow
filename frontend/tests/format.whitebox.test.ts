/** White-box tests for the remaining branches of src/lib/format.ts (empty, invalid and large values). */
import { describe, expect, it } from "vitest";

import { ageMs, formatBytes, formatDateTime, formatDuration, formatRelative, formatTime, humanize, shortId } from "@/lib/format";

const NOW = Date.parse("2026-11-27T12:00:00Z");
const ago = (s: number) => new Date(NOW - s * 1000).toISOString();

describe("format branches", () => {
  it("handles missing and invalid input", () => {
    expect(shortId(null)).toBe("—");
    expect(shortId("P-0123456789ABCDEF")).toBe("P-012345…");
    expect(shortId("P-01234567")).toBe("P-01234567");
    expect(formatDuration(Number.NaN)).toBe("—");
    expect(ageMs(undefined, NOW)).toBeNaN();
    expect(ageMs("not a date", NOW)).toBeNaN();
    expect(formatTime(null)).toBe("—");
    expect(formatTime("garbage")).toBe("garbage");
    expect(formatDateTime(undefined)).toBe("—");
    expect(formatDateTime("garbage")).toBe("garbage");
    expect(formatBytes(null)).toBe("—");
    expect(formatRelative(null, NOW)).toBe("—");
    expect(formatRelative("garbage", NOW)).toBe("garbage");
    expect(humanize("__")).toBe("__");
  });

  it("formats valid times and large values", () => {
    expect(formatTime("2026-11-27T12:00:00Z")).toMatch(/\d{2}:\d{2}:\d{2}/);
    expect(formatDateTime("2026-11-27T12:00:00Z")).toMatch(/2026/);
    expect(formatDuration(3 * 86_400_000 + 4 * 3_600_000)).toBe("3d 4h");
    expect(formatBytes(5 * 1024 ** 4)).toBe("5120 GB");
    expect(ageMs(ago(10), NOW)).toBe(10_000);
  });

  it("formats relative times", () => {
    expect(formatRelative(ago(10), NOW)).toBe("just now");
    expect(formatRelative(ago(300), NOW)).toBe("5 min ago");
    expect(formatRelative(ago(3 * 3600), NOW)).toBe("3 h ago");
    expect(formatRelative(ago(26 * 3600), NOW)).toBe("yesterday");
    expect(formatRelative(ago(3 * 86400), NOW)).toBe("3 days ago");
    expect(formatRelative(ago(30 * 86400), NOW)).toMatch(/2026/);
    expect(typeof formatRelative(ago(10))).toBe("string");
  });
});
