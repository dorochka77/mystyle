import { chromium } from "playwright-core";
import path from "node:path";
import { pathToFileURL } from "node:url";

const root = "/workspace/mystyle-mockups";
const pages = [
  "index.html",
  "landing-lux.html",
  "landing-pop.html",
  "landing-editorial.html",
  "landing-soft.html",
];
const viewports = [
  { name: "mobile", width: 390, height: 844 },
  { name: "desktop", width: 1440, height: 900 },
];

const browser = await chromium.launch({ channel: "chrome" });
for (const vp of viewports) {
  const context = await browser.newContext({
    viewport: { width: vp.width, height: vp.height },
    deviceScaleFactor: 2,
  });
  const page = await context.newPage();
  for (const file of pages) {
    const url = pathToFileURL(path.join(root, file)).href;
    await page.goto(url, { waitUntil: "load" });
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(250);
    const out = path.join(root, "shots", `${file.replace(".html", "")}-${vp.name}.png`);
    await page.screenshot({ path: out, fullPage: true });
    console.log("wrote", out);
  }
  await context.close();
}
await browser.close();
