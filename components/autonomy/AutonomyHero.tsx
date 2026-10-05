import {
  AUTONOMY_DURATION_S,
  AUTONOMY_FREQUENCY_BAND,
  AUTONOMY_SENSOR_ID,
  AUTONOMY_SESSION_ID,
} from "@/lib/autonomy/demo-data";

export function AutonomyHero() {
  return (
    <section
      className="autonomy-hero"
      id="top"
      aria-labelledby="autonomy-hero-title"
    >
      <div className="autonomy-hero__inner">
        <div className="autonomy-hero__eyebrow-row">
          <span className="mono-label">PHYSICAL AI MOBILITY NETWORK</span>
          <span className="mono-label">FIXTURE: {AUTONOMY_SESSION_ID}</span>
        </div>

        <h1 id="autonomy-hero-title" className="autonomy-hero__title">
          Decentralized Environment Intelligence for Autonomous Mobility
        </h1>

        <p className="autonomy-hero__lede">
          QVET Autonomy turns replayable mobile 76-81 GHz FMCW radar, GNSS, and
          IMU captures into versioned WorldGraph intelligence. This
          deterministic vertical slice connects local ENU reconstruction,
          privacy-safe behavior aggregation, freshness-driven missions, and
          Solana USDC escrow.
        </p>

        <div className="autonomy-hero__pipeline">
          <div className="autonomy-hero__pipeline-step">
            <span className="mono-label">STAGE 01</span>
            <strong>Mobile RF Capture</strong>
            <p>
              76-81 GHz FMCW radar, 100 Hz IMU, GNSS pose into binary MCAP
              streams
            </p>
          </div>
          <div className="autonomy-hero__pipeline-divider" aria-hidden="true">
            -&gt;
          </div>
          <div className="autonomy-hero__pipeline-step">
            <span className="mono-label">STAGE 02</span>
            <strong>WorldGraph Ingestion</strong>
            <p>
              Tangent-plane ENU geodesy, Doppler ego-compensation, static
              feature clustering
            </p>
          </div>
          <div className="autonomy-hero__pipeline-divider" aria-hidden="true">
            -&gt;
          </div>
          <div className="autonomy-hero__pipeline-step">
            <span className="mono-label">STAGE 03</span>
            <strong>Kinematic Behavior</strong>
            <p>
              Trajectory smoothing, acceleration/braking/turn classifiers,
              spatial profiles
            </p>
          </div>
          <div className="autonomy-hero__pipeline-divider" aria-hidden="true">
            -&gt;
          </div>
          <div className="autonomy-hero__pipeline-step">
            <span className="mono-label">STAGE 04</span>
            <strong>Solana Settlement</strong>
            <p>
              Exponential freshness decay, customer USDC campaigns, on-chain
              escrow release
            </p>
          </div>
        </div>

        <div className="autonomy-hero__metrics-grid">
          <div className="autonomy-hero__metric">
            <span className="mono-label">RF FREQUENCY BAND</span>
            <strong>{AUTONOMY_FREQUENCY_BAND}</strong>
            <small>Radar-native fixture with no optical identity data</small>
          </div>
          <div className="autonomy-hero__metric">
            <span className="mono-label">PRIMARY SENSOR ID</span>
            <strong>{AUTONOMY_SENSOR_ID}</strong>
            <small>Front-facing azimuth-elevation FMCW transceiver</small>
          </div>
          <div className="autonomy-hero__metric">
            <span className="mono-label">REPLAY DURATION</span>
            <strong>{AUTONOMY_DURATION_S.toFixed(1)} Seconds</strong>
            <small>Deterministic multimodal capture session fixture</small>
          </div>
          <div className="autonomy-hero__metric">
            <span className="mono-label">ESCROW PROTOCOL</span>
            <strong>qvet_marketplace</strong>
            <small>Solana Anchor 0.30.1 program, atomic USDC payouts</small>
          </div>
        </div>
      </div>
    </section>
  );
}
