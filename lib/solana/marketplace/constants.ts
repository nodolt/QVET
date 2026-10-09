import { address } from "@solana/kit";

export const QVET_MARKETPLACE_PROGRAM_ADDRESS = address(
  "E6ehHatZJdKX1HiyEpSDxqcRYpPW8ixH7zCauw4QVmBR",
);
export const SOLANA_DEVNET_RPC_URL =
  process.env.NEXT_PUBLIC_QVET_MARKETPLACE_RPC_URL ??
  "https://api.devnet.solana.com";
export const SOLANA_DEVNET_CLUSTER = "devnet";
export const SOLANA_DEVNET_USDC_MINT = address(
  "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU",
);
export const TOKEN_PROGRAM_ADDRESS = address(
  "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA",
);
export const ASSOCIATED_TOKEN_PROGRAM_ADDRESS = address(
  "ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL",
);
export const SYSTEM_PROGRAM_ADDRESS = address(
  "11111111111111111111111111111111",
);
