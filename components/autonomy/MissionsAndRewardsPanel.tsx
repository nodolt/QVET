import { MAPPING_MISSION, REWARD_QUOTE } from "@/lib/autonomy/demo-data";
import { formatUsdcAtomic, toAtomicBigInt } from "@/lib/autonomy/format";

export function MissionsAndRewardsPanel() {
  const budgetUsdc = formatUsdcAtomic(MAPPING_MISSION.budget_atomic);
  const maxBountyUsdc = formatUsdcAtomic(MAPPING_MISSION.max_bounty_atomic);
  const quoteUsdc = formatUsdcAtomic(REWARD_QUOTE.amount_atomic);

  return (
    <section
      className="autonomy-panel"
      id="missions"
      aria-labelledby="missions-heading"
    >
      <div className="autonomy-panel__header">
        <div>
          <span className="mono-label">COMPONENT 05 / 06</span>
          <h2 id="missions-heading" className="autonomy-panel__title">
            Enterprise Mapping Missions &amp; Deterministic Bounties
          </h2>
        </div>
        <div className="autonomy-status-badge">
          <span className="mono-label">CURRENCY STANDARD</span>
          <strong>USDC (Atomic Integer Units)</strong>
        </div>
      </div>

      <p className="autonomy-panel__lede">
        Autonomous vehicle OEMs, robotaxi operators, and robotics fleets sponsor
        targeted mapping campaigns. Contributors submit verified MCAP
        observation chunks to earn deterministic bounties calculated by spatial
        freshness gain, coverage completeness, and sensor quality.
      </p>

      <div className="autonomy-missions-grid">
        {/* Campaign & Mission Card */}
        <div className="autonomy-mission-card">
          <div className="autonomy-card-header">
            <span className="mono-label">ACTIVE ENTERPRISE CAMPAIGN</span>
            <span className="autonomy-badge autonomy-badge--nominal">
              {MAPPING_MISSION.status}
            </span>
          </div>

          <h3 className="autonomy-mission-title">
            {MAPPING_MISSION.campaign_id}
          </h3>
          <p className="autonomy-mission-desc">
            Physical corridor millimeter-wave feature calibration and
            lane-boundary verification for autonomous delivery pods.
          </p>

          <dl className="autonomy-mission-details">
            <div>
              <dt className="mono-label">CAMPAIGN ESCROW BUDGET</dt>
              <dd className="autonomy-metric-big">
                {budgetUsdc} <small>USDC</small>
                <span className="mono-label">
                  (
                  {toAtomicBigInt(
                    MAPPING_MISSION.budget_atomic,
                  ).toLocaleString()}{" "}
                  atomic)
                </span>
              </dd>
            </div>
            <div>
              <dt className="mono-label">MAXIMUM BOUNTY CAP</dt>
              <dd>
                <strong>{maxBountyUsdc} USDC</strong> per eligible contribution
              </dd>
            </div>
            <div>
              <dt className="mono-label">TARGET GEOGRAPHIC CELL</dt>
              <dd>
                <code>{MAPPING_MISSION.target_h3_cells[0]}</code>
              </dd>
            </div>
            <div>
              <dt className="mono-label">MINIMUM QUALITY THRESHOLD</dt>
              <dd>
                <strong>
                  {(MAPPING_MISSION.minimum_quality * 100).toFixed(0)}%
                </strong>{" "}
                normalized capture quality score
              </dd>
            </div>
          </dl>
        </div>

        {/* Reward Quote Breakdown Card */}
        <div className="autonomy-quote-card">
          <div className="autonomy-card-header">
            <span className="mono-label">
              CONTRIBUTION REWARD QUOTE (RewardQuoteV1)
            </span>
            <span className="mono-label">
              ID: {REWARD_QUOTE.reward_quote_id}
            </span>
          </div>

          <div className="autonomy-quote-hero">
            <span className="mono-label">CALCULATED BOUNTY</span>
            <strong className="autonomy-quote-amount">{quoteUsdc} USDC</strong>
            <span className="mono-label text-nominal">
              ELIGIBLE FOR LOCAL SETTLEMENT REPLAY
            </span>
          </div>

          <div className="autonomy-quote-formula">
            <div className="autonomy-formula-step">
              <span className="mono-label">MISSION MAXIMUM</span>
              <strong>{maxBountyUsdc} USDC</strong>
            </div>
            <div className="autonomy-formula-step">
              <span className="mono-label">COVERAGE SCORE</span>
              <strong>{(REWARD_QUOTE.coverage_score * 100).toFixed(0)}%</strong>
            </div>
            <div className="autonomy-formula-step">
              <span className="mono-label">QUALITY SCORE</span>
              <strong>{(REWARD_QUOTE.quality_score * 100).toFixed(0)}%</strong>
            </div>
            <div className="autonomy-formula-step">
              <span className="mono-label">FRESHNESS MULTIPLIER</span>
              <strong>{REWARD_QUOTE.freshness_multiplier.toFixed(4)}x</strong>
            </div>
            <div className="autonomy-formula-step">
              <span className="mono-label">CAPPED QUOTE</span>
              <strong className="text-nominal">{quoteUsdc} USDC</strong>
            </div>
          </div>

          <div className="autonomy-provenance-box">
            <span className="mono-label">CRYPTOGRAPHIC CHUNK LINEAGE</span>
            <div className="autonomy-chunks-row">
              {REWARD_QUOTE.chunk_ids.map((cid) => (
                <span key={cid} className="autonomy-chunk-pill">
                  {cid.split(":").slice(-2).join(":")}
                </span>
              ))}
            </div>
            <small>
              All 6 chunks checksummed with SHA-256 and verified against session
              schema.
            </small>
          </div>
        </div>
      </div>
    </section>
  );
}
