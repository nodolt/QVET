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
  DecisionRuleCode,
  deriveNetworkConfigSeedDigest,
  deriveNodeSeedDigest,
  deriveStateCommitmentSeedDigest,
  NodeStatus,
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
});
