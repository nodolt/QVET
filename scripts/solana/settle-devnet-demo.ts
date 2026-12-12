import { readFileSync } from "node:fs";
import { parseArgs } from "node:util";
import {
  address,
  createSolanaRpc,
  getAddressEncoder,
  getProgramDerivedAddress,
} from "@solana/kit";

import {
  findCampaignPda,
  findRewardClaimPda,
} from "../../lib/solana/marketplace/addresses.ts";
import { decodeCampaign } from "../../lib/solana/marketplace/campaign-account.ts";
import {
  QVET_MARKETPLACE_PROGRAM_ADDRESS,
  SOLANA_DEVNET_USDC_MINT,
} from "../../lib/solana/marketplace/constants.ts";
import registryIdl from "../../solana/idl/qvet_device_registry.json" with { type: "json" };
import {
  inspectMint,
  inspectUpgradeableProgram,
  UPGRADEABLE_LOADER,
} from "./release-preflight.ts";

const CLUSTERS = {
  devnet: {
    rpc: "https://api.devnet.solana.com",
    genesis: "EtWTRABZaYq6iMfeYKouRu166VU2xqa1wcaWoxPkrZBG",
    mint: SOLANA_DEVNET_USDC_MINT,
  },
  "mainnet-beta": {
    rpc: "https://api.mainnet-beta.solana.com",
    genesis: "5eykt4UsFv8P8NJdTREpY1vzqKqZKvdpKuc147dw2N9d",
    mint: address("EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"),
  },
};
const REGISTRY = address(registryIdl.address);

function object(value: unknown): Record<string, unknown> {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    throw new Error("Invalid browser replay manifest");
  }
  return Object.fromEntries(Object.entries(value));
}

async function main(): Promise<void> {
  const { values } = parseArgs({
    options: {
      cluster: { type: "string", default: "devnet" },
      sponsor: { type: "string" },
      help: { type: "boolean" },
    },
  });
  if (values.help) {
    console.log(
      "Usage: pnpm solana:demo:preflight [--cluster devnet|mainnet-beta] [--sponsor PUBLIC_KEY]",
    );
    return;
  }
  if (values.cluster !== "devnet" && values.cluster !== "mainnet-beta")
    throw new Error("Unsupported cluster");
  const { rpc: endpoint, genesis, mint } = CLUSTERS[values.cluster];
  const rpc = createSolanaRpc(endpoint);
  const signal = AbortSignal.timeout(15_000);
  if ((await rpc.getGenesisHash().send({ abortSignal: signal })) !== genesis) {
    throw new Error("RPC genesis does not match the selected cluster");
  }
  const bundle = object(
    JSON.parse(
      readFileSync(
        new URL("../../public/autonomy/demo-bundle.json", import.meta.url),
        "utf8",
      ),
    ),
  );
  const reward = object(bundle.mission_and_reward);
  const mission = object(reward.mission);
  const quote = object(reward.reward_quote);
  if (
    typeof mission.campaign_id !== "string" ||
    typeof quote.reward_quote_id !== "string"
  ) {
    throw new Error(
      "Browser replay has no pinned campaign or quote identifier",
    );
  }
  const accounts = await rpc
    .getMultipleAccounts([QVET_MARKETPLACE_PROGRAM_ADDRESS, REGISTRY, mint], {
      commitment: "finalized",
      encoding: "base64",
    })
    .send({ abortSignal: signal });
  if (accounts.value.length !== 3)
    throw new Error("Incomplete finalized account response");
  const [marketAccount, registryAccount, mintAccount] = accounts.value;
  const derive = (program: typeof REGISTRY) =>
    getProgramDerivedAddress({
      programAddress: address(UPGRADEABLE_LOADER),
      seeds: [getAddressEncoder().encode(program)],
    });
  const [[marketDataAddress], [registryDataAddress]] = await Promise.all([
    derive(QVET_MARKETPLACE_PROGRAM_ADDRESS),
    derive(REGISTRY),
  ]);
  const metadata = await rpc
    .getMultipleAccounts([marketDataAddress, registryDataAddress], {
      commitment: "finalized",
      minContextSlot: accounts.context.slot,
      encoding: "base64",
      dataSlice: { offset: 0, length: 45 },
    })
    .send({ abortSignal: signal });
  if (
    metadata.value.length !== 2 ||
    metadata.context.slot < accounts.context.slot
  ) {
    throw new Error("Incomplete or stale finalized ProgramData response");
  }
  function unpack(account: typeof marketAccount) {
    if (!account) return null;
    return {
      owner: account.owner,
      executable: account.executable,
      bytes: Buffer.from(account.data[0], "base64"),
    };
  }
  const market = inspectUpgradeableProgram(
    unpack(marketAccount),
    unpack(metadata.value[0]),
    marketDataAddress,
    metadata.context.slot,
  );
  const registry = inspectUpgradeableProgram(
    unpack(registryAccount),
    unpack(metadata.value[1]),
    registryDataAddress,
    metadata.context.slot,
  );
  const expectedMint = inspectMint(unpack(mintAccount));
  const campaign: Record<string, unknown> = {};
  if (values.sponsor) {
    const sponsor = address(values.sponsor);
    const [campaignAddress] = await findCampaignPda({
      sponsor,
      campaignId: mission.campaign_id,
    });
    const [claimAddress] = await findRewardClaimPda({
      campaign: campaignAddress,
      quoteId: quote.reward_quote_id,
    });
    const result = await rpc
      .getAccountInfo(campaignAddress, {
        commitment: "finalized",
        encoding: "base64",
      })
      .send({ abortSignal: signal });
    campaign.address = campaignAddress;
    campaign.claim = claimAddress;
    campaign.slot = result.context.slot;
    campaign.status = "not_found";
    if (result.value) {
      if (result.value.owner !== QVET_MARKETPLACE_PROGRAM_ADDRESS)
        throw new Error("Campaign has an unexpected account owner");
      const state = decodeCampaign(Buffer.from(result.value.data[0], "base64"));
      if (state.sponsor !== sponsor || state.campaignId !== mission.campaign_id)
        throw new Error("Campaign differs from the requested replay");
      if (state.mint !== mint)
        throw new Error("Campaign mint differs from cluster USDC");
      campaign.status = state.status;
      campaign.mint = state.mint;
      campaign.remaining_atomic = state.remainingBudgetAtomic;
      campaign.max_bounty_atomic = state.maxBountyAtomic;
      campaign.expires_at_unix = state.expiresAtUnixSeconds;
    }
  }
  console.log(
    JSON.stringify(
      {
        mode: "read_only",
        cluster: values.cluster,
        genesis,
        commitment: "finalized",
        program: QVET_MARKETPLACE_PROGRAM_ADDRESS,
        program_status: market.status,
        slot: accounts.context.slot,
        program_data_slot: metadata.context.slot,
        marketplace: market,
        registry: { address: REGISTRY, ...registry },
        usdc_mint: { address: mint, ...expectedMint },
        replay: {
          campaign_id: mission.campaign_id,
          quote_id: quote.reward_quote_id,
          amounts: reward.fee_breakdown,
        },
        campaign: values.sponsor ? campaign : undefined,
      },
      (_key, value: unknown) =>
        typeof value === "bigint" ? value.toString() : value,
      2,
    ),
  );
}

main().catch((error: unknown) => {
  console.error(
    error instanceof Error
      ? error.message
      : "Marketplace read-only preflight failed",
  );
  process.exitCode = 1;
});
