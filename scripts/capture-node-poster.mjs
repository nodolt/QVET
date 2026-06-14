import fs from "node:fs";
import os from "node:os";
import path from "node:path";

import { chromium } from "@playwright/test";
import sharp from "sharp";

const browserPaths = [
  process.env.CHROME_PATH,
  process.env.PROGRAMFILES &&
    path.join(
      process.env.PROGRAMFILES,
      "Google",
      "Chrome",
      "Application",
      "chrome.exe",
    ),
  process.env.PROGRAMFILES &&
    path.join(
      process.env.PROGRAMFILES,
      "Microsoft",
      "Edge",
      "Application",
      "msedge.exe",
    ),
  process.env["ProgramFiles(x86)"] &&
    path.join(
      process.env["ProgramFiles(x86)"],
      "Microsoft",
      "Edge",
      "Application",
      "msedge.exe",
    ),
].filter(Boolean);

const executablePath = browserPaths.find((candidate) =>
  fs.existsSync(candidate),
);

if (!executablePath) {
  throw new Error(
    "Chrome or Edge was not found. Set CHROME_PATH before generating the poster.",
  );
}

const origin = process.env.QVET_CAPTURE_ORIGIN ?? "http://localhost:3000";
const output = path.resolve("public/qvet-node-poster-v1.webp");
const temporaryPng = path.join(os.tmpdir(), "qvet-node-poster-source.png");
const browser = await chromium.launch({
  executablePath,
  headless: true,
  args: [
    "--enable-webgl",
    "--ignore-gpu-blocklist",
    "--enable-unsafe-swiftshader",
    "--use-angle=swiftshader",
  ],
});

try {
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 1,
  });
  page.on("console", (message) => {
    if (message.type() === "error") {
      console.error(`[browser] ${message.text()}`);
    }
  });
  page.on("pageerror", (error) => console.error(`[browser] ${error.message}`));

  await page.goto(`${origin}/#system-overview`, { waitUntil: "networkidle" });
  await page.locator(".node-experience").scrollIntoViewIfNeeded();
  await page.evaluate(() => window.scrollBy(0, -1));
  await page.evaluate(() => window.scrollBy(0, 1));
  try {
    await page.locator('.node-experience[data-ready="true"]').waitFor({
      state: "visible",
      timeout: 30_000,
    });
  } catch (error) {
    const state = await page
      .locator(".node-experience")
      .getAttribute("data-state");
    const position = await page
      .locator(".node-experience")
      .evaluate((element) => {
        const rect = element.getBoundingClientRect();
        return {
          top: rect.top,
          bottom: rect.bottom,
          height: rect.height,
          scrollY: window.scrollY,
          viewportHeight: window.innerHeight,
        };
      });
    throw new Error(
      `QVET Node did not become ready; state=${state}; position=${JSON.stringify(position)}`,
      {
        cause: error,
      },
    );
  }
  await page.waitForTimeout(1_000);
  await page.addStyleTag({
    content: `
      .node-section__copy { visibility: hidden !important; }
      .node-experience__frame::before,
      .node-experience__frame::after { display: none !important; }
    `,
  });
  await page.locator(".node-experience__frame").screenshot({
    path: temporaryPng,
    animations: "disabled",
  });

  await sharp(temporaryPng)
    .resize({ width: 1600, withoutEnlargement: true })
    .webp({ quality: 88, smartSubsample: true })
    .toFile(output);

  console.log(`Wrote ${output}`);
} finally {
  await browser.close();
  fs.rmSync(temporaryPng, { force: true });
}
