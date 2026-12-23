//! Decode pre-upgrade instruction and account bytes with the selected Anchor SDK.
use anchor_lang::{
    AccountDeserialize, AccountSerialize, AnchorDeserialize, Discriminator, InstructionData,
};
use qvet_marketplace::{instruction::SettleReward, Campaign, MarketplaceConfig, RewardClaim};
use std::{env, error::Error, fs, path::PathBuf};

fn account<T: AccountDeserialize + AccountSerialize>(
    raw: &[u8],
    space: usize,
) -> Result<(), Box<dyn Error>> {
    let value = T::try_deserialize(&mut &raw[..])?;
    // Match the program's allocated account, including unused identifier space.
    let mut saved = vec![0; space];
    value.try_serialize(&mut saved.as_mut_slice())?;
    if saved != raw {
        return Err("account serialization drift".into());
    }
    Ok(())
}

fn main() -> Result<(), Box<dyn Error>> {
    let root = PathBuf::from(env::args_os().nth(1).ok_or("expected corpus directory")?);
    let raw = fs::read(root.join("instruction.bin"))?;
    let args = SettleReward::try_from_slice(
        raw.strip_prefix(SettleReward::DISCRIMINATOR)
            .ok_or("instruction discriminator")?,
    )?;
    if args.amount_atomic != 2_500_000 || args.data() != raw {
        return Err("settlement instruction drift".into());
    }
    account::<MarketplaceConfig>(
        &fs::read(root.join("account-0.bin"))?,
        MarketplaceConfig::SPACE,
    )?;
    account::<Campaign>(&fs::read(root.join("account-1.bin"))?, Campaign::SPACE)?;
    account::<RewardClaim>(&fs::read(root.join("account-2.bin"))?, RewardClaim::SPACE)?;
    println!("Verified instruction and three accounts");
    Ok(())
}
