//! Bind an x402 receipt to its finalized transfer, including on keyless recovery.

use crate::{Order, Result};
use solana_commitment_config::CommitmentConfig;
use solana_rpc_client::nonblocking::rpc_client::RpcClient;
use solana_rpc_client_types::config::RpcTransactionConfig;
use solana_transaction_status_client_types::{
    UiTransactionEncoding, UiTransactionTokenBalance, option_serializer::OptionSerializer,
};

const MEMO: &str = "MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr";
const TOKEN: &str = "TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA";

fn balance(rows: &[UiTransactionTokenBalance], mint: &str, owner: &str) -> Option<(u8, u64)> {
    let mut matching = rows.iter().filter(|row| {
        row.mint == mint
            && row.ui_token_amount.decimals == 6
            && matches!(&row.owner, OptionSerializer::Some(name) if name == owner)
            && matches!(&row.program_id, OptionSerializer::Some(id) if id == TOKEN)
    });
    let row = matching.next()?;
    if matching.next().is_some()
        || !row
            .ui_token_amount
            .amount
            .bytes()
            .all(|b| b.is_ascii_digit())
    {
        return None;
    }
    Some((row.account_index, row.ui_token_amount.amount.parse().ok()?))
}

fn delta(
    before: &[UiTransactionTokenBalance],
    after: &[UiTransactionTokenBalance],
    mint: &str,
    owner: &str,
) -> Option<i128> {
    let (before_index, pre) = balance(before, mint, owner)?;
    let (after_index, post) = balance(after, mint, owner)?;
    (before_index == after_index).then_some(i128::from(post) - i128::from(pre))
}

pub(super) async fn verify(
    rpc: &RpcClient,
    order: &Order,
    receipt: &str,
    network: &str,
) -> Result<()> {
    let (signature, slot, memo) = order.receipt_evidence(receipt, network)?;
    let signature = signature.parse()?;
    let payment = rpc
        .get_transaction_with_config(
            &signature,
            RpcTransactionConfig {
                commitment: Some(CommitmentConfig::finalized()),
                encoding: Some(UiTransactionEncoding::Base64),
                max_supported_transaction_version: Some(0),
            },
        )
        .await?;
    let meta = payment
        .transaction
        .meta
        .ok_or("missing transaction metadata")?;
    let tx = payment
        .transaction
        .transaction
        .decode()
        .ok_or("invalid transaction")?;
    let keys = tx.message.static_account_keys();
    let has_memo = tx.message.instructions().last().is_some_and(|ix| {
        ix.data == memo.as_bytes()
            && ix.accounts.is_empty()
            && keys
                .get(usize::from(ix.program_id_index))
                .is_some_and(|key| key.to_string() == MEMO)
    });
    if payment.slot != slot
        || meta.err.is_some()
        || tx.signatures.len() != 2
        || tx.signatures[0] != signature
        || !matches!(tx.message.address_table_lookups(), Some([]))
        || !matches!(keys, [sponsor, buyer, ..] if sponsor.to_string() == order.fee_payer && buyer.to_string() == order.payer)
        || !has_memo
    {
        return Err("finalized transaction does not match the order".into());
    }
    let (OptionSerializer::Some(before), OptionSerializer::Some(after)) =
        (meta.pre_token_balances, meta.post_token_balances)
    else {
        return Err("missing transaction token balances".into());
    };
    let amount = i128::from(order.amount_atomic);
    if delta(&before, &after, &order.mint, &order.payer) != Some(-amount)
        || delta(&before, &after, &order.mint, &order.merchant) != Some(amount)
    {
        return Err("finalized token deltas do not match the order".into());
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn require_unambiguous_deltas_on_the_same_token_account() -> Result<()> {
        let prior: UiTransactionTokenBalance = serde_json::from_value(json!({
            "accountIndex": 2, "owner": "buyer", "mint": "test", "programId": TOKEN,
            "uiTokenAmount": {"amount": "20000", "decimals": 6, "uiAmount": null, "uiAmountString": "0.02"}
        }))?;
        let before = [prior.clone()];
        let mut paid = prior.clone();
        // Only the integer amount enters accounting, even with a stale UI display.
        paid.ui_token_amount.amount = "10000".into();
        let after = [paid.clone()];
        assert_eq!(delta(&before, &after, "test", "buyer"), Some(-10_000));
        assert_eq!(delta(&after, &before, "test", "buyer"), Some(10_000));
        assert_eq!(delta(&before, &after, "other", "buyer"), None);
        assert_eq!(delta(&before, &after, "test", "other"), None);
        assert_eq!(
            delta(&before, &[paid.clone(), paid.clone()], "test", "buyer"),
            None
        );
        paid.account_index = 3;
        assert_eq!(delta(&before, &[paid], "test", "buyer"), None);
        let mut wrong_unit = prior;
        wrong_unit.ui_token_amount.decimals = 9;
        assert_eq!(delta(&before, &[wrong_unit], "test", "buyer"), None);
        Ok(())
    }
}
