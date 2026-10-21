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
      ...[
        "/media/environment/camera-visible-wide.webp",
        "/media/environment/camera-visible-multisensor.webp",
        "/media/environment/weather-degraded.webp",
        "/media/environment/camera-obscured-wide.webp",
        "/media/environment/camera-obscured-multisensor.webp",
        "/media/environment/weather-atlas.webp",
        "/media/partners/superteam-georgia.webp",
      ].map((path) => ({
        path,
        type: "image/webp",
        cache: "immutable",
      })),
      ...[
        "/media/partners/Astana-Hub.png",
        "/media/partners/plug-and-play.png",
      ].map((path) => ({
        path,
        type: "image/png",
        cache: "immutable",
      })),
      {
        path: "/media/partners/rashi.svg",
        type: "image/svg+xml",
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
      "/media/environment/weather-atlas.webp",
      "/media/autonomy/fusion-hero.webp",
      "/Prototype-visualization-image.png",
    ]) {
      const response = await request.get(path);
      expect(response.headers()["cross-origin-resource-policy"]).toBe(
        "same-origin",
      );
      expect(response.headers()["x-robots-tag"]).toContain("noimageindex");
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

  test("renders a static black hero without requesting background media", async ({
    page,
  }) => {
    const backgroundMediaRequests: string[] = [];
    page.on("request", (request) => {
      if (
        request.url().includes("hero-section-video") ||
        request.url().includes("hero-section-poster")
      ) {
        backgroundMediaRequests.push(request.url());
      }
    });

    await page.goto("/");

    await expect(page.locator(".hero")).toHaveCSS(
      "background-color",
      "rgb(5, 5, 5)",
    );
    await expect(
      page.locator(
        ".hero__media, .hero__poster, .hero__video, .hero__play-control",
      ),
    ).toHaveCount(0);
    await expect(page.locator(".hero__eyebrow")).toHaveCount(0);
    await expect(page.locator(".hero__title")).toHaveText(
      /Environmental-intelligence network\s*for critical infrastructure and\s*autonomous machines/,
    );
    await expect(page.locator(".hero__brand-line")).toHaveCount(0);
    await expect(
      page.locator(".hero__network-note .hero__network-marks img"),
    ).toHaveCount(2);
    await expect(page.locator(".hero__network-note p span")).toHaveCount(3);
    await expect(page.locator(".hero__partner-group")).toHaveCount(2);
    await expect(page.locator(".hero__partner-line")).toContainText(
      "Backed by",
    );
    await expect(page.locator(".hero__partner-line")).toContainText(
      "Powered by",
    );
    await expect(page.locator(".hero__partner-logo")).toHaveCount(4);
    await expect(
      page.locator('.hero__partner-logo[alt="Superteam Georgia logo"]'),
    ).toHaveAttribute("src", /superteam-georgia\.webp/);
    await expect(page.locator(".hero__partner-name")).toHaveText(
      "Superteam Georgia",
    );
    await expect(
      page.locator('.hero__partner-mark[data-label="Superteam Georgia"]'),
    ).toHaveCount(0);
    await expect(
      page.locator('.hero__partner-mark[data-label="Rashi"]'),
    ).toHaveCount(1);
    await expect(page.locator(".hero__partner-mark[title]")).toHaveCount(0);
    await expect(
      page.locator('.hero__partner-mark[data-label="Plug and Play"]'),
    ).toHaveCount(0);
    const rashiMark = page.locator('.hero__partner-mark[data-label="Rashi"]');
    await rashiMark.hover();
    await expect
      .poll(() =>
        rashiMark.evaluate(
          (element) => getComputedStyle(element, "::after").content,
        ),
      )
      .toBe('"Rashi"');
    await expect(page.locator(".hero__application-visual img")).toHaveAttribute(
      "src",
      /visual-03/,
    );
    await expect(page.locator(".hero__action")).toHaveCount(3);
    await expect(
      page.locator('.hero__action[href="#benchmark"]'),
    ).toBeVisible();
    await expect(page.locator('.hero__action[href="/autonomy"]')).toBeVisible();
    await expect(
      page.locator('.hero__action[href="#corridor-direction"]'),
    ).toBeVisible();
    await expect(page.locator("#corridor-direction")).toBeAttached();
    await expect(page.locator('.primary-nav a[href="/autonomy"]')).toHaveText(
      "Autonomy",
    );
    const applicationVisual = page.locator(".hero__application-visual img");
    await expect
      .poll(() =>
        applicationVisual.evaluate(
          (element) =>
            !element.dispatchEvent(
              new MouseEvent("contextmenu", {
                bubbles: true,
                cancelable: true,
              }),
            ),
        ),
      )
      .toBe(true);
    const actionBackgrounds = await page
      .locator(".hero__action")
      .evaluateAll((actions) =>
        actions.map((action) => getComputedStyle(action).backgroundColor),
      );
    expect(new Set(actionBackgrounds).size).toBe(1);
    expect(backgroundMediaRequests).toEqual([]);
  });

  test("keeps homepage background media detached on narrow viewports", async ({
    page,
  }) => {
    const backgroundMediaRequests: string[] = [];
    page.on("request", (request) => {
      if (
        request.url().includes("hero-section-video") ||
        request.url().includes("hero-section-poster")
      ) {
        backgroundMediaRequests.push(request.url());
      }
    });

    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/");

    await expect(
      page.locator(".hero__media, .hero__poster, .hero__video"),
    ).toHaveCount(0);
    expect(backgroundMediaRequests).toEqual([]);
    await expect(page.locator(".hero__application-visual img")).toBeVisible();
    await expect(page.locator(".hero__actions")).toBeVisible();
    await expect(page.locator(".hero__partner-line")).toBeVisible();
  });

  test("uses one visual treatment for every homepage application action", async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/");

    const actions = page.locator(".hero__action");
    await expect(actions).toHaveCount(3);
    const treatments = await actions.evaluateAll((items) =>
      items.map((item) => {
        const style = getComputedStyle(item);
        return {
          background: style.backgroundColor,
          border: style.borderColor,
          color: style.color,
          height: item.getBoundingClientRect().height,
        };
      }),
    );
    expect(new Set(treatments.map((item) => item.background)).size).toBe(1);
    expect(new Set(treatments.map((item) => item.border)).size).toBe(1);
    expect(new Set(treatments.map((item) => item.color)).size).toBe(1);
    expect(
      Math.max(...treatments.map((item) => item.height)) -
        Math.min(...treatments.map((item) => item.height)),
    ).toBeLessThanOrEqual(1);

    const firstAction = actions.first();
    await firstAction.hover();
    await expect(firstAction).toHaveCSS(
      "background-color",
      "rgb(243, 243, 239)",
    );
    await expect(firstAction).toHaveCSS("color", "rgb(5, 5, 5)");
    await expect(firstAction).toHaveCSS(
      "transition-timing-function",
      /cubic-bezier\(0\.23, 1, 0\.32, 1\)/,
    );

    const lightAction = page.locator(".application-list__link").first();
    await lightAction.scrollIntoViewIfNeeded();
    await lightAction.hover();
    await expect(lightAction).toHaveCSS("background-color", "rgb(5, 5, 5)");
    await expect(lightAction).toHaveCSS("color", "rgb(243, 243, 239)");
  });

  test("keeps the updated homepage within representative widths", async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });

    for (const width of [1440, 1280, 1024, 768, 430, 390, 360, 320]) {
      await page.setViewportSize({ width, height: width >= 1024 ? 900 : 844 });
      await page.goto("/");

      const overflow = await page.evaluate(
        () =>
          document.documentElement.scrollWidth -
          document.documentElement.clientWidth,
      );
      expect(overflow, `${width}px homepage overflow`).toBeLessThanOrEqual(1);
      const partnerLine = page.locator(".hero__partner-line");
      await expect(partnerLine).toBeVisible();
      const heroLayout = await page
        .locator(".hero__content")
        .evaluate((heroContent) => {
          const selectors = [
            ".hero__title",
            ".hero__network-note",
            ".hero__actions",
            ".hero__partner-line",
            ".hero__aside",
          ];
          return selectors.map((selector) => {
            const element = heroContent.querySelector(selector);
            if (!(element instanceof HTMLElement)) {
              return { selector, left: -1, right: -1, internalOverflow: -1 };
            }
            const box = element.getBoundingClientRect();
            return {
              selector,
              left: box.left,
              right: box.right,
              internalOverflow: element.scrollWidth - element.clientWidth,
            };
          });
        });
      const partnerOverflow = heroLayout.find(
        (item) => item.selector === ".hero__partner-line",
      )?.internalOverflow;
      expect(
        partnerOverflow ?? -1,
        `${width}px partner rail overflow`,
      ).toBeLessThanOrEqual(1);
      expect(
        heroLayout.every((item) => item.left >= -1 && item.right <= width + 1),
        `${width}px hero item bounds: ${JSON.stringify(heroLayout)}`,
      ).toBe(true);

      if (width >= 1024) {
        const lowerHeroClearance = await page.evaluate(() => {
          const depth = document
            .querySelector(".viewport-depth")
            ?.getBoundingClientRect();
          const elements = [
            document.querySelector(".hero__actions"),
            document.querySelector(".hero__partner-line"),
            document.querySelector(".hero__aside"),
          ].filter((element): element is HTMLElement =>
            Boolean(element instanceof HTMLElement),
          );
          const transforms = elements.map(
            (element) => getComputedStyle(element).transform,
          );

          return {
            clearsDepth:
              depth !== undefined &&
              elements.every(
                (element) =>
                  element.getBoundingClientRect().bottom <= depth.top + 1,
              ),
            movesTogether:
              transforms.length === 3 &&
              transforms[0] !== "none" &&
              new Set(transforms).size === 1,
          };
        });
        expect(
          lowerHeroClearance.clearsDepth,
          `${width}px lower hero content should clear the viewport blur`,
        ).toBe(true);
        expect(
          lowerHeroClearance.movesTogether,
          `${width}px lower hero content should share one vertical offset`,
        ).toBe(true);
      }

      if (width === 1440) {
        const alignment = await page.evaluate(() => {
          const partnerGroups = [
            ...document.querySelectorAll(".hero__partner-group"),
          ].map((group) => group.getBoundingClientRect());
          const network = document
            .querySelector(".hero__network-note")
            ?.getBoundingClientRect();
          const networkMarks = document
            .querySelector(".hero__network-marks")
            ?.getBoundingClientRect();
          const networkCopy = document
            .querySelector(".hero__network-note p")
            ?.getBoundingClientRect();
          const networkIcons = [
            ...document.querySelectorAll(".hero__network-marks img"),
          ].map((icon) => icon.getBoundingClientRect());
          const applicationVisual = document
            .querySelector(".hero__application-visual")
            ?.getBoundingClientRect();
          const cards = [
            ...document.querySelectorAll(".contact-footer__card"),
          ].map((card) => card.getBoundingClientRect());
          const cardGroup = document
            .querySelector(".contact-footer__cards")
            ?.getBoundingClientRect();
          return {
            partnerRowsSeparated:
              partnerGroups[0] && partnerGroups[1]
                ? partnerGroups[1].top > partnerGroups[0].top
                : false,
            networkCenterDelta:
              network && networkMarks && networkCopy
                ? Math.abs(
                    networkMarks.top +
                      networkMarks.height / 2 -
                      (networkCopy.top + networkCopy.height / 2),
                  )
                : -1,
            networkIconsStacked:
              networkIcons[0] && networkIcons[1]
                ? networkIcons[1].top > networkIcons[0].bottom
                : false,
            networkIconsEqual:
              networkIcons[0] && networkIcons[1]
                ? Math.abs(networkIcons[0].width - networkIcons[1].width) <=
                    1 &&
                  Math.abs(networkIcons[0].height - networkIcons[1].height) <= 1
                : false,
            networkCopyLeftAligned:
              document.querySelector(".hero__network-note p") instanceof
              HTMLElement
                ? getComputedStyle(
                    document.querySelector(
                      ".hero__network-note p",
                    ) as HTMLElement,
                  ).textAlign === "left"
                : false,
            applicationVisualWidth: applicationVisual?.width ?? 0,
            thirdCardCenterDelta:
              cards[2] && cardGroup
                ? Math.abs(
                    cards[2].left +
                      cards[2].width / 2 -
                      (cardGroup.left + cardGroup.width / 2),
                  )
                : -1,
            cardWidthDelta:
              cards[0] && cards[2]
                ? Math.abs(cards[0].width - cards[2].width)
                : -1,
          };
        });
        expect(alignment.partnerRowsSeparated).toBe(true);
        expect(alignment.networkCenterDelta).toBeLessThanOrEqual(8);
        expect(alignment.networkIconsStacked).toBe(true);
        expect(alignment.networkIconsEqual).toBe(true);
        expect(alignment.networkCopyLeftAligned).toBe(true);
        expect(alignment.applicationVisualWidth).toBeGreaterThanOrEqual(560);
        expect(alignment.thirdCardCenterDelta).toBeLessThanOrEqual(1);
        expect(alignment.cardWidthDelta).toBeLessThanOrEqual(1);
      }
    }
  });

  test("keeps navigation persistent and tracks the active section", async ({
    page,
  }) => {
    await page.goto("/");
    const navigation = page.locator(".site-nav");

    await expect(navigation).toHaveCSS("position", "fixed");
    await page.locator("#applications").evaluate((element) =>
      element.scrollIntoView({
        block: "center",
      }),
    );
    await expect(navigation).toHaveAttribute("data-past-hero", "true");
    await expect(navigation.locator('a[href="#applications"]')).toHaveAttribute(
      "aria-current",
      "page",
    );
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
    await expect(productStatus).toContainText(
      "Working software. Hardware validation in progress.",
    );
    await expect(productStatus).toContainText("Roadside program readiness");
    await expect(productStatus.locator(".trl-track__step")).toHaveCount(9);
    await expect(
      productStatus.locator('.trl-track__step[data-status="current"]'),
    ).toContainText("5");
    await expect(
      productStatus.locator('.trl-track__step[data-status="next"]'),
    ).toContainText("6");
    await expect(
      productStatus.locator(".product-status__evidence > div"),
    ).toHaveCount(3);
    await expect(productStatus).toContainText("Built");
    await expect(productStatus).toContainText("Validating");
    await expect(productStatus).toContainText("Next");
    await expect(productStatus).not.toContainText("\u2014");
    await expect(productStatus).toContainText(
      "Traffic coordination is one working application",
    );
    const system = page.locator("#system-overview");
    await expect(system).toContainText("Platform design principles");
    await expect(system.locator(".node-specs__item")).toHaveCount(7);
    await expect(system).not.toContainText("Published figures below");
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

  test("presents Quantum Verse as edge intelligence and a Solana marketplace", async ({
    page,
  }) => {
    await page.goto("/");
    const quantum = page.locator("#quantum-verse");
    await quantum.scrollIntoViewIfNeeded();

    await expect(
      quantum.locator(".intelligence-spread__modes dl > div"),
    ).toHaveCount(2);
    await expect(quantum).toContainText("Time-critical edge");
    await expect(quantum).toContainText("Environment intelligence cloud");
    await expect(quantum).toContainText(
      "without waiting for a cloud or on-chain round trip",
    );
    const marketplace = quantum.locator(".marketplace-flow");
    await expect(marketplace).toContainText("Solana marketplace");
    await expect(marketplace.locator("li")).toHaveCount(4);
    await expect(marketplace).toContainText(
      "Sensor captures, session records, and WorldGraph tiles stay off-chain.",
    );
    await expect(
      marketplace.locator('img[src="/solana-logo-mark.svg"]'),
    ).toBeVisible();
    await expect(marketplace.locator('a[href="/autonomy"]')).toBeVisible();
    await expect(quantum.locator("video")).toHaveCount(2);
    await expect(quantum).toContainText("Vehicle and queue tracking");
    await expect(quantum).toContainText("Multi-lane traffic-state estimation");
    await expect(quantum.locator(".city-mesh, .corridor-explorer")).toHaveCount(
      0,
    );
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
    await expect(experience).toHaveAttribute("data-state", "idle");
    await experience
      .getByRole("button", { name: "Explore the 3D model" })
      .click();
    await expect(experience).toHaveAttribute("data-ready", "true", {
      timeout: 20_000,
    });
    await expect(
      experience.getByRole("button", { name: "Live Radar Feed" }),
    ).toHaveCount(0);
    await expect(experience).not.toContainText("Replay fallback");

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
      await experience
        .getByRole("button", { name: "Explore the 3D model" })
        .tap();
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

    await expect(page.locator(".hero__video")).toHaveCount(0);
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
      "QVET | Environmental intelligence for the physical world",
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
      /environmental-intelligence network.*critical infrastructure and autonomous machines/i,
    );
    await expect(
      page.locator('link[rel="alternate"][type="text/markdown"]'),
    ).toHaveCount(0);
    const organizationData = await page
      .locator('script[type="application/ld+json"]')
      .first()
      .textContent();
    expect(organizationData).not.toBeNull();
    expect(JSON.parse(organizationData ?? "{}")["@graph"][0].name).toBe("QVET");
    expect(await page.locator("body").innerText()).not.toContain(
      String.fromCodePoint(0x2014),
    );

    const robots = await request.get("/robots.txt");
    expect(robots.ok()).toBeTruthy();
    expect(await robots.text()).toContain(
      "Sitemap: https://qvet.ai/sitemap.xml",
    );

    const sitemap = await request.get("/sitemap.xml");
    expect(sitemap.ok()).toBeTruthy();
    const sitemapBody = await sitemap.text();
    expect(sitemapBody).toContain("https://qvet.ai/autonomy");
    expect(sitemapBody).not.toContain("https://qvet.ai/for-ai");
    expect(sitemapBody).not.toContain("https://qvet.ai/autonomy/demo");

    const machineProfile = await request.get("/for-ai");
    expect(machineProfile.status()).toBe(404);

    const llms = await request.get("/llms.txt");
    expect(llms.status()).toBe(404);

    await page.goto("/autonomy/demo");
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute(
      "content",
      /noindex/,
    );
  });

  test("publishes the traffic simulation result without methodology UI", async ({
    page,
  }) => {
    await page.goto("/");
    const benchmark = page.locator("#benchmark");
    await benchmark.scrollIntoViewIfNeeded();

    await expect(benchmark).toContainText("Traffic intelligence");
    await expect(benchmark).toContainText("34%");
    await expect(benchmark).toContainText("lower simulated congestion");
    await expect(benchmark).toContainText("16-intersection");
    await expect(benchmark).toContainText("waiting time and queue pressure");
    await expect(benchmark).not.toContainText("$140,000");
    await expect(benchmark).not.toContainText("$4.6M");
    await expect(benchmark).not.toContainText(
      `20${String.fromCodePoint(0x2013)}35%`,
    );
    await expect(benchmark).not.toContainText(
      `8${String.fromCodePoint(0x2013)}12%`,
    );
    await expect(benchmark.locator(".impact-proof__map").nth(0)).toContainText(
      "Fixed-time baseline",
    );
    await expect(benchmark.locator(".impact-proof__map").nth(1)).toContainText(
      "Quantum Verse",
    );
    await expect(benchmark.locator(".impact-proof__result")).toContainText(
      "34%",
    );
    await expect(benchmark.locator(".impact-proof__result-detail")).toHaveCount(
      0,
    );
    await expect(benchmark.locator(".impact-proof__variables")).toHaveCount(0);
    await expect(benchmark.locator(".impact-proof__method")).toHaveCount(0);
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

  test("presents responsive environment media and on-demand condition sequences", async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/");

    const applications = page.locator("#applications");
    await applications.scrollIntoViewIfNeeded();
    await expect(applications).not.toContainText(
      "Changing physical environment",
    );

    const mediaCards = applications.locator(".environment-media > div");
    await expect(mediaCards).toHaveCount(2);
    const mediaBoxes = await mediaCards.evaluateAll((cards) =>
      cards.map((card) => {
        const box = card.getBoundingClientRect();
        return { width: box.width, y: box.y };
      }),
    );
    expect(Math.abs(mediaBoxes[0]!.width - mediaBoxes[1]!.width)).toBeLessThan(
      2,
    );
    expect(Math.abs(mediaBoxes[0]!.y - mediaBoxes[1]!.y)).toBeLessThan(2);

    const explorer = applications.locator(".condition-explorer");
    await expect(explorer.getByRole("button")).toHaveCount(3);
    await expect(
      explorer.getByRole("button", { name: "Partially degraded" }),
    ).toHaveAttribute("aria-pressed", "true");
    await expect(explorer.locator(".deferred-motion-media")).toHaveCount(1);

    await explorer.getByRole("button", { name: "Camera visible" }).click();
    await expect(explorer.locator(".deferred-motion-media")).toHaveCount(2);
    await expect(explorer).toContainText("Road view");
    await expect(explorer).toContainText("Multi-sensor view");

    await explorer.getByRole("button", { name: "Camera obscured" }).click();
    await expect(explorer.locator(".deferred-motion-media")).toHaveCount(2);
    await expect(
      explorer.getByRole("button", { name: "Camera obscured" }),
    ).toHaveAttribute("aria-pressed", "true");

    for (const selector of [
      ".application-list__link",
      ".marketplace-flow__link",
    ]) {
      await expect(page.locator(selector)).toHaveCSS(
        "background-color",
        "rgb(243, 243, 239)",
      );
      await expect(page.locator(selector)).toHaveCSS("color", "rgb(5, 5, 5)");
    }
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

  test("keeps the contact footer email-first for each buyer group", async ({
    page,
  }) => {
    await page.goto("/");
    const footer = page.locator("#contact");
    await footer.scrollIntoViewIfNeeded();

    await expect(footer.locator(".contact-footer__card")).toHaveCount(3);
    await expect(footer).toContainText("For machine builders");
    await expect(footer).toContainText("For infrastructure operators");
    await expect(footer).toContainText("For strategic partners");
    await expect(footer.locator(".contact-footer__card-cta")).toHaveCount(0);
    await expect(footer.locator('a[href="mailto:contact@qvet.ai"]')).toHaveText(
      "contact@qvet.ai",
    );
    await expect(
      footer.locator('a[href="https://www.linkedin.com/company/qvetai"]'),
    ).toHaveText("LinkedIn");
    const brand = footer.locator('a.contact-footer__brand[href="#top"]');
    await expect(brand).toBeVisible();
    await expect(brand.locator("svg.nav-brand__logo")).toBeVisible();
    await expect(footer.locator(".contact-footer__copyright")).toHaveText(
      "© 2026 Quantum Verse Elevated Transportation. All rights reserved.",
    );
    await expect(
      footer.locator('a.contact-footer__top[href="#top"]'),
    ).toHaveText("Back to top ↑");
  });

  test("presents the company story in a concise narrative order", async ({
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
        "applications",
        "system-overview",
        "quantum-verse",
        "product-status",
        "benchmark",
      ]);
    await expect(page.locator("#commercial-proof")).toContainText(
      "A platform grounded in real operations.",
    );
    await expect(page.locator("#applications")).toContainText(
      "Digital systems lose value when their view of the physical world goes stale.",
    );
    await expect(
      page.locator("#applications .application-list li"),
    ).toHaveCount(3);
    await expect(page.locator("#applications ul.application-list")).toHaveCount(
      1,
    );
    await expect(
      page.locator("#applications .application-list > li > .mono-label"),
    ).toHaveCount(0);
    await expect(page.locator("#applications")).toContainText(
      "Moving machines",
    );
    await expect(page.locator("#applications")).toContainText(
      "Managed infrastructure",
    );
    await expect(page.locator("#applications")).toContainText("Exploratory");
    await expect(page.locator("#applications")).toContainText(
      "Onboard sensing and wayside units",
    );
    const applicationActions = page.locator(
      "#applications .application-list__link",
    );
    await expect(applicationActions).toHaveCount(1);
    const actionRects = await applicationActions.evaluateAll((actions) =>
      actions.map((action) => {
        const rect = action.getBoundingClientRect();
        return { height: rect.height, top: rect.top };
      }),
    );
    expect(actionRects.every((rect) => rect.height >= 44)).toBe(true);
    await expect(page.locator("#system-overview")).toContainText(
      "One intelligence layer across changing environments.",
    );
    await expect(page.locator("#system-overview")).toContainText("Observe");
    await expect(page.locator("#system-overview")).toContainText("Understand");
    await expect(page.locator("#system-overview")).toContainText(
      "Platform design principles",
    );
    await expect(page.locator("#product-status")).toContainText(
      "Working software. Hardware validation in progress.",
    );
    await expect(page.locator("#quantum-verse")).toContainText(
      "One intelligence system. Different operating loops.",
    );
    await expect(page.locator("#benchmark")).toContainText(
      "Signals that respond as one corridor.",
    );
    await expect(page.locator("#business-model")).toContainText(
      "Buy environment data, deploy an operational system, or fund targeted coverage.",
    );
    await expect(page.locator("#business-model")).not.toContainText(
      /token rewards|staking|NFTs|TVL|DAO governance|crypto payments/i,
    );
  });

  test("showcases commercial proof", async ({ page }) => {
    await page.goto("/");
    const commercial = page.locator("#commercial-proof");
    await commercial.scrollIntoViewIfNeeded();

    await expect(commercial).toContainText("Commercial work");
    await expect(commercial).toContainText("$140,000");
    await expect(commercial).toContainText("Signed LOIs");
    await expect(commercial).toContainText("Paying customer");
    await expect(commercial).toContainText("Implementation partners");
    await expect(commercial).not.toContainText("Regional partners");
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
    const groups = commercial.locator(".commercial-proof__group");
    const groupCount = await groups.count();
    expect(groupCount).toBe(2);
    const viewportWidth = (await page.viewportSize())?.width ?? 0;
    if (viewportWidth >= 901) {
      const firstBox = await groups.nth(0).boundingBox();
      const secondBox = await groups.nth(1).boundingBox();
      expect(firstBox).not.toBeNull();
      expect(secondBox).not.toBeNull();
      expect(Math.abs(firstBox!.y - secondBox!.y)).toBeLessThan(8);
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
      failedRequests.push(`${request.method()} ${url} ${errorText}`);
    });

    await page.goto("/", { waitUntil: "networkidle" });
    await page.locator("footer").scrollIntoViewIfNeeded();
    await page.waitForTimeout(750);

    expect(consoleErrors).toEqual([]);
    expect(failedRequests).toEqual([]);
  });
});

test.describe("autonomy product page", () => {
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
    test(`keeps the autonomy story within ${viewport.width}px`, async ({
      page,
    }) => {
      await page.setViewportSize(viewport);
      await page.emulateMedia({ reducedMotion: "reduce" });
      await page.goto("/autonomy", { waitUntil: "networkidle" });

      await expect(page.locator("h1")).toHaveCount(1);
      await expect(page.locator("main#main-content")).toBeVisible();
      await expect(page.locator(".autonomy-marketing-hero")).toBeVisible();
      await expect(page.locator(".autonomy-marketing-list li")).toHaveCount(4);
      await expect(
        page.locator(".autonomy-marketing-workflow__steps li"),
      ).toHaveCount(4);
      await expect(
        page.locator(".autonomy-canvas, .autonomy-table"),
      ).toHaveCount(0);
      await expect(page.locator('a[href="/autonomy/demo"]')).toHaveCount(2);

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

      const heroBox = await page
        .locator(".autonomy-marketing-hero")
        .boundingBox();
      expect(heroBox).not.toBeNull();
      expect(heroBox?.x ?? -1).toBeGreaterThanOrEqual(0);
      expect((heroBox?.x ?? 0) + (heroBox?.width ?? 0)).toBeLessThanOrEqual(
        viewport.width + 1,
      );

      const boundaryImage = await page
        .locator(".autonomy-marketing-workflow__boundary figure")
        .boundingBox();
      const boundaryCopy = await page
        .locator(".autonomy-marketing-workflow__boundary > div")
        .boundingBox();
      expect(boundaryImage).not.toBeNull();
      expect(boundaryCopy).not.toBeNull();
      if (viewport.width > 900) {
        expect(boundaryImage!.x + boundaryImage!.width).toBeLessThanOrEqual(
          boundaryCopy!.x + 1,
        );
      } else {
        expect(boundaryImage!.y + boundaryImage!.height).toBeLessThanOrEqual(
          boundaryCopy!.y + 1,
        );
      }
    });
  }

  test("keeps commercial copy distinct from the technical prototype", async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/autonomy");
    await expect(page).toHaveTitle(
      "QVET Autonomy | Environment intelligence for moving systems",
    );
    await expect(page.locator("h1")).toContainText(
      "A living view of the road.",
    );
    await expect(
      page.locator('.autonomy-credentials__mark[data-label="Rashi"]'),
    ).toHaveCount(1);
    await expect(
      page.locator(".autonomy-credentials__mark[title]"),
    ).toHaveCount(0);
    await expect(page.locator("#marketplace")).toContainText(
      "Sensor captures and WorldGraph products remain off-chain.",
    );
    await expect(page.locator("#status")).toContainText(
      "A working system from capture to settlement.",
    );
    await expect(
      page.getByRole("button", { name: /wallet|settle/i }),
    ).toHaveCount(0);
  });

  test("reverses both autonomy hero action variants on hover", async ({
    page,
  }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/autonomy");

    const lightAction = page
      .locator(".autonomy-marketing-hero__actions a")
      .first();
    await lightAction.hover();
    await expect(lightAction).toHaveCSS("background-color", "rgb(5, 5, 5)");
    await expect(lightAction).toHaveCSS("color", "rgb(243, 243, 239)");

    const darkAction = page
      .locator(".autonomy-marketing-hero__actions a")
      .nth(1);
    await darkAction.hover();
    await expect(darkAction).toHaveCSS(
      "background-color",
      "rgb(243, 243, 239)",
    );
    await expect(darkAction).toHaveCSS("color", "rgb(5, 5, 5)");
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

  test("gives technical demo controls inverse hover feedback", async ({
    page,
  }) => {
    await page.goto("/autonomy/demo");
    await page.getByText("View controls", { exact: true }).click();
    const control = page.getByRole("button", { name: "2D road view" });
    await control.hover();
    await expect(control).toHaveCSS("background-color", "rgb(243, 243, 239)");
    await expect(control).toHaveCSS("color", "rgb(5, 5, 5)");
  });

  test("replays the artifact, settles once, and rejects the duplicate claim", async ({
    page,
  }) => {
    await page.goto("/autonomy/demo");
    await page
      .getByRole("button", { name: /Fund \d+-cell coverage request/ })
      .click();
    await page.getByRole("button", { name: "2x" }).click();
    await page.getByRole("button", { name: "Play", exact: true }).click();
    const settle = page.getByRole("button", { name: "Settle reward" });
    await expect(settle).toBeVisible({ timeout: 10_000 });
    await expect(page.getByText("100%", { exact: true })).toBeVisible();
    await settle.click();
    const duplicate = page.getByRole("button", {
      name: "Test replay protection",
    });
    await expect(duplicate).toBeVisible();
    await duplicate.click();
    await expect(page.getByText(/Claim rejected:/)).toBeVisible();
  });

  test("switches between BEV, 3D perspective, and coordinate frames", async ({
    page,
  }) => {
    await page.goto("/autonomy/demo");
    await expect(page.getByRole("button", { name: /Radar raw/i })).toHaveCount(
      0,
    );
    const roadMap = page.getByLabel("QVET replay on the live road map");
    await expect(roadMap).toHaveAttribute("data-view-mode", "perspective");
    await page.getByText("View controls", { exact: true }).click();
    await page.getByRole("button", { name: "2D road view" }).click();
    await expect(roadMap).toHaveAttribute("data-view-mode", "bev");
    await page.getByRole("button", { name: "3D perspective view" }).click();
    await expect(roadMap).toHaveAttribute("data-view-mode", "perspective");
    await page.getByRole("button", { name: "Vehicle 360 frame" }).click();
    const viewport = page.getByLabel(
      "Interactive radar and WorldGraph viewport",
    );
    await expect(viewport).toHaveAttribute("data-coordinate-frame", "body");
    await expect(viewport).toHaveAttribute(
      "data-coverage-volume",
      "upper-hemisphere",
    );
    await page.getByRole("button", { name: "WorldGraph frame" }).click();
    await expect(
      page.getByLabel("QVET replay on the live road map"),
    ).toHaveAttribute("data-coordinate-frame", "worldgraph");
    await page
      .getByRole("button", { name: /Fund \d+-cell coverage request/ })
      .click();
    await page.getByRole("button", { name: "Play", exact: true }).click();
    await expect(
      page.getByRole("button", { name: "Pause", exact: true }),
    ).toBeVisible();
    await expect
      .poll(async () =>
        page.locator(".autonomy-demo__timeline-controls strong").innerText(),
      )
      .not.toBe("0.0 s");
  });

  test("renders the genuine H3 overlay and full city coverage planner", async ({
    page,
  }) => {
    await page.goto("/autonomy/demo");
    await page
      .getByRole("button", { name: "Coverage request", exact: true })
      .click();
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
    await page.getByRole("button", { name: "Contributor route" }).click();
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
    await page.getByRole("button", { name: "Contributor route" }).click();
    const earnings = page.getByTestId("driver-earnings");
    await expect(earnings).toHaveText("$0.00");
    await page.getByRole("button", { name: "Earn nearby" }).click();
    const map = page.getByLabel("Live route and paid coverage map");
    const zoneCount = Number(await map.getAttribute("data-zone-count"));
    expect(zoneCount).toBeGreaterThan(70);
    const priorityRewards = page.locator(
      ".qvet-driver-map__reward-marker:visible",
    );
    await expect
      .poll(() => priorityRewards.count(), { timeout: 10_000 })
      .toBeGreaterThan(12);
    await expect(priorityRewards.first()).toContainText("+$");
    await page.getByRole("button", { name: "Rider pickup" }).click();
    await page.getByRole("button", { name: "Play route preview" }).click();
    await expect(earnings).not.toHaveText("$0.00", { timeout: 4_000 });
  });

  test("provides an interactive enterprise freshness planner", async ({
    page,
  }) => {
    await page.goto("/autonomy/demo");
    await page
      .getByRole("button", { name: "Coverage request", exact: true })
      .click();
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

  test("presents a curated English-first public planner", async ({ page }) => {
    await page.goto("/autonomy/demo");
    await expect(
      page.getByRole("button", { name: "Customer workspace" }),
    ).toHaveAttribute("aria-pressed", "true");
    await page
      .getByRole("button", { name: "Coverage request", exact: true })
      .click();
    const areaSelect = page.getByRole("combobox", {
      name: "Add a coverage area",
    });
    const optionText = await areaSelect.locator("option").allTextContents();
    expect(optionText.length).toBeLessThanOrEqual(25);
    expect(optionText.join(" ")).not.toMatch(/[\u10a0-\u10ff]|áƒ/i);
    await expect(
      page.getByRole("button", { name: "Solana devnet" }),
    ).toHaveCount(0);
  });
});

test.describe("autonomy mobile phone gate", () => {
  test.use({
    hasTouch: true,
    isMobile: true,
    userAgent:
      "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
    viewport: { width: 390, height: 844 },
  });

  for (const viewport of [
    { width: 430, height: 932 },
    { width: 390, height: 844 },
    { width: 360, height: 800 },
    { width: 320, height: 800 },
  ]) {
    test(`keeps the operational demo off ${viewport.width}px mobile phones`, async ({
      page,
    }) => {
      const demoDataRequests: string[] = [];
      page.on("request", (request) => {
        if (request.url().includes("/autonomy/demo-bundle.json")) {
          demoDataRequests.push(request.url());
        }
      });
      await page.setViewportSize(viewport);
      await page.goto("/autonomy/demo");

      await expect(
        page.getByRole("heading", { name: "Continue on a larger screen." }),
      ).toBeVisible();
      await expect(page.locator("canvas")).toHaveCount(0);
      await expect(
        page.getByRole("link", { name: "Explore QVET Autonomy" }),
      ).toHaveAttribute("href", "/autonomy");
      expect(demoDataRequests).toHaveLength(0);

      const horizontalOverflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      );
      expect(horizontalOverflow).toBeLessThanOrEqual(1);
    });
  }
});
