import { test, expect } from "@playwright/test";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const folder = process.env.QVET_DOC_DIR;
if (!folder)
  throw new Error("Set QVET_DOC_DIR to the generated reference directory");
const offline = pathToFileURL(resolve(folder, "QVET-API-Reference.html")).href;
const server = "http://127.0.0.1:8765";

for (const [width, height] of [
  [1366, 768],
  [1440, 900],
]) {
  test(`contract pages at ${width} x ${height}`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    const unexpected: string[] = [];
    page.on("pageerror", (e) => unexpected.push(e.name));
    let localFile = true;
    await page.route("**/*", (route) => {
      const url = new URL(route.request().url());
      if (
        (localFile && url.protocol === "file:") ||
        (!localFile && url.origin === server)
      )
        return route.continue();
      unexpected.push(url.protocol);
      return route.abort();
    });
    await page.goto(offline);
    await expect(page.locator("article")).toHaveCount(19);
    await expect(page.locator("script,form,iframe")).toHaveCount(0);
    await page.keyboard.press("Tab");
    await expect(
      page.getByRole("link", { name: "All operations" }),
    ).toBeFocused();
    const links = page
      .locator('nav a[href^="#"]')
      .filter({ hasNotText: "All operations" });
    await expect(links).toHaveCount(19);
    for (const link of await links.all()) {
      await link.focus();
      await page.keyboard.press("Enter");
      await expect(page.locator("article:target")).toBeFocused();
      await expect(page.locator("article:target")).toHaveAttribute(
        "id",
        (await link.getAttribute("href"))!.slice(1),
      );
    }
    await page.getByRole("link", { name: /Purchased Corridor/ }).click();
    const detail = page.locator("article:target");
    for (const term of [
      "purchase_id",
      "PAYMENT-SIGNATURE",
      "PAYMENT-RESPONSE",
      "world:read",
      "application/geo+json",
      "Retry-After",
      "PAYMENT-REQUIRED",
    ])
      await expect(detail).toContainText(term);
    await expect(detail.locator("table").last()).toBeInViewport();
    expect(
      await page
        .locator("body,main,section,article,td,nav")
        .evaluateAll(
          (nodes) =>
            nodes.filter((n) => n.scrollWidth > n.clientWidth + 1).length,
        ),
    ).toBe(0);
    localFile = false;
    await page.goto(server + "/docs");
    await expect(page.locator(".opblock")).toHaveCount(19);
    const purchase = page
      .locator(".opblock")
      .filter({ hasText: "/corridor-purchases/" });
    await purchase.locator(".opblock-summary-control").focus();
    await page.keyboard.press("Enter");
    await expect(purchase).toContainText("PAYMENT-SIGNATURE");
    await expect(page.locator(".try-out__btn")).toHaveCount(0);
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    ).toBe(true);
    expect(unexpected).toEqual([]);
  });
}
