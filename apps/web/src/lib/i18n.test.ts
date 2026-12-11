import { describe, expect, it } from "vitest";
import { dirFor, t } from "./i18n";

describe("i18n", () => {
  it("uses RTL only for Urdu script", () => {
    expect(dirFor("ur")).toBe("rtl");
    expect(dirFor("ur-Latn")).toBe("ltr");
    expect(dirFor("en")).toBe("ltr");
  });
  it("falls back to English then key", () => {
    expect(t("ur", "dashboard")).not.toBe("Dashboard");
    expect(t("ur", "nonexistent")).toBe("nonexistent");
  });
});
