import { describe, expect, it } from "vitest";

import { formatHours, formatLastPlayed, formatPlaytime, formatTotalPlaytime } from "./playtime";

describe("formatPlaytime", () => {
  it("formats like a console profile", () => {
    expect(formatPlaytime(0)).toBe("—");
    expect(formatPlaytime(30)).toBe("< 1 min");
    expect(formatPlaytime(2700)).toBe("45 min");
    expect(formatPlaytime(3600)).toBe("1 h");
    expect(formatPlaytime(12000)).toBe("3 h 20 min");
    expect(formatPlaytime(100 * 3600 + 1800)).toBe("100 h");
  });
  it("formats totals without contradicting the period values", () => {
    expect(formatTotalPlaytime(0)).toBe("0 h");
    expect(formatTotalPlaytime(30)).toBe("< 1 min");
    expect(formatTotalPlaytime(2700)).toBe("45 min");
    expect(formatTotalPlaytime(5400)).toBe("1,5 h");
  });
  it("formats hours and last played", () => {
    expect(formatHours(5400)).toBe("1,5");
    const now = Date.parse("2026-12-04T12:00:00Z");
    expect(formatLastPlayed("2026-12-04T11:59:30Z", now)).toBe("agora");
    expect(formatLastPlayed("2026-12-04T09:00:00Z", now)).toBe("há 3 h");
    expect(formatLastPlayed("2026-12-03T10:00:00Z", now)).toBe("ontem");
  });
});
