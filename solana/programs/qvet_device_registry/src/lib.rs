use anchor_lang::prelude::*;

declare_id!("Feiwg3cZwtX7kWznaonNdSwqYokuze3cnN6ZotEb957N");

#[program]
pub mod qvet_device_registry {
    use super::*;

    pub fn initialize_registry(ctx: Context<InitializeRegistry>) -> Result<()> {
        require_keys_neq!(
            ctx.accounts.issuer.key(),
            ctx.accounts.upgrade_authority.key(),
            RegistryError::SeparateAuthorities
        );
        ctx.accounts.registry.set_inner(Registry {
            issuer: ctx.accounts.issuer.key(),
            bump: ctx.bumps.registry,
        });
        Ok(())
    }

    pub fn rotate_issuer(ctx: Context<RotateIssuer>) -> Result<()> {
        require_keys_neq!(
            ctx.accounts.new_issuer.key(),
            ctx.accounts.upgrade_authority.key(),
            RegistryError::SeparateAuthorities
        );
        ctx.accounts.registry.issuer = ctx.accounts.new_issuer.key();
        Ok(())
    }

    pub fn register_device(
        ctx: Context<RegisterDevice>,
        device_id: [u8; 32],
        configuration: [u8; 32],
    ) -> Result<()> {
        require!(
            device_id != [0; 32] && configuration != [0; 32],
            RegistryError::EmptyCommitment
        );
        require_keys_neq!(
            ctx.accounts.device_key.key(),
            ctx.accounts.issuer.key(),
            RegistryError::SeparateAuthorities
        );
        ctx.accounts.device.set_inner(RegistryDevice {
            device_id,
            device_key: ctx.accounts.device_key.key(),
            configuration,
            key_epoch: 1,
            lifecycle_slot: Clock::get()?.slot,
            revoked: false,
            bump: ctx.bumps.device,
        });
        Ok(())
    }

    pub fn rotate_device(
        ctx: Context<RotateDevice>,
        expected_epoch: u32,
        configuration: [u8; 32],
    ) -> Result<()> {
        let device = &mut ctx.accounts.device;
        require!(!device.revoked, RegistryError::Revoked);
        require_eq!(device.key_epoch, expected_epoch, RegistryError::WrongEpoch);
        require!(configuration != [0; 32], RegistryError::EmptyCommitment);
        require_keys_neq!(
            ctx.accounts.new_key.key(),
            ctx.accounts.issuer.key(),
            RegistryError::SeparateAuthorities
        );
        require_keys_neq!(
            ctx.accounts.new_key.key(),
            ctx.accounts.device_key.key(),
            RegistryError::SeparateAuthorities
        );
        device.key_epoch = device
            .key_epoch
            .checked_add(1)
            .ok_or(RegistryError::EpochOverflow)?;
        device.device_key = ctx.accounts.new_key.key();
        device.configuration = configuration;
        device.lifecycle_slot = Clock::get()?.slot;
        Ok(())
    }

    pub fn revoke_device(ctx: Context<RevokeDevice>, expected_epoch: u32) -> Result<()> {
        let device = &mut ctx.accounts.device;
        require!(!device.revoked, RegistryError::Revoked);
        require_eq!(device.key_epoch, expected_epoch, RegistryError::WrongEpoch);
        device.revoked = true;
        device.lifecycle_slot = Clock::get()?.slot;
        Ok(())
    }
}

#[derive(Accounts)]
pub struct InitializeRegistry<'info> {
    #[account(init, payer = payer, space = 8 + Registry::INIT_SPACE, seeds = [b"registry"], bump)]
    pub registry: Account<'info, Registry>,
    #[account(mut)]
    pub payer: Signer<'info>,
    pub issuer: Signer<'info>,
    pub system_program: Program<'info, System>,
    pub program: Program<'info, crate::program::QvetDeviceRegistry>,
    #[account(
        constraint = program.programdata_address()? == Some(program_data.key()) @ RegistryError::UnauthorizedBootstrap,
        constraint = program_data.upgrade_authority_address == Some(upgrade_authority.key()) @ RegistryError::UnauthorizedBootstrap,
    )]
    pub program_data: Account<'info, ProgramData>,
    pub upgrade_authority: Signer<'info>,
}

#[derive(Accounts)]
pub struct RotateIssuer<'info> {
    #[account(mut, seeds = [b"registry"], bump = registry.bump)]
    pub registry: Account<'info, Registry>,
    pub new_issuer: Signer<'info>,
    pub program: Program<'info, crate::program::QvetDeviceRegistry>,
    #[account(
        constraint = program.programdata_address()? == Some(program_data.key()) @ RegistryError::UnauthorizedBootstrap,
        constraint = program_data.upgrade_authority_address == Some(upgrade_authority.key()) @ RegistryError::UnauthorizedBootstrap,
    )]
    pub program_data: Account<'info, ProgramData>,
    pub upgrade_authority: Signer<'info>,
}

#[derive(Accounts)]
#[instruction(device_id: [u8; 32])]
pub struct RegisterDevice<'info> {
    #[account(seeds = [b"registry"], bump = registry.bump, has_one = issuer)]
    pub registry: Account<'info, Registry>,
    pub issuer: Signer<'info>,
    #[account(mut)]
    pub payer: Signer<'info>,
    #[account(init, payer = payer, space = 8 + RegistryDevice::INIT_SPACE, seeds = [b"device", device_id.as_ref()], bump)]
    pub device: Account<'info, RegistryDevice>,
    pub device_key: Signer<'info>,
    pub system_program: Program<'info, System>,
}

#[derive(Accounts)]
pub struct RotateDevice<'info> {
    #[account(seeds = [b"registry"], bump = registry.bump, has_one = issuer)]
    pub registry: Account<'info, Registry>,
    pub issuer: Signer<'info>,
    #[account(mut, seeds = [b"device", device.device_id.as_ref()], bump = device.bump, has_one = device_key)]
    pub device: Account<'info, RegistryDevice>,
    pub device_key: Signer<'info>,
    pub new_key: Signer<'info>,
}

#[derive(Accounts)]
pub struct RevokeDevice<'info> {
    #[account(seeds = [b"registry"], bump = registry.bump, has_one = issuer)]
    pub registry: Account<'info, Registry>,
    pub issuer: Signer<'info>,
    #[account(mut, seeds = [b"device", device.device_id.as_ref()], bump = device.bump)]
    pub device: Account<'info, RegistryDevice>,
}

#[account]
#[derive(InitSpace)]
pub struct Registry {
    pub issuer: Pubkey,
    pub bump: u8,
}

#[account]
#[derive(InitSpace)]
pub struct RegistryDevice {
    pub device_id: [u8; 32],
    pub device_key: Pubkey,
    pub configuration: [u8; 32],
    pub key_epoch: u32,
    pub lifecycle_slot: u64,
    pub revoked: bool,
    pub bump: u8,
}

#[error_code]
pub enum RegistryError {
    #[msg("Registry governance requires the program upgrade authority")]
    UnauthorizedBootstrap,
    #[msg("Issuer, upgrade authority and device signer are distinct roles")]
    SeparateAuthorities,
    #[msg("Device identifier and configuration commitment must be nonzero")]
    EmptyCommitment,
    #[msg("Device has been permanently revoked")]
    Revoked,
    #[msg("Device key epoch differs from the instruction")]
    WrongEpoch,
    #[msg("Device key epoch limit reached")]
    EpochOverflow,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn device_wire_layout_binds_the_declared_epoch_slot_and_status() {
        let account = RegistryDevice {
            device_id: [1; 32],
            device_key: Pubkey::new_from_array([2; 32]),
            configuration: [3; 32],
            key_epoch: 42,
            lifecycle_slot: 1024,
            revoked: true,
            bump: 254,
        };
        let mut wire = Vec::new();
        account.try_serialize(&mut wire).unwrap();
        assert_eq!(wire.len(), 118);
        assert_eq!(&wire[104..108], &42_u32.to_le_bytes());
        assert_eq!(&wire[108..116], &1024_u64.to_le_bytes());
        assert_eq!(&wire[116..], &[1, 254]);
    }
}
