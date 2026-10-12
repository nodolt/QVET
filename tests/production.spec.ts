import { expect, test } from "@playwright/test";
import { address } from "@solana/kit";

import { AUTONOMY_TARGET_H3_CELL } from "../lib/autonomy/demo-data";
import {
  createMockPaymentSignatureHeader,
  decodePaymentRequiredHeader,
} from "../lib/autonomy/x402";

test.describe("production delivery", () => {
  test("serves production media with correct types and caching", async ({
    request,
  }) => {
    const assets = [
      {
        path: "/hero-section-video-desktop-v1.mp4",
        type: "video/mp4",
        cache: "immutable",
      },
      {
        path: "/hero-section-video-mobile-v1.mp4",
        type: "video/mp4",
        cache: "immutable",
      },
      {
        path: "/corridor-v2.mp4",
        type: "video/mp4",
        cache: "immutable",
      },
      {
        path: "/corridor-poster-v1.webp",
        type: "image/webp",
        cache: "immutable",
      },
      {
        path: "/Prototype-visualization-image.png",
        type: "image/png",
        cache: "max-age=86400",
      },
      {
        path: "/web-app-manifest-192x192.png",
        type: "image/png",
        cache: "max-age=86400",
      },
      {
        path: "/web-app-manifest-512x512.png",
        type: "image/png",
        cache: "max-age=86400",
      },
      {
        path: "/logo-button.svg",
        type: "image/svg+xml",
        cache: "max-age=3600",
      },
      {
        path: "/solana-logo-mark.svg",
        type: "image/svg+xml",
        cache: "immutable",
      },
      {
        path: "/qvet-node-desktop-v1.glb",
        type: "model/gltf-binary",
        cache: "immutable",
      },
      {
        path: "/qvet-node-mobile-v1.glb",
        type: "model/gltf-binary",
        cache: "immutable",
      },
      {
        path: "/qvet-node-poster-v1.webp",
        type: "image/webp",
        cache: "immutable",
      },
      {
        path: "/quantum-decision-queue-v1.mp4",
        type: "video/mp4",
        cache: "immutable",
      },
      {
        path: "/quantum-decision-lanes-v1.mp4",
        type: "video/mp4",
        cache: "immutable",
      },
      {
        path: "/quantum-decision-queue-v1.webp",
        type: "image/webp",
        cache: "immutable",
      },
      {
        path: "/quantum-decision-lanes-v1.webp",
        type: "image/webp",
        cache: "immutable",
      },
      {
        path: "/without-qvet-desktop.jpg",
        type: "image/jpeg",
        cache: "max-age=86400",
      },
      {
        path: "/with-qvet-desktop.jpg",
        type: "image/jpeg",
        cache: "max-age=86400",
      },
      {
        path: "/without-qvet-tablet-mobile.jpg",
        type: "image/jpeg",
        cache: "max-age=86400",
      },
      {
        path: "/with-qvet-tablet-mobile.jpg",
        type: "image/jpeg",
        cache: "max-age=86400",
      },
      ...[
        "/without-qvet-desktop-v1.avif",
        "/without-qvet-tablet-mobile-v1.avif",
        "/with-qvet-desktop-v1.avif",
        "/with-qvet-tablet-mobile-v1.avif",
      ].map((path) => ({
        path,
        type: "image/avif",
        cache: "immutable",
      })),
      ...[
        "/without-qvet-desktop-v1.webp",
        "/without-qvet-tablet-mobile-v1.webp",
        "/with-qvet-desktop-v1.webp",
        "/with-qvet-tablet-mobile-v1.webp",
      ].map((path) => ({
        path,
        type: "image/webp",
        cache: "immutable",
      })),
      ...[
        "/Delta.png",
        "/AzRy.png",
        "/Tbilisi-city-hall.png",
        "/Balcom-Group.png",
        "/sergek-group.png",
        "/Qaztech.png",
        "/Center-for-Management-Technologies-of-Yerevan-City.png",
      ].map((path) => ({
        path,
        type: "image/png",
        cache: "max-age=86400",
      })),
    ];

    for (const asset of assets) {
      const response = await request.get(asset.path);
      expect(response.ok(), asset.path).toBeTruthy();
      expect(response.headers()["content-type"]).toContain(asset.type);
      expect(response.headers()["cache-control"]).toContain(asset.cache);
    }

    for (const path of [
      "/hero-section-video-desktop-v1.mp4",
      "/hero-section-video-mobile-v1.mp4",
      "/corridor-v2.mp4",
    ]) {
      const rangeResponse = await request.get(path, {
        headers: { Range: "bytes=0-1023" },
      });
      expect([200, 206], path).toContain(rangeResponse.status());
      if (rangeResponse.status() === 206) {
        expect(rangeResponse.headers()["content-range"]).toMatch(
          /^bytes 0-1023\//,
        );
      }
    }
  });

  test("keeps a valid poster until hero playback is confirmed", async ({
    page,
  }) => {
    await page.goto("/");

    await expect(page.locator(".hero__eyebrow")).toHaveText(
      "Radar-powered traffic infrastructure",
    );
    await expect(page.locator(".hero__title")).toHaveText(
      /Coordinate city traffic\s*as one intelligent\s*network/,
    );
    await expect(page.locator(".hero__brand-line")).toContainText(
      "Move the city, not just the lights",
    );
    await expect(page.locator(".hero__cta")).toHaveCount(0);
    await expect(page.locator(".hero__proof")).toHaveCount(0);
    await expect(page.locator(".hero__proof-strip")).toHaveCount(0);
    const poster = page.locator(".hero__poster");
    const video = page.locator(".hero__video");
    await expect(poster).toBeVisible();
    await expect(video).toHaveAttribute(
      "src",
      "/hero-section-video-desktop-v1.mp4",
    );
    await expect
      .poll(() => video.getAttribute("data-state"))
      .toMatch(/^(playing|blocked|error|loading|poster)$/);

    const state = await video.getAttribute("data-state");
    if (state !== "playing") {
      await expect(video).toHaveCSS("opacity", "0");
      await expect(poster).toBeVisible();
    }
  });

  test("selects the smaller hero film on narrow viewports", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");

    await expect(page.locator(".hero__video")).toHaveAttribute(
      "src",
      "/hero-section-video-mobile-v1.mp4",
    );
  });

  test("keeps navigation persistent and tracks the active section", async ({
    page,
  }) => {
    await page.goto("/");
    const navigation = page.locator(".site-nav");

    await expect(navigation).toHaveCSS("position", "fixed");
    await page.locator("#quantum-verse").evaluate((element) =>
      element.scrollIntoView({
        block: "center",
      }),
    );
    await expect(navigation).toHaveAttribute("data-past-hero", "true");
    await expect(
      navigation.locator('a[href="#quantum-verse"]'),
    ).toHaveAttribute("aria-current", "page");
    await expect(navigation.locator(".nav-cta")).toHaveCount(0);

    const brand = navigation.locator('a.nav-brand[href="#top"]');
    await expect(brand).toBeVisible();
    const logo = brand.locator("svg.nav-brand__logo");
    await expect(logo).toBeVisible();
    await expect(logo).toHaveAttribute("viewBox", "0 0 233 78");
    const box = await logo.boundingBox();
    expect(box?.width ?? 0).toBeGreaterThan(40);
    expect(box?.height ?? 0).toBeGreaterThan(12);
  });

  test("publishes the generated favicon and app manifest set", async ({
    page,
    request,
  }) => {
    await page.goto("/");
    await expect(
      page.locator('meta[name="apple-mobile-web-app-title"]'),
    ).toHaveAttribute("content", "QVET.AI");
    await expect(page.locator('link[rel="manifest"]')).toHaveAttribute(
      "href",
      "/manifest.json",
    );

    for (const asset of [
      { path: "/icon0.svg", type: "image/svg+xml" },
      { path: "/icon1.png", type: "image/png" },
      { path: "/favicon.ico", type: "image/x-icon" },
      { path: "/apple-icon.png", type: "image/png" },
    ]) {
      const response = await request.get(asset.path);
      expect(response.ok(), asset.path).toBeTruthy();
      expect(response.headers()["content-type"]).toContain(asset.type);
    }

    const manifest = await request.get("/manifest.json");
    expect(manifest.ok()).toBeTruthy();
    expect(manifest.headers()["content-type"]).toContain(
      "application/manifest+json",
    );
    expect(await manifest.json()).toMatchObject({
      name: "QVET.AI",
      short_name: "QVET.AI",
      theme_color: "#050505",
      background_color: "#050505",
    });
  });

  test("loads prototype media near the viewport and retains its poster fallback", async ({
    page,
  }) => {
    await page.goto("/");
    const productStatus = page.locator("#product-status");
    const corridor = productStatus.locator(".corridor-media");
    const video = corridor.locator("video");
    const poster = corridor.locator(".corridor-media__poster");
    const prototypeImage = productStatus.locator(
      ".prototype-media-pair__image img",
    );

    await expect(video).not.toHaveAttribute("src", /corridor-v2\.mp4/);
    await productStatus.scrollIntoViewIfNeeded();
    await expect(video).toHaveAttribute("src", "/corridor-v2.mp4");
    await expect(poster).toBeVisible();
    await expect
      .poll(() => corridor.getAttribute("data-state"))
      .toMatch(/^(playing|blocked|error|loading|poster)$/);

    const state = await corridor.getAttribute("data-state");
    if (state !== "playing") {
      await expect
        .poll(async () => {
          const currentState = await corridor.getAttribute("data-state");
          const opacity = await video.evaluate(
            (element) => getComputedStyle(element).opacity,
          );
          return currentState === "playing" || opacity === "0";
        })
        .toBe(true);
      if ((await corridor.getAttribute("data-state")) !== "playing") {
        await expect(poster).toBeVisible();
      }
    }
    await expect(productStatus).not.toContainText("Built today");
    await expect(productStatus).not.toContainText("In development");
    await expect(productStatus).not.toContainText("Target specifications");
    await expect(productStatus).toContainText("Our technology readiness level");
    await expect(productStatus).not.toContainText("Technology readiness");
    await expect(productStatus).not.toContainText("Today at TRL");
    await expect(productStatus).not.toContainText("TRL 5 today");
    await expect(productStatus).not.toContainText("advancing to TRL 6");
    await expect(
      productStatus.locator('.trl-track__step[data-status="current"]'),
    ).toContainText("Current");
    await expect(
      productStatus.locator('.trl-track__step[data-status="next"]'),
    ).toContainText("Next");
    await expect(
      productStatus.locator('.trl-track__step[data-status="target"]'),
    ).toContainText("Target");
    await expect(productStatus).not.toContainText("\u2014");
    await expect(productStatus.locator(".trl-track__step")).toHaveCount(9);
    await expect(
      productStatus.locator(".trl-track__step[data-active] .trl-track__pin"),
    ).toBeVisible();
    await expect(productStatus.locator("#trl-readiness-detail")).toContainText(
      "Relevant environment validation",
    );
    await expect(productStatus).toContainText("Technical design targets");
    await expect(productStatus).toContainText("≥64");
    await expect(productStatus).not.toContainText("≥24");
    await expect(productStatus).not.toContainText(
      "Not footage of live traffic-light control",
    );
    await expect(productStatus.locator(".node-specs__item")).toHaveCount(7);
    await expect(productStatus.locator(".node-specs__row")).toHaveCount(2);
    await expect(productStatus.locator(".node-specs__item").first()).toHaveCSS(
      "border-radius",
      "50%",
    );
    await expect(prototypeImage).toBeVisible();
    await expect(prototypeImage).toHaveAttribute(
      "alt",
      /QVET Node sensing vehicles and pedestrian demand/i,
    );
    const videoBox = await corridor.boundingBox();
    const imageBox = await page
      .locator(".prototype-media-pair__image")
      .boundingBox();
    expect(videoBox).not.toBeNull();
    expect(imageBox).not.toBeNull();
    expect(videoBox!.width).toBeCloseTo(imageBox!.width, 0);
    expect(videoBox!.height).toBeCloseTo(imageBox!.height, 0);
  });

  test("renders Quantum Verse with a responsive two-video evidence band", async ({
    page,
  }) => {
    await page.goto("/");
    const quantum = page.locator("#quantum-verse");
    await quantum.scrollIntoViewIfNeeded();

    const videos = quantum.locator(".quantum-video");
    await expect(videos).toHaveCount(2);
    await expect(quantum).not.toContainText("A decision, made at the edge");
    await expect(quantum.locator(".quantum-example")).toHaveCount(0);
    await expect(quantum).toContainText("Estimate live state");
    await expect(quantum).toContainText("Read authenticated network state");
    await expect(quantum).toContainText(
      "Execute, verify, and measure the result",
    );
    await expect(quantum.locator(".system-stages li")).toHaveCount(5);
    const networkLayer = quantum.locator(".solana-network-layer__panel");
    await expect(networkLayer).toBeVisible();
    await expect(networkLayer).toContainText("Solana network layer");
    await expect(networkLayer).toContainText(
      "Decentralized physical infrastructure",
    );
    await expect(networkLayer.locator("h3")).toHaveText(
      "QVET is a Solana-native DePIN",
    );
    await expect(networkLayer).toContainText(
      "QVET Nodes make decisions locally, then participate in one shared and verifiable global network through Solana.",
    );
    await expect(
      networkLayer.locator('img[src="/solana-logo-mark.svg"]'),
    ).toBeVisible();
    await expect(
      networkLayer.locator(".solana-network-layer__items dt"),
    ).toHaveText(["Identity", "Shared state", "Proof"]);
    await expect(networkLayer).toContainText("Raw radar data stays local");
    const cityMesh = quantum.locator(".system-section__mesh .city-mesh");
    await expect(cityMesh).toContainText(
      "One city. Autonomous at every intersection.",
    );
    const meshLiveFeed = cityMesh.getByRole("button", {
      name: "Live Radar Feed",
    });
    await expect(meshLiveFeed).toHaveAttribute("aria-pressed", "false");
    await meshLiveFeed.click();
    await expect(meshLiveFeed).toHaveAttribute("aria-pressed", "true");
    await expect(cityMesh).toContainText(/Live sensor link|Replay fallback/);
    await cityMesh
      .getByRole("button", { name: "City Mesh Network View" })
      .click();
    await expect(cityMesh.getByRole("img")).toHaveAttribute(
      "aria-label",
      /16-node decentralized city traffic mesh/i,
    );
    await cityMesh.getByRole("button", { name: "64 nodes" }).click();
    await expect(cityMesh.getByRole("img")).toHaveAttribute(
      "aria-label",
      /64-node decentralized city traffic mesh/i,
    );
    await cityMesh
      .getByRole("button", { name: "Run emergency preemption" })
      .click();
    await expect(cityMesh).toContainText("Emergency corridor active");
    const explorer = networkLayer.locator(".corridor-explorer");
    await expect(explorer).toBeVisible();
    await expect(
      explorer.getByRole("button", { name: "Demo Replay" }),
    ).toHaveAttribute("aria-pressed", "true");
    await expect(explorer.locator(".corridor-epoch")).toHaveCount(3);
    await expect(
      explorer.getByRole("tab", { name: "Proof of Traffic ledger" }),
    ).toBeVisible();
    await explorer
      .getByRole("tab", { name: "Proof of Traffic ledger" })
      .click();
    await expect(explorer.locator(".pot-ledger__row")).toHaveCount(4);
    await expect(explorer).toContainText("Staked collateral");
    await expect(explorer).toContainText("Uptime credits");
    await expect(explorer).toContainText("Daily reward");
    await expect(explorer).toContainText("Challenge status");
    await explorer.getByRole("tab", { name: "Epoch ledger" }).click();
    await explorer.getByRole("button", { name: "Verify root" }).first().click();
    await expect(explorer).toContainText("Cryptographic match");
    await explorer.getByRole("searchbox").fill("2Tgacv5");
    await expect(explorer.locator(".corridor-epoch")).toHaveCount(1);
    await explorer.getByRole("searchbox").fill("");
    await expect(
      networkLayer.locator('.solana-network-layer__diagram[role="img"]'),
    ).toHaveAttribute(
      "aria-label",
      /direct low-latency link.*Solana-backed shared network state/i,
    );
    await expect(
      page.getByText(/Solana-native DePIN/, { exact: true }),
    ).toHaveCount(1);
    await expect(quantum).not.toContainText(
      "not a generative AI or language model",
    );
    await expect(videos.nth(0)).toContainText("Vehicle and queue tracking");
    await expect(videos.nth(1)).toContainText(
      "Multi-lane traffic-state estimation",
    );
    await expect(videos.nth(0).locator("video")).toHaveAttribute(
      "src",
      "/quantum-decision-queue-v1.mp4",
    );
    await expect(videos.nth(1).locator("video")).toHaveAttribute(
      "src",
      "/quantum-decision-lanes-v1.mp4",
    );
    await expect(videos.nth(0).locator("video")).toHaveAttribute(
      "poster",
      "/quantum-decision-queue-v1.webp",
    );
    await expect(videos.nth(1).locator("video")).toHaveAttribute(
      "poster",
      "/quantum-decision-lanes-v1.webp",
    );

    const desktopFirst = await videos.nth(0).boundingBox();
    const desktopSecond = await videos.nth(1).boundingBox();
    expect(desktopFirst).not.toBeNull();
    expect(desktopSecond).not.toBeNull();
    expect(desktopFirst!.y).toBeCloseTo(desktopSecond!.y, 0);
    expect(desktopFirst!.width).toBeCloseTo(desktopSecond!.width, 0);
    expect(desktopFirst!.height).toBeCloseTo(desktopSecond!.height, 0);

    await page.setViewportSize({ width: 390, height: 844 });
    const mobileFirst = await videos.nth(0).boundingBox();
    const mobileSecond = await videos.nth(1).boundingBox();
    expect(mobileFirst).not.toBeNull();
    expect(mobileSecond).not.toBeNull();
    expect(mobileSecond!.y).toBeGreaterThanOrEqual(
      mobileFirst!.y + mobileFirst!.height,
    );
    expect(mobileFirst!.width).toBeCloseTo(mobileSecond!.width, 0);
    const explorerBox = await explorer.boundingBox();
    expect(explorerBox).not.toBeNull();
    expect(explorerBox!.x).toBeGreaterThanOrEqual(0);
    expect(explorerBox!.x + explorerBox!.width).toBeLessThanOrEqual(390);
    const meshBox = await cityMesh.boundingBox();
    expect(meshBox).not.toBeNull();
    expect(meshBox!.x).toBeGreaterThanOrEqual(0);
    expect(meshBox!.x + meshBox!.width).toBeLessThanOrEqual(390);

    for (const viewport of [
      { width: 1440, height: 900 },
      { width: 1280, height: 800 },
      { width: 1024, height: 768 },
      { width: 768, height: 1024 },
      { width: 430, height: 932 },
      { width: 390, height: 844 },
      { width: 360, height: 800 },
      { width: 320, height: 800 },
    ]) {
      await page.setViewportSize(viewport);
      await cityMesh.scrollIntoViewIfNeeded();
      const bounds = await cityMesh.boundingBox();
      expect(bounds).not.toBeNull();
      expect(bounds!.x).toBeGreaterThanOrEqual(-1);
      expect(bounds!.x + bounds!.width).toBeLessThanOrEqual(viewport.width + 1);
      expect(
        await page.evaluate(
          () =>
            document.documentElement.scrollWidth -
            document.documentElement.clientWidth,
        ),
      ).toBeLessThanOrEqual(1);
    }
  });

  test("keeps the bottom depth treatment fixed and non-interactive", async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    const depth = page.locator(".viewport-depth");
    const before = await depth.boundingBox();
    expect(before).not.toBeNull();
    await expect(depth).toHaveCSS("position", "fixed");
    await expect(depth).toHaveCSS("pointer-events", "none");

    for (const selector of [
      "#system-overview",
      "#product-status",
      "#quantum-verse",
      "#benchmark",
      "#contact",
    ]) {
      await page.locator(selector).scrollIntoViewIfNeeded();
      const after = await depth.boundingBox();
      expect(after).not.toBeNull();
      expect(after!.y).toBeCloseTo(before!.y, 0);
    }

    expect(before!.height).toBeGreaterThan(page.viewportSize()!.height * 0.07);
    expect(before!.height).toBeLessThan(page.viewportSize()!.height * 0.18);
    expect(
      Number(
        await depth.evaluate((element) => getComputedStyle(element).zIndex),
      ),
    ).toBeLessThan(
      Number(
        await page
          .locator(".site-nav")
          .evaluate((element) => getComputedStyle(element).zIndex),
      ),
    );
  });

  test("locks mobile scroll, contains focus, and restores focus", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");
    const toggle = page.locator(".nav-toggle");

    await expect(toggle).toHaveAccessibleName("Menu");
    await toggle.click();
    await expect(toggle).toHaveAttribute("aria-expanded", "true");
    await expect(page.locator("body")).toHaveAttribute("data-nav-open", "true");
    await expect(page.locator("body")).toHaveCSS("position", "fixed");
    await expect(page.locator("main")).toHaveAttribute("inert", "");
    await expect(page.locator(".primary-nav a").first()).toBeFocused();

    await page.keyboard.press("Escape");
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    await expect(toggle).toBeFocused();
    await expect(page.locator("body")).not.toHaveAttribute("data-nav-open");
  });

  test("preserves native wheel scrolling over the Node stage", async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");
    const stage = page.locator(".node-experience__frame");
    await stage.scrollIntoViewIfNeeded();
    await stage.hover();
    const before = await page.evaluate(() => window.scrollY);

    await page.mouse.wheel(0, 420);
    await expect
      .poll(() => page.evaluate(() => window.scrollY))
      .toBeGreaterThan(before);
  });

  test("uses conventional plus and minus camera-distance semantics", async ({
    page,
  }, testInfo) => {
    test.skip(
      testInfo.project.name === "webkit",
      "Windows WebKit headless WebGL is unstable; other engines cover camera semantics.",
    );
    test.setTimeout(60_000);
    await page.goto("/");
    const experience = page.locator(".node-experience");
    await experience.scrollIntoViewIfNeeded();
    await expect(experience).toHaveAttribute("data-ready", "true", {
      timeout: 20_000,
    });

    const liveFeed = experience.getByRole("button", {
      name: "Live Radar Feed",
    });
    await expect(liveFeed).toHaveAttribute("aria-pressed", "false");
    await liveFeed.click();
    await expect(liveFeed).toHaveAttribute("aria-pressed", "true");
    await expect(experience).toContainText(/Live sensor link|Replay fallback/);

    const reset = page.locator('button[aria-label="Reset QVET Node view"]');
    await reset.click();
    await expect(experience).toHaveAttribute("data-camera-distance", /\d/);
    const resetDistance = Number(
      await experience.getAttribute("data-camera-distance"),
    );

    const zoomIn = page.locator('button[aria-label="Zoom in on QVET Node"]');
    await zoomIn.focus();
    await page.keyboard.press("Enter");
    await expect
      .poll(
        async () =>
          Number(await experience.getAttribute("data-camera-distance")),
        { timeout: 10_000, intervals: [200, 500, 1000] },
      )
      .toBeLessThan(resetDistance);

    const zoomedInDistance = Number(
      await experience.getAttribute("data-camera-distance"),
    );
    const zoomOut = page.locator(
      'button[aria-label="Zoom out from QVET Node"]',
    );
    await zoomOut.focus();
    await page.keyboard.press("Enter");
    await expect
      .poll(
        async () =>
          Number(await experience.getAttribute("data-camera-distance")),
        { timeout: 10_000, intervals: [200, 500, 1000] },
      )
      .toBeGreaterThan(zoomedInDistance);

    await zoomOut.focus();
    await page.keyboard.press("Enter");
    await expect
      .poll(
        async () =>
          Number(await experience.getAttribute("data-camera-distance")),
        { timeout: 10_000, intervals: [200, 500, 1000] },
      )
      .toBeGreaterThan(resetDistance);
  });

  test("keeps zoom controls operable with touch input", async ({
    browser,
    baseURL,
  }, testInfo) => {
    test.skip(
      testInfo.project.name !== "chromium",
      "Chromium provides the mobile touch interaction evidence.",
    );
    test.setTimeout(60_000);

    const context = await browser.newContext({
      hasTouch: true,
      isMobile: true,
      viewport: { width: 390, height: 844 },
    });
    try {
      const page = await context.newPage();
      await page.goto(baseURL ?? "http://127.0.0.1:3000");

      const experience = page.locator(".node-experience");
      await experience.scrollIntoViewIfNeeded();
      await expect(experience).toHaveAttribute("data-ready", "true", {
        timeout: 20_000,
      });

      await page.locator('button[aria-label="Reset QVET Node view"]').tap();
      await expect(experience).toHaveAttribute("data-camera-distance", /\d/);
      const resetDistance = Number(
        await experience.getAttribute("data-camera-distance"),
      );

      await page.locator('button[aria-label="Zoom in on QVET Node"]').tap();
      await expect
        .poll(async () =>
          Number(await experience.getAttribute("data-camera-distance")),
        )
        .toBeLessThan(resetDistance);
    } finally {
      await context.close();
    }
  });

  test("uses static media states when reduced motion is requested", async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");

    await expect(page.locator(".hero__video")).toHaveAttribute(
      "data-state",
      "poster",
    );
    await page.locator(".node-experience").scrollIntoViewIfNeeded();
    await expect(page.locator(".node-experience")).toHaveAttribute(
      "data-state",
      "unsupported",
    );
    await expect(page.locator(".corridor-media")).toHaveAttribute(
      "data-state",
      "poster",
    );
    await expect(page.locator(".corridor-media__video")).toHaveCSS(
      "display",
      "none",
    );
    await expect(page.locator(".reveal").first()).not.toHaveAttribute(
      "data-reveal",
      "pending",
    );
  });

  test("keeps video sources detached when data saver is enabled", async ({
    page,
  }) => {
    await page.addInitScript(() => {
      Object.defineProperty(navigator, "connection", {
        configurable: true,
        value: { effectiveType: "4g", saveData: true },
      });
    });
    await page.goto("/");
    await page.locator(".corridor-media").scrollIntoViewIfNeeded();

    await expect(page.locator(".corridor-media")).toHaveAttribute(
      "data-state",
      "poster",
    );
    await expect(page.locator(".corridor-media__video")).not.toHaveAttribute(
      "src",
    );
  });

  test("reveals content once without changing native scroll behavior", async ({
    page,
  }) => {
    await page.goto("/");
    const reveal = page.locator(".prototype-media-pair");
    await reveal.scrollIntoViewIfNeeded();
    await expect(reveal).toHaveAttribute("data-reveal", "visible");
    await expect(reveal).toHaveCSS("opacity", "1");

    await page.locator("#top").scrollIntoViewIfNeeded();
    await expect(reveal).toHaveAttribute("data-reveal", "visible");
  });

  test("publishes canonical metadata and indexable production routes", async ({
    page,
    request,
  }) => {
    await page.goto("/");
    await expect(page).toHaveTitle(
      "QVET | Radar-powered edge AI for coordinated city traffic",
    );
    await expect(page.locator('link[rel="canonical"]')).toHaveAttribute(
      "href",
      "https://qvet.ai",
    );
    await expect(page.locator('meta[property="og:image"]')).toHaveAttribute(
      "content",
      /\/opengraph-image/,
    );
    await expect(page.locator('meta[name="description"]')).toHaveAttribute(
      "content",
      /radar-powered edge AI infrastructure.*Solana-backed shared network state.*one verifiable network/i,
    );
    expect(await page.locator("body").innerText()).not.toContain(
      String.fromCodePoint(0x2014),
    );

    const robots = await request.get("/robots.txt");
    expect(robots.ok()).toBeTruthy();
    expect(await robots.text()).toContain(
      "Sitemap: https://qvet.ai/sitemap.xml",
    );
  });

  test("publishes the simulation benchmark without commercial metrics", async ({
    page,
  }) => {
    await page.goto("/");
    const benchmark = page.locator("#benchmark");
    await benchmark.scrollIntoViewIfNeeded();

    await expect(benchmark).toContainText("Same-input simulation benchmark");
    await expect(benchmark).toContainText("34%");
    await expect(benchmark).toContainText("lower simulated congestion");
    await expect(benchmark).toContainText("16-intersection");
    await expect(benchmark).toContainText("waiting time and queue pressure");
    await expect(benchmark).not.toContainText("$140,000");
    await expect(benchmark).not.toContainText("$4.6M");
    await expect(benchmark).not.toContainText("20–35%");
    await expect(benchmark).not.toContainText("8–12%");
    await expect(benchmark.locator(".impact-proof__map").nth(0)).toContainText(
      "Fixed-time baseline",
    );
    await expect(benchmark.locator(".impact-proof__map").nth(1)).toContainText(
      "Quantum Verse",
    );
    await expect(benchmark.locator(".impact-proof__result")).toContainText(
      "34%",
    );
    await expect(
      benchmark.locator(".impact-proof__method summary"),
    ).toContainText("View benchmark methodology");
    await benchmark.locator(".impact-proof__method summary").click();
    await expect(benchmark.locator(".impact-proof__method p")).toContainText(
      "reviewed by DELTA traffic engineers",
    );
    await expect
      .poll(() =>
        benchmark
          .locator(".impact-proof__map")
          .nth(0)
          .locator("img")
          .evaluate((img) => (img as HTMLImageElement).currentSrc),
      )
      .toMatch(/without-qvet-(desktop|tablet-mobile)/);
    await expect
      .poll(() =>
        benchmark
          .locator(".impact-proof__map")
          .nth(1)
          .locator("img")
          .evaluate((img) => (img as HTMLImageElement).currentSrc),
      )
      .toMatch(/with-qvet-(desktop|tablet-mobile)/);
    await expect(page.locator("#company, .team, .team-roster")).toHaveCount(0);
    await expect(page.locator(".primary-nav")).not.toContainText("Company");
    await expect(page.locator("body")).not.toContainText(/SUMO/i);
  });

  test("serves viewport-specific impact map art direction", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");
    await page.locator(".impact-proof__media").scrollIntoViewIfNeeded();
    await expect
      .poll(() =>
        page
          .locator(".impact-proof__map")
          .nth(0)
          .locator("img")
          .evaluate((img) => (img as HTMLImageElement).currentSrc),
      )
      .toMatch(/without-qvet-desktop/);
    await expect
      .poll(() =>
        page
          .locator(".impact-proof__map")
          .nth(1)
          .locator("img")
          .evaluate((img) => (img as HTMLImageElement).currentSrc),
      )
      .toMatch(/with-qvet-desktop/);

    await page.setViewportSize({ width: 390, height: 844 });
    await page.reload();
    await page.locator(".impact-proof__media").scrollIntoViewIfNeeded();
    await expect
      .poll(() =>
        page
          .locator(".impact-proof__map")
          .nth(0)
          .locator("img")
          .evaluate((img) => (img as HTMLImageElement).currentSrc),
      )
      .toMatch(/without-qvet-tablet-mobile/);
    await expect
      .poll(() =>
        page
          .locator(".impact-proof__map")
          .nth(1)
          .locator("img")
          .evaluate((img) => (img as HTMLImageElement).currentSrc),
      )
      .toMatch(/with-qvet-tablet-mobile/);
  });

  test("keeps the contact footer email-first for both audiences", async ({
    page,
  }) => {
    await page.goto("/");
    const footer = page.locator("#contact");
    await footer.scrollIntoViewIfNeeded();

    await expect(footer.locator(".contact-footer__card")).toHaveCount(2);
    await expect(footer).toContainText("For cities and integrators");
    await expect(footer).toContainText("For investors");
    await expect(footer).not.toContainText("Plan a pilot");
    await expect(footer).not.toContainText("Request investor materials");
    await expect(footer.locator(".contact-footer__card-cta")).toHaveCount(0);
    await expect(footer.locator('a[href="mailto:contact@qvet.ai"]')).toHaveText(
      "contact@qvet.ai",
    );
    const brand = footer.locator('a.contact-footer__brand[href="#top"]');
    await expect(brand).toBeVisible();
    await expect(brand.locator("svg.nav-brand__logo")).toBeVisible();
    await expect(footer.locator(".contact-footer__copyright")).toHaveText(
      "© 2026 Quantum Verse Elevated Traffic. All rights reserved.",
    );
    await expect(
      footer.locator('a.contact-footer__top[href="#top"]'),
    ).toHaveText("Back to top ↑");
  });

  test("presents the investor-led sections in narrative order", async ({
    page,
  }) => {
    await page.goto("/");
    await expect
      .poll(() =>
        page
          .locator("main > section")
          .evaluateAll((sections) => sections.map((section) => section.id)),
      )
      .toEqual([
        "top",
        "commercial-proof",
        "technology",
        "system-overview",
        "quantum-verse",
        "product-status",
        "benchmark",
        "difference",
        "business-model",
      ]);
    await expect(page.locator("#markets")).toHaveCount(0);
    await expect(page.locator('a[href="#markets"]')).toHaveCount(0);
    await expect(page.locator("#commercial-proof")).toContainText(
      "Paid city demand. Regional deployment access.",
    );
    await expect(page.locator("#technology")).toContainText(
      "Traffic is a network problem. Most signals still act alone.",
    );
    await expect(page.locator("#technology")).toContainText("62%");
    await expect(page.locator("#technology")).toContainText("19–44%");
    await expect(page.locator("#technology")).toContainText("500K–5M");
    await expect(page.locator("#technology")).toContainText("$85.8B");
    await expect(page.locator("#technology")).not.toContainText("Istanbul");
    await expect(page.locator("#system-overview")).toContainText(
      "Every intersection gets its own sensing and decision layer",
    );
    await expect(page.locator("#system-overview")).toContainText(
      "Privacy-preserving multi-radar perception at the intersection",
    );
    await expect(page.locator("#system-overview")).toContainText(
      "Time-critical control remains at the edge",
    );
    await expect(page.locator("#system-overview")).toContainText(
      "Solana-backed shared state with low-latency local coordination",
    );
    await expect(
      page.locator("#system-overview .system-overview__copy"),
    ).not.toContainText("GHz");
    await expect(page.locator("#system-overview")).not.toContainText("mmWave");
    await expect(page.locator("#system-overview")).not.toContainText("NTCIP");
    const diagnostics = page.locator("#system-overview .hardware-diagnostics");
    await expect(diagnostics).toBeVisible();
    await expect(diagnostics).toContainText("77 GHz RF");
    await expect(diagnostics).toContainText("300 m");
    await expect(diagnostics).toContainText("IP68 sealed");
    await expect(diagnostics).toContainText("500 ms watchdog");
    await expect(page.locator("#product-status")).toContainText(
      "Software validated. Hardware moving into field testing.",
    );
    await expect(page.locator("#quantum-verse")).toContainText(
      "Local decisions. Shared network intelligence.",
    );
    await expect(page.locator("#benchmark")).toContainText(
      "Same network. Same demand. Different signal intelligence.",
    );
    await expect(page.locator("#difference")).toContainText(
      "Integrated sensing and decentralized control for cities legacy systems under-serve.",
    );
    await expect(page.locator("#business-model")).toContainText(
      "Start with one corridor. Expand through the network.",
    );
    await expect(
      page.locator("#difference .difference-table tr[data-highlight] th"),
    ).toHaveText("QVET");
    await expect(
      page.locator("#difference .difference-table tr[data-highlight]"),
    ).toContainText("Node-to-node + authenticated shared state");
    await expect(page.locator("#business-model")).not.toContainText(
      /token rewards|staking|NFTs|TVL|DAO governance|crypto payments/i,
    );
  });

  test("showcases commercial proof", async ({ page }) => {
    await page.goto("/");
    const commercial = page.locator("#commercial-proof");
    await commercial.scrollIntoViewIfNeeded();

    await expect(commercial).toContainText("Commercial proof");
    await expect(commercial).toContainText("$140,000");
    await expect(commercial).toContainText("Signed LOIs");
    await expect(commercial).toContainText("Paying customer");
    await expect(commercial).toContainText("Implementation partners");
    await expect(commercial).toContainText("Regional partners");
    await expect(commercial).not.toContainText(
      "LOIs are nonbinding and are not recognized revenue",
    );
    await expect(
      commercial.locator('img[alt="Tbilisi City Hall logo"]'),
    ).toBeVisible();
    await expect(
      commercial.locator(".commercial-proof__role").first(),
    ).toBeVisible();
    await expect(
      commercial.locator(".commercial-proof__group").nth(0),
    ).toBeVisible();
    await expect(
      commercial.locator(".commercial-proof__group").nth(1),
    ).toBeVisible();
    await expect(
      commercial.locator(".commercial-proof__group").nth(2),
    ).toBeVisible();

    const groups = commercial.locator(".commercial-proof__group");
    const groupCount = await groups.count();
    expect(groupCount).toBe(3);
    const viewportWidth = (await page.viewportSize())?.width ?? 0;
    if (viewportWidth >= 901) {
      const firstBox = await groups.nth(0).boundingBox();
      const secondBox = await groups.nth(1).boundingBox();
      const thirdBox = await groups.nth(2).boundingBox();
      expect(firstBox).not.toBeNull();
      expect(secondBox).not.toBeNull();
      expect(thirdBox).not.toBeNull();
      expect(Math.abs(firstBox!.y - secondBox!.y)).toBeLessThan(8);
      expect(Math.abs(secondBox!.y - thirdBox!.y)).toBeLessThan(8);
    }

    const cards = commercial.locator(".commercial-proof__logos li");
    const cardHeights = await cards.evaluateAll((items) =>
      items.map((item) => item.getBoundingClientRect().height),
    );
    expect(cardHeights.length).toBeGreaterThan(1);
    const tallest = Math.max(...cardHeights);
    const shortest = Math.min(...cardHeights);
    expect(tallest - shortest).toBeLessThan(2);
  });

  test("loads the complete page without failed requests or console errors", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const failedRequests: string[] = [];

    page.on("console", (message) => {
      if (message.type() === "error") consoleErrors.push(message.text());
    });
    page.on("requestfailed", (request) => {
      const errorText = request.failure()?.errorText ?? "";
      const url = request.url();
      const isExpectedHeroAbort =
        url.endsWith("/hero-section-video-desktop-v1.mp4") &&
        errorText.includes("ERR_ABORTED");
      if (isExpectedHeroAbort) return;

      failedRequests.push(`${request.method()} ${url} ${errorText}`);
    });

    await page.goto("/", { waitUntil: "networkidle" });
    await page.locator("footer").scrollIntoViewIfNeeded();
    await page.waitForTimeout(750);

    expect(consoleErrors).toEqual([]);
    expect(failedRequests).toEqual([]);
  });
});

test.describe("autonomy operator console", () => {
  for (const viewport of [
    { width: 1440, height: 900 },
    { width: 1280, height: 800 },
    { width: 1024, height: 768 },
    { width: 768, height: 1024 },
    { width: 430, height: 932 },
    { width: 390, height: 844 },
    { width: 360, height: 800 },
    { width: 320, height: 800 },
  ]) {
    test(`keeps the autonomy console within ${viewport.width}px`, async ({
      page,
    }) => {
      await page.setViewportSize(viewport);
      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.goto("/autonomy", { waitUntil: "networkidle" });

      await expect(page.locator("h1")).toHaveCount(1);
      await expect(page.locator("main#main-content")).toBeVisible();
      await expect(page.locator(".autonomy-canvas")).toBeVisible();
      await expect(page.locator(".autonomy-table tbody tr")).toHaveCount(12);
      await expect(page.locator(".autonomy-nav__links")).toBeVisible();

      const layout = await page.evaluate(() => ({
        horizontalOverflow:
          document.documentElement.scrollWidth -
          document.documentElement.clientWidth,
        overflowSources: Array.from(document.querySelectorAll("body *"))
          .map((element) => {
            const rect = element.getBoundingClientRect();
            return {
              name:
                element.id ||
                element.classList.item(0) ||
                element.tagName.toLowerCase(),
              left: Math.round(rect.left),
              right: Math.round(rect.right),
            };
          })
          .filter(
            (element) =>
              element.left < -1 || element.right > window.innerWidth + 1,
          )
          .slice(0, 12),
      }));
      expect(
        layout.horizontalOverflow,
        JSON.stringify(layout.overflowSources),
      ).toBeLessThanOrEqual(1);

      const canvasBox = await page.locator(".autonomy-canvas").boundingBox();
      expect(canvasBox).not.toBeNull();
      expect(canvasBox?.x ?? -1).toBeGreaterThanOrEqual(0);
      expect((canvasBox?.x ?? 0) + (canvasBox?.width ?? 0)).toBeLessThanOrEqual(
        viewport.width + 1,
      );
    });
  }

  test("executes one fee-bearing settlement and rejects replay", async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/autonomy");
    const settlement = page.locator("#settlement");
    await settlement.scrollIntoViewIfNeeded();

    const settleButton = settlement.getByRole("button", {
      name: /Run Local Escrow Settlement/,
    });
    await expect(settleButton).toBeEnabled();
    await settleButton.click();
    await expect(settlement).toContainText("47.50 USDC");
    await expect(settlement).toContainText("2.45 USDC");
    await expect(settlement).toContainText("0.05 USDC");
    await expect(settlement).toContainText("Local settlement confirmed");

    await settlement
      .getByRole("button", { name: /Attempt Duplicate Claim/ })
      .click();
    await expect(settlement.getByRole("alert")).toContainText(
      "reward claim already exists",
    );
  });

  test("keeps behavior selection keyboard operable", async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/autonomy");
    const behavior = page.locator("#behavior");
    await behavior.scrollIntoViewIfNeeded();
    const accelerate = behavior.getByRole("button", { name: /ACCELERATE/ });
    await accelerate.focus();
    await page.keyboard.press("Space");
    await expect(accelerate).toHaveAttribute("aria-pressed", "true");
  });
});

test.describe("autonomy paid WorldGraph route", () => {
  test("challenges, settles, serves the tile, and rejects replay", async ({
    request,
  }) => {
    const tileId = AUTONOMY_TARGET_H3_CELL;
    const path = `/api/autonomy/v1/world/tiles/${encodeURIComponent(tileId)}`;
    const unpaid = await request.get(path);

    expect(unpaid.status()).toBe(402);
    expect(unpaid.headers()["payment-required"]).toBeTruthy();
    expect(unpaid.headers()["x-payment"]).toBeUndefined();

    const paymentRequiredHeader = unpaid.headers()["payment-required"];
    expect(paymentRequiredHeader).toBeTruthy();
    const requirement = decodePaymentRequiredHeader(paymentRequiredHeader);
    const paymentSignature = createMockPaymentSignatureHeader(
      requirement,
      address("7oC6fUPzwx7ESSwFYFLQLnqWcodRZra1zVkJwqi2sBdw"),
    );
    const paid = await request.get(path, {
      headers: { "PAYMENT-SIGNATURE": paymentSignature },
    });

    expect(paid.status()).toBe(200);
    expect(paid.headers()["payment-response"]).toBeTruthy();
    expect(paid.headers()["x-payment-settlement-signature"]).toBeTruthy();
    await expect(paid.json()).resolves.toMatchObject({
      schema: "qvet.world_tile/1",
      schema_version: 1,
      tile_id: tileId,
      coordinate_frame: "local_enu",
    });

    const replay = await request.get(path, {
      headers: { "PAYMENT-SIGNATURE": paymentSignature },
    });
    expect(replay.status()).toBe(402);
    await expect(replay.json()).resolves.toMatchObject({
      x402Version: 2,
      error: "duplicate_settlement",
    });
  });
});

test.describe("autonomy unified demo", () => {
  for (const width of [1440, 390, 320]) {
    test(`keeps the operational demo within ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto("/autonomy/demo");
      await expect(
        page.getByRole("heading", { name: "QVET Autonomy operational demo" }),
      ).toBeAttached();
      await expect(page.locator("canvas")).toBeVisible();
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      );
      expect(overflow).toBeLessThanOrEqual(1);
    });
  }

  test("replays the artifact, settles once, and rejects the duplicate claim", async ({
    page,
  }) => {
    await page.goto("/autonomy/demo");
    await page.getByRole("button", { name: "System proof" }).click();
    await page.getByRole("button", { name: /Fund \d+ cell campaign/ }).click();
    await page.getByRole("button", { name: "2x" }).click();
    await page.getByRole("button", { name: "Play", exact: true }).click();
    const settle = page.getByRole("button", { name: "Settle Reward" });
    await expect(settle).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText("100%", { exact: true })).toBeVisible();
    await settle.click();
    const duplicate = page.getByRole("button", {
      name: "Attempt Duplicate Claim",
    });
    await expect(duplicate).toBeVisible();
    await duplicate.click();
    await expect(page.getByText(/Claim rejected:/)).toBeVisible();
  });

  test("switches between BEV, 3D perspective, and coordinate frames", async ({
    page,
  }) => {
    await page.goto("/autonomy/demo");
    await page.getByRole("button", { name: "System proof" }).click();
    const roadMap = page.getByLabel("QVET replay on the live road map");
    await expect(roadMap).toHaveAttribute("data-view-mode", "perspective");
    await page.getByRole("button", { name: "2D BEV" }).click();
    await expect(roadMap).toHaveAttribute("data-view-mode", "bev");
    await page.getByRole("button", { name: "3D Perspective" }).click();
    await expect(roadMap).toHaveAttribute("data-view-mode", "perspective");
    await page.getByRole("button", { name: "Vehicle 360 frame" }).click();
    const viewport = page.getByLabel(
      "Interactive radar and WorldGraph viewport",
    );
    await expect(viewport).toHaveAttribute("data-coordinate-frame", "body");
    await page.getByRole("button", { name: "WorldGraph frame" }).click();
    await expect(
      page.getByLabel("QVET replay on the live road map"),
    ).toHaveAttribute("data-coordinate-frame", "worldgraph");
  });

  test("renders the genuine H3 overlay and full city coverage planner", async ({
    page,
  }) => {
    await page.goto("/autonomy/demo");
    await page.getByRole("button", { name: "System proof" }).click();
    await page.getByRole("button", { name: "Coverage planner" }).click();
    const planner = page.getByLabel("Enterprise campaign freshness map");
    await expect(planner).toBeVisible();
    const cellCount = Number(await planner.getAttribute("data-cell-count"));
    expect(cellCount).toBeGreaterThan(3_000);
    await expect(page.getByText("Boreas capture")).toHaveCount(0);
    await expect(page.getByText("Messages", { exact: true })).toHaveCount(0);
    await expect(page.getByText("Radar points", { exact: true })).toHaveCount(
      0,
    );
  });

  test("keeps the driver route choice and playback control immediately visible", async ({
    page,
  }) => {
    await page.goto("/autonomy/demo");
    await expect(
      page.getByRole("heading", { name: "Choose your route" }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: /Coverage route/ }),
    ).toContainText("+$2.50");
    await expect(
      page.getByRole("button", { name: "Play route preview" }),
    ).toBeVisible();
    await expect(page.getByText("SESSION SHA-256")).toHaveCount(0);
    await expect(
      page.getByLabel("Live route and paid coverage map"),
    ).toBeVisible();
  });

  test("shows city-wide earning coverage and accrues the route reward from zero", async ({
    page,
  }) => {
    await page.goto("/autonomy/demo");
    const earnings = page.getByTestId("driver-earnings");
    await expect(earnings).toHaveText("$0.00");
    await page.getByRole("button", { name: "Earn nearby" }).click();
    const map = page.getByLabel("Live route and paid coverage map");
    const zoneCount = Number(await map.getAttribute("data-zone-count"));
    expect(zoneCount).toBeGreaterThan(70);
    const priorityRewards = page.locator(
      ".qvet-driver-map__reward-marker:visible",
    );
    expect(await priorityRewards.count()).toBeGreaterThan(12);
    await expect(priorityRewards.first()).toContainText("+$");
    await page.getByRole("button", { name: "Rider pickup" }).click();
    await page.getByRole("button", { name: "Play route preview" }).click();
    await expect(earnings).not.toHaveText("$0.00", { timeout: 4_000 });
  });

  test("provides an interactive enterprise freshness planner", async ({
    page,
  }) => {
    await page.goto("/autonomy/demo");
    await page.getByRole("button", { name: "System proof" }).click();
    await page.getByRole("button", { name: "Coverage planner" }).click();
    const planner = page.getByLabel("Enterprise campaign freshness map");
    await expect(planner).toBeVisible();
    await expect(page.getByText("Campaign allocation")).toBeVisible();
    await page.getByRole("button", { name: "Reset" }).click();
    await expect(planner).toHaveAttribute("data-selected-count", "0");
    await expect(
      page.getByRole("button", { name: "Select coverage cells" }),
    ).toBeDisabled();
    await page.getByRole("button", { name: "Select most urgent" }).click();
    await expect(planner).not.toHaveAttribute("data-selected-count", "0");
    const selectedAtLayerOne = Number(
      await planner.getAttribute("data-selected-count"),
    );
    expect(selectedAtLayerOne).toBeGreaterThan(0);
    await page.getByRole("button", { name: "Add one urgency layer" }).click();
    const selectedAtLayerTwo = Number(
      await planner.getAttribute("data-selected-count"),
    );
    expect(selectedAtLayerTwo).toBeGreaterThan(selectedAtLayerOne);
    await page
      .getByRole("button", { name: "Remove one urgency layer" })
      .click();
    await expect(planner).toHaveAttribute(
      "data-selected-count",
      String(selectedAtLayerOne),
    );
    const budget = page.getByLabel("Escrow budget in USDC");
    await budget.fill("2500.125001");
    await expect(page.getByText("$2500.12", { exact: true })).toBeVisible();
    for (let layer = 1; layer < 12; layer += 1) {
      await page.getByRole("button", { name: "Add one urgency layer" }).click();
    }
    const totalCellCount = await planner.getAttribute("data-cell-count");
    expect(totalCellCount).not.toBeNull();
    await expect(planner).toHaveAttribute(
      "data-selected-count",
      totalCellCount ?? "",
    );
    await expect(page.getByText("Priority layer 12 of 12")).toBeVisible();
  });
});
