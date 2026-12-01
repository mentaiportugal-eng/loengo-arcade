import { describe, expect, it } from "vitest";

import { detectMobileOs, detectOperatingSystem, orderByPreferredOs } from "./device";

describe("detectMobileOs", () => {
  it.each([
    ["Mozilla/5.0 (Linux; Android 14; SM-A146B) AppleWebKit/537.36 Chrome/131 Mobile Safari/537.36", 5, "android"],
    ["Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148", 5, "ios"],
    ["Mozilla/5.0 (iPad; CPU OS 17_0 like Mac OS X) AppleWebKit/605.1.15", 5, "ios"],
    // iPadOS em modo "desktop": UA de Mac mas com ecrã tátil.
    ["Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15", 5, "ios"],
    ["Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15", 0, null],
    ["Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36", 0, null],
    ["Mozilla/5.0 (X11; Linux x86_64) Gecko/20100101 Firefox/133.0", 0, null],
  ] as const)("%s → %s", (ua, touch, expected) => {
    expect(detectMobileOs(ua, touch)).toBe(expected);
  });
});

describe("detectOperatingSystem", () => {
  it.each([
    ["Mozilla/5.0 (Windows NT 10.0; Win64; x64)", 0, "windows"],
    ["Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)", 0, "macos"],
    ["Mozilla/5.0 (X11; Linux x86_64)", 0, "linux"],
    ["Mozilla/5.0 (Linux; Android 14)", 5, "android"],
    ["curl/8.0", 0, null],
  ] as const)("%s → %s", (ua, touch, expected) => {
    expect(detectOperatingSystem(ua, touch)).toBe(expected);
  });
});

describe("orderByPreferredOs", () => {
  const releases = [{ os: "android" }, { os: "ios" }];

  it("põe primeiro o SO preferido", () => {
    expect(orderByPreferredOs(releases, "ios").map((r) => r.os)).toEqual(["ios", "android"]);
  });

  it("mantém a ordem sem preferência e não muta o original", () => {
    expect(orderByPreferredOs(releases, null)).toEqual(releases);
    orderByPreferredOs(releases, "ios");
    expect(releases[0]!.os).toBe("android");
  });
});
