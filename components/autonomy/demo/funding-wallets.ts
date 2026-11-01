import { getWallets } from "@wallet-standard/app";

export const FUNDING_WALLETS = [
  { id: "jupiter", name: "Jupiter", installUrl: "https://jup.ag/wallet" },
  {
    id: "metamask",
    name: "MetaMask",
    installUrl: "https://metamask.com/download/",
  },
  {
    id: "phantom",
    name: "Phantom",
    installUrl: "https://phantom.com/download",
  },
  {
    id: "backpack",
    name: "Backpack",
    installUrl: "https://wallet.backpack.exchange/download",
  },
] as const;

export type FundingWallet = (typeof FUNDING_WALLETS)[number];
type ConnectionResult = "connected" | "dismissed" | "unavailable";

declare global {
  interface Window {
    phantom?: {
      solana?: { isPhantom: boolean; connect: () => Promise<unknown> };
    };
  }
}

export async function connectFundingWallet(
  wallet: FundingWallet,
): Promise<ConnectionResult> {
  const standardWallet = getWallets()
    .get()
    .find(
      (candidate) =>
        (candidate.name === wallet.name ||
          candidate.name === `${wallet.name} Wallet`) &&
        candidate.chains.some((chain) => chain.startsWith("solana:")) &&
        "standard:connect" in candidate.features,
    );
  const feature = standardWallet?.features["standard:connect"];
  try {
    if (
      typeof feature === "object" &&
      feature !== null &&
      "connect" in feature &&
      typeof feature.connect === "function"
    ) {
      const result: unknown = await feature.connect();
      if (
        typeof result !== "object" ||
        result === null ||
        !("accounts" in result) ||
        !Array.isArray(result.accounts)
      ) {
        throw new Error("Invalid wallet connection response");
      }
      return result.accounts.length > 0 ? "connected" : "dismissed";
    }

    const phantom =
      wallet.id === "phantom" ? window.phantom?.solana : undefined;
    if (!phantom?.isPhantom) return "unavailable";
    await phantom.connect();
    return "connected";
  } catch (error) {
    if (isConnectionDismissal(error)) return "dismissed";
    throw error;
  }
}

function isConnectionDismissal(error: unknown): boolean {
  if (typeof error !== "object" || error === null) return false;
  if ("code" in error && (error.code === 4001 || error.code === "4001")) {
    return true;
  }
  return (
    "message" in error &&
    typeof error.message === "string" &&
    /^user (?:rejected|denied) (?:the )?(?:request|connection|connect request)\.?$/i.test(
      error.message,
    )
  );
}
