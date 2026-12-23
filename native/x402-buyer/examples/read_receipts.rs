//! Offline compatibility reader for legacy, unsponsored pilot receipts.
use r402_protocol::{Base64Bytes, SettleResponse};
use serde_json::Value;
use sha2::{Digest, Sha256};
use std::{env, error::Error, fs, path::PathBuf};

fn main() -> Result<(), Box<dyn Error>> {
    let root = PathBuf::from(env::args_os().nth(1).ok_or("expected corpus directory")?);
    for version in [1, 2] {
        let encoded = fs::read(root.join(format!("receipt-{version}.txt")))?;
        let bytes = Base64Bytes::from(encoded.as_slice()).decode()?;
        let SettleResponse::Success {
            payer: Some(_),
            transaction,
            ..
        } = serde_json::from_slice(&bytes)?
        else {
            return Err("expected a successful receipt".into());
        };
        let manifest: Value =
            serde_json::from_slice(&fs::read(root.join(format!("manifest-{version}.json")))?)?;
        let data = fs::read(root.join(format!("road-{version}.geojson")))?;
        if manifest["version"] != version
            || manifest["release_id"] != "road"
            || manifest["artifact_sha256"] != format!("{:x}", Sha256::digest(data))
            || transaction != fs::read_to_string(root.join(format!("signature-{version}.txt")))?
        {
            return Err("purchase or release mismatch".into());
        }
    }
    println!("Verified two legacy receipts and release digests");
    Ok(())
}
