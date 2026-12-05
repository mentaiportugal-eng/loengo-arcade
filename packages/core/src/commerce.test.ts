import { describe, expect, it } from "vitest";

import { formatPrice, normalizeAngolanMobile, parseKwanza, paymentErrorText } from "./commerce";

describe("formatPrice", () => {
  it("shows free and kwanza amounts", () => {
    expect(formatPrice(0)).toBe("Grátis");
    expect(formatPrice(150000)).toBe("1 500 Kz");
    expect(formatPrice(5050)).toBe("50,5 Kz");
  });
});

describe("parseKwanza", () => {
  it("parses creator input into minor units", () => {
    expect(parseKwanza("1500")).toBe(150000);
    expect(parseKwanza("1 500,50 Kz")).toBe(150050);
    expect(parseKwanza("")).toBe(0);
    expect(parseKwanza("abc")).toBeNull();
    expect(parseKwanza("1.234")).toBeNull();
  });
});

describe("normalizeAngolanMobile", () => {
  it("matches the backend rules", () => {
    expect(normalizeAngolanMobile("923 456 789")).toBe("923456789");
    expect(normalizeAngolanMobile("+244 923-456-789")).toBe("923456789");
    expect(normalizeAngolanMobile("00244923456789")).toBe("923456789");
    expect(normalizeAngolanMobile("823456789")).toBeNull();
    expect(normalizeAngolanMobile("92345678")).toBeNull();
  });
});

it("maps payment error codes", () => {
  expect(paymentErrorText("insufficient_funds")).toBe("Saldo insuficiente.");
  expect(paymentErrorText("weird")).toContain("weird");
});
