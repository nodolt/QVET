from __future__ import annotations

import unittest

from solders.pubkey import Pubkey

from qvet_demo.telemetry.solana_attestation import (
    CorridorMerkleLeaf,
    CorridorMerkleTree,
    verify_corridor_leaf_hash,
)
from qvet_demo.telemetry.solana_client import (
    derive_node_pda,
    derive_vault_pda,
    split_slash_amount,
)


class AnchorVaultContractTests(unittest.TestCase):
    def test_vault_pda_is_deterministic_and_node_scoped(self) -> None:
        node_a = derive_node_pda(
            Pubkey.from_string("7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU")
        )
        node_b = derive_node_pda(
            Pubkey.from_string("2JppRdq3ZWxHad6aNHg22ic3EypsX5Sjyi7KjRXUfY64")
        )

        self.assertEqual(derive_vault_pda(node_a), derive_vault_pda(node_a))
        self.assertNotEqual(derive_vault_pda(node_a), derive_vault_pda(node_b))

    def test_slash_distribution_preserves_exact_token_units(self) -> None:
        slash = split_slash_amount(5_000_003)

        self.assertEqual(slash.total, 1_000_000)
        self.assertEqual(slash.challenger_bounty, 200_000)
        self.assertEqual(slash.protocol_reserve, 800_000)
        self.assertEqual(
            slash.challenger_bounty + slash.protocol_reserve,
            slash.total,
        )
        self.assertEqual(split_slash_amount(1).total, 1)
        with self.assertRaises(ValueError):
            split_slash_amount(0)

    def test_merkle_proof_matches_onchain_index_semantics(self) -> None:
        tree = CorridorMerkleTree(
            tuple(
                CorridorMerkleLeaf(f"NODE-{index:02d}", f"{index:02x}" * 32)
                for index in range(1, 6)
            )
        )
        leaf_index = next(
            index
            for index, leaf in enumerate(tree.leaves)
            if leaf.node_id == "NODE-04"
        )
        proof = tree.proof_for("NODE-04")

        self.assertTrue(
            verify_corridor_leaf_hash(
                tree.leaves[leaf_index].digest(),
                tuple(bytes.fromhex(step.sibling) for step in proof),
                leaf_index,
                tree.root_bytes,
            )
        )
        self.assertFalse(
            verify_corridor_leaf_hash(
                bytes(32),
                tuple(bytes.fromhex(step.sibling) for step in proof),
                leaf_index,
                tree.root_bytes,
            )
        )


if __name__ == "__main__":
    unittest.main()
