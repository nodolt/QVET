import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { describe, it } from "node:test";

import {
  bytesToHex,
  canonicalJson,
  computeActionDigest,
  computeSha256Digest,
  computeStateRoot,
  computeTelemetryDigest,
  CorridorMerkleTree,
  DecisionRuleCode,
  deriveNetworkConfigSeedDigest,
  deriveNodeSeedDigest,
  deriveStateCommitmentSeedDigest,
  deriveVaultSeedDigest,
  decodeCorridorStateCommitmentAccount,
  decodeNodeAccount,
  encodeRegisterNodeInstructionData,
  instructionDiscriminator,
  NodeStatus,
  splitSlashAmount,
  verifyCorridorLeafHash,
  verifyStateRoot,
} from "../lib/solana/index.ts";

interface CommitmentVector {
  payload: Record<string, unknown>;
  canonical: string;
  sha256: string;
}

const commitmentVectors = JSON.parse(
  readFileSync(
    new URL("./fixtures/commitment-vectors.json", import.meta.url),
    "utf8",
  ),
) as Record<string, CommitmentVector>;

describe("Solana DePIN State Commitment Layer", () => {
  it("computes deterministic canonical JSON regardless of object key order", () => {
    const objA = { b: 2, a: 1, c: { z: 10, y: 20 } };
    const objB = { a: 1, c: { y: 20, z: 10 }, b: 2 };

    const canonicalA = canonicalJson(objA);
    const canonicalB = canonicalJson(objB);

    assert.equal(canonicalA, canonicalB);
    assert.equal(canonicalA, '{"a":1,"b":2,"c":{"y":20,"z":10}}');
  });

  it("produces deterministic 32-byte state roots for traffic states", () => {
    const stateA = {
      intersectionId: "TBILISI-RUSTAVELI-01",
      timestamp: 1727870400,
      approachQueueLengths: { north: 14, south: 12, east: 32, west: 8 },
      approachDensities: { north: 0.45, south: 0.38, east: 0.88, west: 0.22 },
      activePhaseIndex: 2,
      totalVehiclesTracked: 66,
      confidenceScore: 0.98,
    };

    const stateB = { ...stateA };

    const rootA = computeStateRoot(stateA);
    const rootB = computeStateRoot(stateB);

    assert.equal(rootA.length, 32);
    assert.equal(bytesToHex(rootA), bytesToHex(rootB));
  });

  it("produces distinct digests for distinct phase plans", () => {
    const actionA = {
      intersectionId: "TBILISI-RUSTAVELI-01",
      epochIndex: 104,
      selectedPhaseIndex: 2,
      allocatedGreenSeconds: 45,
      ruleCode: DecisionRuleCode.QueuePressureAdaptive,
      transitionReason:
        "East approach queue pressure exceeded threshold (0.88)",
    };

    const actionB = {
      ...actionA,
      allocatedGreenSeconds: 30,
    };

    const digestA = computeActionDigest(actionA);
    const digestB = computeActionDigest(actionB);

    assert.notEqual(bytesToHex(digestA), bytesToHex(digestB));
  });

  it("produces valid telemetry digests and PDA seed digests", () => {
    const telemetry = {
      intersectionId: "TBILISI-RUSTAVELI-01",
      epochIndex: 104,
      meanWaitSeconds: 18.4,
      totalThroughputVehicles: 84,
      maxQueueImbalanceRatio: 2.4,
    };

    const telemDigest = computeTelemetryDigest(telemetry);
    assert.equal(telemDigest.length, 32);

    const configDigest = deriveNetworkConfigSeedDigest();
    assert.equal(configDigest.length, 64);

    const nodeDigest = deriveNodeSeedDigest(
      "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU",
    );
    assert.equal(nodeDigest.length, 64);

    const stateDigest = deriveStateCommitmentSeedDigest(
      "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU",
      104,
    );
    assert.equal(stateDigest.length, 64);
  });

  it("validates NodeStatus enum mapping", () => {
    assert.equal(NodeStatus.Active, 0);
    assert.equal(NodeStatus.Degraded, 1);
    assert.equal(NodeStatus.Maintenance, 2);
    assert.equal(NodeStatus.Suspended, 3);
    assert.equal(NodeStatus.EmergencyPriority, 4);
  });

  it("matches the shared Python and TypeScript commitment vectors", () => {
    for (const vector of Object.values(commitmentVectors)) {
      const canonical = canonicalJson(vector.payload);
      assert.equal(canonical, vector.canonical);
      assert.equal(bytesToHex(computeSha256Digest(canonical)), vector.sha256);
    }
  });

  it("encodes register_node with bonded collateral", () => {
    const data = encodeRegisterNodeInstructionData({
      hardwareIdHash: new Uint8Array(32).fill(1),
      jurisdictionId: new Uint8Array(16).fill(2),
      intersectionId: new Uint8Array(32).fill(3),
      latitudeScaled: BigInt(41_715_100),
      longitudeScaled: BigInt(44_827_100),
      firmwareVersion: 7,
      stakeAmount: BigInt(2_000_000),
    });

    assert.deepEqual(
      data.slice(0, 8),
      instructionDiscriminator("register_node"),
    );
    assert.equal(data.length, 8 + 32 + 16 + 32 + 8 + 8 + 4 + 8);
    assert.equal(
      new DataView(data.buffer).getBigUint64(data.length - 8, true),
      BigInt(2_000_000),
    );
  });

  it("decodes bonded node and verified corridor commitment accounts", () => {
    const nodeData = Buffer.alloc(283);
    Buffer.from(instructionDiscriminator("account:NodeAccount", false)).copy(
      nodeData,
      0,
    );
    nodeData.fill(4, 8, 40);
    nodeData.fill(5, 40, 72);
    nodeData.writeUInt8(NodeStatus.Active, 172);
    nodeData.writeBigUInt64LE(BigInt(12), 173);
    nodeData.writeBigUInt64LE(BigInt(2_000_000), 197);
    nodeData.fill(6, 205, 237);
    nodeData.writeBigUInt64LE(BigInt(9), 237);
    nodeData.writeUInt32LE(1, 245);
    nodeData.writeUInt8(255, 249);
    nodeData.writeUInt8(254, 250);

    const node = decodeNodeAccount(nodeData);
    assert.equal(node.status, NodeStatus.Active);
    assert.equal(node.totalEpochsRecorded, BigInt(12));
    assert.equal(node.stakeAmount, BigInt(2_000_000));
    assert.equal(node.uptimeCredits, BigInt(9));
    assert.equal(node.slashCount, 1);
    assert.equal(node.vaultBump, 254);

    const commitmentData = Buffer.alloc(286);
    Buffer.from(
      instructionDiscriminator("account:CorridorStateCommitment", false),
    ).copy(commitmentData, 0);
    commitmentData.writeBigUInt64LE(BigInt(104), 40);
    commitmentData.writeBigUInt64LE(BigInt(8_765), 56);
    commitmentData.fill(0xed, 64, 96);
    commitmentData.fill(0xaa, 160, 192);
    commitmentData.writeUInt8(1, 194);
    commitmentData.writeUInt16LE(1, 235);
    commitmentData.writeUInt8(253, 269);

    const commitment = decodeCorridorStateCommitmentAccount(commitmentData);
    assert.equal(commitment.epochIndex, BigInt(104));
    assert.equal(commitment.slot, BigInt(8_765));
    assert.equal(commitment.isVerified, true);
    assert.equal(commitment.challengeCount, 1);
    assert.deepEqual(commitment.corridorRoot, new Uint8Array(32).fill(0xaa));
  });

  it("verifies canonical traffic state against a 32-byte on-chain root", async () => {
    const state = commitmentVectors.state;
    const result = await verifyStateRoot(state.payload, state.sha256);

    assert.equal(result.verified, true);
    assert.equal(result.computedRoot, state.sha256);
  });

  it("keeps the generated IDL synchronized with staking and challenge instructions", () => {
    const idl = JSON.parse(
      readFileSync(
        new URL("../solana/idl/qvet_protocol.json", import.meta.url),
        "utf8",
      ),
    ) as {
      instructions: Array<{ name: string; args: Array<{ name: string }> }>;
    };
    const register = idl.instructions.find(
      ({ name }) => name === "register_node",
    );
    const challenge = idl.instructions.find(
      ({ name }) => name === "challenge_commitment",
    );

    assert.ok(register);
    assert.ok(register.args.some(({ name }) => name === "stake_amount"));
    assert.ok(challenge);
    assert.deepEqual(
      challenge.args.map(({ name }) => name),
      ["conflicting_state_root"],
    );
  });

  it("aggregates ordered node roots into a verifiable corridor Merkle root", () => {
    const tree = CorridorMerkleTree.fromStateRoots([
      { nodeId: "NODE-03", stateRoot: "03".repeat(32) },
      { nodeId: "NODE-01", stateRoot: "01".repeat(32) },
      { nodeId: "NODE-02", stateRoot: "02".repeat(32) },
    ]);

    assert.equal(tree.root.length, 32);
    assert.equal(
      bytesToHex(tree.root),
      "9cfbdb5bc087a9e9496156bee3a55862be6d21aaa85cf8fea7639dc4b191eb61",
    );
    assert.deepEqual(
      tree.leaves.map((leaf) => leaf.nodeId),
      ["NODE-01", "NODE-02", "NODE-03"],
    );
    const proof = tree.proofFor("NODE-02");
    assert.equal(
      CorridorMerkleTree.verifyProof(tree.leaves[1], proof, tree.root),
      true,
    );
    assert.equal(
      CorridorMerkleTree.verifyProof(
        { nodeId: "NODE-02", stateRoot: "04".repeat(32) },
        proof,
        tree.root,
      ),
      false,
    );

    const leafIndex = tree.leaves.findIndex(
      ({ nodeId }) => nodeId === "NODE-02",
    );
    assert.equal(
      verifyCorridorLeafHash(
        tree.leafHashFor("NODE-02"),
        tree.proofHashesFor("NODE-02"),
        leafIndex,
        tree.root,
      ),
      true,
    );
  });

  it("derives vault seeds and allocates a bounded slash deterministically", () => {
    const nodePda = "Ebp7crC92YXamejQn6yz5HytwG51yP9LQBQNgpAayzbb";
    const digest = deriveVaultSeedDigest(nodePda);
    const distribution = splitSlashAmount(BigInt(5_000_000));

    assert.equal(digest.length, 64);
    assert.deepEqual(distribution, {
      total: BigInt(1_000_000),
      challengerBounty: BigInt(200_000),
      protocolReserve: BigInt(800_000),
    });
    assert.equal(
      distribution.challengerBounty + distribution.protocolReserve,
      distribution.total,
    );
    assert.equal(splitSlashAmount(BigInt(1)).total, BigInt(1));
    assert.throws(() => splitSlashAmount(BigInt(0)), /must be positive/);
  });

  it("keeps the IDL synchronized with vault custody and Merkle verification", () => {
    const idl = JSON.parse(
      readFileSync(
        new URL("../solana/idl/qvet_protocol.json", import.meta.url),
        "utf8",
      ),
    ) as {
      instructions: Array<{
        name: string;
        accounts: Array<{ name: string }>;
        args: Array<{ name: string }>;
      }>;
    };
    const register = idl.instructions.find(
      ({ name }) => name === "register_node",
    );
    const challenge = idl.instructions.find(
      ({ name }) => name === "challenge_commitment",
    );
    const verifyLeaf = idl.instructions.find(
      ({ name }) => name === "verify_corridor_leaf",
    );

    assert.ok(register);
    assert.deepEqual(
      register.accounts.map(({ name }) => name),
      [
        "config",
        "node_account",
        "vault",
        "stake_mint",
        "authority_stake_account",
        "node_signer",
        "authority",
        "token_program",
        "system_program",
      ],
    );
    assert.ok(challenge);
    for (const required of [
      "vault",
      "challenger_token_account",
      "protocol_reserve",
      "stake_mint",
      "token_program",
    ]) {
      assert.ok(challenge.accounts.some(({ name }) => name === required));
    }
    assert.ok(verifyLeaf);
    assert.deepEqual(
      verifyLeaf.args.map(({ name }) => name),
      ["leaf_hash", "proof", "index"],
    );
  });
});
