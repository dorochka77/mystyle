import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const root = process.cwd();
const sources = () => [...sourceFiles(join(root, "src")), ...sourceFiles(join(root, "app"))];
function sourceFiles(directory: string): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name);
    return entry.isDirectory() ? sourceFiles(path) : /\.(ts|tsx)$/.test(path) && !path.includes(".test.") ? [path] : [];
  });
}
describe("design system boundaries", () => {
  it("keeps literal lengths, typography and palette values out of components", () => {
    for (const file of sources()) {
      const source = readFileSync(file, "utf8");
      expect(source, file).not.toMatch(/(?:text|leading|tracking|rounded|border|p[xytrbl]?|m[xytrbl]?|w|h|max-w|min-h|grid-cols|aspect)-\[(?:\d|#|rgb|clamp|minmax|min\(|max\()/);
      expect(source, file).not.toMatch(/#[a-f\d]{6}\b/i);
      expect(source, file).not.toMatch(/\b(?:bg|text|border|from|to|via)-(?:white|black|gray|red|green|orange|amber|neutral|slate|zinc)(?:-|\b)/);
    }
  });
  it("declares common control, layout and portrait tokens centrally", () => {
    const css = readFileSync(join(root, "app/globals.css"), "utf8");
    for (const token of ["--spacing-page-gutter", "--radius-action", "--radius-card", "--text-control", "--leading-heading", "--grid-template-columns-admin", "--aspect-portrait", "--space-safe-action", "--shadow-focus"]) {
      expect(css).toContain(`${token}:`);
    }
  });
});

it("styles keyboard focus on the visible upload/table/section surfaces and ships a real favicon", () => {
  const css = readFileSync(join(root, "app/globals.css"), "utf8");
  expect(css).toContain(".file-upload:has(input:focus-visible)");
  expect(css).toContain(".table-scroll:focus-visible");
  expect(css).toContain(".admin-heading:focus-visible");
  const icon = readFileSync(join(root, "app/favicon.ico"));
  expect([...icon.subarray(0, 4)]).toEqual([0, 0, 1, 0]);
  for (let index = 0; index < icon.readUInt16LE(4); index++) {
    const offset = icon.readUInt32LE(6 + index * 16 + 12);
    // Turbopack requires RGBA, not RGB, for PNG frames inside ICO.
    expect(icon.subarray(offset + 1, offset + 4).toString()).toBe("PNG");
    expect(icon[offset + 25]).toBe(6);
  }
});
