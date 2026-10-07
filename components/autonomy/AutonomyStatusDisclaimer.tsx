export function AutonomyStatusDisclaimer() {
  return (
    <footer
      className="autonomy-disclaimer"
      aria-labelledby="disclaimer-heading"
    >
      <div className="autonomy-disclaimer__inner">
        <div className="autonomy-disclaimer__badges">
          <span className="autonomy-badge autonomy-badge--neutral">
            STATUS: DETERMINISTIC SOFTWARE PROTOTYPE
          </span>
          <span className="autonomy-badge autonomy-badge--neutral">
            SENSOR FIDELITY: 76-81 GHz FMCW FIXTURE
          </span>
          <span className="autonomy-badge autonomy-badge--neutral">
            SOLANA: LOCAL MODEL / ANCHOR 0.30.1 PARITY
          </span>
        </div>

        <h3 id="disclaimer-heading" className="autonomy-disclaimer__title">
          Engineering Scope &amp; Physical AI Boundary Disclosure
        </h3>

        <p className="autonomy-disclaimer__text">
          The telemetry, WorldGraph tile reconstructions, kinematic behavior
          classifications, and settlement flows displayed on this console are
          powered by deterministic 10-second multimodal MCAP capture sessions
          (session-3cd8859c9491127a), 76-81 GHz radar adapter processing, and a
          deterministic qvet_marketplace settlement model aligned with the
          Anchor escrow program. The page does not represent a live fleet, a
          production customer campaign, an automotive certification, or a
          city-scale commercial deployment.
        </p>

        <div className="autonomy-disclaimer__foot">
          <span className="mono-label">
            QVET AUTONOMY &bull; ENVIRONMENT INTELLIGENCE
          </span>
          <span className="mono-label">
            FIXTURE LINEAGE &amp; CONTRACT IDS DISPLAYED
          </span>
        </div>
      </div>
    </footer>
  );
}
