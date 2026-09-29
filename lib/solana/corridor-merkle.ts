import { computeSha256Digest } from "./commitments.ts";

const LEAF_DOMAIN = new TextEncoder().encode("QVET_CORRIDOR_LEAF_V1\0");
const NODE_DOMAIN = new TextEncoder().encode("QVET_CORRIDOR_NODE_V1\0");

export interface CorridorMerkleLeaf {
  nodeId: string;
  stateRoot: string;
}

export interface CorridorMerkleProofStep {
  sibling: string;
  siblingOnLeft: boolean;
}

function concat(parts: readonly Uint8Array[]): Uint8Array {
  const output = new Uint8Array(
    parts.reduce((size, part) => size + part.length, 0),
  );
  let offset = 0;
  for (const part of parts) {
    output.set(part, offset);
    offset += part.length;
  }
  return output;
}

function fromHex(value: string): Uint8Array {
  if (!/^[0-9a-f]{64}$/.test(value)) {
    throw new TypeError(
      "state root must be a lowercase 32-byte hexadecimal digest",
    );
  }
  return Uint8Array.from(value.match(/.{2}/g) ?? [], (byte) =>
    parseInt(byte, 16),
  );
}

function toHex(value: Uint8Array): string {
  return Array.from(value, (byte) => byte.toString(16).padStart(2, "0")).join(
    "",
  );
}

function leafDigest(leaf: CorridorMerkleLeaf): Uint8Array {
  if (!leaf.nodeId) throw new TypeError("Merkle leaf nodeId must not be empty");
  const nodeId = new TextEncoder().encode(leaf.nodeId);
  if (nodeId.length > 65_535)
    throw new RangeError("nodeId exceeds the Merkle leaf schema");
  const length = new Uint8Array([nodeId.length >> 8, nodeId.length & 0xff]);
  return computeSha256Digest(
    concat([LEAF_DOMAIN, length, nodeId, fromHex(leaf.stateRoot)]),
  );
}

function parentDigest(left: Uint8Array, right: Uint8Array): Uint8Array {
  return computeSha256Digest(concat([NODE_DOMAIN, left, right]));
}

export function verifyCorridorLeafHash(
  leafHash: Uint8Array,
  proof: readonly Uint8Array[],
  index: number,
  expectedRoot: Uint8Array,
): boolean {
  if (leafHash.length !== 32 || expectedRoot.length !== 32) return false;
  if (!Number.isSafeInteger(index) || index < 0 || proof.length > 32) {
    return false;
  }
  let digest = leafHash;
  let cursor = index;
  for (const sibling of proof) {
    if (sibling.length !== 32) return false;
    digest =
      cursor % 2 === 0
        ? parentDigest(digest, sibling)
        : parentDigest(sibling, digest);
    cursor = Math.floor(cursor / 2);
  }
  return toHex(digest) === toHex(expectedRoot);
}

export class CorridorMerkleTree {
  readonly leaves: readonly CorridorMerkleLeaf[];
  readonly root: Uint8Array;
  private readonly levels: readonly (readonly Uint8Array[])[];

  private constructor(leaves: readonly CorridorMerkleLeaf[]) {
    this.leaves = [...leaves].sort((a, b) => a.nodeId.localeCompare(b.nodeId));
    if (
      this.leaves.length === 0 ||
      new Set(this.leaves.map((leaf) => leaf.nodeId)).size !==
        this.leaves.length
    ) {
      throw new TypeError("Merkle tree requires unique non-empty node leaves");
    }
    const levels: Uint8Array[][] = [this.leaves.map(leafDigest)];
    while (levels.at(-1)!.length > 1) {
      const current = levels.at(-1)!;
      const next: Uint8Array[] = [];
      for (let index = 0; index < current.length; index += 2) {
        next.push(
          parentDigest(current[index], current[index + 1] ?? current[index]),
        );
      }
      levels.push(next);
    }
    this.levels = levels;
    this.root = levels.at(-1)![0];
  }

  static fromStateRoots(
    leaves: readonly CorridorMerkleLeaf[],
  ): CorridorMerkleTree {
    return new CorridorMerkleTree(leaves);
  }

  proofFor(nodeId: string): readonly CorridorMerkleProofStep[] {
    let index = this.leaves.findIndex((leaf) => leaf.nodeId === nodeId);
    if (index < 0) throw new RangeError(`Merkle leaf not found: ${nodeId}`);
    const proof: CorridorMerkleProofStep[] = [];
    for (const level of this.levels.slice(0, -1)) {
      let siblingIndex = index % 2 === 0 ? index + 1 : index - 1;
      if (siblingIndex >= level.length) siblingIndex = index;
      proof.push({
        sibling: toHex(level[siblingIndex]),
        siblingOnLeft: index % 2 === 1,
      });
      index = Math.floor(index / 2);
    }
    return proof;
  }

  leafHashFor(nodeId: string): Uint8Array {
    const index = this.leaves.findIndex((leaf) => leaf.nodeId === nodeId);
    if (index < 0) throw new RangeError(`Merkle leaf not found: ${nodeId}`);
    return this.levels[0][index].slice();
  }

  proofHashesFor(nodeId: string): readonly Uint8Array[] {
    return this.proofFor(nodeId).map((step) => fromHex(step.sibling));
  }

  static verifyProof(
    leaf: CorridorMerkleLeaf,
    proof: readonly CorridorMerkleProofStep[],
    expectedRoot: Uint8Array,
  ): boolean {
    let digest = leafDigest(leaf);
    for (const step of proof) {
      const sibling = fromHex(step.sibling);
      digest = step.siblingOnLeft
        ? parentDigest(sibling, digest)
        : parentDigest(digest, sibling);
    }
    return toHex(digest) === toHex(expectedRoot);
  }
}
