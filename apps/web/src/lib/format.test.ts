import { describe, expect, it } from "vitest";
import { humanize, isoDate, money, statusLabel } from "./format";

describe("money", () => {
  it("formats decimal strings without float math", () => {
    expect(money("41250.00")).toBe("$41,250.00");
    expect(money("1234567.5")).toBe("$1,234,567.50");
    expect(money("-12.345")).toBe("-$12.34");
    expect(money("0.1")).toBe("$0.10");
    expect(money(null)).toBe("—");
    expect(money("5000", "PKR")).toBe("Rs 5,000.00");
  });
});

describe("dates and labels", () => {
  it("formats ISO dates as calendar dates", () => {
    expect(isoDate("2024-02-29")).toBe("29 Feb 2024");
    expect(isoDate(null)).toBe("—");
  });
  it("never maps an unknown status to an approval", () => {
    expect(statusLabel("professionally_reviewed").tone).toBe("ok");
    expect(statusLabel("automated_estimate").tone).toBe("info");
    expect(statusLabel("something_new").tone).toBe("neutral");
    expect(humanize("aos_fee_paid")).toBe("Aos fee paid");
  });
});
