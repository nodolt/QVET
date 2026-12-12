import assert from "node:assert/strict";
import { test } from "node:test";
import { address, getAddressEncoder } from "@solana/kit";
import {
  inspectMint,
  inspectUpgradeableProgram,
} from "../scripts/solana/release-preflight.ts";

const loader = address("BPFLoaderUpgradeab1e11111111111111111111111");
const token = address("TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA");
const other = address("11111111111111111111111111111111");
const programDataAddress = address(
  "4zMMC9srt5Ri5X14GAgXhaHii3GnPAEERYPJgZJDncDU",
);
const authority = address("Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB");
const deployedSlot = BigInt(900);
const finalizedSlot = BigInt(1000);

function programAccounts() {
  const program = Buffer.alloc(36);
  program.writeUInt32LE(2);
  program.set(getAddressEncoder().encode(programDataAddress), 4);
  const data = Buffer.alloc(45);
  data.writeUInt32LE(3);
  data.writeBigUInt64LE(deployedSlot, 4);
  data[12] = 1;
  data.set(getAddressEncoder().encode(authority), 13);
  return {
    program: { owner: loader, executable: true, bytes: program },
    programData: { owner: loader, executable: false, bytes: data },
  };
}

test("public preflight reports only linked, finalized upgradeable program metadata", () => {
  const { program, programData } = programAccounts();
  assert.deepEqual(
    inspectUpgradeableProgram(
      program,
      programData,
      programDataAddress,
      finalizedSlot,
    ),
    {
      status: "executable",
      program_data: programDataAddress,
      deployed_slot: deployedSlot,
      upgrade_authority: authority,
    },
  );
  assert.deepEqual(
    inspectUpgradeableProgram(null, null, programDataAddress, finalizedSlot),
    {
      status: "not_found",
    },
  );
  programData.bytes[12] = 0;
  assert.deepEqual(
    inspectUpgradeableProgram(
      program,
      programData,
      programDataAddress,
      finalizedSlot,
    ),
    {
      status: "executable",
      program_data: programDataAddress,
      deployed_slot: deployedSlot,
      upgrade_authority: null,
    },
  );
});

test("public preflight rejects substituted, truncated and unfinalized loader state", () => {
  const { program, programData } = programAccounts();
  for (const result of [
    inspectUpgradeableProgram(program, programData, other, finalizedSlot),
    inspectUpgradeableProgram(
      program,
      { ...programData, owner: other },
      programDataAddress,
      finalizedSlot,
    ),
    inspectUpgradeableProgram(
      program,
      { ...programData, bytes: programData.bytes.subarray(0, 44) },
      programDataAddress,
      finalizedSlot,
    ),
    inspectUpgradeableProgram(
      program,
      programData,
      programDataAddress,
      deployedSlot - BigInt(1),
    ),
    inspectUpgradeableProgram(
      null,
      programData,
      programDataAddress,
      finalizedSlot,
    ),
  ])
    assert.equal(result.status, "unexpected_account");
});

test("public preflight requires an initialized six-decimal SPL Token mint", () => {
  const bytes = Buffer.alloc(82);
  bytes[44] = 6;
  bytes[45] = 1;
  const mint = { owner: token, executable: false, bytes };
  assert.deepEqual(inspectMint(mint), { status: "initialized", decimals: 6 });
  assert.deepEqual(inspectMint(null), { status: "not_found" });
  assert.equal(
    inspectMint({ ...mint, owner: other }).status,
    "unexpected_account",
  );
  assert.equal(
    inspectMint({ ...mint, bytes: bytes.subarray(0, 81) }).status,
    "unexpected_account",
  );
  bytes[44] = 9;
  assert.equal(inspectMint(mint).status, "unexpected_account");
  bytes[44] = 6;
  bytes[45] = 0;
  assert.equal(inspectMint(mint).status, "unexpected_account");
});
