import { describe, expect, it } from "vitest";
import en from "./en.json";
import de from "./de.json";

type Tree = { [key: string]: string | Tree };

function keys(tree: Tree, prefix = ""): string[] {
  return Object.entries(tree).flatMap(([key, value]) =>
    typeof value === "string"
      ? [`${prefix}${key}`]
      : keys(value, `${prefix}${key}.`),
  );
}

describe("locales", () => {
  it("only translate keys that exist in English", () => {
    const english = new Set(keys(en));
    expect(keys(de).filter((key) => !english.has(key))).toEqual([]);
  });

  it("name and describe every format", () => {
    for (const id of [
      "standard",
      "pioneer",
      "modern",
      "legacy",
      "vintage",
      "pauper",
    ]) {
      expect(en.formats.names).toHaveProperty(id);
      expect(en.formats.summaries).toHaveProperty(id);
    }
  });
});
