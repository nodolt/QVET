"""Execute the built autonomy programs with reproducible financial invariants."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import struct
from pathlib import Path
from time import perf_counter

from solders.account import Account
from solders.instruction import AccountMeta, Instruction
from solders.keypair import Keypair
from solders.litesvm import LiteSVM
from solders.pubkey import Pubkey
from solders.transaction import Transaction
from solders.transaction_metadata import FailedTransactionMetadata

from qvet_autonomy.api.corridor_checkout import TOKEN, associated_token

ROOT = Path(__file__).resolve().parents[2]
SYSTEM = Pubkey.default()
SEED = 8052
CONFIG = b"\x07" * 32
ADMISSION = b"\x08" * 32
ZERO = bytes(32)
INITIAL = 2_000_000
FEE_BPS = 200


def discriminator(namespace: str, name: str) -> bytes:
    return hashlib.sha256(f"{namespace}:{name}".encode()).digest()[:8]


def program(name: str) -> Pubkey:
    idl = json.loads((ROOT / f"solana/idl/{name}.json").read_bytes())
    return Pubkey.from_string(idl["address"])


def run(artifacts: Path, cases: int) -> dict[str, object]:
    if not 1 <= cases <= 10_000:
        raise ValueError("expected 1 to 10,000 settlement attempts")
    start = perf_counter()
    rng = random.Random(SEED)
    vm = LiteSVM().with_sigverify(True).with_blockhash_check(True)
    market, registry_program = (
        program(n) for n in ("qvet_marketplace", "qvet_device_registry")
    )
    binaries = {}
    for address, name in zip(
        (market, registry_program),
        ("qvet_marketplace", "qvet_device_registry"),
        strict=True,
    ):
        binary = (artifacts / f"{name}.so").read_bytes()
        binaries[name] = hashlib.sha256(binary).hexdigest()
        vm.add_program(address, binary)

    def persist(address: Pubkey, owner: Pubkey, data: bytes) -> None:
        vm.set_account(
            address,
            Account(vm.minimum_balance_for_rent_exemption(len(data)), data, owner),
        )

    def key() -> Keypair:
        return Keypair.from_seed(rng.randbytes(32))

    authority, wrong, issuer, device_key = key(), key(), key(), key()
    for signer in (authority, wrong, issuer):
        vm.airdrop(signer.pubkey(), 10_000_000_000)
    buyer, treasury, mint = key().pubkey(), key().pubkey(), key().pubkey()
    account, config_bump = Pubkey.find_program_address([b"marketplace_config"], market)
    registry, registry_bump = Pubkey.find_program_address(
        [b"registry"], registry_program
    )
    ident = b"\x01" * 32
    device, _ = Pubkey.find_program_address([b"device", ident], registry_program)
    persist(
        registry,
        registry_program,
        discriminator("account", "Registry")
        + bytes(issuer.pubkey())
        + bytes([registry_bump]),
    )
    token = struct.pack("<I32sQBBI32s", 0, ZERO, INITIAL, 6, 1, 0, ZERO)
    persist(mint, TOKEN, token)
    deadline = vm.get_clock().unix_timestamp + 600

    def execute(ix: Instruction, payer: Keypair, *others: Keypair) -> bool:
        tx = Transaction.new_signed_with_payer(
            [ix], payer.pubkey(), [payer, *others], vm.latest_blockhash()
        )
        return not isinstance(vm.send_transaction(tx), FailedTransactionMetadata)

    def ro(key: Pubkey) -> AccountMeta:
        return AccountMeta(key, False, False)

    def rw(key: Pubkey) -> AccountMeta:
        return AccountMeta(key, False, True)

    registration = Instruction(
        registry_program,
        discriminator("global", "register_device") + ident + CONFIG,
        [
            ro(registry),
            AccountMeta(issuer.pubkey(), True, False),
            AccountMeta(authority.pubkey(), True, True),
            rw(device),
            AccountMeta(device_key.pubkey(), True, False),
            ro(SYSTEM),
        ],
    )
    assert execute(registration, authority, issuer, device_key)

    treasury_token = associated_token(treasury, mint)
    buyer_token = associated_token(buyer, mint)
    persist(
        account,
        market,
        discriminator("account", "MarketplaceConfig")
        + bytes(issuer.pubkey())
        + bytes(authority.pubkey())
        + bytes(mint)
        + bytes(treasury_token)
        + struct.pack("<HBB", FEE_BPS, 0, config_bump),
    )

    def token_account(address: Pubkey, owner: Pubkey, amount: int) -> None:
        raw = (
            bytes(mint)
            + bytes(owner)
            + struct.pack("<QI32sBIQQI32s", amount, 0, ZERO, 1, 0, 0, 0, 0, ZERO)
        )
        persist(address, TOKEN, raw)

    def amount(address: Pubkey) -> int:
        state = vm.get_account(address)
        assert state is not None
        return int.from_bytes(state.data[64:72], "little")

    token_account(buyer_token, buyer, 0)
    token_account(treasury_token, treasury, 0)
    campaigns = {}
    for label, status in ((b"legacy", 0), (b"protected", 2)):
        campaign, bump = Pubkey.find_program_address(
            [b"campaign", bytes(issuer.pubkey()), label], market
        )
        vault = associated_token(campaign, mint)
        token_account(vault, campaign, INITIAL)
        campaign_data = (
            discriminator("account", "Campaign")
            + bytes(issuer.pubkey())
            + bytes(mint)
            + bytes(vault)
            + struct.pack(
                "<QQQqBBI", INITIAL, INITIAL, 5_000, deadline, status, bump, len(label)
            )
            + label
        )
        persist(campaign, market, campaign_data.ljust(174, b"\0"))
        campaigns[label] = (campaign, vault)

    paused = revoked = False
    rotated_key = key()
    active_key = device_key
    epoch = 1
    transitions: dict[str, int] = {}
    successes = failures = earned = fees = 0
    debit = {label: 0 for label in campaigns}
    coverage: dict[str, int] = {}
    for index in range(cases):
        if index == cases // 4 and index < cases // 2:
            rotate = Instruction(
                registry_program,
                discriminator("global", "rotate_device")
                + struct.pack("<I", 1)
                + CONFIG,
                [
                    ro(registry),
                    AccountMeta(issuer.pubkey(), True, False),
                    rw(device),
                    AccountMeta(device_key.pubkey(), True, False),
                    AccountMeta(rotated_key.pubkey(), True, False),
                ],
            )
            assert execute(rotate, authority, issuer, device_key, rotated_key)
            epoch, active_key = 2, rotated_key
            transitions["device_rotated"] = 1
        if index == cases // 2:
            revoke = Instruction(
                registry_program,
                discriminator("global", "revoke_device") + struct.pack("<I", epoch),
                [ro(registry), AccountMeta(issuer.pubkey(), True, False), rw(device)],
            )
            assert execute(revoke, authority, issuer)
            revoked = True
            transitions["device_revoked"] = 1
        if index % 13 == 1:
            pause = Instruction(
                market,
                discriminator("global", "set_marketplace_paused") + bytes([not paused]),
                [rw(account), AccountMeta(issuer.pubkey(), True, False)],
            )
            vm.expire_blockhash()
            assert execute(pause, authority, issuer)
            paused = not paused
            action = "paused" if paused else "resumed"
            transitions[action] = transitions.get(action, 0) + 1
        expired = index >= cases * 7 // 8 and cases >= 8
        if expired and vm.get_clock().unix_timestamp <= deadline:
            clock = vm.get_clock()
            clock.unix_timestamp = deadline + 1
            vm.set_clock(clock)
            transitions["expired"] = 1
        label = rng.choice(list(campaigns))
        fault = rng.choice(
            (
                "valid",
                "zero",
                "oversize",
                "wrong_authority",
                "stale_epoch",
                "wrong_mode",
                "wrong_treasury",
            )
        )
        coverage[fault] = coverage.get(fault, 0) + 1
        protected = (label == b"protected") != (fault == "wrong_mode")
        claim_id = f"sim-{index}".encode()
        campaign, vault = campaigns[label]
        claim, _ = Pubkey.find_program_address(
            [b"claim", bytes(campaign), claim_id], market
        )
        pay = (
            0
            if fault == "zero"
            else 5_001
            if fault == "oversize"
            else rng.randrange(1, 1_001)
        )
        signer = wrong if fault == "wrong_authority" else authority
        dest = buyer_token if fault == "wrong_treasury" else treasury_token
        method = "settle_device_reward" if protected else "settle_reward"
        data = (
            discriminator("global", method)
            + struct.pack("<I", len(claim_id))
            + claim_id
            + struct.pack("<Qq", pay, deadline)
        )
        metas = [
            ro(account),
            rw(campaign),
            rw(vault),
            ro(mint),
            ro(buyer),
            rw(buyer_token),
            rw(dest),
            rw(claim),
            AccountMeta(signer.pubkey(), True, True),
            ro(TOKEN),
            ro(SYSTEM),
        ]
        if protected:
            data += (
                struct.pack("<I", epoch + 1 if fault == "stale_epoch" else epoch)
                + CONFIG
                + bytes(active_key.pubkey())
                + ADMISSION
            )
            metas.append(ro(device))
        ix = Instruction(market, data, metas)
        expected = (
            (fault == "valid" or (fault == "stale_epoch" and not protected))
            and not (protected and revoked)
            and not paused
            and not expired
        )
        assert execute(ix, signer) == expected, (SEED, index, label, fault, revoked)
        if expected:
            successes += 1
            cut = pay * FEE_BPS // 10_000
            earned += pay - cut
            fees += cut
            debit[label] += pay
            assert vm.get_account(claim) is not None
            vm.expire_blockhash()
            assert not execute(ix, signer), (SEED, index, "replay")
        else:
            failures += 1
            assert vm.get_account(claim) is None
        assert amount(buyer_token) == earned and amount(treasury_token) == fees
        assert amount(vault) == INITIAL - debit[label]
        state = vm.get_account(campaign)
        assert state is not None
        assert int.from_bytes(state.data[112:120], "little") == amount(vault)
    if transitions.get("expired"):
        refund_account = associated_token(issuer.pubkey(), mint)
        token_account(refund_account, issuer.pubkey(), 0)
        refunded = 0
        for label, (campaign, vault) in campaigns.items():
            reclaim = Instruction(
                market,
                discriminator("global", "cancel_or_reclaim_campaign"),
                [
                    ro(account),
                    rw(campaign),
                    rw(vault),
                    ro(mint),
                    rw(refund_account),
                    AccountMeta(issuer.pubkey(), True, True),
                    ro(TOKEN),
                ],
            )
            vm.expire_blockhash()
            assert execute(reclaim, issuer)
            refunded += INITIAL - debit[label]
            assert amount(vault) == 0 and amount(refund_account) == refunded
            vm.expire_blockhash()
            assert not execute(reclaim, issuer)
        assert earned + fees + refunded == INITIAL * len(campaigns)
        transitions["reclaimed"] = len(campaigns)
    return {
        "engine": "solders LiteSVM",
        "seed": SEED,
        "attempts": cases,
        "accepted": successes,
        "rejected": failures,
        "replays_rejected": successes,
        "cases": coverage,
        "lifecycle": transitions,
        "elapsed_s": perf_counter() - start,
        "program_sha256": binaries,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("artifacts", type=Path)
    parser.add_argument("--cases", type=int, default=1_000)
    args = parser.parse_args()
    print(json.dumps(run(args.artifacts, args.cases), sort_keys=True))


if __name__ == "__main__":
    main()
