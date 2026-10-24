#![allow(unexpected_cfgs)]

use anchor_lang::prelude::*;
use anchor_spl::token::{self, Mint, Token, TokenAccount, TransferChecked};
use solana_sha256_hasher::hashv;

declare_id!("7tpuVFvxNC5axdj2SQMF1jXoFbJxS2bAXpoMau3h2usF");

const PROTOCOL_VERSION: u16 = 1;
const MIN_NODE_STAKE_LAMPORTS: u64 = 1_000_000;
const SLASH_BASIS_POINTS: u64 = 2_000;
const CHALLENGER_BOUNTY_BASIS_POINTS: u64 = 2_000;
const BASIS_POINTS_DENOMINATOR: u64 = 10_000;
const SUSPENSION_SLASH_COUNT: u32 = 3;
const MAX_ADJACENT_COORDINATE_DELTA: u64 = 25_000;
const CORRIDOR_NODE_DOMAIN: &[u8] = b"QVET_CORRIDOR_NODE_V1\0";
const MAX_MERKLE_PROOF_DEPTH: usize = 32;

#[program]
pub mod qvet_protocol {
    use super::*;

    pub fn initialize_network(
        ctx: Context<InitializeNetwork>,
        operator_authority: Pubkey,
        stake_mint: Pubkey,
        protocol_reserve: Pubkey,
    ) -> Result<()> {
        require!(
            operator_authority != Pubkey::default(),
            QvetError::InvalidAuthority
        );
        require!(stake_mint != Pubkey::default(), QvetError::InvalidStakeMint);
        require!(
            protocol_reserve != Pubkey::default(),
            QvetError::InvalidProtocolReserve
        );

        let config = &mut ctx.accounts.config;
        config.admin = ctx.accounts.admin.key();
        config.operator_authority = operator_authority;
        config.stake_mint = stake_mint;
        config.protocol_reserve = protocol_reserve;
        config.total_registered_nodes = 0;
        config.total_commitments = 0;
        config.created_at = Clock::get()?.unix_timestamp;
        config.version = PROTOCOL_VERSION;
        config.bump = ctx.bumps.config;
        config.reserved = [0; 32];
        Ok(())
    }

    #[allow(clippy::too_many_arguments)]
    pub fn register_node(
        ctx: Context<RegisterNode>,
        hardware_id_hash: [u8; 32],
        jurisdiction_id: [u8; 16],
        intersection_id: [u8; 32],
        latitude_scaled: i64,
        longitude_scaled: i64,
        firmware_version: u32,
        stake_amount: u64,
    ) -> Result<()> {
        require_nonzero_hash(&hardware_id_hash)?;
        require_nonzero_hash(&intersection_id)?;
        require!(
            stake_amount >= MIN_NODE_STAKE_LAMPORTS,
            QvetError::InsufficientStake
        );

        token::transfer_checked(
            CpiContext::new(
                ctx.accounts.token_program.key(),
                TransferChecked {
                    from: ctx.accounts.authority_stake_account.to_account_info(),
                    mint: ctx.accounts.stake_mint.to_account_info(),
                    to: ctx.accounts.vault.to_account_info(),
                    authority: ctx.accounts.authority.to_account_info(),
                },
            ),
            stake_amount,
            ctx.accounts.stake_mint.decimals,
        )?;

        let node = &mut ctx.accounts.node_account;
        node.authority = ctx.accounts.authority.key();
        node.node_pubkey = ctx.accounts.node_signer.key();
        node.hardware_id_hash = hardware_id_hash;
        node.jurisdiction_id = jurisdiction_id;
        node.intersection_id = intersection_id;
        node.latitude_scaled = latitude_scaled;
        node.longitude_scaled = longitude_scaled;
        node.firmware_version = firmware_version;
        node.status = NodeStatus::Active as u8;
        node.total_epochs_recorded = 0;
        node.last_epoch_timestamp = 0;
        node.registered_at = Clock::get()?.unix_timestamp;
        node.stake_amount = stake_amount;
        node.stake_mint = ctx.accounts.stake_mint.key();
        node.uptime_credits = 0;
        node.slash_count = 0;
        node.bump = ctx.bumps.node_account;
        node.vault_bump = ctx.bumps.vault;
        node.reserved = [0; 32];

        let config = &mut ctx.accounts.config;
        config.total_registered_nodes = config
            .total_registered_nodes
            .checked_add(1)
            .ok_or_else(|| error!(QvetError::CounterOverflow))?;

        Ok(())
    }

    pub fn commit_corridor_state(
        ctx: Context<CommitCorridorState>,
        epoch_index: u64,
        state_root: [u8; 32],
        action_digest: [u8; 32],
        telemetry_digest: [u8; 32],
        corridor_root: [u8; 32],
        decision_rule_code: u16,
    ) -> Result<()> {
        require_nonzero_hash(&state_root)?;
        require_nonzero_hash(&action_digest)?;
        require_nonzero_hash(&telemetry_digest)?;
        require_nonzero_hash(&corridor_root)?;

        let node = &mut ctx.accounts.node_account;
        require!(
            node.status == (NodeStatus::Active as u8)
                || node.status == (NodeStatus::EmergencyPriority as u8),
            QvetError::NodeNotActive
        );

        let now = Clock::get()?.unix_timestamp;
        let slot = Clock::get()?.slot;

        let commitment = &mut ctx.accounts.commitment;
        commitment.node_account = node.key();
        commitment.epoch_index = epoch_index;
        commitment.timestamp = now;
        commitment.slot = slot;
        commitment.state_root = state_root;
        commitment.action_digest = action_digest;
        commitment.telemetry_digest = telemetry_digest;
        commitment.corridor_root = corridor_root;
        commitment.decision_rule_code = decision_rule_code;
        commitment.is_verified = false;
        commitment.verified_by = Pubkey::default();
        commitment.verified_at = 0;
        commitment.challenge_count = 0;
        commitment.challenged_root = [0; 32];
        commitment.bump = ctx.bumps.commitment;
        commitment.reserved = [0; 16];

        node.total_epochs_recorded = node
            .total_epochs_recorded
            .checked_add(1)
            .ok_or_else(|| error!(QvetError::CounterOverflow))?;
        node.last_epoch_timestamp = now;

        let config = &mut ctx.accounts.config;
        config.total_commitments = config
            .total_commitments
            .checked_add(1)
            .ok_or_else(|| error!(QvetError::CounterOverflow))?;

        Ok(())
    }

    pub fn verify_corridor_audit(
        ctx: Context<VerifyCorridorAudit>,
        audit_proof_hash: [u8; 32],
    ) -> Result<()> {
        require_nonzero_hash(&audit_proof_hash)?;

        let commitment = &mut ctx.accounts.commitment;
        require!(!commitment.is_verified, QvetError::AlreadyVerified);

        commitment.is_verified = true;
        commitment.verified_by = ctx.accounts.auditor.key();
        commitment.verified_at = Clock::get()?.unix_timestamp;

        let node = &mut ctx.accounts.node_account;
        node.uptime_credits = node
            .uptime_credits
            .checked_add(1)
            .ok_or_else(|| error!(QvetError::CounterOverflow))?;

        Ok(())
    }

    pub fn challenge_commitment(
        ctx: Context<ChallengeCommitment>,
        conflicting_state_root: [u8; 32],
    ) -> Result<()> {
        require_nonzero_hash(&conflicting_state_root)?;
        require!(
            conflicting_state_root != ctx.accounts.commitment.state_root,
            QvetError::MatchingStateRoot
        );
        require!(
            ctx.accounts.commitment.challenge_count == 0,
            QvetError::CommitmentAlreadyChallenged
        );

        let challenger = ctx.accounts.challenger.key();
        let is_operator = challenger == ctx.accounts.config.operator_authority;
        let is_active_node = ctx
            .accounts
            .challenger_node
            .as_ref()
            .map(|node| {
                node.authority == challenger
                    && node.key() != ctx.accounts.node_account.key()
                    && (node.status == NodeStatus::Active as u8
                        || node.status == NodeStatus::EmergencyPriority as u8)
                    && are_adjacent_nodes(node, &ctx.accounts.node_account)
            })
            .unwrap_or(false);
        require!(
            is_operator || is_active_node,
            QvetError::UnauthorizedChallenger
        );

        if !is_operator {
            let challenger_node = ctx
                .accounts
                .challenger_node
                .as_ref()
                .ok_or_else(|| error!(QvetError::MissingConflictEvidence))?;
            let evidence = ctx
                .accounts
                .challenger_commitment
                .as_ref()
                .ok_or_else(|| error!(QvetError::MissingConflictEvidence))?;
            require!(
                evidence.node_account == challenger_node.key()
                    && evidence.epoch_index == ctx.accounts.commitment.epoch_index
                    && evidence.state_root == conflicting_state_root
                    && evidence.is_verified,
                QvetError::InvalidConflictEvidence
            );
        }

        let node = &mut ctx.accounts.node_account;
        let slashable_balance = ctx.accounts.vault.amount.min(node.stake_amount);
        let (slash_amount, bounty_amount, reserve_amount) = split_slash_amount(slashable_balance)?;

        let node_pubkey = node.node_pubkey;
        let node_bump = [node.bump];
        let signer_seeds: &[&[&[u8]]] = &[&[b"node", node_pubkey.as_ref(), &node_bump]];
        if bounty_amount > 0 {
            transfer_from_vault(
                &ctx.accounts.token_program,
                &ctx.accounts.vault,
                &ctx.accounts.stake_mint,
                &ctx.accounts.challenger_token_account,
                node,
                bounty_amount,
                ctx.accounts.stake_mint.decimals,
                signer_seeds,
            )?;
        }
        if reserve_amount > 0 {
            transfer_from_vault(
                &ctx.accounts.token_program,
                &ctx.accounts.vault,
                &ctx.accounts.stake_mint,
                &ctx.accounts.protocol_reserve,
                node,
                reserve_amount,
                ctx.accounts.stake_mint.decimals,
                signer_seeds,
            )?;
        }

        node.stake_amount = node
            .stake_amount
            .checked_sub(slash_amount)
            .ok_or_else(|| error!(QvetError::CounterOverflow))?;
        node.slash_count = node
            .slash_count
            .checked_add(1)
            .ok_or_else(|| error!(QvetError::CounterOverflow))?;
        node.status = if node.slash_count >= SUSPENSION_SLASH_COUNT
            || node.stake_amount < MIN_NODE_STAKE_LAMPORTS
        {
            NodeStatus::Suspended as u8
        } else {
            NodeStatus::Degraded as u8
        };

        let commitment = &mut ctx.accounts.commitment;
        commitment.challenge_count = 1;
        commitment.challenged_root = conflicting_state_root;
        Ok(())
    }

    pub fn verify_corridor_leaf(
        ctx: Context<VerifyCorridorLeaf>,
        leaf_hash: [u8; 32],
        proof: Vec<[u8; 32]>,
        index: u32,
    ) -> Result<()> {
        require_nonzero_hash(&leaf_hash)?;
        require!(
            proof.len() <= MAX_MERKLE_PROOF_DEPTH,
            QvetError::MerkleProofTooLong
        );
        let computed = compute_corridor_root(leaf_hash, &proof, index);
        require!(
            computed == ctx.accounts.commitment.corridor_root,
            QvetError::InvalidMerkleProof
        );
        Ok(())
    }

    pub fn update_node_status(ctx: Context<UpdateNodeStatus>, new_status: u8) -> Result<()> {
        require!(
            new_status <= (NodeStatus::EmergencyPriority as u8),
            QvetError::InvalidStatus
        );

        let node = &mut ctx.accounts.node_account;
        node.status = new_status;
        Ok(())
    }
}

#[allow(clippy::too_many_arguments)]
fn transfer_from_vault<'info>(
    token_program: &Program<'info, Token>,
    vault: &Account<'info, TokenAccount>,
    stake_mint: &Account<'info, Mint>,
    destination: &Account<'info, TokenAccount>,
    authority: &Account<'info, NodeAccount>,
    amount: u64,
    decimals: u8,
    signer_seeds: &[&[&[u8]]],
) -> Result<()> {
    token::transfer_checked(
        CpiContext::new(
            token_program.key(),
            TransferChecked {
                from: vault.to_account_info(),
                mint: stake_mint.to_account_info(),
                to: destination.to_account_info(),
                authority: authority.to_account_info(),
            },
        )
        .with_signer(signer_seeds),
        amount,
        decimals,
    )
}

fn compute_corridor_root(leaf_hash: [u8; 32], proof: &[[u8; 32]], mut index: u32) -> [u8; 32] {
    let mut current = leaf_hash;
    for sibling in proof {
        current = if index & 1 == 0 {
            hashv(&[CORRIDOR_NODE_DOMAIN, &current, sibling]).to_bytes()
        } else {
            hashv(&[CORRIDOR_NODE_DOMAIN, sibling, &current]).to_bytes()
        };
        index >>= 1;
    }
    current
}

fn split_slash_amount(vault_balance: u64) -> Result<(u64, u64, u64)> {
    require!(vault_balance > 0, QvetError::InsufficientStake);
    let proportional_slash = vault_balance
        .checked_mul(SLASH_BASIS_POINTS)
        .ok_or_else(|| error!(QvetError::CounterOverflow))?
        / BASIS_POINTS_DENOMINATOR;
    let slash_amount = proportional_slash.max(1).min(vault_balance);
    let bounty_amount = slash_amount
        .checked_mul(CHALLENGER_BOUNTY_BASIS_POINTS)
        .ok_or_else(|| error!(QvetError::CounterOverflow))?
        / BASIS_POINTS_DENOMINATOR;
    let reserve_amount = slash_amount
        .checked_sub(bounty_amount)
        .ok_or_else(|| error!(QvetError::CounterOverflow))?;
    Ok((slash_amount, bounty_amount, reserve_amount))
}

fn require_nonzero_hash(hash: &[u8; 32]) -> Result<()> {
    require!(hash.iter().any(|&byte| byte != 0), QvetError::ZeroHash);
    Ok(())
}

#[repr(u8)]
#[derive(AnchorSerialize, AnchorDeserialize, Clone, Copy, PartialEq, Eq)]
#[borsh(use_discriminant = true)]
pub enum NodeStatus {
    Active = 0,
    Degraded = 1,
    Maintenance = 2,
    Suspended = 3,
    EmergencyPriority = 4,
}

#[derive(Accounts)]
pub struct InitializeNetwork<'info> {
    #[account(
        init,
        payer = admin,
        space = NetworkConfig::SPACE,
        seeds = [b"network_config"],
        bump
    )]
    pub config: Account<'info, NetworkConfig>,

    #[account(mut)]
    pub admin: Signer<'info>,

    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct RegisterNode<'info> {
    #[account(
        mut,
        seeds = [b"network_config"],
        bump = config.bump
    )]
    pub config: Account<'info, NetworkConfig>,

    #[account(
        init,
        payer = authority,
        space = NodeAccount::SPACE,
        seeds = [b"node", node_signer.key().as_ref()],
        bump
    )]
    pub node_account: Account<'info, NodeAccount>,

    #[account(
        init,
        payer = authority,
        seeds = [b"vault", node_account.key().as_ref()],
        bump,
        token::mint = stake_mint,
        token::authority = node_account
    )]
    pub vault: Account<'info, TokenAccount>,

    #[account(address = config.stake_mint @ QvetError::InvalidStakeMint)]
    pub stake_mint: Account<'info, Mint>,

    #[account(
        mut,
        token::mint = stake_mint,
        token::authority = authority
    )]
    pub authority_stake_account: Account<'info, TokenAccount>,

    pub node_signer: Signer<'info>,

    #[account(mut)]
    pub authority: Signer<'info>,

    pub token_program: Program<'info, Token>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
#[instruction(epoch_index: u64)]
pub struct CommitCorridorState<'info> {
    #[account(
        mut,
        seeds = [b"network_config"],
        bump = config.bump
    )]
    pub config: Account<'info, NetworkConfig>,

    #[account(
        mut,
        seeds = [b"node", node_signer.key().as_ref()],
        bump = node_account.bump,
        has_one = authority @ QvetError::Unauthorized
    )]
    pub node_account: Account<'info, NodeAccount>,

    #[account(
        init,
        payer = authority,
        space = CorridorStateCommitment::SPACE,
        seeds = [b"state_commitment", node_account.key().as_ref(), &epoch_index.to_le_bytes()],
        bump
    )]
    pub commitment: Account<'info, CorridorStateCommitment>,

    pub node_signer: Signer<'info>,

    #[account(mut)]
    pub authority: Signer<'info>,

    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct VerifyCorridorAudit<'info> {
    #[account(
        seeds = [b"network_config"],
        bump = config.bump,
        has_one = operator_authority @ QvetError::Unauthorized
    )]
    pub config: Account<'info, NetworkConfig>,

    #[account(mut)]
    pub commitment: Account<'info, CorridorStateCommitment>,

    #[account(
        mut,
        constraint = commitment.node_account == node_account.key() @ QvetError::CommitmentNodeMismatch
    )]
    pub node_account: Account<'info, NodeAccount>,

    pub operator_authority: Signer<'info>,
    pub auditor: Signer<'info>,
}

fn are_adjacent_nodes(candidate: &NodeAccount, target: &NodeAccount) -> bool {
    let candidate_has_coordinates =
        candidate.latitude_scaled != 0 || candidate.longitude_scaled != 0;
    let target_has_coordinates = target.latitude_scaled != 0 || target.longitude_scaled != 0;
    candidate_has_coordinates
        && target_has_coordinates
        && candidate.jurisdiction_id == target.jurisdiction_id
        && candidate.latitude_scaled.abs_diff(target.latitude_scaled)
            <= MAX_ADJACENT_COORDINATE_DELTA
        && candidate.longitude_scaled.abs_diff(target.longitude_scaled)
            <= MAX_ADJACENT_COORDINATE_DELTA
}

#[derive(Accounts)]
pub struct ChallengeCommitment<'info> {
    #[account(seeds = [b"network_config"], bump = config.bump)]
    pub config: Box<Account<'info, NetworkConfig>>,

    #[account(
        mut,
        constraint = commitment.node_account == node_account.key() @ QvetError::CommitmentNodeMismatch
    )]
    pub commitment: Box<Account<'info, CorridorStateCommitment>>,

    #[account(
        mut,
        seeds = [b"node", node_account.node_pubkey.as_ref()],
        bump = node_account.bump
    )]
    pub node_account: Box<Account<'info, NodeAccount>>,

    #[account(
        mut,
        seeds = [b"vault", node_account.key().as_ref()],
        bump = node_account.vault_bump,
        token::mint = stake_mint,
        token::authority = node_account
    )]
    pub vault: Box<Account<'info, TokenAccount>>,

    pub challenger: Signer<'info>,

    #[account(
        mut,
        token::mint = stake_mint,
        token::authority = challenger
    )]
    pub challenger_token_account: Box<Account<'info, TokenAccount>>,

    #[account(
        mut,
        address = config.protocol_reserve @ QvetError::InvalidProtocolReserve,
        token::mint = stake_mint
    )]
    pub protocol_reserve: Box<Account<'info, TokenAccount>>,

    #[account(address = config.stake_mint @ QvetError::InvalidStakeMint)]
    pub stake_mint: Box<Account<'info, Mint>>,

    pub challenger_node: Option<Box<Account<'info, NodeAccount>>>,

    pub challenger_commitment: Option<Box<Account<'info, CorridorStateCommitment>>>,

    pub token_program: Program<'info, Token>,
}

#[derive(Accounts)]
pub struct VerifyCorridorLeaf<'info> {
    pub commitment: Account<'info, CorridorStateCommitment>,
}

#[derive(Accounts)]
pub struct UpdateNodeStatus<'info> {
    #[account(
        mut,
        seeds = [b"node", node_signer.key().as_ref()],
        bump = node_account.bump,
        has_one = authority @ QvetError::Unauthorized
    )]
    pub node_account: Account<'info, NodeAccount>,

    pub node_signer: Signer<'info>,
    pub authority: Signer<'info>,
}

#[account]
pub struct NetworkConfig {
    pub admin: Pubkey,
    pub operator_authority: Pubkey,
    pub stake_mint: Pubkey,
    pub protocol_reserve: Pubkey,
    pub total_registered_nodes: u64,
    pub total_commitments: u64,
    pub created_at: i64,
    pub version: u16,
    pub bump: u8,
    pub reserved: [u8; 32],
}

impl NetworkConfig {
    pub const SPACE: usize = 8 + 32 + 32 + 32 + 32 + 8 + 8 + 8 + 2 + 1 + 32;
}

#[account]
pub struct NodeAccount {
    pub authority: Pubkey,
    pub node_pubkey: Pubkey,
    pub hardware_id_hash: [u8; 32],
    pub jurisdiction_id: [u8; 16],
    pub intersection_id: [u8; 32],
    pub latitude_scaled: i64,
    pub longitude_scaled: i64,
    pub firmware_version: u32,
    pub status: u8,
    pub total_epochs_recorded: u64,
    pub last_epoch_timestamp: i64,
    pub registered_at: i64,
    pub stake_amount: u64,
    pub stake_mint: Pubkey,
    pub uptime_credits: u64,
    pub slash_count: u32,
    pub bump: u8,
    pub vault_bump: u8,
    pub reserved: [u8; 32],
}

impl NodeAccount {
    pub const SPACE: usize =
        8 + 32 + 32 + 32 + 16 + 32 + 8 + 8 + 4 + 1 + 8 + 8 + 8 + 8 + 32 + 8 + 4 + 1 + 1 + 32;
}

#[account]
pub struct CorridorStateCommitment {
    pub node_account: Pubkey,
    pub epoch_index: u64,
    pub timestamp: i64,
    pub slot: u64,
    pub state_root: [u8; 32],
    pub action_digest: [u8; 32],
    pub telemetry_digest: [u8; 32],
    pub corridor_root: [u8; 32],
    pub decision_rule_code: u16,
    pub is_verified: bool,
    pub verified_by: Pubkey,
    pub verified_at: i64,
    pub challenge_count: u16,
    pub challenged_root: [u8; 32],
    pub bump: u8,
    pub reserved: [u8; 16],
}

impl CorridorStateCommitment {
    pub const SPACE: usize =
        8 + 32 + 8 + 8 + 8 + 32 + 32 + 32 + 32 + 2 + 1 + 32 + 8 + 2 + 32 + 1 + 16;
}

#[error_code]
pub enum QvetError {
    #[msg("Supplied authority public key is invalid")]
    InvalidAuthority,
    #[msg("Provided hash cannot be zero")]
    ZeroHash,
    #[msg("Counter arithmetic resulted in overflow")]
    CounterOverflow,
    #[msg("Signer is not authorized to perform this operation")]
    Unauthorized,
    #[msg("Node is not in an active operating state")]
    NodeNotActive,
    #[msg("Commitment has already been verified")]
    AlreadyVerified,
    #[msg("Supplied node status code is invalid")]
    InvalidStatus,
    #[msg("Node collateral is below the protocol minimum")]
    InsufficientStake,
    #[msg("Conflicting state root matches the committed root")]
    MatchingStateRoot,
    #[msg("Commitment has already been challenged")]
    CommitmentAlreadyChallenged,
    #[msg("Signer is not an authorized municipal operator or active adjacent node")]
    UnauthorizedChallenger,
    #[msg("Commitment does not belong to the supplied node account")]
    CommitmentNodeMismatch,
    #[msg("Stake mint does not match the network configuration")]
    InvalidStakeMint,
    #[msg("Protocol reserve does not match the network configuration")]
    InvalidProtocolReserve,
    #[msg("Adjacent-node challenges require an anchored conflict commitment")]
    MissingConflictEvidence,
    #[msg("Conflict commitment does not verify the challenged epoch and root")]
    InvalidConflictEvidence,
    #[msg("Corridor Merkle proof exceeds the supported depth")]
    MerkleProofTooLong,
    #[msg("Corridor leaf does not belong to the anchored corridor root")]
    InvalidMerkleProof,
}

#[cfg(test)]
mod commitment_vectors {
    use super::{compute_corridor_root, split_slash_amount, CORRIDOR_NODE_DOMAIN};
    use solana_sha256_hasher::{hash, hashv};

    #[test]
    fn canonical_client_vectors_produce_anchor_digest_bytes() {
        let vectors = [
            (
                r#"{"activePhaseIndex":2,"approachDensities":{"east":0.88,"north":0.45,"south":0.38,"west":0.22},"approachQueueLengths":{"east":32,"north":14,"south":12,"west":8},"confidenceScore":0.98,"intersectionId":"QVET-NODE-001","timestamp":1727870400000000,"totalVehiclesTracked":66}"#,
                [
                    0xed, 0x6d, 0x19, 0xff, 0xd6, 0x0d, 0x99, 0x1b, 0x04, 0xc3, 0x8e, 0xed, 0xf8,
                    0x56, 0x91, 0x25, 0x81, 0x0d, 0x97, 0x6e, 0x47, 0x40, 0x33, 0x51, 0xa9, 0x55,
                    0x3f, 0x3b, 0x78, 0xcc, 0x58, 0x3c,
                ],
            ),
            (
                r#"{"allocatedGreenSeconds":45,"epochIndex":104,"intersectionId":"QVET-NODE-001","ruleCode":1,"selectedPhaseIndex":2,"transitionReason":"East approach pressure exceeded safe threshold"}"#,
                [
                    0x02, 0xc7, 0x0c, 0x88, 0x62, 0x74, 0x31, 0x5c, 0x02, 0xa9, 0x83, 0x88, 0x8f,
                    0xce, 0xd6, 0x65, 0x65, 0x6f, 0x08, 0xf7, 0x77, 0x00, 0x57, 0x77, 0xb5, 0x56,
                    0xae, 0x34, 0xef, 0x4b, 0x3d, 0xd5,
                ],
            ),
            (
                r#"{"epochIndex":104,"intersectionId":"QVET-NODE-001","maxQueueImbalanceRatio":2.4,"meanWaitSeconds":18.4,"totalThroughputVehicles":84}"#,
                [
                    0xb0, 0x63, 0x03, 0x91, 0xa1, 0xf1, 0x47, 0x46, 0x06, 0x8d, 0x1d, 0xa6, 0xdf,
                    0x38, 0x99, 0x1d, 0xa2, 0x22, 0x72, 0x4f, 0xee, 0x4c, 0x6b, 0x82, 0x24, 0x1d,
                    0xaf, 0x7f, 0x56, 0x04, 0x8d, 0x5a,
                ],
            ),
        ];

        for (canonical_json, expected_digest) in vectors {
            assert_eq!(hash(canonical_json.as_bytes()).to_bytes(), expected_digest);
        }
    }

    #[test]
    fn indexed_corridor_proof_matches_domain_separated_parent_hashing() {
        let leaf = [3_u8; 32];
        let sibling = [9_u8; 32];
        let expected = hashv(&[CORRIDOR_NODE_DOMAIN, &sibling, &leaf]).to_bytes();

        assert_eq!(compute_corridor_root(leaf, &[sibling], 1), expected);
        assert_ne!(compute_corridor_root(leaf, &[sibling], 0), expected);
    }

    #[test]
    fn token_slash_preserves_all_assigned_units() {
        let (total, bounty, reserve) = split_slash_amount(5_000_003).unwrap();

        assert_eq!(total, 1_000_000);
        assert_eq!(bounty, 200_000);
        assert_eq!(reserve, 800_000);
        assert_eq!(bounty + reserve, total);
    }
}
