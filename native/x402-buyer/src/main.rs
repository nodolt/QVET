//! A local buyer. The upstream middleware owns the 402 exchange and transaction.
//! The caller supplies a pre-approved order over stdin and consumes the exact bytes.

// The locked Solana client uses curve25519-dalek 4.1.3. Follow the stable
// compiler workaround for RUSTSEC-2026-0620 until the graph accepts 5.1.
#[cfg(target_arch = "x86_64")]
#[rustversion::not(stable)]
compile_error!("Build the local x402 buyer with stable Rust on x86-64 (RUSTSEC-2026-0620).");

mod receipt;

use std::{
    error::Error,
    io::{self, Read},
    sync::{
        Arc, OnceLock,
        atomic::{AtomicBool, Ordering},
    },
    time::Duration,
};

use r402_client::{
    AllowedAssets, ClientHooks, CreatedPayment, HookDecision, PaymentCreationContext,
    SpendControlAsset, SpendControls,
};
use r402_http::{PAYMENT_RESPONSE, X402Client};
use r402_protocol::{Base64Bytes, PaymentRequired, SettleResponse};
use r402_svm::SolanaExactClient;
use reqwest::{Client, Response, StatusCode, Url, redirect::Policy};
use serde::Deserialize;
use serde_json::json;
use sha2::{Digest, Sha256};
use solana_commitment_config::CommitmentConfig;
use solana_keypair::Keypair;
use solana_rpc_client::{
    http_sender::HttpSender, nonblocking::rpc_client::RpcClient, rpc_client::RpcClientConfig,
};
use solana_signer::Signer;
use tokio::time::{Instant, sleep};

type Result<T> = std::result::Result<T, Box<dyn Error>>;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Order {
    origin: String,
    genesis: String,
    mint: String,
    merchant: String,
    fee_payer: String,
    amount_atomic: u64,
    digest: String,
    approved: PaymentRequired,
    token: String,
    payer: String,
    // A restarted buyer only needs the order and its tenant credential.
    keypair: Option<Vec<u8>>,
}

// A second challenge on GET must match the approved offer, including the URL
// and memo. Spend controls alone do not pin the recipient or the resource.
struct Approval {
    expected: PaymentRequired,
    claimed: AtomicBool,
    submitted: Arc<OnceLock<String>>,
}

impl ClientHooks for Approval {
    async fn before_payment_creation(&self, ctx: &PaymentCreationContext) -> HookDecision {
        if self.expected == ctx.payment_required && !self.claimed.swap(true, Ordering::AcqRel) {
            HookDecision::Continue
        } else {
            HookDecision::Abort {
                reason: "unapproved_payment".into(),
                message: "challenge changed or payment already authorized".into(),
            }
        }
    }

    async fn after_payment_creation(&self, _: &PaymentCreationContext, payment: &CreatedPayment) {
        self.submitted
            .get_or_init(|| payment.signed_payload.clone());
    }
}

// For a rejected control report only the public fields the SDK echoed.
fn echoed_terms(payload: &str) -> Result<serde_json::Value> {
    let bytes = Base64Bytes::from(payload.as_bytes()).decode()?;
    let value: serde_json::Value = serde_json::from_slice(&bytes)?;
    Ok(json!({
        "x402Version": value["x402Version"],
        "resource": value["resource"],
        "accepted": value["accepted"]
    }))
}

impl Order {
    fn validate(&self) -> Result<(Url, String)> {
        let url = Url::parse(&self.approved.resource.url)?;
        let reference = self.genesis.get(..32).ok_or("invalid genesis")?;
        if url.scheme() != "http"
            || url.host_str() != Some("127.0.0.1")
            || url.origin().ascii_serialization() != self.origin
            || !url.username().is_empty()
            || url.password().is_some()
            || url.query().is_some()
            || url.fragment().is_some()
            || matches!(
                reference,
                "5eykt4UsFv8P8NJdTREpY1vzqKqZKvdp"
                    | "EtWTRABZaYq6iMfeYKouRu166VU2xqa1"
                    | "4uhcVJyU9pJkvQyS88uRDiswHXSCkY3z"
            )
        {
            return Err("expected a local resource and non-public validator".into());
        }
        let network = format!("solana:{reference}");
        let [terms] = self.approved.accepts.as_slice() else {
            return Err("expected exactly one payment option".into());
        };
        let extra = terms.extra.as_ref().ok_or("missing sponsor terms")?;
        if self.amount_atomic == 0
            || self.amount_atomic > 1_000_000_000_000
            || terms.scheme != "exact"
            || terms.network.to_string() != network
            || terms.asset.as_str() != self.mint
            || terms.pay_to.as_str() != self.merchant
            || terms.amount.as_str() != self.amount_atomic.to_string()
            || extra["feePayer"] != self.fee_payer
            || extra["memo"].as_str().is_none_or(str::is_empty)
            || !(1..=120).contains(&terms.max_timeout_seconds)
        {
            return Err("payment terms do not match the order".into());
        }
        Ok((url, network))
    }

    fn receipt_evidence(&self, receipt: &str, network: &str) -> Result<(String, u64, &str)> {
        let decoded = Base64Bytes::from(receipt.as_bytes()).decode()?;
        let SettleResponse::Success {
            payer: Some(owner),
            network: chain,
            amount: Some(amount),
            transaction,
            extensions,
            ..
        } = serde_json::from_slice::<SettleResponse>(&decoded)?
        else {
            return Err("missing or unsuccessful payment receipt".into());
        };
        let detail = extensions
            .get("qvet")
            .ok_or("missing relay evidence")?
            .to_value();
        let extra = self
            .approved
            .accepts
            .first()
            .and_then(|terms| terms.extra.as_ref())
            .ok_or("missing approved payment terms")?;
        if owner != self.payer
            || chain != network
            || amount != self.amount_atomic.to_string()
            || detail["mode"] != "local-validator"
            || detail["feePayer"] != self.fee_payer
            || detail["memo"] != extra["memo"]
        {
            return Err("receipt does not match the purchase".into());
        }
        let slot = detail["finalizedSlot"]
            .as_u64()
            .ok_or("missing finalized slot")?;
        let memo = extra["memo"].as_str().ok_or("missing approved memo")?;
        Ok((transaction.to_string(), slot, memo))
    }
}

fn local_rpc() -> Result<RpcClient> {
    let client = rpc_http::Client::builder()
        .no_proxy()
        .redirect(rpc_http::redirect::Policy::none())
        .timeout(Duration::from_secs(8))
        .build()?;
    Ok(RpcClient::new_sender(
        HttpSender::new_with_client("http://127.0.0.1:8899", client),
        RpcClientConfig::with_commitment(CommitmentConfig::confirmed()),
    ))
}

async fn deliver(
    mut response: Response,
    order: &Order,
    network: &str,
    rpc: &RpcClient,
    signed: bool,
    pending: u32,
) -> Result<()> {
    let receipt = response
        .headers()
        .get(PAYMENT_RESPONSE)
        .ok_or("missing receipt")?
        .to_str()?
        .to_owned();
    receipt::verify(rpc, order, &receipt, network).await?;
    let mut bytes = Vec::new();
    while let Some(chunk) = response.chunk().await? {
        if bytes.len() + chunk.len() > 8 * 1024 * 1024 {
            return Err("artifact exceeds size limit".into());
        }
        bytes.extend_from_slice(&chunk);
    }
    let digest = format!("{:x}", Sha256::digest(&bytes));
    if digest != order.digest
        || response.headers().get("etag").and_then(|v| v.to_str().ok())
            != Some(&format!("\"{digest}\""))
        || response
            .headers()
            .get("content-type")
            .and_then(|v| v.to_str().ok())
            != Some("application/geo+json")
    {
        return Err("delivered artifact differs from the order".into());
    }
    println!(
        "{}",
        json!({
            "status": 200, "signed": signed, "pending_gets": pending,
            "receipt": receipt, "artifact": Base64Bytes::encode(bytes).to_string()
        })
    );
    Ok(())
}

// Poll the original URL after a pending response, lost reply or buyer restart.
// No signing middleware participates in recovery, even on a new 402.
async fn recover(http: &Client, url: &Url, token: &str) -> Result<(Response, u32)> {
    let deadline = Instant::now() + Duration::from_secs(60);
    let mut pending = 0;
    while Instant::now() < deadline {
        match http.get(url.clone()).bearer_auth(token).send().await {
            Ok(response) if response.status() == StatusCode::OK => return Ok((response, pending)),
            Ok(response) if response.status() == StatusCode::ACCEPTED => pending += 1,
            Ok(_) => return Err("delivery unresolved, refusing another payment".into()),
            Err(error) if error.is_connect() || error.is_timeout() => {}
            Err(error) => return Err(error.into()),
        }
        sleep(Duration::from_secs(1)).await;
    }
    Err("delivery deadline elapsed, retain the purchase URL".into())
}

#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<()> {
    let mut order: Order = serde_json::from_reader(io::stdin().lock().take(32_768))?;
    let (url, network) = order.validate()?;
    let rpc = Arc::new(local_rpc()?);
    if rpc.get_genesis_hash().await?.to_string() != order.genesis {
        return Err("validator genesis mismatch".into());
    }
    let http = Client::builder()
        .no_proxy()
        .redirect(Policy::none())
        .timeout(Duration::from_secs(12))
        .build()?;
    let Some(secret) = order.keypair.take() else {
        let (response, pending) = recover(&http, &url, &order.token).await?;
        return deliver(response, &order, &network, &rpc, false, pending).await;
    };
    let buyer = Arc::new(Keypair::try_from(secret.as_slice())?);
    drop(secret);
    if buyer.pubkey().to_string() != order.payer {
        return Err("unexpected buyer signing key".into());
    }
    let submitted = Arc::new(OnceLock::new());
    let paid = X402Client::new()
        .register(SolanaExactClient::new(buyer, rpc.clone()))
        .with_spend_controls(SpendControls {
            allowed_assets: AllowedAssets::List(vec![SpendControlAsset {
                network: network.parse()?,
                asset: order.mint.as_str().into(),
                max_amount_per_payment: Some(order.amount_atomic.to_string().into()),
            }]),
            ..SpendControls::default()
        })
        .with_hook(Approval {
            expected: order.approved.clone(),
            claimed: AtomicBool::new(false),
            submitted: submitted.clone(),
        })
        .wrap(http.clone());

    let result = paid.get(url.clone()).bearer_auth(&order.token).send().await;
    drop(paid);
    let signed = submitted.get().is_some();
    let (response, pending) = match result {
        Ok(response) if response.status() == StatusCode::OK => (response, 0),
        Ok(response) if response.status() == StatusCode::ACCEPTED => {
            recover(&http, &url, &order.token).await?
        }
        Ok(response) => {
            let status = response.status().as_u16();
            let problem = if status == 422 && response.content_length().is_some_and(|n| n <= 4096) {
                response.json::<serde_json::Value>().await?["error"].clone()
            } else {
                serde_json::Value::Null
            };
            let echoed = submitted
                .get()
                .map(|payload| echoed_terms(payload))
                .transpose()?;
            println!(
                "{}",
                json!({
                    "status": status, "signed": signed, "problem": problem, "echoed": echoed
                })
            );
            return Ok(());
        }
        Err(reqwest_middleware::Error::Reqwest(_)) if signed => {
            recover(&http, &url, &order.token).await?
        }
        Err(error) => return Err(error.into()),
    };
    deliver(response, &order, &network, &rpc, signed, pending).await
}

#[cfg(test)]
mod tests {
    use super::*;

    fn order() -> Result<Order> {
        let genesis = Keypair::new().pubkey().to_string();
        let mint = Keypair::new().pubkey().to_string();
        let merchant = Keypair::new().pubkey().to_string();
        let fee_payer = Keypair::new().pubkey().to_string();
        let approved = serde_json::from_value(json!({
            "x402Version": 2,
            "resource": {"url": "http://127.0.0.1:8080/resource"},
            "accepts": [{
                "scheme": "exact", "amount": "10000", "maxTimeoutSeconds": 120,
                "asset": mint, "network": format!("solana:{}", &genesis[..32]),
                "payTo": merchant, "extra": {"feePayer": fee_payer, "memo": "invoice"}
            }]
        }))?;
        Ok(Order {
            origin: "http://127.0.0.1:8080".into(),
            genesis,
            mint,
            merchant,
            fee_payer,
            approved,
            amount_atomic: 10_000,
            digest: "a".repeat(64),
            token: String::new(),
            payer: Keypair::new().pubkey().to_string(),
            keypair: None,
        })
    }

    #[test]
    fn reject_unapproved_terms_before_rpc() -> Result<()> {
        let mut order = order()?;
        order.validate()?;
        let initial = order.approved.clone();
        for field in ["amount", "asset", "payTo", "scheme", "network"] {
            let mut challenge = serde_json::to_value(&initial)?;
            challenge["accepts"][0][field] = match field {
                "amount" => json!("10001"),
                "network" => json!("solana:EtWTRABZaYq6iMfeYKouRu166VU2xqa1"),
                _ => json!("different"),
            };
            order.approved = serde_json::from_value(challenge)?;
            assert!(order.validate().is_err(), "{field}");
        }
        order.approved = initial;
        order.fee_payer = order.merchant.clone();
        assert!(order.validate().is_err());
        Ok(())
    }

    #[tokio::test]
    async fn get_challenge_is_pinned_and_single_use() -> Result<()> {
        let order = order()?;
        let gate = Approval {
            expected: order.approved.clone(),
            claimed: AtomicBool::new(false),
            submitted: Arc::new(OnceLock::new()),
        };
        let mut ctx = PaymentCreationContext::new(order.approved);
        ctx.payment_required.resource.url.push_str("/elsewhere");
        assert!(matches!(
            gate.before_payment_creation(&ctx).await,
            HookDecision::Abort { .. }
        ));
        let ctx = PaymentCreationContext::new(gate.expected.clone());
        assert!(matches!(
            gate.before_payment_creation(&ctx).await,
            HookDecision::Continue
        ));
        assert!(matches!(
            gate.before_payment_creation(&ctx).await,
            HookDecision::Abort { .. }
        ));
        Ok(())
    }

    #[test]
    fn receipt_must_match_authorized_terms() -> Result<()> {
        let order = order()?;
        let (_, network) = order.validate()?;
        let receipt = json!({
            "success":true, "payer":order.payer, "network":network, "amount":"10000",
            "transaction":"signature", "extensions":{"qvet":{
                "mode":"local-validator", "memo":"invoice", "feePayer":order.fee_payer,
                "finalizedSlot":123
            }}
        });
        let encode =
            |v: &serde_json::Value| Base64Bytes::encode(v.to_string().as_bytes()).to_string();
        assert_eq!(order.receipt_evidence(&encode(&receipt), &network)?.1, 123);
        for field in ["amount", "payer", "network"] {
            let mut altered = receipt.clone();
            altered[field] = json!("different");
            assert!(order.receipt_evidence(&encode(&altered), &network).is_err());
        }
        for field in ["finalizedSlot", "memo", "feePayer", "mode"] {
            let mut altered = receipt.clone();
            altered["extensions"]["qvet"][field] = json!("different");
            assert!(order.receipt_evidence(&encode(&altered), &network).is_err());
        }
        Ok(())
    }
}
