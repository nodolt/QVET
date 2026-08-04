type LedgerRecord = {
  node: string;
  collateral: string;
  uptimeCredits: string;
  dailyReward: string;
  challenge: "Clear" | "Review open";
};

const LEDGER_RECORDS: readonly LedgerRecord[] = [
  {
    node: "QVET-NODE-001",
    collateral: "5,000 units",
    uptimeCredits: "1,440 / 1,440",
    dailyReward: "1,086.42 units",
    challenge: "Clear",
  },
  {
    node: "QVET-NODE-002",
    collateral: "5,000 units",
    uptimeCredits: "1,438 / 1,440",
    dailyReward: "1,021.67 units",
    challenge: "Clear",
  },
  {
    node: "QVET-NODE-003",
    collateral: "5,000 units",
    uptimeCredits: "1,432 / 1,440",
    dailyReward: "948.13 units",
    challenge: "Review open",
  },
  {
    node: "QVET-NODE-004",
    collateral: "5,000 units",
    uptimeCredits: "1,440 / 1,440",
    dailyReward: "1,104.90 units",
    challenge: "Clear",
  },
];

interface ProofOfTrafficLedgerProps {
  onSelectChallenge: (nodeId: string) => void;
}

export function ProofOfTrafficLedger({
  onSelectChallenge,
}: ProofOfTrafficLedgerProps) {
  return (
    <div
      className="pot-ledger"
      id="proof-of-traffic-panel"
      role="tabpanel"
      aria-labelledby="proof-of-traffic-tab"
    >
      <div className="pot-ledger__intro">
        <div>
          <p className="eyebrow">PROOF OF TRAFFIC</p>
          <h5>Verified infrastructure work</h5>
        </div>
        <p>
          Deterministic demo settlement from uptime, adjacent-node vehicle
          verification, and corridor progression efficiency.
        </p>
      </div>
      <div className="pot-ledger__labels" aria-hidden="true">
        <span>Node</span>
        <span>Staked collateral</span>
        <span>Uptime credits</span>
        <span>Daily reward</span>
        <span>Challenge status</span>
      </div>
      <div className="pot-ledger__records">
        {LEDGER_RECORDS.map((record) => (
          <dl className="pot-ledger__row" key={record.node}>
            <div>
              <dt>Node</dt>
              <dd>{record.node}</dd>
            </div>
            <div>
              <dt>Staked collateral</dt>
              <dd>{record.collateral}</dd>
            </div>
            <div>
              <dt>Uptime credits</dt>
              <dd>{record.uptimeCredits}</dd>
            </div>
            <div>
              <dt>Daily reward</dt>
              <dd>{record.dailyReward}</dd>
            </div>
            <div>
              <dt>Challenge status</dt>
              <dd
                data-status={record.challenge === "Clear" ? "clear" : "review"}
              >
                {record.challenge}
                {record.challenge === "Review open" ? (
                  <button
                    type="button"
                    onClick={() => onSelectChallenge(record.node)}
                  >
                    Select audit
                  </button>
                ) : null}
              </dd>
            </div>
          </dl>
        ))}
      </div>
      <p className="pot-ledger__footnote">
        Demonstration values use the 24-hour Proof of Traffic simulator. No live
        token issuance is represented.
      </p>
    </div>
  );
}
