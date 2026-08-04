import fs from "node:fs";
import path from "node:path";

import { chromium } from "@playwright/test";

const allViewports = [
  [1440, 900],
  [1280, 800],
  [1024, 768],
  [768, 1024],
  [430, 932],
  [390, 844],
  [360, 800],
  [320, 800],
];
const selectedWidths = new Set(
  (process.env.QVET_CAPTURE_WIDTHS ?? "")
    .split(",")
    .map((value) => Number.parseInt(value.trim(), 10))
    .filter(Number.isFinite),
);
const viewports =
  selectedWidths.size > 0
    ? allViewports.filter(([width]) => selectedWidths.has(width))
    : allViewports;
const captureScreenshots = process.env.QVET_CAPTURE_SCREENSHOTS !== "0";
const origin = process.env.QVET_CAPTURE_ORIGIN ?? "http://127.0.0.1:3000";
const outputDirectory = path.resolve("test-results/visual-qa");

fs.mkdirSync(outputDirectory, { recursive: true });

async function launchBrowser() {
  try {
    return await chromium.launch();
  } catch (error) {
    if (process.platform !== "win32") throw error;
    console.warn(
      "Bundled Chromium unavailable; using installed Microsoft Edge.",
    );
    return chromium.launch({ channel: "msedge" });
  }
}

const browser = await launchBrowser();

try {
  for (const [width, height] of viewports) {
    const page = await browser.newPage({
      viewport: { width, height },
      deviceScaleFactor: 1,
    });
    const errors = [];

    page.on("console", (message) => {
      if (message.type() !== "error") return;
      const text = message.text();
      if (
        text.includes("webpack-hmr") ||
        text.includes("WebSocket connection")
      ) {
        return;
      }
      errors.push(text);
    });
    page.on("pageerror", (error) => errors.push(error.message));

    await page.goto(origin, { waitUntil: "domcontentloaded" });
    await page
      .waitForLoadState("networkidle", { timeout: 10_000 })
      .catch(() => undefined);
    for (const selector of [
      "#commercial-proof",
      "#technology",
      "#system-overview",
      "#product-status",
      "#quantum-verse",
      "#benchmark",
      "#difference",
      "#business-model",
      "#contact",
    ]) {
      await page.evaluate(
        (targetSelector) =>
          document.querySelector(targetSelector)?.scrollIntoView({
            block: "center",
          }),
        selector,
      );
      await page.waitForTimeout(150);
      if (selector === "#benchmark") {
        await page.waitForFunction(
          () =>
            [...document.querySelectorAll(".impact-proof__map img")].every(
              (image) => image.currentSrc.length > 0,
            ),
          undefined,
          { timeout: 10_000 },
        );
      }
    }
    await page.evaluate(() => window.scrollTo({ top: 0 }));

    const layout = await page.evaluate(() => {
      const systemHeading = document
        .querySelector(".system-section__heading")
        ?.getBoundingClientRect();
      const systemDetail = document
        .querySelector(".system-section__detail")
        ?.getBoundingClientRect();
      const overlap =
        systemHeading && systemDetail
          ? !(
              systemHeading.right <= systemDetail.left ||
              systemDetail.right <= systemHeading.left ||
              systemHeading.bottom <= systemDetail.top ||
              systemDetail.bottom <= systemHeading.top
            )
          : false;
      const depthElement = document.querySelector(".viewport-depth");
      const depth = depthElement?.getBoundingClientRect();
      const footer = document.querySelector("footer");
      const footerPaddingBottom = footer
        ? Number.parseFloat(getComputedStyle(footer).paddingBottom)
        : 0;
      const bodySelectors = [
        ".editorial-transition__body",
        ".commercial-proof__body",
        ".system-overview__body",
        ".product-status__prototype-body",
        ".system-section__detail",
        ".difference-section__body",
        ".business-model__body",
        ".impact-proof__body",
        ".contact-footer__email",
      ];
      const criticalBodyTooSmall = bodySelectors
        .map((selector) => document.querySelector(selector))
        .filter(Boolean)
        .some(
          (element) =>
            Number.parseFloat(getComputedStyle(element).fontSize) <
            (window.innerWidth <= 640 ? 16 : 17),
        );
      const publicTextThreshold = window.innerWidth <= 640 ? 15 : 14;
      const importantTextTooSmall = [
        ...document.querySelectorAll(
          ".proof-row__label, .proof-row dd, .impact-categories li",
        ),
      ].some(
        (element) =>
          Number.parseFloat(getComputedStyle(element).fontSize) <
          publicTextThreshold,
      );
      const technicalTextTooSmall = [
        ...document.querySelectorAll(".eyebrow, .mono-label"),
      ].some(
        (element) => Number.parseFloat(getComputedStyle(element).fontSize) < 12,
      );
      const navigationTooSmall = [
        ...document.querySelectorAll(".primary-nav a"),
      ].some(
        (element) => Number.parseFloat(getComputedStyle(element).fontSize) < 14,
      );
      const pairedMedia = [
        ...document.querySelectorAll(".prototype-media-pair__item"),
      ].map((element) => element.getBoundingClientRect());
      const mediaPairMismatch =
        pairedMedia.length !== 2 ||
        Math.abs(pairedMedia[0].width - pairedMedia[1].width) > 1 ||
        Math.abs(pairedMedia[0].height - pairedMedia[1].height) > 1 ||
        (window.innerWidth > 640
          ? Math.abs(pairedMedia[0].top - pairedMedia[1].top) > 1
          : pairedMedia[1].top < pairedMedia[0].bottom);

      const quantumVideos = [
        ...document.querySelectorAll(".quantum-video"),
      ].map((element) => element.getBoundingClientRect());
      const quantumVideoLayoutCorrect =
        quantumVideos.length === 2 &&
        Math.abs(quantumVideos[0].width - quantumVideos[1].width) <= 1 &&
        (window.innerWidth > 640
          ? Math.abs(quantumVideos[0].top - quantumVideos[1].top) <= 1
          : quantumVideos[1].top >= quantumVideos[0].bottom - 1);
      const quantumVideoAspectCorrect =
        quantumVideos.length === 2 &&
        quantumVideos.every(
          (video) => Math.abs(video.width / video.height - 16 / 9) <= 0.02,
        );

      const impactMaps = [
        ...document.querySelectorAll(".impact-proof__map img"),
      ].map((element) => ({
        currentSrc: element.currentSrc,
      }));
      const expectsDesktop = window.innerWidth >= 1025;
      const impactMapPairingCorrect =
        impactMaps.length === 2 &&
        impactMaps[0].currentSrc.includes(
          expectsDesktop
            ? "without-qvet-desktop"
            : "without-qvet-tablet-mobile",
        ) &&
        impactMaps[1].currentSrc.includes(
          expectsDesktop ? "with-qvet-desktop" : "with-qvet-tablet-mobile",
        );
      const impactMapLabels = [
        ...document.querySelectorAll(".impact-proof__map figcaption strong"),
      ].map((element) => element.textContent?.trim() ?? "");
      const impactMapLabelsCorrect =
        impactMapLabels[0] === "Fixed-time baseline" &&
        impactMapLabels[1] === "Quantum Verse";
      const impactMapRects = [
        ...document.querySelectorAll(".impact-proof__map-image"),
      ].map((element) => element.getBoundingClientRect());
      const impactMapLayoutCorrect =
        impactMapRects.length === 2 &&
        (window.innerWidth <= 640
          ? impactMapRects[1].top >= impactMapRects[0].bottom - 1
          : Math.abs(impactMapRects[0].top - impactMapRects[1].top) <= 1);
      const explorer = document
        .querySelector(".corridor-explorer")
        ?.getBoundingClientRect();
      const explorerWithinViewport = explorer
        ? explorer.left >= -1 && explorer.right <= window.innerWidth + 1
        : false;
      const explorerTargetsLargeEnough = [
        ...document.querySelectorAll(
          ".corridor-explorer button, .corridor-explorer input",
        ),
      ].every((element) => element.getBoundingClientRect().height >= 44);

      return {
        bottomDepthFixed:
          depth &&
          depthElement &&
          Math.abs(depth.bottom - window.innerHeight) <= 1 &&
          getComputedStyle(depthElement).position === "fixed",
        footerSafeSpace: depth ? footerPaddingBottom >= depth.height : false,
        horizontalOverflow:
          document.documentElement.scrollWidth -
          document.documentElement.clientWidth,
        impactMapLabelsCorrect,
        impactMapLayoutCorrect,
        impactMapPairingCorrect,
        impactMaps,
        explorerTargetsLargeEnough,
        explorerWithinViewport,
        criticalBodyTooSmall,
        importantTextTooSmall,
        mediaPairMismatch,
        navigationTooSmall,
        quantumVideoAspectCorrect,
        quantumVideoLayoutCorrect,
        systemCopyOverlap: overlap,
        technicalTextTooSmall,
      };
    });

    if (
      layout.horizontalOverflow > 1 ||
      layout.criticalBodyTooSmall ||
      layout.importantTextTooSmall ||
      layout.mediaPairMismatch ||
      layout.navigationTooSmall ||
      !layout.quantumVideoAspectCorrect ||
      !layout.quantumVideoLayoutCorrect ||
      layout.systemCopyOverlap ||
      layout.technicalTextTooSmall ||
      !layout.impactMapPairingCorrect ||
      !layout.impactMapLabelsCorrect ||
      !layout.impactMapLayoutCorrect ||
      !layout.explorerTargetsLargeEnough ||
      !layout.explorerWithinViewport ||
      !layout.bottomDepthFixed ||
      !layout.footerSafeSpace
    ) {
      throw new Error(
        `${width}x${height} layout failed: ${JSON.stringify(layout)}`,
      );
    }
    if (errors.length) {
      throw new Error(
        `${width}x${height} browser errors: ${errors.join(" | ")}`,
      );
    }

    if (captureScreenshots) {
      await page
        .locator(".corridor-explorer")
        .evaluate((element) => element.scrollIntoView({ block: "start" }));
      await page.waitForTimeout(100);
      await page
        .screenshot({
          path: path.join(outputDirectory, `${width}x${height}.jpg`),
          type: "jpeg",
          quality: 76,
          animations: "disabled",
        })
        .catch((error) => {
          console.warn(
            `${width}x${height}: screenshot skipped (${error.message})`,
          );
        });
    }
    console.log(`${width}x${height}: ${JSON.stringify(layout)}`);
    await page.close();
  }
} finally {
  await browser.close();
}
