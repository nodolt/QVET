import assert from "node:assert/strict";
import { createHash, randomBytes } from "node:crypto";
import {
  spawn,
  spawnSync,
  type ChildProcessWithoutNullStreams,
} from "node:child_process";
import {
  constants,
  copyFileSync,
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { createServer as createHttpServer } from "node:http";
import { createServer } from "node:net";
import { homedir, tmpdir } from "node:os";
import path from "node:path";
import { parseArgs } from "node:util";

import {
  AccountRole,
  address,
  appendTransactionMessageInstructions,
  assertIsSignature,
  createSolanaRpc,
  createTransactionMessage,
  devnet,
  generateKeyPairSigner,
  getAddressEncoder,
  getBase64EncodedWireTransaction,
  getProgramDerivedAddress,
  lamports,
  pipe,
  setTransactionMessageFeePayerSigner,
  setTransactionMessageLifetimeUsingBlockhash,
  signTransactionMessageWithSigners,
  type AccountSignerMeta,
  type Address,
  type Instruction,
  type InstructionWithSigners,
  type KeyPairSigner,
} from "@solana/kit";

import {
  findCampaignPda,
  findCampaignVaultPda,
  findMarketplaceConfigPda,
} from "../../lib/solana/marketplace/addresses.ts";
import {
  ASSOCIATED_TOKEN_PROGRAM_ADDRESS,
  QVET_MARKETPLACE_PROGRAM_ADDRESS,
  SYSTEM_PROGRAM_ADDRESS,
  TOKEN_PROGRAM_ADDRESS,
} from "../../lib/solana/marketplace/constants.ts";
import {
  dispatchMarketplaceSettlement,
  prepareDeviceMarketplaceSettlement,
  prepareMarketplaceSettlement,
  type PreparedMarketplaceSettlement,
} from "../../lib/solana/marketplace/live-client.ts";
import { decodeCampaign } from "../../lib/solana/marketplace/campaign-account.ts";

const RPC_URL = "http://127.0.0.1:8899";
const LOCAL_RPC_URL = devnet(RPC_URL);
const WSL_DISTRO = process.env.QVET_WSL_DISTRO ?? "Ubuntu";
const USE_WSL = process.platform === "win32";
let wslToolPath: string | undefined;
const CAMPAIGN_ID = "local-mission-001";
const CAMPAIGN_BUDGET_ATOMIC = BigInt(10_000_000);
const MAX_BOUNTY_ATOMIC = BigInt(2_500_000);
const FEE_BPS = 200;
const MINT_ACCOUNT_SIZE = BigInt(82);
const TOKEN_DECIMALS = 6;
const CORRIDOR_PRICE_ATOMIC = BigInt(10_000);
const RECLAIM_BUDGET_ATOMIC = BigInt(500_000);
const RECLAIM_CAMPAIGN_ID = "local-reclaim-001";
const UPGRADEABLE_LOADER = address(
  "BPFLoaderUpgradeab1e11111111111111111111111",
);
const CLOCK_SYSVAR_ADDRESS = address(
  "SysvarC1ock11111111111111111111111111111111",
);
const MEMO_PROGRAM_ADDRESS = address(
  "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr",
);
const addressEncoder = getAddressEncoder();
const DEVICE_REGISTRY = address("Feiwg3cZwtX7kWznaonNdSwqYokuze3cnN6ZotEb957N");

type LocalInstruction = Instruction & InstructionWithSigners;
type LocalRpc = ReturnType<typeof createLocalRpc>;
type ValidatorPaths = Readonly<{
  repository: string;
  sbfOutputDirectory: string;
  sbfProgram: string;
  sbfTargetDirectory: string;
  solanaTestValidator: string;
}>;

function createLocalRpc() {
  return createSolanaRpc(LOCAL_RPC_URL);
}

async function main(): Promise<void> {
  const { values } = parseArgs({
    options: {
      "evidence-dir": { type: "string" },
      "device-proof": { type: "boolean" },
      "useful-coverage": { type: "boolean" },
      x402: { type: "boolean" },
    },
  });
  const deviceProof = values["device-proof"] === true;
  const usefulCoverage = values["useful-coverage"] === true;
  const machineBuyer = values.x402 === true;
  assert.ok(
    !machineBuyer || !deviceProof,
    "--x402 requires the two-release fixture",
  );
  assert.ok(
    !usefulCoverage || deviceProof,
    "Useful coverage requires --device-proof",
  );
  const started = performance.now();
  if (machineBuyer) {
    const build = spawnSync(
      "cargo",
      [
        "build",
        "--locked",
        "--manifest-path",
        "native/x402-buyer/Cargo.toml",
        "--target-dir",
        "native/x402-buyer/target",
      ],
      { stdio: "inherit", windowsHide: true },
    );
    if (build.error) throw build.error;
    assert.equal(build.status, 0, "Failed to build the isolated x402 buyer");
  }
  const paths = resolveValidatorPaths();
  buildMarketplaceProgram(paths);
  if (deviceProof) buildMarketplaceProgram(paths, "qvet_device_registry");
  const built = performance.now();
  await assertRpcPortAvailable();
  const ledgerPath = USE_WSL
    ? runToolText("mktemp", ["-d", "/tmp/qvet-marketplace-validator.XXXXXXXX"])
    : mkdtempSync(path.join(tmpdir(), "qvet-marketplace-validator."));
  if (USE_WSL)
    assert.match(
      ledgerPath,
      /^\/tmp\/qvet-marketplace-validator\.[a-zA-Z0-9]{8}$/u,
    );
  const upgradeAuthority = await generateKeyPairSigner(false);
  const validator = startValidator(
    ledgerPath,
    paths.sbfProgram,
    paths.solanaTestValidator,
    upgradeAuthority.address,
    deviceProof
      ? `${paths.sbfOutputDirectory}/qvet_device_registry.so`
      : undefined,
  );
  const mark = (stage: string) => {
    if (process.env.QVET_PILOT_RUN) {
      writeFileSync(
        path.join(process.env.QVET_PILOT_RUN, "stages.jsonl"),
        JSON.stringify({
          stage,
          elapsed_ms: performance.now() - started,
          utc_ms: Date.now(),
        }) + "\n",
        { flag: "a", flush: true },
      );
    }
  };
  let validatorOutput = "";
  validator.stdout.on("data", (chunk: Buffer) => {
    validatorOutput = appendBounded(validatorOutput, chunk.toString("utf8"));
  });
  validator.stderr.on("data", (chunk: Buffer) => {
    validatorOutput = appendBounded(validatorOutput, chunk.toString("utf8"));
  });

  try {
    mark("starting");
    await waitForValidator(validator, () => validatorOutput);
    mark("ready");
    const stateDirectory = mkdtempSync(
      path.join(tmpdir(), "qvet-marketplace-capture-"),
    );
    try {
      const result = await runMarketplaceFlow(
        stateDirectory,
        upgradeAuthority,
        deviceProof,
        usefulCoverage,
        machineBuyer,
      );
      const evidence = JSON.stringify(
        {
          ...result,
          launcher: USE_WSL ? "windows-wsl" : process.platform,
          build_ms: Math.round(built - started),
          total_ms: Math.round(performance.now() - started),
        },
        undefined,
        2,
      );
      writeFileSync(
        path.join(stateDirectory, "local-validator-evidence.json"),
        evidence + "\n",
        { flag: "wx" },
      );
      if (deviceProof) {
        if (values["evidence-dir"]) {
          const output = path.resolve(values["evidence-dir"]);
          const scratch = path.resolve(".tmp") + path.sep;
          assert.ok(
            output.startsWith(scratch),
            "Device evidence must stay in ignored scratch",
          );
          mkdirSync(output);
          for (const name of [
            "signed-capture-evidence.json",
            "local-validator-evidence.json",
            ...(usefulCoverage ? ["fixture-coverage-proof.json"] : []),
            ...(usefulCoverage
              ? ["corridor-manifest.json", "corridor.geojson"]
              : []),
          ]) {
            copyFileSync(
              path.join(stateDirectory, name),
              path.join(output, name),
              constants.COPYFILE_EXCL,
            );
          }
        }
        const checked = runPython("scripts.verify_capture_value", [
          stateDirectory,
          "--dataset",
          path.join(stateDirectory, "restricted-capture-dataset.json"),
        ]);
        assert.equal(checked.dataset, "bytes_verified");
        assert.equal(checked.settlement, "archived_local_receipt_linked");
        assert.equal(checked.device_intent, "signed_transaction_bound");
        if (usefulCoverage) {
          assert.equal(
            checked.fixture_coverage,
            "bound_to_mission_and_capture",
          );
          assert.equal(
            checked.corridor_artifact_sha256,
            result.corridor_artifact_sha256,
          );
        }
        console.log(evidence);
        return;
      }
      const authorizedProof = runPython("scripts.verify_capture_value", [
        stateDirectory,
        "--dataset",
        path.join(stateDirectory, "restricted-capture-dataset.json"),
        "--refresh-dataset",
        path.join(stateDirectory, "restricted-refresh-dataset.json"),
      ]);
      assert.equal(authorizedProof.dataset, "bytes_verified");
      assert.equal(authorizedProof.refresh_dataset, "bytes_verified");
      if (values["evidence-dir"]) {
        const output = path.resolve(values["evidence-dir"]);
        mkdirSync(output);
        for (const name of [
          "corridor.geojson",
          "corridor-manifest.json",
          "signed-capture-evidence.json",
          "capture-refresh-value.json",
          "corridor-refresh.geojson",
          "corridor-refresh-manifest.json",
          "corridor-comparison.json",
        ]) {
          copyFileSync(
            path.join(stateDirectory, name),
            path.join(output, name),
            constants.COPYFILE_EXCL,
          );
        }
        writeFileSync(
          path.join(output, "local-validator-evidence.json"),
          evidence + "\n",
          { flag: "wx" },
        );
      }
      console.log(evidence);
    } finally {
      rmSync(stateDirectory, { recursive: true, force: true });
    }
  } finally {
    try {
      mark("terminal");
    } finally {
      await stopValidator(validator, ledgerPath);
      mark("stopped");
    }
  }
}

function resolveValidatorPaths(): ValidatorPaths {
  const repository = USE_WSL ? windowsPathToWsl(process.cwd()) : process.cwd();
  let home = homedir();
  if (USE_WSL) {
    const result = spawnSync(
      "wsl",
      ["-d", WSL_DISTRO, "--exec", "/usr/bin/printenv", "HOME"],
      {
        encoding: "utf8",
        windowsHide: true,
        timeout: 45_000,
      },
    );
    if (result.status !== 0 || !result.stdout.trim()) {
      throw new Error(
        `Cannot resolve the WSL home directory: ${result.error?.message ?? result.stderr.trim()}`,
      );
    }
    home = result.stdout.trim();
    wslToolPath =
      process.env.QVET_WSL_TOOL_PATH ??
      [
        `${home}/.local/share/solana/install/active_release/bin`,
        `${home}/.cargo/bin`,
        "/usr/local/bin",
        "/usr/bin",
        "/bin",
      ].join(":");
  }
  assert.ok(home.startsWith("/"), "Validator build requires a POSIX home");
  runToolText("solana-test-validator", ["--version"]);
  runToolText("cargo", ["build-sbf", "--version"]);
  const sbfOutputDirectory = `${home}/.cache/qvet-sbf-output`;
  return {
    repository,
    sbfOutputDirectory,
    sbfProgram: `${sbfOutputDirectory}/qvet_marketplace.so`,
    sbfTargetDirectory: `${home}/.cache/qvet-sbf-target`,
    solanaTestValidator: "solana-test-validator",
  };
}

function windowsPathToWsl(windowsPath: string): string {
  const match = /^([A-Za-z]):\\(.+)$/u.exec(windowsPath);
  if (match === null) {
    throw new Error(`Expected an absolute Windows drive path: ${windowsPath}`);
  }
  const drive = match[1];
  const relativePath = match[2];
  if (drive === undefined || relativePath === undefined) {
    throw new Error(`Failed to parse the Windows path: ${windowsPath}`);
  }
  return (
    "/mnt/" +
    drive.toLowerCase() +
    "/" +
    relativePath.replaceAll(String.fromCharCode(92), "/")
  );
}

function commandFor(
  executable: string,
  args: readonly string[],
): [string, string[]] {
  return USE_WSL
    ? [
        "wsl",
        [
          "-d",
          WSL_DISTRO,
          "--exec",
          "env",
          `PATH=${wslToolPath}`,
          executable,
          ...args,
        ],
      ]
    : [executable, [...args]];
}

function runToolText(
  executable: string,
  args: readonly string[],
  timeout = USE_WSL ? 45_000 : 10_000,
): string {
  const [command, arguments_] = commandFor(executable, args);
  const result = spawnSync(command, arguments_, {
    encoding: "utf8",
    stdio: "pipe",
    windowsHide: true,
    timeout,
    maxBuffer: 4 * 1024 * 1024,
  });
  if (result.status !== 0) {
    throw new Error(
      `${executable} failed: ${result.error?.message ?? result.status}\n${result.stdout}\n${result.stderr}`,
    );
  }
  return result.stdout.trim();
}

function buildMarketplaceProgram(
  paths: ValidatorPaths,
  program: "qvet_marketplace" | "qvet_device_registry" = "qvet_marketplace",
): void {
  if (USE_WSL)
    runToolText("mkdir", [
      "-p",
      "--",
      paths.sbfOutputDirectory,
      paths.sbfTargetDirectory,
    ]);
  else
    for (const dir of [paths.sbfOutputDirectory, paths.sbfTargetDirectory])
      mkdirSync(dir, { recursive: true });
  runToolText(
    "env",
    [
      "NO_DNA=1",
      `CARGO_TARGET_DIR=${paths.sbfTargetDirectory}`,
      "cargo",
      "build-sbf",
      "--manifest-path",
      `${paths.repository}/solana/programs/${program}/Cargo.toml`,
      "--sbf-out-dir",
      paths.sbfOutputDirectory,
      ...(process.env.QVET_SBF_BOOTSTRAP === "1"
        ? []
        : ["--skip-tools-install"]),
      "--jobs",
      "2",
      "--",
      "--locked",
    ],
    15 * 60_000,
  );
}

function startValidator(
  ledgerPath: string,
  sbfProgram: string,
  solanaTestValidator: string,
  upgradeAuthority: Address,
  registryProgram?: string,
): ChildProcessWithoutNullStreams {
  const [command, args] = commandFor(solanaTestValidator, [
    "--ledger",
    ledgerPath,
    "--bind-address",
    "127.0.0.1",
    "--rpc-port",
    "8899",
    "--upgradeable-program",
    QVET_MARKETPLACE_PROGRAM_ADDRESS,
    sbfProgram,
    upgradeAuthority,
    ...(registryProgram
      ? [
          "--upgradeable-program",
          DEVICE_REGISTRY,
          registryProgram,
          upgradeAuthority,
        ]
      : []),
  ]);
  return spawn(command, args, { stdio: "pipe", windowsHide: true });
}

async function assertRpcPortAvailable(): Promise<void> {
  await new Promise<void>((resolve, reject) => {
    const probe = createServer();
    probe.once("error", (error) =>
      reject(new Error("Local RPC port 8899 must be free", { cause: error })),
    );
    probe.listen(8899, "127.0.0.1", () =>
      probe.close((error) => (error ? reject(error) : resolve())),
    );
  });
}

async function waitForValidator(
  validator: ChildProcessWithoutNullStreams,
  output: () => string,
): Promise<void> {
  const rpc = createLocalRpc();
  for (let attempt = 0; attempt < 120; attempt += 1) {
    if (validator.exitCode !== null) {
      throw new Error(
        `Local validator exited with ${validator.exitCode}:\n${output()}`,
      );
    }
    try {
      if (
        (await rpc
          .getHealth()
          .send({ abortSignal: AbortSignal.timeout(1_000) })) === "ok"
      )
        return;
    } catch {
      await delay(250);
    }
  }
  throw new Error(`Local validator did not become ready:\n${output()}`);
}

async function stopValidator(
  validator: ChildProcessWithoutNullStreams,
  ledgerPath: string,
): Promise<void> {
  if (USE_WSL) {
    const [command, args] = commandFor("pkill", [
      "-TERM",
      "-f",
      "--",
      `^solana-test-validator --ledger ${ledgerPath} `,
    ]);
    spawnSync(command, args, {
      stdio: "ignore",
      windowsHide: true,
      timeout: 5_000,
    });
  }
  if (validator.exitCode === null && validator.signalCode === null) {
    validator.kill("SIGTERM");
    for (
      let attempt = 0;
      attempt < 20 &&
      validator.exitCode === null &&
      validator.signalCode === null;
      attempt++
    )
      await delay(100);
    if (validator.exitCode === null && validator.signalCode === null)
      validator.kill("SIGKILL");
  }
  if (USE_WSL) runToolText("rm", ["-rf", "--", ledgerPath]);
  else rmSync(ledgerPath, { recursive: true, force: true });
}

async function runMarketplaceFlow(
  stateDirectory: string,
  upgradeAuthority: KeyPairSigner,
  deviceProof = false,
  usefulCoverage = false,
  machineBuyer = false,
): Promise<Record<string, unknown>> {
  const rpc = createLocalRpc();
  const sponsor = await generateKeyPairSigner(false);
  const settlementAuthority = await generateKeyPairSigner(false);
  const successor = await generateKeyPairSigner(false);
  const contributor = await generateKeyPairSigner(false);
  const treasuryOwner = await generateKeyPairSigner(false);
  const mint = await generateKeyPairSigner(false);

  await airdrop(rpc, sponsor.address, BigInt(10_000_000_000));
  await airdrop(rpc, settlementAuthority.address, BigInt(5_000_000_000));
  await airdrop(rpc, successor.address, BigInt(5_000_000_000));

  const mintRent = await rpc
    .getMinimumBalanceForRentExemption(MINT_ACCOUNT_SIZE)
    .send();
  await sendInstructions(rpc, sponsor, [
    createAccountInstruction({
      payer: sponsor,
      account: mint,
      lamports: mintRent,
      space: MINT_ACCOUNT_SIZE,
      owner: TOKEN_PROGRAM_ADDRESS,
    }),
    initializeMintInstruction({
      mint: mint.address,
      mintAuthority: sponsor.address,
    }),
  ]);

  const [sponsorTokenAccount] = await findCampaignVaultPda({
    campaign: sponsor.address,
    mint: mint.address,
  });
  const [contributorTokenAccount] = await findCampaignVaultPda({
    campaign: contributor.address,
    mint: mint.address,
  });
  const [treasuryTokenAccount] = await findCampaignVaultPda({
    campaign: treasuryOwner.address,
    mint: mint.address,
  });
  await sendInstructions(rpc, sponsor, [
    createAssociatedTokenAccountInstruction({
      payer: sponsor,
      tokenAccount: sponsorTokenAccount,
      owner: sponsor.address,
      mint: mint.address,
    }),
    createAssociatedTokenAccountInstruction({
      payer: sponsor,
      tokenAccount: contributorTokenAccount,
      owner: contributor.address,
      mint: mint.address,
    }),
    createAssociatedTokenAccountInstruction({
      payer: sponsor,
      tokenAccount: treasuryTokenAccount,
      owner: treasuryOwner.address,
      mint: mint.address,
    }),
  ]);
  await sendInstructions(rpc, sponsor, [
    mintToInstruction({
      mint: mint.address,
      destination: sponsorTokenAccount,
      authority: sponsor,
      amountAtomic: CAMPAIGN_BUDGET_ATOMIC + RECLAIM_BUDGET_ATOMIC,
    }),
  ]);

  const [marketplaceConfig] = await findMarketplaceConfigPda();
  const [programData] = await getProgramDerivedAddress({
    programAddress: UPGRADEABLE_LOADER,
    seeds: [addressEncoder.encode(QVET_MARKETPLACE_PROGRAM_ADDRESS)],
  });
  const initTerms = {
    admin: sponsor,
    settlementAuthority: settlementAuthority.address,
    marketplaceConfig,
    mint: mint.address,
    treasuryTokenAccount,
    programData,
    upgradeAuthority,
  };
  const wrongBootstrap = await initializeMarketplaceInstruction({
    ...initTerms,
    upgradeAuthority: settlementAuthority,
  });
  await assert.rejects(
    sendInstructions(rpc, sponsor, [wrongBootstrap]),
    /UnauthorizedBootstrap/u,
  );
  assert.equal(
    (await rpc.getAccountInfo(marketplaceConfig, { encoding: "base64" }).send())
      .value,
    null,
  );
  await assert.rejects(
    sendInstructions(rpc, sponsor, [
      await initializeMarketplaceInstruction({
        ...initTerms,
        programData: mint.address,
      }),
    ]),
    /AccountOwnedByWrongProgram/u,
  );
  const initialize = await initializeMarketplaceInstruction(initTerms);
  await sendInstructions(rpc, sponsor, [initialize]);
  await assert.rejects(
    sendInstructions(rpc, sponsor, [initialize]),
    /already in use/u,
  );

  const [campaign] = await findCampaignPda({
    sponsor: sponsor.address,
    campaignId: CAMPAIGN_ID,
  });
  const [campaignVault] = await findCampaignVaultPda({
    campaign,
    mint: mint.address,
  });
  const campaignTerms = {
    sponsor,
    marketplaceConfig,
    campaign,
    campaignVault,
    mint: mint.address,
    sponsorTokenAccount,
  };
  if (deviceProof) {
    const protectedResult = await runDeviceBoundFlow({
      stateDirectory,
      rpc,
      sponsor,
      upgradeAuthority,
      settlementAuthority,
      market: campaignTerms,
      contributor: contributor.address,
      contributorTokenAccount,
      treasuryTokenAccount,
      usefulCoverage,
    });
    if (!usefulCoverage) return protectedResult;
    const buyer = await generateKeyPairSigner(false);
    await airdrop(rpc, buyer.address, BigInt(1_000_000_000));
    const [buyerToken] = await findCampaignVaultPda({
      campaign: buyer.address,
      mint: mint.address,
    });
    await sendInstructions(rpc, sponsor, [
      createAssociatedTokenAccountInstruction({
        payer: sponsor,
        tokenAccount: buyerToken,
        owner: buyer.address,
        mint: mint.address,
      }),
      mintToInstruction({
        mint: mint.address,
        destination: buyerToken,
        authority: sponsor,
        amountAtomic: CORRIDOR_PRICE_ATOMIC,
      }),
    ]);
    const before = await tokenBalance(rpc, treasuryTokenAccount);
    const sale = await runCorridorSale({
      rpc,
      stateDirectory,
      captureSessionId: requiredText(protectedResult, "capture_session_id"),
      payer: buyer,
      mint: mint.address,
      merchant: treasuryOwner.address,
      source: buyerToken,
      destination: treasuryTokenAccount,
      version: 1,
    });
    assert.equal(await tokenBalance(rpc, buyerToken), BigInt(0));
    assert.equal(
      (await tokenBalance(rpc, treasuryTokenAccount)) - before,
      CORRIDOR_PRICE_ATOMIC,
    );
    assertIsSignature(sale.signature);
    const finalizedSale = await rpc
      .getTransaction(sale.signature, {
        commitment: "finalized",
        encoding: "base64",
        maxSupportedTransactionVersion: 0,
      })
      .send();
    assert.ok(finalizedSale?.meta && finalizedSale.meta.err === null);
    return {
      ...protectedResult,
      corridor_artifact_sha256: sale.artifact_sha256,
      corridor_stale_landmark_points: sale.stale_landmark_points,
      corridor_fresh_landmark_points: sale.fresh_landmark_points,
      corridor_purchase_signature: sale.signature,
      corridor_purchase_finalized_slot: String(finalizedSale.slot),
      corridor_purchase_atomic: String(CORRIDOR_PRICE_ATOMIC),
    };
  }
  const [reclaimCampaign] = await findCampaignPda({
    sponsor: sponsor.address,
    campaignId: RECLAIM_CAMPAIGN_ID,
  });
  const [reclaimVault] = await findCampaignVaultPda({
    campaign: reclaimCampaign,
    mint: mint.address,
  });
  const create = await createCampaignInstruction(campaignTerms);
  const pause = await setPausedInstruction(marketplaceConfig, sponsor, true);
  const resume = await setPausedInstruction(marketplaceConfig, sponsor, false);
  await assert.rejects(
    sendInstructions(rpc, sponsor, [
      await setPausedInstruction(marketplaceConfig, settlementAuthority, true),
    ]),
    /UnauthorizedAdmin/u,
  );
  await sendInstructions(rpc, sponsor, [pause]);
  await assert.rejects(
    sendInstructions(rpc, sponsor, [create]),
    /MarketplacePaused/u,
  );
  assert.equal(
    await tokenBalance(rpc, sponsorTokenAccount),
    CAMPAIGN_BUDGET_ATOMIC + RECLAIM_BUDGET_ATOMIC,
  );
  await sendInstructions(rpc, sponsor, [resume]);
  await sendInstructions(rpc, sponsor, [
    create,
    await createCampaignInstruction({
      ...campaignTerms,
      campaign: reclaimCampaign,
      campaignVault: reclaimVault,
      campaignId: RECLAIM_CAMPAIGN_ID,
      budgetAtomic: RECLAIM_BUDGET_ATOMIC,
      durationSeconds: 20,
    }),
  ]);
  assert.equal(await tokenBalance(rpc, campaignVault), CAMPAIGN_BUDGET_ATOMIC);
  const reclaim = await reclaimCampaignInstruction({
    ...campaignTerms,
    campaign: reclaimCampaign,
    campaignVault: reclaimVault,
  });
  await assert.rejects(
    sendInstructions(rpc, sponsor, [reclaim]),
    /CampaignNotExpired/u,
  );

  const proof = runPython("scripts.solana.test_capture_marketplace", [
    stateDirectory,
    CAMPAIGN_ID,
    CAMPAIGN_BUDGET_ATOMIC.toString(),
    MAX_BOUNTY_ATOMIC.toString(),
    "--recipient",
    contributor.address,
  ]);
  const {
    capture_session_id,
    dataset_sha256,
    reward_quote_id,
    reward_amount_atomic,
    reward_expires_at_unix,
    refresh_session_id,
    capture_manifest_sha256,
    pricing_version,
    repeat_outcome,
    sponsor_tenant,
    contributor_tenant,
  } = proof;
  if (
    proof.source !== "synthetic-mcap" ||
    typeof capture_session_id !== "string" ||
    typeof dataset_sha256 !== "string" ||
    typeof reward_quote_id !== "string" ||
    typeof reward_amount_atomic !== "string" ||
    typeof reward_expires_at_unix !== "string" ||
    typeof refresh_session_id !== "string" ||
    typeof capture_manifest_sha256 !== "string" ||
    pricing_version !== "capture-value/1" ||
    repeat_outcome !== "REDUNDANT_COVERAGE" ||
    typeof sponsor_tenant !== "string" ||
    typeof contributor_tenant !== "string" ||
    sponsor_tenant === contributor_tenant
  ) {
    throw new Error("Invalid capture contribution proof");
  }
  assert.match(dataset_sha256, /^[a-f0-9]{64}$/u);
  assert.match(capture_manifest_sha256, /^[a-f0-9]{64}$/u);
  const rewardAtomic = BigInt(reward_amount_atomic);
  assert(rewardAtomic > BigInt(0) && rewardAtomic <= MAX_BOUNTY_ATOMIC);
  const expectedFeeAtomic = (rewardAtomic * BigInt(FEE_BPS)) / BigInt(10_000);
  const expectedContributorAtomic = rewardAtomic - expectedFeeAtomic;
  const expectedRemaining = CAMPAIGN_BUDGET_ATOMIC - rewardAtomic;

  const rewardTerms = {
    sponsor: sponsor.address,
    campaignId: CAMPAIGN_ID,
    mint: mint.address,
    contributor: contributor.address,
    contributorTokenAccount,
    treasuryTokenAccount,
    quoteId: reward_quote_id,
    amountAtomic: rewardAtomic,
    expiresAtUnixSeconds: BigInt(reward_expires_at_unix),
  };
  const retired = await prepareMarketplaceSettlement({
    ...rewardTerms,
    signer: settlementAuthority,
  });
  await assert.rejects(
    sendInstructions(rpc, sponsor, [
      await rotateAuthorityInstruction(
        marketplaceConfig,
        settlementAuthority,
        successor,
        programData,
      ),
    ]),
    /UnauthorizedAdmin/u,
  );
  await sendInstructions(rpc, sponsor, [
    await rotateAuthorityInstruction(
      marketplaceConfig,
      sponsor,
      successor,
      programData,
    ),
  ]);
  const prepared = await prepareMarketplaceSettlement({
    ...rewardTerms,
    signer: successor,
  });
  await assert.rejects(
    sendInstructions(rpc, settlementAuthority, [retired.instruction]),
    /UnauthorizedSettlementAuthority/u,
  );
  await sendInstructions(rpc, sponsor, [pause]);
  await assert.rejects(
    sendInstructions(rpc, successor, [prepared.instruction]),
    /MarketplacePaused/u,
  );
  await sendInstructions(rpc, sponsor, [resume]);
  const invalidRewards = [
    {
      terms: { amountAtomic: MAX_BOUNTY_ATOMIC + BigInt(1) },
      message: /BountyCapExceeded/u,
    },
    { terms: { expiresAtUnixSeconds: BigInt(1) }, message: /QuoteExpired/u },
    {
      terms: { treasuryTokenAccount: sponsorTokenAccount },
      message: /InvalidTreasury/u,
    },
    {
      terms: { contributorTokenAccount: sponsorTokenAccount },
      message: /ConstraintTokenOwner/u,
    },
    {
      terms: {
        contributor: treasuryOwner.address,
        contributorTokenAccount: treasuryTokenAccount,
      },
      message: /ConstraintDuplicateMutableAccount|AliasedTokenAccount/u,
    },
  ];
  for (const { terms, message } of invalidRewards) {
    const invalid = await prepareMarketplaceSettlement({
      ...rewardTerms,
      signer: successor,
      ...terms,
    });
    await assert.rejects(
      sendInstructions(rpc, successor, [invalid.instruction]),
      message,
    );
  }
  assert.equal(await tokenBalance(rpc, campaignVault), CAMPAIGN_BUDGET_ATOMIC);
  assert.equal(await tokenBalance(rpc, contributorTokenAccount), BigInt(0));
  assert.equal(await tokenBalance(rpc, treasuryTokenAccount), BigInt(0));
  const settlementLineage = {
    workflowDatabase: path.join(stateDirectory, "workflow.sqlite3"),
    quoteId: reward_quote_id,
    marketplaceConfig,
    campaign,
    campaignVault,
    claim: prepared.claimPda,
    recipient: contributor.address,
    contributorTokenAccount,
    treasuryTokenAccount,
    mint: mint.address,
  };
  const reservation = runDurableReconciliation(settlementLineage);
  assert.equal(reservation.status, "RESERVED");
  const settlement = await submitWithJournal(
    rpc,
    prepared,
    stateDirectory,
    "payout",
    true,
  );

  assert.equal(
    await tokenBalance(rpc, contributorTokenAccount),
    expectedContributorAtomic,
  );
  assert.equal(
    await tokenBalance(rpc, treasuryTokenAccount),
    expectedFeeAtomic,
  );
  assert.equal(await tokenBalance(rpc, campaignVault), expectedRemaining);
  assert.equal(await campaignRemainingBudget(rpc, campaign), expectedRemaining);
  assert.notEqual(
    (
      await rpc
        .getAccountInfo(prepared.claimPda, {
          commitment: "confirmed",
          encoding: "base64",
        })
        .send()
    ).value,
    null,
  );

  await assert.rejects(
    submitWithJournal(rpc, prepared, stateDirectory, "duplicate"),
    /settlement simulation failed/iu,
  );
  assert.equal(
    await tokenBalance(rpc, contributorTokenAccount),
    expectedContributorAtomic,
  );
  assert.equal(
    await tokenBalance(rpc, treasuryTokenAccount),
    expectedFeeAtomic,
  );

  await sendInstructions(rpc, sponsor, [
    await rotateAuthorityInstruction(
      marketplaceConfig,
      sponsor,
      settlementAuthority,
      programData,
    ),
    pause,
  ]);
  const reconciliation = runDurableReconciliation({
    ...settlementLineage,
    signature: settlement.signature,
  });
  assert.equal(reconciliation.status, "FINALIZED");
  assert.equal(reconciliation.recovered_after_submission, true);
  assert.equal(reconciliation.settled_atomic, Number(rewardAtomic));
  assert.equal(reconciliation.reserved_atomic, 0);
  assert.equal(reconciliation.receipt_count, 1);
  assert.equal(reconciliation.transaction_signature, settlement.signature);
  assert.equal(reconciliation.capture_session_id, capture_session_id);
  assert.equal(reconciliation.reward_quote_id, reward_quote_id);
  const refresh = runPython("scripts.solana.test_capture_marketplace", [
    stateDirectory,
    CAMPAIGN_ID,
    CAMPAIGN_BUDGET_ATOMIC.toString(),
    MAX_BOUNTY_ATOMIC.toString(),
    "--qualify-refresh",
    refresh_session_id,
  ]);
  assert(
    typeof refresh.amount_atomic === "string" &&
      typeof refresh.quote_id === "string" &&
      typeof refresh.expires_at_unix === "string",
  );
  assert(
    BigInt(refresh.amount_atomic) > BigInt(0) &&
      BigInt(refresh.amount_atomic) < rewardAtomic,
  );
  await waitForCampaignExpiry(rpc, reclaimCampaign);
  await sendInstructions(rpc, sponsor, [reclaim]);
  assert.equal(
    await tokenBalance(rpc, sponsorTokenAccount),
    RECLAIM_BUDGET_ATOMIC,
  );
  assert.equal(await tokenBalance(rpc, reclaimVault), BigInt(0));
  await assert.rejects(
    sendInstructions(rpc, sponsor, [reclaim]),
    /CampaignNotActive/u,
  );
  await sendInstructions(rpc, sponsor, [resume]);

  const buyer = await generateKeyPairSigner(false);
  await airdrop(rpc, buyer.address, BigInt(1_000_000_000));
  const [buyerTokenAccount] = await findCampaignVaultPda({
    campaign: buyer.address,
    mint: mint.address,
  });
  await sendInstructions(rpc, sponsor, [
    createAssociatedTokenAccountInstruction({
      payer: sponsor,
      tokenAccount: buyerTokenAccount,
      owner: buyer.address,
      mint: mint.address,
    }),
    mintToInstruction({
      mint: mint.address,
      destination: buyerTokenAccount,
      authority: sponsor,
      amountAtomic: CORRIDOR_PRICE_ATOMIC,
    }),
  ]);
  const checkout = {
    rpc,
    stateDirectory,
    payer: buyer,
    mint: mint.address,
    merchant: treasuryOwner.address,
    source: buyerTokenAccount,
    destination: treasuryTokenAccount,
  };
  const sale = await runCorridorSale({
    ...checkout,
    captureSessionId: capture_session_id,
    version: 1,
  });
  assert.equal(await tokenBalance(rpc, buyerTokenAccount), BigInt(0));

  const refreshAtomic = BigInt(refresh.amount_atomic);
  const refreshFee = (refreshAtomic * BigInt(FEE_BPS)) / BigInt(10_000);
  const refreshed = await prepareMarketplaceSettlement({
    ...rewardTerms,
    signer: settlementAuthority,
    quoteId: refresh.quote_id,
    amountAtomic: refreshAtomic,
    expiresAtUnixSeconds: BigInt(refresh.expires_at_unix),
  });
  const refreshLineage = {
    ...settlementLineage,
    quoteId: refresh.quote_id,
    claim: refreshed.claimPda,
  };
  assert.equal(runDurableReconciliation(refreshLineage).status, "RESERVED");
  const refreshSettlement = await submitWithJournal(
    rpc,
    refreshed,
    stateDirectory,
  );
  const refreshedReceipt = runDurableReconciliation({
    ...refreshLineage,
    signature: refreshSettlement.signature,
  });
  assert.equal(refreshedReceipt.status, "FINALIZED");
  assert.equal(refreshedReceipt.capture_session_id, refresh_session_id);
  assert.equal(refreshedReceipt.receipt_count, 2);
  assert.equal(refreshedReceipt.reserved_atomic, 0);
  assert.equal(
    refreshedReceipt.settled_atomic,
    Number(rewardAtomic + refreshAtomic),
  );
  assert.equal(
    await tokenBalance(rpc, campaignVault),
    expectedRemaining - refreshAtomic,
  );
  assert.equal(
    await campaignRemainingBudget(rpc, campaign),
    expectedRemaining - refreshAtomic,
  );
  assert.equal(
    await tokenBalance(rpc, contributorTokenAccount),
    expectedContributorAtomic + refreshAtomic - refreshFee,
  );
  const genesis = await rpc.getGenesisHash().send();
  const args = [stateDirectory, genesis, mint.address, treasuryOwner.address];
  const salesScript = "scripts.solana.test_corridor_checkout_local";
  const keys = runPython(salesScript, [
    "keys",
    ...args,
    "local",
    "--version",
    "2",
  ]);
  assert(typeof keys.buyer === "string" && typeof keys.feePayer === "string");
  const sponsoredBuyer = address(keys.buyer);
  const feePayer = address(keys.feePayer);
  await airdrop(rpc, feePayer, BigInt(1_000_000));
  const [sponsoredToken] = await findCampaignVaultPda({
    campaign: sponsoredBuyer,
    mint: mint.address,
  });
  await sendInstructions(rpc, sponsor, [
    createAssociatedTokenAccountInstruction({
      payer: sponsor,
      tokenAccount: sponsoredToken,
      owner: sponsoredBuyer,
      mint: mint.address,
    }),
    mintToInstruction({
      mint: mint.address,
      destination: sponsoredToken,
      authority: sponsor,
      amountAtomic: CORRIDOR_PRICE_ATOMIC,
    }),
  ]);
  const sponsorBefore = (
    await rpc.getBalance(feePayer, { commitment: "confirmed" }).send()
  ).value;
  const buyerBefore = await tokenBalance(rpc, sponsoredToken);
  const merchantBefore = await tokenBalance(rpc, treasuryTokenAccount);
  assert.equal(sponsorBefore, BigInt(1_000_000));
  assert.equal(buyerBefore, CORRIDOR_PRICE_ATOMIC);
  assert.equal((await rpc.getBalance(sponsoredBuyer).send()).value, BigInt(0));
  runPython(salesScript, [
    "offer",
    ...args,
    refresh_session_id,
    "--version",
    "2",
    "--payer",
    sponsoredBuyer,
    "--sponsored",
  ]);
  const newSale = runPython(salesScript, [
    "pay",
    ...args,
    "local",
    "--version",
    "2",
    "--sponsored",
  ]);
  assert(typeof newSale.signature === "string");
  assertIsSignature(newSale.signature);
  assert.equal(
    newSale.recovery,
    "accepted-response-lost-process-killed-two-retries",
  );
  assert.equal(newSale.recovery_signature, newSale.signature);
  assert.equal(newSale.recovery_fee_payer, feePayer);
  assert.match(
    requiredText(newSale, "recovery_last_valid_height"),
    /^[1-9]\d*$/,
  );
  const buyerAfter = await tokenBalance(rpc, sponsoredToken);
  const merchantAfter = await tokenBalance(rpc, treasuryTokenAccount);
  assert.equal(buyerAfter, BigInt(0));
  assert.equal(merchantAfter - merchantBefore, CORRIDOR_PRICE_ATOMIC);
  assert.equal((await rpc.getBalance(sponsoredBuyer).send()).value, BigInt(0));
  const sponsorAfter = (
    await rpc.getBalance(feePayer, { commitment: "finalized" }).send()
  ).value;
  const sponsoredTx = await rpc
    .getTransaction(newSale.signature, {
      commitment: "finalized",
      encoding: "base64",
      maxSupportedTransactionVersion: 0,
    })
    .send();
  assert.ok(sponsoredTx?.meta);
  assert.equal(
    createHash("sha256")
      .update(Buffer.from(sponsoredTx.transaction[0], "base64"))
      .digest("hex"),
    newSale.recovery_wire_sha256,
  );
  assert.equal(sponsorBefore - sponsorAfter, sponsoredTx.meta.fee);
  assert.equal(sponsoredTx.meta.fee, BigInt(10_000));
  assert.notEqual(sale.signature, newSale.signature);
  assert.equal(await tokenBalance(rpc, buyerTokenAccount), BigInt(0));
  assert.equal(
    await tokenBalance(rpc, sponsorTokenAccount),
    RECLAIM_BUDGET_ATOMIC,
  );
  assert.equal(
    await tokenBalance(rpc, treasuryTokenAccount),
    expectedFeeAtomic + refreshFee + CORRIDOR_PRICE_ATOMIC * BigInt(2),
  );
  assertIsSignature(settlement.signature);
  const legacyTx = await rpc
    .getTransaction(settlement.signature, {
      commitment: "finalized",
      encoding: "base64",
      maxSupportedTransactionVersion: 0,
    })
    .send();
  assert.ok(legacyTx?.meta);
  const campaignAccount = (
    await rpc
      .getAccountInfo(campaign, { commitment: "finalized", encoding: "base64" })
      .send()
  ).value;
  assert.ok(
    campaignAccount &&
      campaignAccount.owner === QVET_MARKETPLACE_PROGRAM_ADDRESS,
  );

  if (process.env.QVET_PILOT_RUN) {
    const folder = mkdtempSync(path.join(stateDirectory, "revisions-"));
    const params = [folder, genesis, mint.address, treasuryOwner.address];
    const keys = runPython(salesScript, [
      "keys",
      ...params,
      "local",
      "--version",
      "2",
    ]);
    const purchaser = address(requiredText(keys, "buyer"));
    const payer = address(requiredText(keys, "feePayer"));
    const [source] = await findCampaignVaultPda({
      campaign: purchaser,
      mint: mint.address,
    });
    await airdrop(rpc, payer, BigInt(1_000_000));
    await sendInstructions(rpc, sponsor, [
      createAssociatedTokenAccountInstruction({
        payer: sponsor,
        tokenAccount: source,
        owner: purchaser,
        mint: mint.address,
      }),
      mintToInstruction({
        mint: mint.address,
        destination: source,
        authority: sponsor,
        amountAtomic: CORRIDOR_PRICE_ATOMIC * BigInt(2),
      }),
    ]);
    const before = await tokenBalance(rpc, treasuryTokenAccount);
    const fees = (
      await rpc.getBalance(payer, { commitment: "confirmed" }).send()
    ).value;
    const sourceBefore = await tokenBalance(rpc, source);
    const proof = runPython("scripts.pilot_purchase", params);
    const sourceAfter = await tokenBalance(rpc, source);
    const after = await tokenBalance(rpc, treasuryTokenAccount);
    const spent =
      fees -
      (await rpc.getBalance(payer, { commitment: "finalized" }).send()).value;
    assert.equal(sourceAfter, BigInt(0));
    assert.equal(sourceBefore - sourceAfter, after - before);
    assert.equal(after - before, CORRIDOR_PRICE_ATOMIC * BigInt(2));
    assert.equal(spent, BigInt(20000));
    writeFileSync(
      path.join(process.env.QVET_PILOT_RUN, "purchase.json"),
      JSON.stringify({
        ...proof,
        merchant_delta_atomic: String(after - before),
        buyer_delta_atomic: String(sourceAfter - sourceBefore),
        buyer_before: String(sourceBefore),
        buyer_after: String(sourceAfter),
        merchant_before: String(before),
        merchant_after: String(after),
        sponsor_before: String(fees),
        sponsor_after: String(fees - spent),
        fee_lamports: String(spent),
      }),
      { flag: "wx" },
    );
  }
  const machine = machineBuyer
    ? await runMachinePurchase({
        rpc,
        stateDirectory,
        genesis,
        mint: mint.address,
        mintAuthority: sponsor,
        merchant: treasuryOwner.address,
        destination: treasuryTokenAccount,
        digest: requiredText(newSale, "artifact_sha256"),
      })
    : undefined;
  return {
    execution_mode: "local-validator",
    ...(machine ? { x402: machine } : {}),
    source: "synthetic-mcap",
    settlement_compute_units: Number(legacyTx.meta.computeUnitsConsumed),
    settlement_wire_bytes: Buffer.from(legacyTx.transaction[0], "base64")
      .length,
    capture_session_id,
    dataset_sha256,
    capture_manifest_sha256,
    pricing_version,
    repeat_outcome,
    refresh_quote_id: refresh.quote_id,
    refresh_amount_atomic: refresh.amount_atomic,
    sponsor_tenant,
    contributor_tenant,
    campaign_id: CAMPAIGN_ID,
    campaign_address: campaign,
    campaign_account_base64: campaignAccount.data[0],
    treasury_fee_bps: FEE_BPS.toString(),
    recipient: contributor.address,
    reward_quote_id,
    claim_address: prepared.claimPda,
    program: QVET_MARKETPLACE_PROGRAM_ADDRESS,
    transaction_signature: settlement.signature,
    slot: settlement.slot.toString(),
    campaign_budget_atomic: CAMPAIGN_BUDGET_ATOMIC.toString(),
    contributor_payout_atomic: expectedContributorAtomic.toString(),
    treasury_fee_atomic: expectedFeeAtomic.toString(),
    remaining_budget_atomic: expectedRemaining.toString(),
    duplicate_claim: "rejected",
    governance: "bootstrap-pause-rotation-reclaim",
    paused_reclaim_atomic: RECLAIM_BUDGET_ATOMIC.toString(),
    reconciliation_status: "FINALIZED",
    recovered_after_submission: "true",
    contributor_recovery: "validator-accepted-response-lost-journal-reopened",
    corridor_sale_signature: sale.signature,
    corridor_artifact_sha256: sale.artifact_sha256,
    corridor_stale_landmark_points: sale.stale_landmark_points,
    refresh_session_id,
    refresh_claim_address: refreshed.claimPda,
    refresh_transaction_signature: refreshSettlement.signature,
    refresh_slot: refreshSettlement.slot.toString(),
    refresh_contributor_payout_atomic: (refreshAtomic - refreshFee).toString(),
    refresh_treasury_fee_atomic: refreshFee.toString(),
    final_remaining_budget_atomic: (
      expectedRemaining - refreshAtomic
    ).toString(),
    refresh_corridor_sale_signature: newSale.signature,
    refresh_corridor_artifact_sha256: newSale.artifact_sha256,
    refresh_corridor_fresh_landmark_points: newSale.fresh_landmark_points,
    refresh_corridor_sponsor_fee_lamports: sponsoredTx.meta.fee.toString(),
    refresh_corridor_compute_units: Number(
      sponsoredTx.meta.computeUnitsConsumed,
    ),
    refresh_corridor_wire_bytes: Buffer.from(
      sponsoredTx.transaction[0],
      "base64",
    ).length,
    refresh_corridor_zero_sol_buyer: "true",
    sponsored_checkout_recovery: newSale.recovery,
    sponsored_checkout_recovery_signature: newSale.recovery_signature,
    sponsored_checkout_recovery_fee_payer: newSale.recovery_fee_payer,
    sponsored_checkout_recovery_last_valid_height:
      newSale.recovery_last_valid_height,
    sponsored_checkout_recovery_wire_sha256: newSale.recovery_wire_sha256,
    sponsored_checkout_restore: newSale.recovery_restore,
    sponsored_checkout_buyer_before_atomic: buyerBefore.toString(),
    sponsored_checkout_buyer_after_atomic: buyerAfter.toString(),
    sponsored_checkout_merchant_before_atomic: merchantBefore.toString(),
    sponsored_checkout_merchant_after_atomic: merchantAfter.toString(),
    sponsored_checkout_sponsor_before_lamports: sponsorBefore.toString(),
    sponsored_checkout_sponsor_after_lamports: sponsorAfter.toString(),
  };
}

async function runMachinePurchase(input: {
  rpc: LocalRpc;
  stateDirectory: string;
  genesis: string;
  mint: Address;
  mintAuthority: KeyPairSigner;
  merchant: Address;
  destination: Address;
  digest: string;
}): Promise<Record<string, unknown>> {
  const {
    rpc,
    stateDirectory,
    genesis,
    mint,
    mintAuthority,
    merchant,
    destination,
  } = input;
  const directory = path.join(stateDirectory, "machine");
  mkdirSync(directory);
  const keys = runPython("scripts.solana.test_corridor_checkout_local", [
    "keys",
    directory,
    genesis,
    mint,
    merchant,
    "local",
    "--version",
    "2",
  ]);
  const buyer = address(requiredText(keys, "buyer"));
  const feePayer = address(requiredText(keys, "feePayer"));
  const [source] = await findCampaignVaultPda({ campaign: buyer, mint });
  await airdrop(rpc, feePayer, BigInt(1_000_000));
  // Leave enough tokens for a duplicate charge to succeed if recovery regresses.
  const funding = CORRIDOR_PRICE_ATOMIC * BigInt(2);
  await sendInstructions(rpc, mintAuthority, [
    createAssociatedTokenAccountInstruction({
      payer: mintAuthority,
      tokenAccount: source,
      owner: buyer,
      mint,
    }),
    mintToInstruction({
      mint,
      destination: source,
      authority: mintAuthority,
      amountAtomic: funding,
    }),
  ]);
  const before = await tokenBalance(rpc, destination);
  const fees = (
    await rpc.getBalance(feePayer, { commitment: "confirmed" }).send()
  ).value;
  assert.equal(await tokenBalance(rpc, source), funding);
  assert.equal((await rpc.getBalance(buyer).send()).value, BigInt(0));
  const result = runPython("scripts.solana.test_x402_local", [
    stateDirectory,
    genesis,
    mint,
    merchant,
  ]);
  const signature = requiredText(result, "signature");
  assertIsSignature(signature);
  const tx = await rpc
    .getTransaction(signature, {
      commitment: "finalized",
      encoding: "base64",
      maxSupportedTransactionVersion: 0,
    })
    .send();
  assert.ok(tx?.meta);
  assert.equal(tx.meta.err, null);
  assert.equal(tx.version, 0);
  assert.equal(tx.slot.toString(), result.finalized_slot);
  const wire = Buffer.from(tx.transaction[0], "base64");
  assert.equal(
    createHash("sha256").update(wire).digest("hex"),
    result.wire_sha256,
  );
  assert.equal(result.artifact_sha256, input.digest);
  const buyerAfter = await tokenBalance(rpc, source);
  const merchantAfter = await tokenBalance(rpc, destination);
  const debit = funding - buyerAfter;
  const credit = merchantAfter - before;
  const fee =
    fees -
    (await rpc.getBalance(feePayer, { commitment: "finalized" }).send()).value;
  assert.equal(debit, CORRIDOR_PRICE_ATOMIC);
  assert.equal(credit, debit);
  assert.equal(fee, tx.meta.fee);
  assert.equal(fee, BigInt(10_001));
  assert.equal((await rpc.getBalance(buyer).send()).value, BigInt(0));
  return {
    ...result,
    test_mint: mint,
    genesis,
    network: `solana:${genesis.slice(0, 32)}`,
    buyer_before_atomic: funding.toString(),
    buyer_after_atomic: buyerAfter.toString(),
    buyer_debit_atomic: debit.toString(),
    merchant_before_atomic: before.toString(),
    merchant_after_atomic: merchantAfter.toString(),
    merchant_credit_atomic: credit.toString(),
    sponsor_fee_lamports: fee.toString(),
    wire_bytes: wire.length,
    compute_units: Number(tx.meta.computeUnitsConsumed),
  };
}

async function runCorridorSale(input: {
  readonly rpc: LocalRpc;
  readonly stateDirectory: string;
  readonly captureSessionId: string;
  readonly payer: KeyPairSigner;
  readonly mint: Address;
  readonly merchant: Address;
  readonly source: Address;
  readonly destination: Address;
  readonly version: number;
}): Promise<{
  signature: string;
  artifact_sha256: string;
  stale_landmark_points: string;
  fresh_landmark_points: string;
}> {
  const genesis = await input.rpc.getGenesisHash().send();
  const args = [input.stateDirectory, genesis, input.mint, input.merchant];
  const script = "scripts.solana.test_corridor_checkout_local";
  const { memo } = runPython(script, [
    "offer",
    ...args,
    input.captureSessionId,
    "--version",
    String(input.version),
    "--payer",
    input.payer.address,
  ]);
  assert(typeof memo === "string");
  assert.match(memo, /^qvet:[a-f0-9]{32}$/u);
  const data = new Uint8Array(10);
  data[0] = 12;
  new DataView(data.buffer).setBigUint64(1, CORRIDOR_PRICE_ATOMIC, true);
  data[9] = TOKEN_DECIMALS;
  const blockhash = (
    await input.rpc.getLatestBlockhash({ commitment: "confirmed" }).send()
  ).value;
  const signed = await signTransactionMessageWithSigners(
    pipe(
      createTransactionMessage({ version: "legacy" }),
      (message) => setTransactionMessageFeePayerSigner(input.payer, message),
      (message) =>
        setTransactionMessageLifetimeUsingBlockhash(blockhash, message),
      (message) =>
        appendTransactionMessageInstructions(
          [
            {
              programAddress: TOKEN_PROGRAM_ADDRESS,
              accounts: [
                { address: input.source, role: AccountRole.WRITABLE },
                { address: input.mint, role: AccountRole.READONLY },
                { address: input.destination, role: AccountRole.WRITABLE },
                {
                  address: input.payer.address,
                  role: AccountRole.READONLY_SIGNER,
                },
              ],
              data,
            },
            {
              programAddress: MEMO_PROGRAM_ADDRESS,
              data: new TextEncoder().encode(memo),
            },
          ],
          message,
        ),
    ),
  );
  const {
    signature,
    artifact_sha256,
    stale_landmark_points,
    fresh_landmark_points,
  } = runPython(script, [
    "pay",
    ...args,
    getBase64EncodedWireTransaction(signed),
    "--version",
    String(input.version),
  ]);
  assert(
    typeof signature === "string" &&
      typeof artifact_sha256 === "string" &&
      typeof stale_landmark_points === "string" &&
      typeof fresh_landmark_points === "string",
  );
  assertIsSignature(signature);
  assert.match(artifact_sha256, /^[a-f0-9]{64}$/u);
  return {
    signature,
    artifact_sha256,
    stale_landmark_points,
    fresh_landmark_points,
  };
}

async function runDeviceBoundFlow(input: {
  stateDirectory: string;
  rpc: LocalRpc;
  sponsor: KeyPairSigner;
  upgradeAuthority: KeyPairSigner;
  settlementAuthority: KeyPairSigner;
  market: Parameters<typeof createCampaignInstruction>[0];
  contributor: Address;
  contributorTokenAccount: Address;
  treasuryTokenAccount: Address;
  usefulCoverage: boolean;
}): Promise<Record<string, unknown>> {
  const {
    stateDirectory,
    rpc,
    sponsor,
    upgradeAuthority,
    settlementAuthority,
    market,
    contributor,
  } = input;
  const config = createHash("sha256")
    .update("qvet-mobile-normal:radar-20hz:gnss-10hz:imu-100hz:health-1hz")
    .digest();
  const identity = randomBytes(32);
  const deviceSigner = await generateKeyPairSigner(true);
  const nextSigner = await generateKeyPairSigner(false);
  const issuer = await generateKeyPairSigner(false);
  const [registry] = await getProgramDerivedAddress({
    programAddress: DEVICE_REGISTRY,
    seeds: ["registry"],
  });
  const [device] = await getProgramDerivedAddress({
    programAddress: DEVICE_REGISTRY,
    seeds: ["device", identity],
  });
  const [registryProgramData] = await getProgramDerivedAddress({
    programAddress: UPGRADEABLE_LOADER,
    seeds: [addressEncoder.encode(DEVICE_REGISTRY)],
  });
  const read = (key: Address) => ({ address: key, role: AccountRole.READONLY });
  const write = (key: Address) => ({
    address: key,
    role: AccountRole.WRITABLE,
  });
  async function registryIx(
    name: string,
    accounts: NonNullable<LocalInstruction["accounts"]>,
    args: Uint8Array = new Uint8Array(),
  ): Promise<LocalInstruction> {
    return {
      programAddress: DEVICE_REGISTRY,
      accounts,
      data: Buffer.concat([await discriminator(name), args]),
    };
  }
  await sendInstructions(rpc, sponsor, [
    await createCampaignInstruction({ ...market, deviceRequired: true }),
    await registryIx("initialize_registry", [
      write(registry),
      signerMeta(sponsor),
      readonlySignerMeta(issuer),
      read(SYSTEM_PROGRAM_ADDRESS),
      read(DEVICE_REGISTRY),
      read(registryProgramData),
      readonlySignerMeta(upgradeAuthority),
    ]),
  ]);
  await sendInstructions(rpc, sponsor, [
    await registryIx(
      "register_device",
      [
        read(registry),
        readonlySignerMeta(issuer),
        signerMeta(sponsor),
        write(device),
        readonlySignerMeta(deviceSigner),
        read(SYSTEM_PROGRAM_ADDRESS),
      ],
      Buffer.concat([identity, config]),
    ),
  ]);
  let registration = await rpc
    .getAccountInfo(device, { commitment: "finalized", encoding: "base64" })
    .send();
  for (let i = 0; registration.value === null && i < 160; i++) {
    await delay(250);
    registration = await rpc
      .getAccountInfo(device, { commitment: "finalized", encoding: "base64" })
      .send();
  }
  assert.equal(registration.value?.owner, DEVICE_REGISTRY);
  const genesis = await rpc.getGenesisHash().send();
  const seed = (
    await crypto.subtle.exportKey("jwk", deviceSigner.keyPair.privateKey)
  ).d;
  assert.equal(typeof seed, "string");
  const proof = runPython(
    "scripts.solana.test_capture_marketplace",
    [
      input.stateDirectory,
      CAMPAIGN_ID,
      CAMPAIGN_BUDGET_ATOMIC.toString(),
      MAX_BOUNTY_ATOMIC.toString(),
      "--recipient",
      contributor,
      "--registered-fixture",
      `sr-${identity.toString("hex")}`,
      ...(input.usefulCoverage ? ["--useful-coverage"] : []),
    ],
    Buffer.from(seed ?? "", "base64url").toString("hex"),
  );
  assert.equal(proof.source, "synthetic-mcap");
  const quoteId = requiredText(proof, "reward_quote_id");
  const amount = BigInt(requiredText(proof, "reward_amount_atomic"));
  const expiry = BigInt(requiredText(proof, "reward_expires_at_unix"));
  const terms = {
    signer: settlementAuthority,
    sponsor: sponsor.address,
    campaignId: CAMPAIGN_ID,
    mint: market.mint,
    contributor,
    contributorTokenAccount: input.contributorTokenAccount,
    treasuryTokenAccount: input.treasuryTokenAccount,
    quoteId,
    amountAtomic: amount,
    expiresAtUnixSeconds: expiry,
  };
  const legacy = await prepareMarketplaceSettlement(terms);
  const reconcile = {
    workflowDatabase: path.join(input.stateDirectory, "workflow.sqlite3"),
    quoteId,
    marketplaceConfig: market.marketplaceConfig,
    campaign: market.campaign,
    campaignVault: market.campaignVault,
    claim: legacy.claimPda,
    recipient: contributor,
    contributorTokenAccount: input.contributorTokenAccount,
    treasuryTokenAccount: input.treasuryTokenAccount,
    mint: market.mint,
    deviceAccount: device,
    expectedGenesis: genesis,
  };
  const reserved = runDurableReconciliation(reconcile);
  assert.equal(reserved.status, "RESERVED");
  const evidence = {
    device,
    epoch: 1,
    deviceKey: deviceSigner.address,
    configuration: config.toString("hex"),
    admissionSha256: requiredText(reserved, "admission_sha256"),
  };
  const prepared = await prepareDeviceMarketplaceSettlement(terms, evidence);
  assert.equal(legacy.claimPda, prepared.claimPda);
  await assert.rejects(
    sendInstructions(rpc, settlementAuthority, [legacy.instruction]),
    /LegacyCampaignRequired/u,
  );
  for (const [modification, expected] of [
    [{ device: market.mint }, /AccountOwnedByWrongProgram/u],
    [{ configuration: "99".repeat(32) }, /DeviceConfigurationMismatch/u],
    [{ deviceKey: nextSigner.address }, /DeviceKeyMismatch/u],
    [{ epoch: 2 }, /DeviceEpochMismatch/u],
  ] as const) {
    const rejected = await prepareDeviceMarketplaceSettlement(terms, {
      ...evidence,
      ...modification,
    });
    await assert.rejects(
      sendInstructions(rpc, settlementAuthority, [rejected.instruction]),
      expected,
    );
  }
  const wrongBeneficiary = await prepareDeviceMarketplaceSettlement(
    { ...terms, contributor: sponsor.address },
    evidence,
  );
  await assert.rejects(
    sendInstructions(rpc, settlementAuthority, [wrongBeneficiary.instruction]),
    /ConstraintTokenOwner/u,
  );
  const overCap = await prepareDeviceMarketplaceSettlement(
    { ...terms, amountAtomic: MAX_BOUNTY_ATOMIC + BigInt(1) },
    evidence,
  );
  await assert.rejects(
    sendInstructions(rpc, settlementAuthority, [overCap.instruction]),
    /BountyCapExceeded/u,
  );
  assert.equal(
    await tokenBalance(rpc, market.campaignVault),
    CAMPAIGN_BUDGET_ATOMIC,
  );
  const settlement = await submitWithJournal(rpc, prepared, stateDirectory);
  await assert.rejects(
    sendInstructions(rpc, settlementAuthority, [prepared.instruction]),
    /already in use/u,
  );
  const epoch = Buffer.alloc(4);
  epoch.writeUInt32LE(1);
  const rotation = await sendInstructions(rpc, sponsor, [
    await registryIx(
      "rotate_device",
      [
        read(registry),
        readonlySignerMeta(issuer),
        write(device),
        readonlySignerMeta(deviceSigner),
        readonlySignerMeta(nextSigner),
      ],
      Buffer.concat([epoch, config]),
    ),
  ]);
  const stale = await prepareDeviceMarketplaceSettlement(
    { ...terms, quoteId: "stale-epoch-probe" },
    evidence,
  );
  await assert.rejects(
    sendInstructions(rpc, settlementAuthority, [stale.instruction]),
    /DeviceEpochMismatch/u,
  );
  epoch.writeUInt32LE(2);
  const revocation = await sendInstructions(rpc, sponsor, [
    await registryIx(
      "revoke_device",
      [read(registry), readonlySignerMeta(issuer), write(device)],
      epoch,
    ),
  ]);
  const revoked = await prepareDeviceMarketplaceSettlement(
    { ...terms, quoteId: "revoked-device-probe" },
    {
      ...evidence,
      epoch: 2,
      deviceKey: nextSigner.address,
    },
  );
  await assert.rejects(
    sendInstructions(rpc, settlementAuthority, [revoked.instruction]),
    /DeviceRevoked/u,
  );
  const fee = (amount * BigInt(FEE_BPS)) / BigInt(10_000);
  const remaining = CAMPAIGN_BUDGET_ATOMIC - amount;
  assert.equal(await tokenBalance(rpc, market.campaignVault), remaining);
  assert.equal(
    await tokenBalance(rpc, input.contributorTokenAccount),
    amount - fee,
  );
  assert.equal(await tokenBalance(rpc, input.treasuryTokenAccount), fee);
  assert.equal(await campaignRemainingBudget(rpc, market.campaign), remaining);
  const historical = runDurableReconciliation({
    ...reconcile,
    signature: settlement.signature,
  });
  assert.equal(historical.status, "FINALIZED");
  assert.equal(historical.recovered_after_submission, true);
  assertIsSignature(settlement.signature);
  const tx = await rpc
    .getTransaction(settlement.signature, {
      commitment: "finalized",
      encoding: "base64",
      maxSupportedTransactionVersion: 0,
    })
    .send();
  assert.ok(tx?.meta);
  return {
    execution_mode: "local-validator",
    reconciliation_status: historical.status,
    program: QVET_MARKETPLACE_PROGRAM_ADDRESS,
    campaign_address: market.campaign,
    campaign_id: CAMPAIGN_ID,
    claim_address: prepared.claimPda,
    recipient: contributor,
    transaction_signature: settlement.signature,
    capture_session_id: proof.capture_session_id,
    dataset_sha256: proof.dataset_sha256,
    capture_manifest_sha256: proof.capture_manifest_sha256,
    reward_quote_id: quoteId,
    treasury_fee_bps: FEE_BPS,
    treasury_fee_atomic: Number(fee),
    contributor_payout_atomic: Number(amount - fee),
    remaining_budget_atomic: Number(remaining),
    campaign_budget_atomic: Number(CAMPAIGN_BUDGET_ATOMIC),
    admission: reserved.admission,
    admission_sha256: evidence.admissionSha256,
    registry_rotation: rotation,
    registry_revocation: revocation,
    historical,
    device_rent_lamports: Number(
      await rpc.getMinimumBalanceForRentExemption(BigInt(118)).send(),
    ),
    claim_rent_lamports: Number(
      await rpc.getMinimumBalanceForRentExemption(BigInt(93)).send(),
    ),
    settlement_compute_units: Number(tx.meta.computeUnitsConsumed),
    settlement_wire_bytes: Buffer.from(tx.transaction[0], "base64").length,
    signed_transaction_base64: tx.transaction[0],
  };
}

function requiredText(record: Record<string, unknown>, key: string): string {
  const value = record[key];
  if (typeof value !== "string" || value.length === 0)
    throw new Error(`Invalid fixture field: ${key}`);
  return value;
}

function runDurableReconciliation(input: {
  readonly workflowDatabase: string;
  readonly quoteId: string;
  readonly signature?: string;
  readonly marketplaceConfig: Address;
  readonly campaign: Address;
  readonly campaignVault: Address;
  readonly claim: Address;
  readonly recipient: Address;
  readonly contributorTokenAccount: Address;
  readonly treasuryTokenAccount: Address;
  readonly mint: Address;
  readonly deviceAccount?: Address;
  readonly expectedGenesis?: string;
}): Record<string, unknown> {
  return runPython("scripts.solana.test_marketplace_reconciliation", [
    "--rpc-url",
    RPC_URL,
    ...(input.signature ? ["--signature", input.signature] : []),
    ...(input.deviceAccount && input.expectedGenesis
      ? [
          "--device-account",
          input.deviceAccount,
          "--expected-genesis",
          input.expectedGenesis,
        ]
      : []),
    "--program",
    QVET_MARKETPLACE_PROGRAM_ADDRESS,
    "--marketplace-config",
    input.marketplaceConfig,
    "--campaign",
    input.campaign,
    "--campaign-vault",
    input.campaignVault,
    "--claim",
    input.claim,
    "--recipient",
    input.recipient,
    "--contributor-token",
    input.contributorTokenAccount,
    "--treasury-token",
    input.treasuryTokenAccount,
    "--mint",
    input.mint,
    "--campaign-id",
    CAMPAIGN_ID,
    "--quote-id",
    input.quoteId,
    "--workflow-database",
    input.workflowDatabase,
  ]);
}

function runPython(
  module: string,
  args: readonly string[],
  input?: string,
): Record<string, unknown> {
  const venv = path.join(
    process.cwd(),
    ".venv",
    ...(USE_WSL ? ["Scripts", "python.exe"] : ["bin", "python"]),
  );
  const python =
    process.env.QVET_PYTHON ??
    (existsSync(venv) ? venv : USE_WSL ? "python" : "python3");
  const result = spawnSync(python, ["-m", module, ...args], {
    cwd: process.cwd(),
    encoding: "utf8",
    stdio: "pipe",
    input,
    windowsHide: true,
    // Cold WSL imports from the shared worktree precede the reconciler's own RPC deadlines.
    timeout: 240_000,
  });
  if (result.status !== 0) {
    const reason =
      result.error?.message ?? result.signal ?? `exit ${result.status}`;
    throw new Error(
      `${module} failed (${reason}):\n${result.stdout}\n${result.stderr}`,
    );
  }
  const parsed: unknown = JSON.parse(result.stdout.trim());
  if (!isRecord(parsed)) {
    throw new Error(`${module} returned a non-object payload`);
  }
  return parsed;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function createAccountInstruction(input: {
  readonly payer: KeyPairSigner;
  readonly account: KeyPairSigner;
  readonly lamports: bigint;
  readonly space: bigint;
  readonly owner: Address;
}): LocalInstruction {
  const data = new Uint8Array(52);
  const view = new DataView(data.buffer);
  view.setUint32(0, 0, true);
  view.setBigUint64(4, input.lamports, true);
  view.setBigUint64(12, input.space, true);
  data.set(addressEncoder.encode(input.owner), 20);
  return {
    programAddress: SYSTEM_PROGRAM_ADDRESS,
    accounts: [signerMeta(input.payer), signerMeta(input.account)],
    data,
  };
}

function initializeMintInstruction(input: {
  readonly mint: Address;
  readonly mintAuthority: Address;
}): LocalInstruction {
  const data = new Uint8Array(35);
  data[0] = 20;
  data[1] = TOKEN_DECIMALS;
  data.set(addressEncoder.encode(input.mintAuthority), 2);
  data[34] = 0;
  return {
    programAddress: TOKEN_PROGRAM_ADDRESS,
    accounts: [{ address: input.mint, role: AccountRole.WRITABLE }],
    data,
  };
}

function createAssociatedTokenAccountInstruction(input: {
  readonly payer: KeyPairSigner;
  readonly tokenAccount: Address;
  readonly owner: Address;
  readonly mint: Address;
}): LocalInstruction {
  return {
    programAddress: ASSOCIATED_TOKEN_PROGRAM_ADDRESS,
    accounts: [
      signerMeta(input.payer),
      { address: input.tokenAccount, role: AccountRole.WRITABLE },
      { address: input.owner, role: AccountRole.READONLY },
      { address: input.mint, role: AccountRole.READONLY },
      { address: SYSTEM_PROGRAM_ADDRESS, role: AccountRole.READONLY },
      { address: TOKEN_PROGRAM_ADDRESS, role: AccountRole.READONLY },
    ],
    data: new Uint8Array([1]),
  };
}

function mintToInstruction(input: {
  readonly mint: Address;
  readonly destination: Address;
  readonly authority: KeyPairSigner;
  readonly amountAtomic: bigint;
}): LocalInstruction {
  const data = new Uint8Array(9);
  data[0] = 7;
  new DataView(data.buffer).setBigUint64(1, input.amountAtomic, true);
  return {
    programAddress: TOKEN_PROGRAM_ADDRESS,
    accounts: [
      { address: input.mint, role: AccountRole.WRITABLE },
      { address: input.destination, role: AccountRole.WRITABLE },
      readonlySignerMeta(input.authority),
    ],
    data,
  };
}

async function initializeMarketplaceInstruction(input: {
  readonly admin: KeyPairSigner;
  readonly settlementAuthority: Address;
  readonly marketplaceConfig: Address;
  readonly mint: Address;
  readonly treasuryTokenAccount: Address;
  readonly programData: Address;
  readonly upgradeAuthority: KeyPairSigner;
}): Promise<LocalInstruction> {
  const data = new Uint8Array(10);
  data.set(await discriminator("initialize_marketplace"), 0);
  new DataView(data.buffer).setUint16(8, FEE_BPS, true);
  return {
    programAddress: QVET_MARKETPLACE_PROGRAM_ADDRESS,
    accounts: [
      { address: input.marketplaceConfig, role: AccountRole.WRITABLE },
      signerMeta(input.admin),
      { address: input.settlementAuthority, role: AccountRole.READONLY },
      { address: input.mint, role: AccountRole.READONLY },
      { address: input.treasuryTokenAccount, role: AccountRole.READONLY },
      { address: SYSTEM_PROGRAM_ADDRESS, role: AccountRole.READONLY },
      { address: QVET_MARKETPLACE_PROGRAM_ADDRESS, role: AccountRole.READONLY },
      { address: input.programData, role: AccountRole.READONLY },
      readonlySignerMeta(input.upgradeAuthority),
    ],
    data,
  };
}

async function createCampaignInstruction(input: {
  readonly sponsor: KeyPairSigner;
  readonly marketplaceConfig: Address;
  readonly campaign: Address;
  readonly campaignVault: Address;
  readonly mint: Address;
  readonly sponsorTokenAccount: Address;
  readonly campaignId?: string;
  readonly budgetAtomic?: bigint;
  readonly durationSeconds?: number;
  readonly deviceRequired?: boolean;
}): Promise<LocalInstruction> {
  const budget = input.budgetAtomic ?? CAMPAIGN_BUDGET_ATOMIC;
  const campaignId = new TextEncoder().encode(input.campaignId ?? CAMPAIGN_ID);
  const data = new Uint8Array(8 + 4 + campaignId.length + 8 + 8 + 8);
  const view = new DataView(data.buffer);
  let offset = 0;
  data.set(
    await discriminator(
      input.deviceRequired ? "create_device_campaign" : "create_campaign",
    ),
    offset,
  );
  offset += 8;
  view.setUint32(offset, campaignId.length, true);
  offset += 4;
  data.set(campaignId, offset);
  offset += campaignId.length;
  view.setBigUint64(offset, budget, true);
  offset += 8;
  view.setBigUint64(
    offset,
    budget < MAX_BOUNTY_ATOMIC ? budget : MAX_BOUNTY_ATOMIC,
    true,
  );
  offset += 8;
  view.setBigInt64(offset, BigInt(input.durationSeconds ?? 3_600), true);
  return {
    programAddress: QVET_MARKETPLACE_PROGRAM_ADDRESS,
    accounts: [
      { address: input.marketplaceConfig, role: AccountRole.READONLY },
      { address: input.campaign, role: AccountRole.WRITABLE },
      { address: input.campaignVault, role: AccountRole.WRITABLE },
      { address: input.mint, role: AccountRole.READONLY },
      { address: input.sponsorTokenAccount, role: AccountRole.WRITABLE },
      signerMeta(input.sponsor),
      { address: TOKEN_PROGRAM_ADDRESS, role: AccountRole.READONLY },
      { address: ASSOCIATED_TOKEN_PROGRAM_ADDRESS, role: AccountRole.READONLY },
      { address: SYSTEM_PROGRAM_ADDRESS, role: AccountRole.READONLY },
    ],
    data,
  };
}

async function setPausedInstruction(
  config: Address,
  admin: KeyPairSigner,
  paused: boolean,
): Promise<LocalInstruction> {
  const data = new Uint8Array(9);
  data.set(await discriminator("set_marketplace_paused"));
  data[8] = Number(paused);
  return {
    programAddress: QVET_MARKETPLACE_PROGRAM_ADDRESS,
    data,
    accounts: [
      { address: config, role: AccountRole.WRITABLE },
      readonlySignerMeta(admin),
    ],
  };
}

async function rotateAuthorityInstruction(
  config: Address,
  admin: KeyPairSigner,
  successor: KeyPairSigner,
  programData: Address,
): Promise<LocalInstruction> {
  return {
    programAddress: QVET_MARKETPLACE_PROGRAM_ADDRESS,
    data: await discriminator("rotate_settlement_authority"),
    accounts: [
      { address: config, role: AccountRole.WRITABLE },
      readonlySignerMeta(admin),
      readonlySignerMeta(successor),
      { address: QVET_MARKETPLACE_PROGRAM_ADDRESS, role: AccountRole.READONLY },
      { address: programData, role: AccountRole.READONLY },
    ],
  };
}

async function reclaimCampaignInstruction(input: {
  readonly sponsor: KeyPairSigner;
  readonly marketplaceConfig: Address;
  readonly campaign: Address;
  readonly campaignVault: Address;
  readonly mint: Address;
  readonly sponsorTokenAccount: Address;
}): Promise<LocalInstruction> {
  return {
    programAddress: QVET_MARKETPLACE_PROGRAM_ADDRESS,
    data: await discriminator("cancel_or_reclaim_campaign"),
    accounts: [
      { address: input.marketplaceConfig, role: AccountRole.READONLY },
      { address: input.campaign, role: AccountRole.WRITABLE },
      { address: input.campaignVault, role: AccountRole.WRITABLE },
      { address: input.mint, role: AccountRole.READONLY },
      { address: input.sponsorTokenAccount, role: AccountRole.WRITABLE },
      signerMeta(input.sponsor),
      { address: TOKEN_PROGRAM_ADDRESS, role: AccountRole.READONLY },
    ],
  };
}

async function discriminator(name: string): Promise<Uint8Array> {
  return new Uint8Array(
    await crypto.subtle.digest(
      "SHA-256",
      new TextEncoder().encode(`global:${name}`),
    ),
  ).slice(0, 8);
}

async function airdrop(
  rpc: LocalRpc,
  recipient: Address,
  amount: bigint,
): Promise<void> {
  const signatureText = await rpc
    .requestAirdrop(recipient, lamports(amount), { commitment: "confirmed" })
    .send();
  assertIsSignature(signatureText);
  await waitForConfirmation(rpc, signatureText);
}

async function sendInstructions(
  rpc: LocalRpc,
  feePayer: KeyPairSigner,
  instructions: readonly LocalInstruction[],
): Promise<string> {
  const latest = await rpc
    .getLatestBlockhash({ commitment: "confirmed" })
    .send();
  const message = pipe(
    createTransactionMessage({ version: 0 }),
    (current) => setTransactionMessageFeePayerSigner(feePayer, current),
    (current) =>
      setTransactionMessageLifetimeUsingBlockhash(latest.value, current),
    (current) => appendTransactionMessageInstructions(instructions, current),
  );
  const signed = await signTransactionMessageWithSigners(message);
  const encoded = getBase64EncodedWireTransaction(signed);
  const simulation = await rpc
    .simulateTransaction(encoded, {
      commitment: "confirmed",
      encoding: "base64",
      sigVerify: true,
    })
    .send();
  if (simulation.value.err !== null) {
    throw new Error(
      `Local transaction simulation failed: ${formatRpcValue(simulation.value.err)}\n${simulation.value.logs?.join("\n") ?? ""}`,
    );
  }
  const signatureText = await rpc
    .sendTransaction(encoded, {
      encoding: "base64",
      preflightCommitment: "confirmed",
      minContextSlot: latest.context.slot,
    })
    .send();
  assertIsSignature(signatureText);
  await waitForConfirmation(rpc, signatureText);
  return signatureText;
}

async function submitWithJournal(
  rpc: LocalRpc,
  prepared: PreparedMarketplaceSettlement,
  directory: string,
  suffix = "payout",
  loseResponse = false,
): Promise<{ signature: string; slot: bigint }> {
  const genesis = await rpc.getGenesisHash().send();
  const pathToAttempt = path.join(
    directory,
    `${prepared.claimPda}-${suffix}.txt`,
  );
  const check = (url = RPC_URL) =>
    dispatchMarketplaceSettlement(
      prepared,
      {
        read: () =>
          existsSync(pathToAttempt)
            ? readFileSync(pathToAttempt, "utf8")
            : null,
        write: (signature) =>
          writeFileSync(pathToAttempt, signature, { flag: "wx", flush: true }),
      },
      url,
      genesis,
    );
  const first = loseResponse
    ? await discardAcceptedReply(check)
    : await check();
  assert.ok(first.signature, "payout did not record its signature");
  for (let attempt = 0; attempt < 60; attempt += 1) {
    const current = await check();
    assert.equal(current.signature, first.signature);
    if (current.state === "finalized")
      return { signature: first.signature, slot: current.slot };
    assert.notEqual(
      current.state,
      "failed",
      "local payout finalized with an error",
    );
    await delay(500);
  }
  throw new Error("local payout did not finalize before the recovery deadline");
}

async function discardAcceptedReply(
  submit: (url: string) => ReturnType<typeof dispatchMarketplaceSettlement>,
): ReturnType<typeof dispatchMarketplaceSettlement> {
  let accepted: string | undefined;
  let relayFailure: unknown;
  const proxy = createHttpServer(async (request, response) => {
    try {
      const chunks: Buffer[] = [];
      let length = 0;
      for await (const chunk of request) {
        assert.ok(Buffer.isBuffer(chunk));
        length += chunk.length;
        assert.ok(
          length <= 16_384,
          "local test relay request exceeded the limit",
        );
        chunks.push(chunk);
      }
      const body = Buffer.concat(chunks).toString("utf8");
      const upstream = await fetch(RPC_URL, {
        method: "POST",
        body,
        headers: { "Content-Type": "application/json" },
        signal: AbortSignal.timeout(5_000),
      });
      const payload = await upstream.text();
      const message: unknown = JSON.parse(body);
      if (isRecord(message) && message.method === "sendTransaction") {
        const result: unknown = JSON.parse(payload);
        assert.ok(
          upstream.ok && isRecord(result) && typeof result.result === "string",
        );
        assert.equal(
          accepted,
          undefined,
          "relay saw a second payment submission",
        );
        accepted = result.result;
        response.destroy();
        return;
      }
      response.writeHead(upstream.status, {
        "Content-Type": "application/json",
      });
      response.end(payload);
    } catch (error: unknown) {
      relayFailure = error;
      response.destroy();
    }
  });
  try {
    await new Promise<void>((resolve, reject) => {
      proxy.once("error", reject);
      proxy.listen(0, "127.0.0.1", resolve);
    });
    const address = proxy.address();
    assert.ok(address && typeof address !== "string");
    const result = await submit(`http://127.0.0.1:${address.port}`);
    if (relayFailure) throw relayFailure;
    assert.ok(accepted, "validator did not accept the interrupted payout");
    assert.equal(result.signature, accepted);
    return result;
  } finally {
    proxy.closeAllConnections();
    proxy.close();
  }
}

async function waitForConfirmation(
  rpc: LocalRpc,
  signature: string,
): Promise<void> {
  assertIsSignature(signature);
  let lastStatus: unknown = null;
  for (let attempt = 0; attempt < 240; attempt += 1) {
    const response = await rpc
      .getSignatureStatuses([signature], { searchTransactionHistory: true })
      .send();
    const status = response.value[0];
    lastStatus = status;
    if (status?.err !== null && status?.err !== undefined) {
      throw new Error(
        `Local transaction failed: ${JSON.stringify(status.err)}`,
      );
    }
    if (
      status?.confirmationStatus === "confirmed" ||
      status?.confirmationStatus === "finalized"
    ) {
      return;
    }
    await delay(250);
  }
  throw new Error(
    `Local transaction confirmation timed out: ${formatRpcValue(lastStatus)}`,
  );
}

async function tokenBalance(
  rpc: LocalRpc,
  tokenAccount: Address,
): Promise<bigint> {
  const response = await rpc
    .getTokenAccountBalance(tokenAccount, { commitment: "confirmed" })
    .send();
  assert.equal(response.value.decimals, TOKEN_DECIMALS);
  return BigInt(response.value.amount);
}

async function campaignRemainingBudget(
  rpc: LocalRpc,
  campaign: Address,
): Promise<bigint> {
  const response = await rpc
    .getAccountInfo(campaign, { commitment: "confirmed", encoding: "base64" })
    .send();
  const account = response.value;
  if (account === null) {
    throw new Error("Campaign account was not found after settlement");
  }
  assert.equal(account.owner, QVET_MARKETPLACE_PROGRAM_ADDRESS);
  const state = decodeCampaign(Buffer.from(account.data[0], "base64"));
  assert.equal(state.campaignId, CAMPAIGN_ID);
  assert.equal(state.budgetAtomic, CAMPAIGN_BUDGET_ATOMIC);
  return state.remainingBudgetAtomic;
}

async function waitForCampaignExpiry(
  rpc: LocalRpc,
  campaign: Address,
): Promise<void> {
  const response = await rpc
    .getAccountInfo(campaign, { commitment: "confirmed", encoding: "base64" })
    .send();
  const account = response.value;
  if (account === null) {
    throw new Error("Reclaim campaign account was not found");
  }
  assert.equal(account.owner, QVET_MARKETPLACE_PROGRAM_ADDRESS);
  const { expiresAtUnixSeconds } = decodeCampaign(
    Buffer.from(account.data[0], "base64"),
  );
  const deadline = Date.now() + 45_000;
  let lastUnixSeconds: bigint | null = null;
  while (Date.now() < deadline) {
    const clock = (
      await rpc
        .getAccountInfo(CLOCK_SYSVAR_ADDRESS, {
          commitment: "confirmed",
          encoding: "base64",
        })
        .send()
    ).value;
    if (clock !== null) {
      const payload = Buffer.from(clock.data[0], "base64");
      assert.ok(payload.byteLength >= 40);
      lastUnixSeconds = new DataView(
        payload.buffer,
        payload.byteOffset,
        payload.byteLength,
      ).getBigInt64(32, true);
      if (lastUnixSeconds > expiresAtUnixSeconds) {
        return;
      }
    }
    await delay(500);
  }
  throw new Error(
    `Timed out waiting for campaign expiry ${expiresAtUnixSeconds.toString()}; clock=${lastUnixSeconds?.toString() ?? "unknown"}`,
  );
}

function signerMeta(signer: KeyPairSigner): AccountSignerMeta {
  return {
    address: signer.address,
    role: AccountRole.WRITABLE_SIGNER,
    signer,
  };
}

function readonlySignerMeta(signer: KeyPairSigner): AccountSignerMeta {
  return {
    address: signer.address,
    role: AccountRole.READONLY_SIGNER,
    signer,
  };
}

function appendBounded(current: string, next: string): string {
  return (current + next).slice(-65_536);
}

function formatRpcValue(value: unknown): string {
  return JSON.stringify(value, (_key, field: unknown) =>
    typeof field === "bigint" ? field.toString() : field,
  );
}

function delay(milliseconds: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

main().catch((error: unknown) => {
  console.error(error instanceof Error ? error.stack : error);
  process.exitCode = 1;
});
