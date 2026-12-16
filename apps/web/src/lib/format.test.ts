import { describe, expect, it } from "vitest";
import { humanize, isoDate, money, monthYear, statusLabel } from "./format";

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
  it("formats months for single- and double-digit days", () => {
    expect(monthYear("2026-12-01")).toBe("Dec 2026");
    expect(monthYear("2026-12-15")).toBe("Dec 2026");
    expect(monthYear("2025-01-09T00:00:00Z")).toBe("Jan 2025");
    expect(monthYear("2026-03")).toBe("Mar 2026");
    expect(monthYear(null)).toBe("—");
    expect(monthYear("not-a-date")).toBe("not-a-date");
  });
  it("keeps NVC upper-case in stage labels", () => {
    expect(humanize("nvc_processing")).toBe("NVC processing");
    expect(humanize("at_nvc")).toBe("At NVC");
    expect(humanize("documentarily_qualified")).toBe("Documentarily qualified");
  });
  it("never maps an unknown status to an approval", () => {
    expect(statusLabel("professionally_reviewed").tone).toBe("ok");
    expect(statusLabel("automated_estimate").tone).toBe("info");
    expect(statusLabel("something_new").tone).toBe("neutral");
    expect(humanize("aos_fee_paid")).toBe("Aos fee paid");
  });
});
