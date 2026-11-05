import { expect, test, type Page } from "@playwright/test";

const walletNames = ["Jupiter", "MetaMask", "Phantom", "Backpack"] as const;
const promptResults = {
  Jupiter: "dismissed",
  MetaMask: "empty",
  Phantom: "approved",
  Backpack: "dismissed",
} as const;

async function openCoverageRequest(page: Page) {
  await page.goto("/autonomy/demo");
  await page
    .getByRole("button", { name: "Coverage request", exact: true })
    .click();
}

test("keeps the four wallet buttons in one equal-width row", async ({
  page,
}, testInfo) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.emulateMedia({ reducedMotion: "reduce" });
  await openCoverageRequest(page);
  const row = page.getByRole("group", { name: "Wallet connections" });
  const buttons = row.getByRole("button");
  await expect(buttons).toHaveText([...walletNames]);
  await expect
    .poll(() =>
      row
        .locator("img")
        .evaluateAll(
          (images) =>
            images.filter(
              (image) =>
                image instanceof HTMLImageElement &&
                image.complete &&
                image.naturalWidth > 0,
            ).length,
        ),
    )
    .toBe(4);

  for (const width of [1440, 1280, 1024, 768, 430, 390, 360, 320]) {
    await page.setViewportSize({ width, height: 900 });
    await row.scrollIntoViewIfNeeded();
    const bounds = await buttons.evaluateAll((nodes) =>
      nodes.map((node) => {
        const { width, height, top, left, right } =
          node.getBoundingClientRect();
        return { width, height, top, left, right };
      }),
    );
    for (const bound of bounds) {
      expect(bound.height).toBeGreaterThanOrEqual(44);
      expect(bound.width).toBeGreaterThanOrEqual(44);
      expect(Math.abs(bound.width - bounds[0].width)).toBeLessThan(1);
      expect(bound.top).toEqual(bounds[0].top);
      expect(bound.left).toBeGreaterThanOrEqual(0);
      expect(bound.right).toBeLessThanOrEqual(width);
    }
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width + 1);
    if (process.env.QVET_WALLET_SCREENSHOTS === "1") {
      await page.screenshot({
        path: testInfo.outputPath(`wallets-${width}.png`),
      });
    }
  }
  await page
    .getByRole("button", { name: /Fund \d+-cell coverage request/ })
    .focus();
  for (const name of walletNames) {
    await page.keyboard.press("Tab");
    const button = row.getByRole("button", { name: `Connect ${name}` });
    await expect(button).toBeFocused();
    await expect(button).toHaveCSS("outline-width", "2px");
  }
  expect(errors).toEqual([]);
});

for (const name of walletNames) {
  test(`keeps funding separate from the ${name} prompt`, async ({ page }) => {
    await page.addInitScript(
      ({ names, results }) => {
        const registerWallets = (api: {
          register: (wallet: object) => void;
        }) => {
          for (const name of names) {
            api.register({
              version: "1.0.0",
              name: name === "Jupiter" ? "Jupiter Wallet" : name,
              icon: "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg'/>",
              chains: ["solana:mainnet"],
              accounts: [],
              features: {
                "standard:connect": {
                  version: "1.0.0",
                  connect: () =>
                    new Promise((resolve, reject) => {
                      window.addEventListener(
                        `test:finish-${name}`,
                        () => {
                          const result = results[name];
                          if (result === "dismissed") {
                            reject(
                              Object.assign(
                                new Error("User rejected the request."),
                                { code: 4001 },
                              ),
                            );
                            return;
                          }
                          resolve({
                            accounts:
                              result === "empty"
                                ? []
                                : [
                                    {
                                      address:
                                        "11111111111111111111111111111111",
                                      publicKey: new Uint8Array(32),
                                      chains: ["solana:mainnet"],
                                      features: [],
                                    },
                                  ],
                          });
                        },
                        { once: true },
                      );
                    }),
                },
              },
            });
          }
        };
        window.addEventListener("wallet-standard:app-ready", (event) => {
          if (
            "detail" in event &&
            typeof event.detail === "object" &&
            event.detail !== null &&
            "register" in event.detail &&
            typeof event.detail.register === "function"
          ) {
            const { register } = event.detail;
            registerWallets({ register: (wallet) => register(wallet) });
          }
        });
        window.dispatchEvent(
          new CustomEvent("wallet-standard:register-wallet", {
            detail: registerWallets,
          }),
        );
      },
      { names: walletNames, results: promptResults },
    );

    await openCoverageRequest(page);
    const wallets = page.getByRole("group", { name: "Wallet connections" });
    await expect(wallets.getByRole("button")).toHaveText([...walletNames], {
      timeout: 7000,
    });
    await wallets.getByRole("button", { name: `Connect ${name}` }).click();
    await expect(page.getByText(`Waiting for ${name}...`)).toBeVisible();
    for (const wallet of walletNames) {
      await expect(
        wallets.getByRole("button", { name: `Connect ${wallet}` }),
      ).toBeDisabled();
    }
    await expect(
      page.getByRole("textbox", { name: "Escrow budget in USDC" }),
    ).toBeDisabled();
    await expect(
      page.getByText("Ready to fund", { exact: true }),
    ).toBeVisible();

    await page.evaluate(
      (wallet) => window.dispatchEvent(new Event(`test:finish-${wallet}`)),
      name,
    );

    await expect(
      page.getByText("Ready to fund", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByText(
        promptResults[name] === "approved"
          ? `${name} connected.`
          : `${name} prompt closed.`,
      ),
    ).toBeVisible();
    await page
      .getByRole("button", { name: /Fund \d+-cell coverage request/ })
      .click();
    await expect(
      page.getByText("Coverage funded", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("button", { name: "Play", exact: true }),
    ).toBeEnabled();
  });
}

test("keeps direct funding available when a wallet is missing", async ({
  page,
}) => {
  await openCoverageRequest(page);
  const jupiter = page.getByRole("button", { name: "Connect Jupiter" });
  const budget = page.getByRole("textbox", { name: "Escrow budget in USDC" });
  const previousBudget = await budget.inputValue();
  await budget.fill("0");
  await expect(jupiter).toBeEnabled();
  await budget.fill(previousBudget);
  await jupiter.click();
  await expect(page.getByRole("link", { name: "Get Jupiter" })).toHaveAttribute(
    "href",
    "https://jup.ag/wallet",
  );
  await expect(page.getByText("Ready to fund", { exact: true })).toBeVisible();
  await page
    .getByRole("button", { name: /Fund \d+-cell coverage request/ })
    .click();
  await expect(
    page.getByText("Coverage funded", { exact: true }),
  ).toBeVisible();
});
