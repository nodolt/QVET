#![allow(unexpected_cfgs)]

use anchor_lang::prelude::*;
use anchor_spl::associated_token::AssociatedToken;
use anchor_spl::token::{self, Mint, Token, TokenAccount, TransferChecked};
use qvet_device_registry::RegistryDevice;

declare_id!("E6ehHatZJdKX1HiyEpSDxqcRYpPW8ixH7zCauw4QVmBR");

const MAX_IDENTIFIER_BYTES: usize = 32;
const MAX_FEE_BPS: u16 = 1_000;
const BASIS_POINT_SCALE: u64 = 10_000;

#[program]
pub mod qvet_marketplace {
    use super::*;

    pub fn initialize_marketplace(ctx: Context<InitializeMarketplace>, fee_bps: u16) -> Result<()> {
        require!(fee_bps <= MAX_FEE_BPS, MarketplaceError::FeeTooHigh);
        require_keys_neq!(
            ctx.accounts.settlement_authority.key(),
            Pubkey::default(),
            MarketplaceError::InvalidAuthority
        );
        require!(
            ctx.accounts.admin.key() != ctx.accounts.upgrade_authority.key()
                && ctx.accounts.settlement_authority.key() != ctx.accounts.upgrade_authority.key()
                && ctx.accounts.admin.key() != ctx.accounts.settlement_authority.key(),
            MarketplaceError::AuthorityOverlap
        );
        require_keys_neq!(
            ctx.accounts.treasury.key(),
            Pubkey::default(),
            MarketplaceError::InvalidTreasury
        );

        let config = &mut ctx.accounts.marketplace_config;
        config.admin = ctx.accounts.admin.key();
        config.settlement_authority = ctx.accounts.settlement_authority.key();
        config.allowed_mint = ctx.accounts.allowed_mint.key();
        config.treasury = ctx.accounts.treasury.key();
        config.fee_bps = fee_bps;
        config.is_paused = false;
        config.bump = ctx.bumps.marketplace_config;
        Ok(())
    }

    pub fn set_marketplace_paused(ctx: Context<GovernMarketplace>, paused: bool) -> Result<()> {
        ctx.accounts.marketplace_config.is_paused = paused;
        Ok(())
    }

    pub fn rotate_settlement_authority(ctx: Context<RotateSettlementAuthority>) -> Result<()> {
        let successor = ctx.accounts.new_settlement_authority.key();
        require_keys_neq!(
            successor,
            Pubkey::default(),
            MarketplaceError::InvalidAuthority
        );
        require!(
            successor != ctx.accounts.admin.key()
                && ctx.accounts.program_data.upgrade_authority_address != Some(successor),
            MarketplaceError::AuthorityOverlap
        );
        ctx.accounts.marketplace_config.settlement_authority = successor;
        Ok(())
    }

    pub fn create_campaign(
        ctx: Context<CreateCampaign>,
        campaign_id: String,
        budget_atomic: u64,
        max_bounty_atomic: u64,
        duration_seconds: i64,
    ) -> Result<()> {
        initialize_campaign(
            ctx.accounts,
            ctx.bumps.campaign,
            campaign_id,
            budget_atomic,
            max_bounty_atomic,
            duration_seconds,
            CampaignStatus::Active,
        )
    }

    pub fn create_device_campaign(
        ctx: Context<CreateCampaign>,
        campaign_id: String,
        budget_atomic: u64,
        max_bounty_atomic: u64,
        duration_seconds: i64,
    ) -> Result<()> {
        initialize_campaign(
            ctx.accounts,
            ctx.bumps.campaign,
            campaign_id,
            budget_atomic,
            max_bounty_atomic,
            duration_seconds,
            CampaignStatus::DeviceRequired,
        )
    }

    pub fn settle_reward(
        ctx: Context<SettleReward>,
        quote_id: String,
        amount_atomic: u64,
        expires_at: i64,
    ) -> Result<()> {
        require!(
            ctx.accounts.campaign.status.supports_settlement(false),
            MarketplaceError::LegacyCampaignRequired
        );
        settle(
            ctx.accounts,
            ctx.bumps.reward_claim,
            quote_id,
            amount_atomic,
            expires_at,
        )
    }

    pub fn settle_device_reward(
        ctx: Context<SettleDeviceReward>,
        quote_id: String,
        amount_atomic: u64,
        expires_at: i64,
        proof: DeviceRewardEvidence,
    ) -> Result<()> {
        require!(
            ctx.accounts
                .reward
                .campaign
                .status
                .supports_settlement(true),
            MarketplaceError::DeviceCampaignRequired
        );
        let device = &ctx.accounts.device;
        require!(!device.revoked, MarketplaceError::DeviceRevoked);
        require_eq!(
            device.key_epoch,
            proof.epoch,
            MarketplaceError::DeviceEpochMismatch
        );
        require!(
            device.configuration == proof.configuration,
            MarketplaceError::DeviceConfigurationMismatch
        );
        require_keys_eq!(
            device.device_key,
            proof.device_key,
            MarketplaceError::DeviceKeyMismatch
        );
        require_keys_neq!(
            proof.device_key,
            ctx.accounts.reward.contributor.key(),
            MarketplaceError::DeviceRecipientOverlap
        );
        require!(
            proof.admission_digest != [0; 32],
            MarketplaceError::MissingAdmissionDigest
        );
        settle(
            &mut ctx.accounts.reward,
            ctx.bumps.reward.reward_claim,
            quote_id,
            amount_atomic,
            expires_at,
        )?;
        emit!(DeviceContributionSettled {
            claim: ctx.accounts.reward.reward_claim.key(),
            device: device.key(),
            epoch: proof.epoch,
            admission_digest: proof.admission_digest,
        });
        Ok(())
    }

    pub fn cancel_or_reclaim_campaign(ctx: Context<CancelOrReclaimCampaign>) -> Result<()> {
        reclaim(ctx)
    }
}

fn initialize_campaign(
    accounts: &mut CreateCampaign<'_>,
    bump: u8,
    campaign_id: String,
    budget_atomic: u64,
    max_bounty_atomic: u64,
    duration_seconds: i64,
    status: CampaignStatus,
) -> Result<()> {
    validate_identifier(&campaign_id)?;
    require!(budget_atomic > 0, MarketplaceError::InvalidAmount);
    require!(
        max_bounty_atomic > 0 && max_bounty_atomic <= budget_atomic,
        MarketplaceError::InvalidBountyCap
    );
    require!(duration_seconds > 0, MarketplaceError::InvalidDuration);

    let now = Clock::get()?.unix_timestamp;
    let expires_at = now
        .checked_add(duration_seconds)
        .ok_or(MarketplaceError::ArithmeticOverflow)?;

    token::transfer_checked(
        CpiContext::new(
            accounts.token_program.key(),
            TransferChecked {
                from: accounts.sponsor_token_account.to_account_info(),
                mint: accounts.mint.to_account_info(),
                to: accounts.campaign_vault.to_account_info(),
                authority: accounts.sponsor.to_account_info(),
            },
        ),
        budget_atomic,
        accounts.mint.decimals,
    )?;

    let campaign = &mut accounts.campaign;
    campaign.sponsor = accounts.sponsor.key();
    campaign.campaign_id = campaign_id;
    campaign.mint = accounts.mint.key();
    campaign.vault = accounts.campaign_vault.key();
    campaign.budget_atomic = budget_atomic;
    campaign.remaining_budget_atomic = budget_atomic;
    campaign.max_bounty_atomic = max_bounty_atomic;
    campaign.expires_at = expires_at;
    campaign.status = status;
    campaign.bump = bump;
    Ok(())
}

fn settle(
    accounts: &mut SettleReward<'_>,
    bump: u8,
    quote_id: String,
    amount_atomic: u64,
    expires_at: i64,
) -> Result<()> {
    validate_identifier(&quote_id)?;
    require!(amount_atomic > 0, MarketplaceError::InvalidAmount);

    let now = Clock::get()?.unix_timestamp;
    let campaign = &accounts.campaign;
    require!(
        now <= campaign.expires_at,
        MarketplaceError::CampaignExpired
    );
    require!(now <= expires_at, MarketplaceError::QuoteExpired);
    require!(
        amount_atomic <= campaign.max_bounty_atomic,
        MarketplaceError::BountyCapExceeded
    );
    require!(
        amount_atomic <= campaign.remaining_budget_atomic,
        MarketplaceError::InsufficientCampaignBudget
    );
    let fee_atomic = calculate_fee_atomic(amount_atomic, accounts.marketplace_config.fee_bps)?;
    let contributor_amount_atomic = amount_atomic
        .checked_sub(fee_atomic)
        .ok_or(MarketplaceError::ArithmeticOverflow)?;

    let sponsor = campaign.sponsor;
    let campaign_id = campaign.campaign_id.clone();
    let campaign_bump = [campaign.bump];
    let signer_seeds: &[&[u8]] = &[
        b"campaign",
        sponsor.as_ref(),
        campaign_id.as_bytes(),
        &campaign_bump,
    ];

    token::transfer_checked(
        CpiContext::new_with_signer(
            accounts.token_program.key(),
            TransferChecked {
                from: accounts.campaign_vault.to_account_info(),
                mint: accounts.mint.to_account_info(),
                to: accounts.contributor_token_account.to_account_info(),
                authority: accounts.campaign.to_account_info(),
            },
            &[signer_seeds],
        ),
        contributor_amount_atomic,
        accounts.mint.decimals,
    )?;

    if fee_atomic > 0 {
        token::transfer_checked(
            CpiContext::new_with_signer(
                accounts.token_program.key(),
                TransferChecked {
                    from: accounts.campaign_vault.to_account_info(),
                    mint: accounts.mint.to_account_info(),
                    to: accounts.treasury_token_account.to_account_info(),
                    authority: accounts.campaign.to_account_info(),
                },
                &[signer_seeds],
            ),
            fee_atomic,
            accounts.mint.decimals,
        )?;
    }

    let campaign = &mut accounts.campaign;
    campaign.remaining_budget_atomic = campaign
        .remaining_budget_atomic
        .checked_sub(amount_atomic)
        .ok_or(MarketplaceError::ArithmeticOverflow)?;

    let reward_claim = &mut accounts.reward_claim;
    reward_claim.quote_id = quote_id.clone();
    reward_claim.contributor = accounts.contributor.key();
    reward_claim.amount_atomic = amount_atomic;
    reward_claim.settled_at = now;
    reward_claim.bump = bump;

    emit!(RewardSettled {
        quote_id,
        campaign_id,
        contributor: accounts.contributor.key(),
        amount_atomic,
        contributor_amount_atomic,
        fee_atomic,
    });
    Ok(())
}

fn reclaim(ctx: Context<CancelOrReclaimCampaign>) -> Result<()> {
    let now = Clock::get()?.unix_timestamp;
    let campaign = &ctx.accounts.campaign;
    require!(
        campaign.status != CampaignStatus::Reclaimed,
        MarketplaceError::CampaignNotActive
    );
    require!(
        now > campaign.expires_at,
        MarketplaceError::CampaignNotExpired
    );

    let amount_atomic = campaign.remaining_budget_atomic;
    let sponsor = campaign.sponsor;
    let campaign_id = campaign.campaign_id.clone();
    let campaign_bump = [campaign.bump];
    let signer_seeds: &[&[u8]] = &[
        b"campaign",
        sponsor.as_ref(),
        campaign_id.as_bytes(),
        &campaign_bump,
    ];

    if amount_atomic > 0 {
        token::transfer_checked(
            CpiContext::new_with_signer(
                ctx.accounts.token_program.key(),
                TransferChecked {
                    from: ctx.accounts.campaign_vault.to_account_info(),
                    mint: ctx.accounts.mint.to_account_info(),
                    to: ctx.accounts.sponsor_token_account.to_account_info(),
                    authority: ctx.accounts.campaign.to_account_info(),
                },
                &[signer_seeds],
            ),
            amount_atomic,
            ctx.accounts.mint.decimals,
        )?;
    }

    let campaign = &mut ctx.accounts.campaign;
    campaign.remaining_budget_atomic = 0;
    campaign.status = CampaignStatus::Reclaimed;
    Ok(())
}

#[derive(Accounts)]
pub struct InitializeMarketplace<'info> {
    #[account(
        init,
        payer = admin,
        space = MarketplaceConfig::SPACE,
        seeds = [b"marketplace_config"],
        bump
    )]
    pub marketplace_config: Account<'info, MarketplaceConfig>,
    #[account(mut)]
    pub admin: Signer<'info>,
    /// CHECK: The address is stored as the only authorized settlement signer.
    pub settlement_authority: UncheckedAccount<'info>,
    #[account(constraint = allowed_mint.decimals == 6 @ MarketplaceError::InvalidMintDecimals)]
    pub allowed_mint: Account<'info, Mint>,
    #[account(token::mint = allowed_mint)]
    pub treasury: Account<'info, TokenAccount>,
    pub system_program: Program<'info, System>,
    pub program: Program<'info, crate::program::QvetMarketplace>,
    #[account(
        constraint = program.programdata_address()? == Some(program_data.key()) @ MarketplaceError::InvalidProgramData,
        constraint = program_data.upgrade_authority_address == Some(upgrade_authority.key()) @ MarketplaceError::UnauthorizedBootstrap
    )]
    pub program_data: Account<'info, ProgramData>,
    pub upgrade_authority: Signer<'info>,
}

#[derive(Accounts)]
pub struct GovernMarketplace<'info> {
    #[account(
        mut, seeds = [b"marketplace_config"], bump = marketplace_config.bump,
        has_one = admin @ MarketplaceError::UnauthorizedAdmin
    )]
    pub marketplace_config: Account<'info, MarketplaceConfig>,
    pub admin: Signer<'info>,
}

#[derive(Accounts)]
pub struct RotateSettlementAuthority<'info> {
    #[account(
        mut, seeds = [b"marketplace_config"], bump = marketplace_config.bump,
        has_one = admin @ MarketplaceError::UnauthorizedAdmin
    )]
    pub marketplace_config: Account<'info, MarketplaceConfig>,
    pub admin: Signer<'info>,
    pub new_settlement_authority: Signer<'info>,
    pub program: Program<'info, crate::program::QvetMarketplace>,
    #[account(
        constraint = program.programdata_address()? == Some(program_data.key()) @ MarketplaceError::InvalidProgramData
    )]
    pub program_data: Account<'info, ProgramData>,
}

#[derive(Accounts)]
#[instruction(campaign_id: String)]
pub struct CreateCampaign<'info> {
    #[account(
        seeds = [b"marketplace_config"],
        bump = marketplace_config.bump,
        constraint = !marketplace_config.is_paused @ MarketplaceError::MarketplacePaused
    )]
    pub marketplace_config: Account<'info, MarketplaceConfig>,
    #[account(
        init,
        payer = sponsor,
        space = Campaign::SPACE,
        seeds = [b"campaign", sponsor.key().as_ref(), campaign_id.as_bytes()],
        bump
    )]
    pub campaign: Account<'info, Campaign>,
    #[account(
        init,
        payer = sponsor,
        associated_token::mint = mint,
        associated_token::authority = campaign
    )]
    pub campaign_vault: Account<'info, TokenAccount>,
    #[account(address = marketplace_config.allowed_mint @ MarketplaceError::InvalidMint)]
    pub mint: Account<'info, Mint>,
    #[account(mut, token::mint = mint, token::authority = sponsor)]
    pub sponsor_token_account: Account<'info, TokenAccount>,
    #[account(mut)]
    pub sponsor: Signer<'info>,
    pub token_program: Program<'info, Token>,
    pub associated_token_program: Program<'info, AssociatedToken>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
#[instruction(quote_id: String)]
pub struct SettleReward<'info> {
    #[account(
        seeds = [b"marketplace_config"],
        bump = marketplace_config.bump,
        has_one = settlement_authority @ MarketplaceError::UnauthorizedSettlementAuthority,
        constraint = !marketplace_config.is_paused @ MarketplaceError::MarketplacePaused
    )]
    pub marketplace_config: Box<Account<'info, MarketplaceConfig>>,
    #[account(
        mut,
        seeds = [b"campaign", campaign.sponsor.as_ref(), campaign.campaign_id.as_bytes()],
        bump = campaign.bump,
        has_one = mint @ MarketplaceError::InvalidMint,
        constraint = campaign.vault == campaign_vault.key() @ MarketplaceError::InvalidVault,
        constraint = campaign.mint == marketplace_config.allowed_mint @ MarketplaceError::InvalidMint
    )]
    pub campaign: Box<Account<'info, Campaign>>,
    #[account(
        mut,
        associated_token::mint = mint,
        associated_token::authority = campaign
    )]
    pub campaign_vault: Box<Account<'info, TokenAccount>>,
    pub mint: Box<Account<'info, Mint>>,
    /// CHECK: The token-account authority constraint binds this recipient address.
    pub contributor: UncheckedAccount<'info>,
    #[account(
        mut, token::mint = mint, token::authority = contributor,
        constraint = contributor_token_account.key() != campaign_vault.key() @ MarketplaceError::AliasedTokenAccount,
        constraint = contributor_token_account.key() != treasury_token_account.key() @ MarketplaceError::AliasedTokenAccount
    )]
    pub contributor_token_account: Box<Account<'info, TokenAccount>>,
    #[account(
        mut,
        address = marketplace_config.treasury @ MarketplaceError::InvalidTreasury,
        token::mint = mint
    )]
    pub treasury_token_account: Box<Account<'info, TokenAccount>>,
    #[account(
        init,
        payer = settlement_authority,
        space = RewardClaim::SPACE,
        seeds = [b"claim", campaign.key().as_ref(), quote_id.as_bytes()],
        bump
    )]
    pub reward_claim: Box<Account<'info, RewardClaim>>,
    #[account(mut)]
    pub settlement_authority: Signer<'info>,
    pub token_program: Program<'info, Token>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct SettleDeviceReward<'info> {
    pub reward: SettleReward<'info>,
    #[account(
        seeds = [b"device", device.device_id.as_ref()],
        bump = device.bump,
        seeds::program = qvet_device_registry::ID
    )]
    pub device: Box<Account<'info, RegistryDevice>>,
}

#[derive(Accounts)]
pub struct CancelOrReclaimCampaign<'info> {
    #[account(
        seeds = [b"marketplace_config"],
        bump = marketplace_config.bump
    )]
    pub marketplace_config: Account<'info, MarketplaceConfig>,
    #[account(
        mut,
        seeds = [b"campaign", campaign.sponsor.as_ref(), campaign.campaign_id.as_bytes()],
        bump = campaign.bump,
        has_one = sponsor @ MarketplaceError::UnauthorizedSponsor,
        has_one = mint @ MarketplaceError::InvalidMint,
        constraint = campaign.vault == campaign_vault.key() @ MarketplaceError::InvalidVault,
        constraint = campaign.mint == marketplace_config.allowed_mint @ MarketplaceError::InvalidMint
    )]
    pub campaign: Account<'info, Campaign>,
    #[account(
        mut,
        associated_token::mint = mint,
        associated_token::authority = campaign
    )]
    pub campaign_vault: Account<'info, TokenAccount>,
    pub mint: Account<'info, Mint>,
    #[account(mut, token::mint = mint, token::authority = sponsor)]
    pub sponsor_token_account: Account<'info, TokenAccount>,
    #[account(mut)]
    pub sponsor: Signer<'info>,
    pub token_program: Program<'info, Token>,
}

#[account]
pub struct MarketplaceConfig {
    pub admin: Pubkey,
    pub settlement_authority: Pubkey,
    pub allowed_mint: Pubkey,
    pub treasury: Pubkey,
    pub fee_bps: u16,
    pub is_paused: bool,
    pub bump: u8,
}

impl MarketplaceConfig {
    pub const SPACE: usize = 8 + 32 + 32 + 32 + 32 + 2 + 1 + 1;
}

#[account]
pub struct Campaign {
    pub sponsor: Pubkey,
    pub mint: Pubkey,
    pub vault: Pubkey,
    pub budget_atomic: u64,
    pub remaining_budget_atomic: u64,
    pub max_bounty_atomic: u64,
    pub expires_at: i64,
    pub status: CampaignStatus,
    pub bump: u8,
    pub campaign_id: String,
}

impl Campaign {
    pub const SPACE: usize = 8 + 32 + 32 + 32 + 8 + 8 + 8 + 8 + 1 + 1 + 4 + MAX_IDENTIFIER_BYTES;
}

#[account]
pub struct RewardClaim {
    pub contributor: Pubkey,
    pub amount_atomic: u64,
    pub settled_at: i64,
    pub bump: u8,
    pub quote_id: String,
}

impl RewardClaim {
    pub const SPACE: usize = 8 + 32 + 8 + 8 + 1 + 4 + MAX_IDENTIFIER_BYTES;
}

#[derive(AnchorSerialize, AnchorDeserialize, Clone, Copy, PartialEq, Eq)]
pub enum CampaignStatus {
    Active,
    Reclaimed,
    DeviceRequired,
}

impl CampaignStatus {
    fn supports_settlement(self, device: bool) -> bool {
        matches!(
            (self, device),
            (Self::Active, false) | (Self::DeviceRequired, true)
        )
    }
}

#[event]
pub struct DeviceContributionSettled {
    pub claim: Pubkey,
    pub device: Pubkey,
    pub epoch: u32,
    pub admission_digest: [u8; 32],
}

#[derive(AnchorSerialize, AnchorDeserialize)]
pub struct DeviceRewardEvidence {
    pub epoch: u32,
    pub configuration: [u8; 32],
    pub device_key: Pubkey,
    pub admission_digest: [u8; 32],
}

#[event]
pub struct RewardSettled {
    pub quote_id: String,
    pub campaign_id: String,
    pub contributor: Pubkey,
    pub amount_atomic: u64,
    pub contributor_amount_atomic: u64,
    pub fee_atomic: u64,
}

#[error_code]
pub enum MarketplaceError {
    #[msg("Marketplace fee exceeds the configured hard cap")]
    FeeTooHigh,
    #[msg("Settlement authority is invalid")]
    InvalidAuthority,
    #[msg("Treasury address is invalid")]
    InvalidTreasury,
    #[msg("Stablecoin mint must use six decimals")]
    InvalidMintDecimals,
    #[msg("Marketplace settlement is paused")]
    MarketplacePaused,
    #[msg("Identifier must contain between 1 and 32 UTF-8 bytes")]
    InvalidIdentifier,
    #[msg("Atomic token amount must be positive")]
    InvalidAmount,
    #[msg("Maximum bounty must be positive and no greater than campaign budget")]
    InvalidBountyCap,
    #[msg("Campaign duration must be positive")]
    InvalidDuration,
    #[msg("Integer arithmetic overflow")]
    ArithmeticOverflow,
    #[msg("Campaign is not active")]
    CampaignNotActive,
    #[msg("Campaign has expired")]
    CampaignExpired,
    #[msg("Reward quote has expired")]
    QuoteExpired,
    #[msg("Reward amount exceeds campaign maximum bounty")]
    BountyCapExceeded,
    #[msg("Reward amount exceeds remaining campaign budget")]
    InsufficientCampaignBudget,
    #[msg("Settlement authority did not authorize this reward")]
    UnauthorizedSettlementAuthority,
    #[msg("Campaign mint does not match the allowed stablecoin mint")]
    InvalidMint,
    #[msg("Campaign vault does not match campaign state")]
    InvalidVault,
    #[msg("Only the campaign sponsor may reclaim funds")]
    UnauthorizedSponsor,
    #[msg("Campaign has not expired")]
    CampaignNotExpired,
    #[msg("Program data is not bound to this marketplace executable")]
    InvalidProgramData,
    #[msg("Only the deployed program upgrade authority may bootstrap the marketplace")]
    UnauthorizedBootstrap,
    #[msg("Only the marketplace admin may change governance state")]
    UnauthorizedAdmin,
    #[msg("Marketplace governance roles must use distinct authorities")]
    AuthorityOverlap,
    #[msg("Reward token accounts must be distinct")]
    AliasedTokenAccount,
    #[msg("Legacy settlement requires a legacy campaign")]
    LegacyCampaignRequired,
    #[msg("Device settlement requires a device-required campaign")]
    DeviceCampaignRequired,
    #[msg("Device has been revoked")]
    DeviceRevoked,
    #[msg("Device key epoch has changed")]
    DeviceEpochMismatch,
    #[msg("Device configuration does not match the admission")]
    DeviceConfigurationMismatch,
    #[msg("Device signing key does not match the admission")]
    DeviceKeyMismatch,
    #[msg("Device settlement requires an admission commitment")]
    MissingAdmissionDigest,
    #[msg("The device signing key cannot be the payout beneficiary")]
    DeviceRecipientOverlap,
}

fn validate_identifier(value: &str) -> Result<()> {
    require!(
        !value.is_empty() && value.len() <= MAX_IDENTIFIER_BYTES,
        MarketplaceError::InvalidIdentifier
    );
    Ok(())
}

fn calculate_fee_atomic(amount_atomic: u64, fee_bps: u16) -> Result<u64> {
    let fee_bps_u64 = u64::from(fee_bps);
    let quotient = amount_atomic / BASIS_POINT_SCALE;
    let remainder = amount_atomic % BASIS_POINT_SCALE;
    let whole_fee = quotient
        .checked_mul(fee_bps_u64)
        .ok_or(MarketplaceError::ArithmeticOverflow)?;
    let remainder_fee = remainder
        .checked_mul(fee_bps_u64)
        .ok_or(MarketplaceError::ArithmeticOverflow)?
        / BASIS_POINT_SCALE;
    whole_fee
        .checked_add(remainder_fee)
        .ok_or(MarketplaceError::ArithmeticOverflow.into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn immutable_campaign_mode_rejects_fallback_and_preserves_wire_values() {
        assert!(CampaignStatus::Active.supports_settlement(false));
        assert!(!CampaignStatus::Active.supports_settlement(true));
        assert!(!CampaignStatus::DeviceRequired.supports_settlement(false));
        assert!(CampaignStatus::DeviceRequired.supports_settlement(true));
        assert!(!CampaignStatus::Reclaimed.supports_settlement(true));
        assert!(!CampaignStatus::Reclaimed.supports_settlement(false));
        for (status, expected) in [
            (CampaignStatus::Active, 0),
            (CampaignStatus::Reclaimed, 1),
            (CampaignStatus::DeviceRequired, 2),
        ] {
            let mut bytes = Vec::new();
            status.serialize(&mut bytes).unwrap();
            assert_eq!(bytes, [expected]);
        }
    }

    #[test]
    fn fee_rounds_down_without_overflow() {
        for amount in [0, 1, 499, 500, 2_500_000, u64::MAX] {
            for bps in [0, 1, 200, MAX_FEE_BPS] {
                let expected = (u128::from(amount) * u128::from(bps)) / 10_000;
                assert_eq!(
                    u128::from(calculate_fee_atomic(amount, bps).unwrap()),
                    expected
                );
            }
        }
    }
}
