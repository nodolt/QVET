/** Compare commitment sizes without changing any marketplace account or publishing a root. */
import assert from "node:assert/strict";
import { createHash, generateKeyPairSync, sign, verify } from "node:crypto";
import { CorridorMerkleTree } from "../../lib/solana/corridor-merkle.ts";

const digest = (text: string) =>
  createHash("sha256").update(text).digest("hex");
const { publicKey, privateKey } = generateKeyPairSync("ed25519");
const output = [100, 1000, 10000].map((count) => {
  const leaves = Array.from({ length: count }, (_, index) => {
    const nodeId = `fixture-quote-${String(index).padStart(5, "0")}`;
    return { nodeId, stateRoot: digest(`synthetic-coverage-v1:${nodeId}`) };
  });
  const started = performance.now();
  const tree = CorridorMerkleTree.fromStateRoots(leaves);
  const buildMs = performance.now() - started;
  const leaf = leaves[count - 1];
  const proof = tree.proofFor(leaf.nodeId);
  assert(CorridorMerkleTree.verifyProof(leaf, proof, tree.root));
  assert(
    !CorridorMerkleTree.verifyProof(
      { ...leaf, stateRoot: digest("substituted") },
      proof,
      tree.root,
    ),
  );
  const envelope = createHash("sha256")
    .update("qvet.fixture_coverage_batch/1\0")
    .update(String(count))
    .update("\0")
    .update(tree.root)
    .digest();
  const signature = sign(null, envelope, privateKey);
  assert(verify(null, envelope, publicKey, signature));
  const encodedProof = Buffer.concat(
    proof.map((step) =>
      Buffer.concat([
        Buffer.of(Number(step.siblingOnLeft)),
        Buffer.from(step.sibling, "hex"),
      ]),
    ),
  );
  return {
    leaves: count,
    perLeafDigestBytes: count * 32,
    signedBatchBytes: tree.root.length + 4 + signature.length,
    encodedProofBytes: encodedProof.length,
    buildMs: Number(buildMs.toFixed(3)),
  };
});
console.log(
  JSON.stringify({
    mode: "offline size study of existing Merkle codec",
    excludes:
      "issuer discovery, leaf availability, encoding framing, program execution and rent",
    requiresExistingClaims: true,
    output,
  }),
);
