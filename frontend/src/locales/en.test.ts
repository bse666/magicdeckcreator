import { describe, expect, it } from "vitest";
import en from "./en.json";

describe("English locale", () => {
  it("contains the required Fan Content Policy notice", () => {
    expect(en.footer.fanContent).toContain("Fan Content Policy");
    expect(en.footer.sources).toContain("Scryfall");
    expect(en.footer.sources).toContain("MTGJSON");
  });
});
